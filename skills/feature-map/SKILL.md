---
name: feature-map
description: Explain a feature across services as step-through diagrams anyone can follow - one boxes-and-arrows diagram per path (entry point), plain role names with the real service name small, 1-4 word arrow labels, each step lit up with Next/Back or a click, a one-line plain sentence per step, the rules as tiles, a collapsed table of every call and event for engineers, and - always last - one whole-picture diagram with every service, database and message broker. Two modes - "plan" maps the design to build from a ticket, TA or plan (new parts marked NEW); "current" maps what the code does today, every step verified in the code (changed parts marked CHANGED). Renders one self-contained HTML page from a JSON file and shares it as an artifact when that tool is available. Use when asked to "explain / map / visualise how this feature works", "diagram of all services", "show the flow", "explain it to non-technical people", or when planning a feature that crosses services. Generic - project facts stay in the project's .claude/feature-maps/. Never commits, pushes or posts. Usage: /feature-map [plan|current] [<ticket | plan file | PR | branch | free text>]... [--out=<dir>]
---

# feature-map — a feature anyone can follow, one step at a time

The reader may have no technical background. Each diagram answers "who talks to whom, in what order, and why",
in a few words per step. Detail for engineers is there, but folded away.

## Input (`args`)

- `plan`: map the design to build. Sources: ticket, TA / design doc, plan in `.claude/plans/`, free text.
- `current` (default when a branch, PR or repo is given): map what the code does.
- Sources: ticket keys, URLs, plan files, PRs, branches, repo paths. With none, use the conversation and the
  current branch.
- `--out=<dir>`: default `.claude/feature-maps/<slug>/` in the project (or workspace) root.

## Step 1 — collect the facts

1. Read every source given and one level of what it links (`get-jira-task`, `get-confluence-page`,
   `get-notion-page`, PRs). Read the project's root `CLAUDE.md` / `AGENTS.md` and the docs it routes "how services
   connect" to (service catalogue, event list, request path).
2. **current:** for each service on the path, read the code on the branch you were given (or the default branch):
   the entry route or handler, each outbound call (client and method), each event published or consumed, the
   query filters, and each skip/guard. Note `file:line` for every step; a step you cannot point to in code does not
   go in the map (put it in `gaps` instead). Say which branch or commit each repo was read at.
3. **plan:** take the target design from the sources. Mark what exists today vs what the plan adds (`new: true`).
   Every open question in the sources goes to `gaps`. Before inventing a new service, event or method, check the
   project's existing ones (its code index or service docs) and reuse them in the map.
4. List the **paths**: each distinct way the flow starts (a different entry point, actor or trigger) is its own
   flow. A late or asynchronous follow-up (a retry, a webhook, a second chance) is its own flow too.

## Step 2 — write the JSON

Format: `references/data-format.md`; example: `examples/sample.json`. Rules:

- **One diagram per path.** Never merge two entry points into one picture.
- **Tiny words.** Node `name` is a plain role ("Booking manager", "Prize machine", "Notice board"); the real name
  goes in `tech`. Arrow `label` 1–4 words. Step `text` one sentence a child could follow; put the method, route,
  event or query in `tech`.
- Solid arrow = a call that waits for an answer; `event: true` = an async message (dashed).
- At most 10 steps per flow and a 4×3 grid of nodes; keep a shared node in the same cell in every flow.
- `rules` = who qualifies / the business conditions, as short tiles. `facts` = 2–4 key numbers.
- No ticket keys, people's names or secrets in the page. Unmerged behaviour in `current` mode is labelled by its
  branch in `source`.

## Step 3 — the whole picture (always last)

Every map ends with one `overview` diagram; the build fails without it, and the page shows it as its last section.
Do it after the paths, never instead of them:

1. Put in every service from every flow, plus each database or cache those services read or write and the message
   broker (`kind: store | broker | external`). Same plain names as in the flows; a node with a different id per
   flow joins with `ref`.
2. Arrows come from the flows by themselves (events are drawn through the broker). Add `extraEdges` only for links
   no flow shows, such as a service and its database.
3. Lay it out left to right in the order things happen: callers first, stores and the broker in the middle rows,
   async workers at the bottom. Leave empty the cells a long arrow crosses: no arrow may run through a box.

## Step 4 — render and check

```bash
python3 -I <skill-dir>/scripts/build_feature_map.py <out>/feature.json
```

It prints `ok <out>/index.html` or the list of problems to fix. Open the page in a browser (built-in browser pane
or Playwright): step through every flow once, click each chip of the whole picture, at desktop width and at a phone width, and fix overlapping labels by
moving nodes. Never hand-edit `index.html`; change the JSON and render again.

## Step 5 — share

When an artifact tool is available, publish `index.html` as an artifact (update the same artifact on later runs;
keep its slug in `feature.json` under `artifact`). It stays private until the user shares it: say so. Otherwise
give the local path.

Report in chat: the paths mapped, anything that went to `gaps`, and for `current` the branch or commit each repo
was read at.

## Updating

Run again with the same `--out`: re-read the sources, merge into the existing `feature.json` (keep node ids and
cells so the pictures stay familiar), render, and update the same artifact. A `plan` map becomes a `current` map
once the code lands: switch `mode`, verify each step in code, and turn `new` marks into what actually changed.

## What not to do

- No prose-only page, and the whole picture never replaces the per-path diagrams: it comes last, after them.
- No project values in this skill; they live in the project's `feature.json`.
- No commit, push or post on the user's behalf.
