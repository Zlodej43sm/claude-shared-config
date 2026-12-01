---
name: daily-status
description: Prepare your daily stand-up status from your own Claude Code sessions and git activity - in one repo, or across a whole workspace folder of repos, even when that folder is not a git repo - per ticket (key, short Jira summary, what was done, what is next), blockers, and a 30-second version to read out. Default day is yesterday (on a day with no activity, the last active day before it); any past day can be asked for. Read-only; posts nothing. Use when asked for a "daily status", "stand-up update", "daily update", "what did I do yesterday" or "what did I do on <day>". Usage: /daily-status [yesterday | today | -N | YYYY-MM-DD | <weekday> | "last friday"] [--workspace=<root>] [--repo=<path>] [--author=<email>] [--no-jira]
---

# daily-status — what I did, what I'll do next

The reader is the team at stand-up. They want tickets and outcomes, not commits, SHAs or file names.

## Input (`args`)

- No date: yesterday. If yesterday has no activity (a weekend, a day off), the collector steps back to the last
  day that has some, up to 7 days.
- A date: `today`, `yesterday`, `-N` (N days ago), `YYYY-MM-DD`, or words such as `friday`, `last tuesday`,
  `20 nov`. Turn words into `YYYY-MM-DD` yourself from today's date (a bare weekday means the most recent past
  one). An explicit date is reported as is, even when empty.
- `--workspace=<root>`: report on a workspace folder that holds several git repos (default: the current folder).
  The status covers the Claude sessions of the whole workspace, including sessions started at its root, and the
  commits of every repo directly under it. Use this for a workspace root; it works when the folder is not a git repo.
- `--repo=<path>`: report on that one repo only. Use it when the user names a single repo.
- `--author=<email>`: the git author to match. Default `git config user.email` of the repo.
- `--no-jira`: skip the Jira lookup.

## Step 1 — collect the activity

```bash
eval "$(python3 .claude/tools/env_exports.py)"   # JIRA_WORKSPACE, JIRA_BASE_URL; fine if .claude/.env is absent
python3 -I .claude/tools/activity.py [<YYYY-MM-DD | -N | today>] [--workspace <root> | --repo <path>] [--author <email>]
```

Pass no date argument when the user gave none, so the fallback to the last active day works. Without `--repo`, the
collector runs in workspace mode when the current folder is not inside a git repo (the workspace root), and in repo
mode otherwise. Use `--workspace <root>` to cover the whole workspace from anywhere. Run it once; do not loop over
repos. The output schema is in the script's header (`tools/activity.py`, day mode). `mode` and `repos` say which
mode ran. In short:

- `git.commits`, `git.branches_touched`, `git.reflog` — your commits on all branches, checkouts, rebases and pulls
  on that day. In workspace mode each commit and reflog entry has a `repo` field and branches read `repo:branch`.
- `claude.sessions` — every Claude Code session that day for this folder: sessions started at the workspace root
  or in any of its repos (`started_in` shows the parent folder when the session was started above the repo). Each
  has a title, branches, your prompts, slash commands, files edited, open and done todos, and the last reply. A
  session may touch no repo at all (planning, investigation, Slack or Notion work): it still counts.
- `now` — in repo mode, the current branch, uncommitted files, unpushed commits, recent branches and
  `.claude/plans/`. In workspace mode the same fields are flattened over all repos, prefixed with the repo name.
  `since`: commits and sessions after the reported day, up to now.
- `tickets` — Jira-looking keys and where each was seen (`branch`, `commit`, `title`, `prompt`, `reply`). Skip keys
  that name something else, such as API keys (`API-172`) or a ticket quoted from another team's message.

Exit `1` means a bad date, a missing workspace folder, or `--repo` outside a git repo: say so in one line and stop.
If `fell_back` is true, start the status with "No activity on <requested_date>; showing <date>, the last active
day." If there are sessions but no commits and the user expected some, mention `--author` (commits may use another
email). Zero commits across the workspace is normal when the work was planning or analysis: say so, do not treat it
as a failure.

## Step 2 — look up the tickets

Skip with `--no-jira`. Take the keys from `tickets`, plus keys in plan file names (`now.recent_plans`) and in
`now.since`, at most 8. A key seen only in a prompt (often a pasted message) counts only when the session clearly
worked on it.

Fetch each key's summary and status in parallel, using the access order in `agents/jira-context.md` → "Access
paths" (hosted Atlassian MCP `getJiraIssue`, then `mcp__atlassian__jira_get_issue`, then
`python3 .claude/tools/atlassian_fetch.py jira <KEY>`). Only the summary and status are needed: no description,
comments or Confluence pages. If no path works, take the short description from the branch name, the commit
subjects or the session title, and add one line at the end: "Jira not reached — ticket titles are guessed from
branches and commits."

## Step 3 — build the picture per ticket

Group all activity under tickets. A session or commit belongs to a ticket when its branch, title, commit text or
plan file names the key, or when it edited the same files as that ticket's commits. Everything else goes under
**Other**, and only if it is worth saying at stand-up (an investigation, a review, a production check, a doc).
Leave out sessions that only tuned tooling or asked a one-line question, and sessions that were themselves a
status request: their reply describes an earlier day.

**Done** — outcomes, in plain words. Commits say what changed. Sessions without commits are still work:
investigation, root cause found, plan written, PR reviewed, job run on UAT, support question answered. Read the
session titles, prompts and `last_reply` to find the outcome ("merged as PR #…", "found the cause…"). One line
per ticket, two at most. Every ticket line says two things: what the task is about (a few words, from the Jira
summary, or from the session title when Jira is not reached) and what was done on it.

**Next** — use the evidence in this order, and never invent work:

1. `now.since` — what you already started after the reported day (for "yesterday", that is today so far).
2. `open_todos` of the last session on the ticket.
3. Next steps or open questions at the end of `last_reply`.
4. Git state: unpushed commits or uncommitted files on a ticket's branch → "finish and push", "open the PR".
5. A plan in `now.recent_plans` with steps left, and the Jira status (In Review → address review comments;
   In Progress → continue).

A ticket with no evidence of next steps gets no **Next** line. If nothing at all is found, write
"Next: (fill in)".

**Blockers** — only with evidence: a prompt or reply that says waiting for someone, access missing, an environment
down, a failing pipeline that is not yours. Otherwise "none".

## Step 4 — write the status

Plain, short English, first person, past tense for Done and future for Next. No SHAs, file paths, line counts or
branch names. Ticket key first, then what the task is about in about 8 words (the Jira summary cut short, or the
session title), then what was done. Do not quote prompts: they can hold pasted Slack messages, customer data, names
or secrets. Use the outcome only.

```
**Daily status — <Weekday, DD Mon> · <repo name(s), or "workspace (N repos)" in workspace mode>**

**Done**
- **<KEY>** — <what the task is about, ~8 words> (<status>): <what was done>.
- **Other**: <what was done>.

**Next**
- **<KEY>** — <short summary>: <next step>.

**Blockers**: <none | the blocker>.

**30 seconds**
> <Yesterday | On <weekday>> I <done, by ticket, in 2–3 sentences>. <Today> I'll <next>. <No blockers | blocker>.
```

The **30 seconds** paragraph is at most 80 words (about 30 seconds read aloud). It names each ticket by key, then a
few words on what the task is about, then what was done on it, for example "MORE-4404, the batch coupon update
design, where I wrote the analysis and chose option A". Keep it to the ticket summaries, not the full Jira text. When the reported day is not yesterday, say "On <weekday>" instead of
"Yesterday". When the reported day is today, Done is "so far today" and Next is "for the rest of the day".

End with one line: `Sources: <n> commits in <r> repos, <m> Claude sessions<, Jira: <oauth|mcp|rest|not reached>>.`
(In repo mode, say `in 1 repo`.) If any
**Next** item came from steps 2–5 above rather than from `now.since`, add: "Next is inferred from open todos and
the last session — check it."

## Constraints

- Read-only. The collector runs git read commands and reads `~/.claude/projects/*.jsonl`; Jira is read with GETs
  only. Nothing is written, committed or posted. To share the status, the user copies it.
- Only your activity: commits are filtered by author, sessions are your local Claude Code sessions.
- Claude sessions are the main source for a workspace: a day of planning, review or analysis has no commits and
  still belongs in Done.
- Sub-agent work (`isSidechain`) is skipped; the main session's prompts and replies already describe it.
