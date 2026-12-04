#!/usr/bin/env python3
"""
roadmap — keep a project roadmap as one JSON file, check progress from git and pull
requests, and render it as a self-contained HTML page with "you are here" and "next".
Used by the `roadmap` skill. Standard library only; run with `python3 -I`.

SCHEMA_IN
  argv  render <roadmap.json> [--out <file.html>]
            Writes the page (default: index.html next to the JSON). Prints the path.
        status <roadmap.json> [--write] [--no-pr]
            Checks every task's evidence (git branch, commit, file content, pull request),
            prints where you are and what comes next. --write saves tasks the evidence
            proves done (a task is never moved back from done). --no-pr skips `gh`.
        tick <roadmap.json> <task-id>... [--status done|doing|waiting|blocked|todo]
            Sets the status of the given tasks (default done) and today's date in `updated`.
        check <roadmap.json>
            Validates the file: unique ids, known `needs`, known repos, known statuses.
  file  roadmap.json — format in skills/roadmap/references/roadmap-format.md

SCHEMA_OUT
  render  stdout: the HTML path
  status  stdout JSON {
            "here": {"phase", "step"},            step of your first ready task, else the
                                                   first step with open tasks
            "next": [task],                        your ready tasks (needs done), `doing` first, up to 3
            "waiting": [task],                     status `waiting`, or others' open tasks that are ready
            "blocked": [task],                     your open tasks whose needs are open
            "proved": [{"id", "evidence"}],        open tasks the evidence shows as done
            "evidence_errors": [{"id", "error"}],
            "counts": {"done", "total"} }
          task = {"id", "title", "owner", "status", "step"}
  tick    stdout: the changed ids
  check   stdout: "ok" or the problems, exit 1 on problems

Exit codes: 0 ok; 1 invalid file or arguments; 2 a git or gh call failed in a way that
stops the command (single evidence failures are reported, not fatal).
"""

import datetime
import html
import json
import os
import re
import shutil
import subprocess
import sys

STATUSES = ("todo", "doing", "waiting", "blocked", "done")
YOU = "you"


# ---------- file ----------

def load(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault("phases", [])
    for phase in data["phases"]:
        phase.setdefault("steps", [])
        for step in phase["steps"]:
            step.setdefault("tasks", [])
            for task in step["tasks"]:
                task.setdefault("status", "todo")
                task.setdefault("owner", step.get("owner", YOU))
                task.setdefault("needs", [])
                task.setdefault("evidence", [])
    return data


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def tasks_of(data):
    for phase in data["phases"]:
        for step in phase["steps"]:
            for task in step["tasks"]:
                yield phase, step, task


def problems(data):
    found = []
    ids = {}
    for phase in data["phases"]:
        for step in phase["steps"]:
            for key in (step.get("id"),):
                if key in ids:
                    found.append(f"duplicate id {key}")
                ids[key] = "step"
            for task in step["tasks"]:
                if task.get("id") in ids:
                    found.append(f"duplicate id {task.get('id')}")
                ids[task.get("id")] = "task"
                if not task.get("title"):
                    found.append(f"{task.get('id')}: no title")
                if task["status"] not in STATUSES:
                    found.append(f"{task['id']}: unknown status {task['status']}")
    repos = data.get("repos", {})
    for _, _, task in tasks_of(data):
        for need in task["needs"]:
            if need not in ids:
                found.append(f"{task['id']}: needs unknown id {need}")
        for ev in task["evidence"]:
            if ev.get("type") not in ("branch", "commit", "file", "pr"):
                found.append(f"{task['id']}: unknown evidence type {ev.get('type')}")
            elif ev.get("repo") not in repos:
                found.append(f"{task['id']}: evidence repo {ev.get('repo')} not in repos")
    return found


# ---------- evidence ----------

def repo_path(data, alias, base):
    path = data.get("repos", {}).get(alias)
    if path is None:
        raise ValueError(f"unknown repo {alias}")
    path = os.path.expanduser(path)
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))


def git(path, *args):
    out = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError((out.stderr.strip().splitlines() or [f"git {args[0]} failed"])[0][:200])
    return out.stdout


def check_evidence(data, ev, base, use_pr):
    """True when the evidence holds, False when it does not; raises on errors."""
    path = repo_path(data, ev["repo"], base)
    kind = ev["type"]
    if kind == "branch":
        out = git(path, "branch", "-a", "--list", f"*{ev['pattern']}*")
        return bool(out.strip())
    if kind == "commit":
        out = git(path, "log", "--all", "-i", "-1", "--format=%h", f"--grep={ev['pattern']}")
        return bool(out.strip())
    if kind == "file":
        ref = ev.get("ref")
        if ref:
            try:
                text = git(path, "show", f"{ref}:{ev['path']}")
            except RuntimeError:
                return False
        else:
            full = os.path.join(path, ev["path"])
            if not os.path.isfile(full):
                return False
            with open(full, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        return ev.get("contains", "") in text
    if kind == "pr":
        if not use_pr:
            return False
        if not shutil.which("gh"):
            raise RuntimeError("gh is not installed")
        out = subprocess.run(
            ["gh", "pr", "list", "--state", "all", "--limit", "200", "--author", ev.get("author", "@me"),
             "--json", "state,headRefName,url"],
            cwd=path, capture_output=True, text=True, timeout=60)
        if out.returncode != 0:
            raise RuntimeError((out.stderr.strip().splitlines() or ["gh pr list failed"])[0][:200])
        want = ev.get("state", "merged").upper()
        prs = [p for p in json.loads(out.stdout or "[]") if ev["head"] in p.get("headRefName", "")]
        if want == "OPEN":
            return any(p["state"] in ("OPEN", "MERGED") for p in prs)
        return any(p["state"] == want for p in prs)
    raise ValueError(f"unknown evidence type {kind}")


# ---------- where you are ----------

def summary(data):
    done_ids = {t["id"] for _, _, t in tasks_of(data) if t["status"] == "done"}
    step_done = {}
    for _, step, task in tasks_of(data):
        step_done.setdefault(step["id"], True)
        if task["status"] != "done":
            step_done[step["id"]] = False

    def ready(task):
        return all(n in done_ids or step_done.get(n) for n in task["needs"])

    def brief(step, task):
        return {"id": task["id"], "title": task["title"], "owner": task["owner"],
                "status": task["status"], "step": step["id"]}

    here = first_open = None
    nxt, waiting, blocked = [], [], []
    total = 0
    for phase, step, task in tasks_of(data):
        total += 1
        if task["status"] == "done":
            continue
        if first_open is None:
            first_open = {"phase": phase.get("id"), "step": step["id"]}
        if task["owner"] != YOU or task["status"] == "waiting":
            if task["status"] == "waiting" or ready(task):
                waiting.append(brief(step, task))
        elif task["status"] == "blocked" or not ready(task):
            blocked.append(brief(step, task))
        else:
            if here is None:
                here = {"phase": phase.get("id"), "step": step["id"]}
            if len(nxt) < 3 or task["status"] == "doing":
                nxt.append(brief(step, task))
    nxt.sort(key=lambda t: 0 if t["status"] == "doing" else 1)
    nxt = nxt[:3]
    here = here or first_open
    return {"here": here, "next": nxt, "waiting": waiting, "blocked": blocked,
            "counts": {"done": len(done_ids), "total": total}}


# ---------- page ----------

INLINE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)")


def rich(text):
    """Escape, then allow `code`, **bold** and [label](https://url)."""
    out, pos = [], 0
    text = text or ""
    for m in INLINE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f"<code>{html.escape(m.group(1))}</code>")
        elif m.group(2) is not None:
            out.append(f"<b>{html.escape(m.group(2))}</b>")
        else:
            out.append(f'<a href="{html.escape(m.group(4))}">{html.escape(m.group(3))}</a>')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def chip(text, cls):
    return f'<span class="chip {cls}">{rich(text)}</span>'


STATUS_CHIP = {"doing": ("in progress", "c-par"), "waiting": ("waiting", "c-other"),
               "blocked": ("blocked", "c-block")}


def render(data):
    info = summary(data)
    next_ids = {t["id"] for t in info["next"]}
    here_step = (info["here"] or {}).get("step")
    title = data.get("title", "Roadmap")
    slug = data.get("slug") or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    base_state = {t["id"]: t["status"] == "done" for _, _, t in tasks_of(data)}

    done_recent = [t for _, _, t in tasks_of(data) if t["status"] == "done"][-4:]

    def li(items, empty):
        if not items:
            return f"<li class='muted'>{empty}</li>"
        return "".join(f"<li><b>{html.escape(t['id'])}</b> {rich(t['title'])}</li>" for t in items)

    here_note = data.get("here_note", "")
    first_next = info["next"][0]["id"] if info["next"] else None
    headline = data.get("here_title") or (
        f"Next: task {first_next}" if first_next else "All your tasks are done")

    parts = []
    parts.append(f"""
  <header style="display:grid;gap:18px">
    <p class="eyebrow">{rich(data.get('subtitle', ''))}</p>
    <h1>{rich(title)}</h1>
    <p class="lead">{rich(data.get('lead', ''))}</p>
    <div class="progress"><div class="bar"><span id="bar"></span></div><span class="progress-label" id="plabel"></span></div>
  </header>
  <section aria-labelledby="h-here"><div class="here">
    <p class="eyebrow">You are here · updated {html.escape(data.get('updated', ''))}</p>
    <h2 id="h-here">{rich(headline)}</h2>
    {f'<p>{rich(here_note)}</p>' if here_note else ''}
    <div class="cols">
      <div><h3>Done lately</h3><ul>{li(done_recent, 'Nothing yet')}</ul></div>
      <div><h3>Waiting for others</h3><ul>{li(info['waiting'][:5], 'Nothing')}</ul></div>
      <div><h3>Next for you</h3><ul>{li(info['next'], 'Nothing ready: see blocked tasks')}</ul></div>
    </div>
  </div></section>""")

    crit = [s for p in data["phases"] for s in p["steps"] if s.get("critical")]
    if crit:
        nodes = '<span class="parr">→</span>'.join(
            f'<span class="pnode crit">{html.escape(s["id"])} {rich(s["title"])}</span>' for s in crit)
        if data.get("launch"):
            nodes += f'<span class="parr">→</span><span class="pnode live">{rich(data["launch"])}</span>'
        parts.append(f"""
  <section aria-labelledby="h-path"><div class="sec-head"><p class="eyebrow">Critical path</p>
    <h2 id="h-path">What decides the date</h2>{f'<p class="muted">{rich(data["path_note"])}</p>' if data.get('path_note') else ''}</div>
    <div class="path">{nodes}</div></section>""")

    for phase in data["phases"]:
        steps_html = []
        for step in phase["steps"]:
            meta = []
            if step.get("owner"):
                meta.append(chip(step["owner"], "c-you" if step["owner"] == YOU else "c-other"))
            if step.get("days"):
                meta.append(chip(f"{step['days']} d", "c-days"))
            for tag in step.get("tags", []):
                meta.append(chip(tag, "c-par"))
            if step.get("critical"):
                meta.append(chip("critical", "c-block"))
            if step["id"] == here_step:
                meta.append(chip("you are here", "c-next"))
            rows = []
            for task in step["tasks"]:
                cls = "next-task" if task["id"] in next_ids else ""
                extra = ""
                if task["status"] in STATUS_CHIP:
                    label, c = STATUS_CHIP[task["status"]]
                    extra += " " + chip(label, c)
                if task["owner"] != step.get("owner", YOU):
                    extra += " " + chip(task["owner"], "c-you" if task["owner"] == YOU else "c-other")
                if task["needs"]:
                    extra += f' <span class="muted">needs {html.escape(", ".join(task["needs"]))}</span>'
                note = f'<span class="muted"> · {rich(task["note"])}</span>' if task.get("note") else ""
                tid = html.escape(task["id"])
                rows.append(
                    f'<li class="{cls}"><input type="checkbox" data-id="{tid}" aria-label="Task {tid} done">'
                    f'<span class="tid">{tid}</span><span class="txt">{rich(task["title"])}{note}{extra}</span></li>')
            note = f'<p>{rich(step["note"])}</p>' if step.get("note") else ""
            steps_html.append(f"""
      <div class="step{' next' if step['id'] == here_step else ''}"><div class="row"><div class="title"><span class="sid">{html.escape(step['id'])}</span><h3>{rich(step['title'])}</h3></div><div class="meta">{''.join(meta)}</div></div>{note}
        <ul class="tasks">{''.join(rows)}</ul></div>""")
        pid = html.escape(str(phase.get("id", "")))
        now = " now" if any(s["id"] == here_step for s in phase["steps"]) else ""
        parts.append(f"""
  <section aria-labelledby="h-p{pid}" class="phase{now}">
    <div class="phase-head"><h2 id="h-p{pid}">{pid} · {rich(phase.get('title', ''))}</h2><span class="dates">{rich(phase.get('dates', ''))}</span></div>
    <div class="steps">{''.join(steps_html)}</div></section>""")

    panels = []
    if data.get("risks"):
        panels.append('<div class="panel"><h2>What can slip</h2><ul>'
                      + "".join(f"<li>{rich(r)}</li>" for r in data["risks"]) + "</ul></div>")
    if data.get("sources"):
        panels.append('<div class="panel"><h2>Sources</h2><ul>'
                      + "".join(f"<li>{rich(s)}</li>" for s in data["sources"]) + "</ul></div>")
    if panels:
        parts.append(f'<section><div class="two">{"".join(panels)}</div></section>')
    parts.append(f"""
  <section class="sync"><div class="panel">
    <h2>Send your ticks back</h2>
    <p class="muted">Ticks you make here stay in this browser. Copy the command and paste it into Claude Code; the next refresh of this page shows them for everyone.</p>
    <div class="syncrow"><code id="cmd">No changes</code><button type="button" id="copy">Copy</button></div>
  </div></section>
  <footer>{rich(data.get('footer', ''))}</footer>""")

    return (TEMPLATE.replace("__TITLE__", html.escape(title))
            .replace("__BODY__", "".join(parts))
            .replace("__STATE__", json.dumps(base_state).replace("</", "<\\/"))
            .replace("__KEY__", json.dumps(f"roadmap:{slug}"))
            .replace("__CMD__", json.dumps(data.get("tick_command", f"/roadmap tick {slug}"))))


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Unbounded:wght@500;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
:root {
  --bg: #f4f6f3; --surface: #ffffff; --sunken: #eaeee9; --ink: #18201c; --muted: #56645d; --line: #d7ded9;
  --gold: #b9780b; --gold-soft: #fbefd6; --green: #1d7653; --green-soft: #dcf0e6; --red: #b0412c; --red-soft: #f8e1da;
  --blue: #2c5c9a; --blue-soft: #dfe8f5;
  --display: "Unbounded", "Segoe UI", system-ui, sans-serif;
  --body: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #111613; --surface: #1a201c; --sunken: #151a17; --ink: #e6ebe8; --muted: #9aa8a1; --line: #2c3530;
    --gold: #e7ad45; --gold-soft: #3a2e17; --green: #5cc495; --green-soft: #183327; --red: #eb836c; --red-soft: #3b211b;
    --blue: #86ade3; --blue-soft: #1c2a3d; color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #111613; --surface: #1a201c; --sunken: #151a17; --ink: #e6ebe8; --muted: #9aa8a1; --line: #2c3530;
  --gold: #e7ad45; --gold-soft: #3a2e17; --green: #5cc495; --green-soft: #183327; --red: #eb836c; --red-soft: #3b211b;
  --blue: #86ade3; --blue-soft: #1c2a3d; color-scheme: dark;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--body); font-size: 16px; line-height: 1.55; }
.wrap { max-width: 1040px; margin: 0 auto; padding: 40px max(16px, env(safe-area-inset-right, 0px)) 64px max(16px, env(safe-area-inset-left, 0px)); display: grid; gap: 44px; }
h1, h2, h3 { font-family: var(--display); text-wrap: balance; margin: 0; letter-spacing: -0.01em; }
h1 { font-size: clamp(1.8rem, 4.4vw, 2.8rem); line-height: 1.1; font-weight: 700; }
h2 { font-size: clamp(1.15rem, 2.4vw, 1.5rem); font-weight: 700; }
h3 { font-size: 0.98rem; font-weight: 500; }
p { margin: 0; }
code { font-family: var(--mono); font-size: 0.84em; background: var(--sunken); padding: 1px 5px; border-radius: 4px; overflow-wrap: anywhere; }
a { color: var(--blue); }
.eyebrow { font-family: var(--mono); font-size: 0.75rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.lead { font-size: 1.08rem; max-width: 68ch; }
.muted { color: var(--muted); }
section { display: grid; gap: 18px; }
.sec-head { display: grid; gap: 8px; max-width: 72ch; }
.progress { display: grid; gap: 8px; max-width: 520px; }
.bar { height: 10px; border-radius: 999px; background: var(--sunken); border: 1px solid var(--line); overflow: hidden; }
.bar > span { display: block; height: 100%; width: 0; background: var(--green); transition: width 0.2s ease; }
.progress-label { font-family: var(--mono); font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.here { background: var(--gold-soft); border: 1px solid var(--gold); border-radius: 16px; padding: 20px; display: grid; gap: 14px; }
.here .cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; }
.here h3 { font-size: 0.8rem; font-family: var(--mono); font-weight: 500; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
.here ul { margin: 6px 0 0; padding-left: 18px; display: grid; gap: 5px; font-size: 0.92rem; }
.path { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.pnode { background: var(--surface); border: 1px solid var(--red); border-radius: 10px; padding: 8px 12px; font-size: 0.88rem; }
.pnode.live { background: var(--gold-soft); border-color: var(--gold); font-weight: 600; }
.parr { color: var(--muted); font-family: var(--mono); }
.phase { display: grid; gap: 12px; }
.phase-head { display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: baseline; justify-content: space-between; border-bottom: 2px solid var(--line); padding-bottom: 8px; }
.phase-head .dates { font-family: var(--mono); font-size: 0.82rem; color: var(--muted); }
.phase.now .phase-head { border-color: var(--gold); }
.steps { display: grid; gap: 10px; }
.step { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; display: grid; gap: 8px; min-width: 0; }
.step.next { border: 2px solid var(--gold); }
.step .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; justify-content: space-between; }
.step .title { display: flex; gap: 10px; align-items: baseline; min-width: 0; }
.step .sid { font-family: var(--mono); font-size: 0.75rem; color: var(--muted); }
.step .meta { display: flex; flex-wrap: wrap; gap: 6px; }
.step > p { font-size: 0.9rem; color: var(--muted); }
.step.complete h3 { text-decoration: line-through; color: var(--muted); }
.tasks { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.tasks li { display: grid; grid-template-columns: 22px 48px minmax(0, 1fr); gap: 6px; align-items: start; padding: 4px 6px; border-radius: 8px; font-size: 0.9rem; }
.tasks li.next-task { background: var(--gold-soft); }
.tasks input { width: 17px; height: 17px; margin: 2px 0 0; accent-color: var(--green); cursor: pointer; }
.tasks input:focus-visible, button:focus-visible { outline: 2px solid var(--blue); outline-offset: 2px; }
.tasks .tid { font-family: var(--mono); font-size: 0.72rem; color: var(--muted); padding-top: 2px; }
.tasks li.checked .txt { color: var(--muted); text-decoration: line-through; }
.tasks li.changed .tid { color: var(--gold); font-weight: 600; }
.chip { font-family: var(--mono); font-size: 0.7rem; padding: 3px 8px; border-radius: 999px; white-space: nowrap; }
.c-you { background: var(--green-soft); color: var(--green); }
.c-other { background: var(--blue-soft); color: var(--blue); }
.c-days { background: var(--sunken); color: var(--muted); }
.c-block { background: var(--red-soft); color: var(--red); }
.c-par { background: var(--gold-soft); color: var(--gold); }
.c-next { background: var(--gold); color: #2b1c00; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 18px; display: grid; gap: 10px; align-content: start; min-width: 0; }
.panel ul { margin: 0; padding-left: 18px; display: grid; gap: 6px; font-size: 0.9rem; }
.syncrow { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.syncrow code { font-size: 0.85rem; padding: 6px 8px; }
button { font: 500 0.85rem var(--body); padding: 6px 14px; border-radius: 8px; border: 1px solid var(--line); background: var(--sunken); color: var(--ink); cursor: pointer; }
footer { font-size: 0.85rem; color: var(--muted); border-top: 1px solid var(--line); padding-top: 18px; }
</style>
</head>
<body>
<div class="wrap">__BODY__
</div>
<script>
(function () {
  var BASE = __STATE__, KEY = __KEY__, CMD = __CMD__;
  var boxes = Array.prototype.slice.call(document.querySelectorAll('.tasks input[type="checkbox"]'));
  var local = {};
  try { local = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { local = {}; }
  Object.keys(local).forEach(function (id) { if (!(id in BASE) || local[id] === BASE[id]) delete local[id]; });
  function store() { try { localStorage.setItem(KEY, JSON.stringify(local)); } catch (e) {} }
  function render() {
    var done = 0, on = [], off = [];
    boxes.forEach(function (b) {
      var id = b.getAttribute('data-id'), li = b.closest('li');
      li.classList.toggle('checked', b.checked);
      li.classList.toggle('changed', id in local);
      if (b.checked) done++;
      if (id in local) (local[id] ? on : off).push(id);
    });
    Array.prototype.forEach.call(document.querySelectorAll('.step'), function (s) {
      var all = s.querySelectorAll('.tasks input'), ok = s.querySelectorAll('.tasks input:checked');
      s.classList.toggle('complete', all.length > 0 && all.length === ok.length);
    });
    document.getElementById('bar').style.width = (boxes.length ? done / boxes.length * 100 : 0) + '%';
    document.getElementById('plabel').textContent = done + ' of ' + boxes.length + ' tasks done';
    var cmd = [];
    if (on.length) cmd.push(CMD + ' ' + on.join(' '));
    if (off.length) cmd.push(CMD + ' ' + off.join(' ') + ' --status todo');
    document.getElementById('cmd').textContent = cmd.length ? cmd.join(' ; ') : 'No changes';
  }
  boxes.forEach(function (b) {
    var id = b.getAttribute('data-id');
    b.checked = id in local ? local[id] : !!BASE[id];
    b.addEventListener('change', function () {
      if (b.checked === !!BASE[id]) delete local[id]; else local[id] = b.checked;
      store(); render();
    });
  });
  document.getElementById('copy').addEventListener('click', function () {
    var text = document.getElementById('cmd').textContent;
    if (text === 'No changes') return;
    try { navigator.clipboard.writeText(text); } catch (e) {}
  });
  store(); render();
})();
</script>
</body>
</html>
"""


# ---------- commands ----------

def main(argv):
    if len(argv) < 2 or argv[0] not in ("render", "status", "tick", "check"):
        print(__doc__.split("SCHEMA_OUT")[0], file=sys.stderr)
        return 1
    cmd, path, rest = argv[0], argv[1], argv[2:]
    data = load(path)
    base = os.path.expanduser(data.get("root") or os.getcwd())
    if not os.path.isabs(base):
        base = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), base))

    found = problems(data)
    if cmd == "check":
        print("\n".join(found) if found else "ok")
        return 1 if found else 0
    if found:
        print("roadmap file has problems:\n" + "\n".join(found), file=sys.stderr)
        return 1

    if cmd == "render":
        out = rest[rest.index("--out") + 1] if "--out" in rest else os.path.join(os.path.dirname(os.path.abspath(path)), "index.html")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(render(data))
        print(out)
        return 0

    if cmd == "tick":
        status = "done"
        if "--status" in rest:
            i = rest.index("--status")
            status = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        if status not in STATUSES:
            print(f"unknown status {status}", file=sys.stderr)
            return 1
        wanted = set(rest)
        changed = []
        for _, _, task in tasks_of(data):
            if task["id"] in wanted and task["status"] != status:
                task["status"] = status
                if status == "done":
                    task["done_on"] = datetime.date.today().isoformat()
                else:
                    task.pop("done_on", None)
                changed.append(task["id"])
        unknown = wanted - {t["id"] for _, _, t in tasks_of(data)}
        if unknown:
            print("unknown task ids: " + ", ".join(sorted(unknown)), file=sys.stderr)
            return 1
        data["updated"] = datetime.date.today().isoformat()
        save(path, data)
        print(" ".join(changed))
        return 0

    # status
    use_pr = "--no-pr" not in rest
    proved, errors = [], []
    for _, _, task in tasks_of(data):
        if task["status"] == "done" or not task["evidence"]:
            continue
        try:
            if all(check_evidence(data, ev, base, use_pr) for ev in task["evidence"]):
                proved.append({"id": task["id"], "evidence": task["evidence"]})
        except (RuntimeError, ValueError, subprocess.TimeoutExpired, OSError) as exc:
            errors.append({"id": task["id"], "error": str(exc)})
    if "--write" in rest and proved:
        ids = {p["id"] for p in proved}
        for _, _, task in tasks_of(data):
            if task["id"] in ids:
                task["status"] = "done"
                task["done_on"] = datetime.date.today().isoformat()
        data["updated"] = datetime.date.today().isoformat()
        save(path, data)
    result = summary(data)
    result["proved"] = proved
    result["evidence_errors"] = errors
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
