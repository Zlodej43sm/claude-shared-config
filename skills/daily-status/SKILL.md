---
name: daily-status
description: Prepare your daily stand-up status from your Claude Code session history, with your git activity as a second source - in one repo, or across a workspace folder of repos, even when that folder is not a git repo. Per ticket - the key, what the task is about, what was done, what is next - plus blockers and a 30-second Progress / Plan / Problems version to paste or read out. Default day is yesterday (on a day with no activity, the last active day before it); any past day can be asked for. Read-only; posts nothing. Use when asked for a "daily status", "stand-up update", "daily update", "what did I do yesterday" or "what did I do on <day>". Usage: /daily-status [yesterday | today | -N | YYYY-MM-DD | <weekday> | "last friday"] [--workspace=<root>] [--repo=<path>] [--author=<email>] [--no-jira]
---

# daily-status — what I did, what I'll do next

The reader is the team at stand-up. They want tickets and outcomes, not commits, SHAs or file names.

The status is built from two sources:

| Source | What it shows |
|---|---|
| Claude Code sessions (main) | All work done with Claude, including work that leaves no commit: planning, analysis, reviews, production checks, Slack and Notion drafts |
| Git | Commits, checkouts and unpushed work: what changed in code |

## Input (`args`)

- No date: yesterday. If yesterday has no activity (a weekend, a day off), the collector steps back to the last
  day that has some, up to 7 days.
- A date: `today`, `yesterday`, `-N` (N days ago), `YYYY-MM-DD`, or words such as `friday`, `last tuesday`,
  `20 nov`. Turn words into `YYYY-MM-DD` yourself from today's date (a bare weekday means the most recent past
  one). An explicit date is reported as is, even when empty.
- `--workspace=<root>`: report on a folder that holds several git repos (default: the current folder). Covers the
  sessions started at the root or in any repo under it, and the commits of every repo directly under it. Works
  when the folder is not a git repo.
- `--repo=<path>`: report on that one repo only. Use it when the user names a single repo.
- `--author=<email>`: the git author to match. Default `git config user.email`.
- `--no-jira`: skip the Jira lookup.

## Step 1 — collect the activity

```bash
eval "$(python3 .claude/tools/env_exports.py)"   # JIRA_WORKSPACE, JIRA_BASE_URL; fine if .claude/.env is absent
python3 -I .claude/tools/activity.py [<YYYY-MM-DD | -N | today>] [--workspace <root> | --repo <path>] [--author <email>]
```

Pass no date when the user gave none, so the fallback to the last active day works. Run the collector once; do not
loop over repos. Without `--repo` it runs in workspace mode when the current folder is not inside a git repo, and in
repo mode otherwise. `mode` and `repos` in the output say which mode ran. The full schema is in the header of
`tools/activity.py` (day mode). In short:

- `claude.sessions` — every Claude Code session of that day, started at the workspace root or in any of its repos
  (`started_in` names the parent folder when the session was started above the repo). Each has a title, branches,
  your prompts, slash commands, files edited, open and done todos, and the last reply. A session that touched no
  repo still counts.
- `git.commits`, `git.branches_touched`, `git.reflog` — your commits on all branches, checkouts, rebases and pulls.
  In workspace mode each commit and reflog entry has a `repo` field and branches read `repo:branch`.
- `now` — current branch, uncommitted files, unpushed commits, recent branches and `.claude/plans/`; in workspace
  mode flattened over all repos and prefixed with the repo name. `now.since` lists the commits and sessions after
  the reported day, up to now.
- `tickets` — Jira-looking keys and where each was seen (`branch`, `commit`, `title`, `prompt`, `reply`). Skip keys
  that name something else, such as an API key (`API-172`) or a ticket quoted from another team's message.

Exit `1` means a bad date, a missing workspace folder, or `--repo` outside a git repo: say so in one line and stop.
If `fell_back` is true, start the status with "No activity on <requested_date>; showing <date>, the last active
day." Zero commits is normal on a day of planning or analysis. Mention `--author` only when the user expected
commits and none were found.

## Step 2 — look up the tickets

Skip with `--no-jira`. Take the keys from `tickets`, plus keys in plan file names (`now.recent_plans`) and in
`now.since`, at most 8. A key seen only in a prompt (often a pasted message) counts only when the session clearly
worked on it.

Fetch each key's summary and status in parallel, using the access order in `agents/jira-context.md` → "Access
paths" (hosted Atlassian MCP `getJiraIssue` on a V2 connector, then `mcp__atlassian__jira_get_issue`, then
`python3 .claude/tools/atlassian_fetch.py jira <KEY>`). If the V2 connector is not signed in, ask the user to sign in
to it first, as "Endpoint version" there says; use a V1 connector only when they cannot. Only the summary and status are needed. If no path works,
take what the task is about from the session titles, then branch names and commit subjects, and end the status with
"Jira not reached — ticket descriptions are guessed from session titles and commits."

## Step 3 — build the picture per ticket

Group all activity under tickets. A session or commit belongs to a ticket when its title, branch, commit text or
plan file names the key, or when it edited the same files as that ticket's commits. Everything else goes under
**Other**, and only if it is worth saying at stand-up (an investigation, a review, a production check, a doc).
Leave out sessions that only tuned tooling or asked a one-line question, and sessions that were themselves a status
request: their reply describes an earlier day.

**Done** — outcomes, in plain words. Read each session's title, prompts and `last_reply` to find the result ("merged
as PR #…", "found the cause…", "job run on UAT"). A step in the middle of a session is not its result: read to the
end. Commits confirm what changed in code. One line per ticket, two at most, saying what the task is about and what
was done.

**Next** — use the evidence in this order, and never invent work:

1. `now.since` — what you already started after the reported day (for "yesterday", that is today so far).
2. `open_todos` of the last session on the ticket.
3. Next steps or open questions at the end of `last_reply`.
4. Git state: unpushed commits or uncommitted files on a ticket's branch → "push", "open the PR".
5. A plan in `now.recent_plans` with steps left, and the Jira status (In Review → address review comments;
   In Progress → continue).

A ticket with no evidence of next steps gets no **Next** line. If nothing at all is found, write
"Next: (fill in)".

**Blockers** — only with evidence: a prompt or reply that says waiting for someone, access missing, an environment
down, a failing pipeline that is not yours. Otherwise "none".

## Step 4 — write the status

Plain, short English, first person, past tense for Done and future for Next. No SHAs, file paths, line counts or
branch names. Every ticket line in Done and Next gives the key, then what the task is about
in a few words (the Jira summary cut short, or the session title), then what was done or comes next. Do not quote
prompts: they can hold pasted Slack messages, customer data, names or secrets. Use the outcome only.

```
**Daily status — <Weekday, DD Mon> · <repo name | "workspace (N repos)">**

**Done**
- **<KEY>** — <what the task is about, ~8 words> (<Jira status>): <what was done>.
- **Other**: <what was done>.

**Next**
- **<KEY>** — <what the task is about>: <next step>.

**Blockers**: <none | the blocker>.

**30 seconds**
* Progress: <what was done, one item per task, separated by semicolons>.
* Plan: <what comes next, same items>.
* Problems: <what you wait on or what blocks you | None>.
```

The **30 seconds** part is three bullets, at most 60 words in all, ready to paste into a stand-up thread. Each item
names the task in a few plain words, without the ticket key, then what was done or comes next, for example
"Progress: designed the batch coupon sync and agreed a staging load test with the DB team; documented API key
requests". Past tense in Progress, plain verbs in Plan ("Finish …", "Check …"). Problems lists only what Blockers
lists, said as what you are waiting on; otherwise "None". Keep it safe to share: no names of people outside the team,
no customer data, no channel links, no numbers from production.

End with one line: `Sources: <m> Claude sessions, <n> commits in <r> repo(s)<, Jira: <oauth|mcp|rest|not reached>>.`
If any **Next** item came from steps 2–5 above rather than from `now.since`, add: "Next is inferred from open todos
and the last session — check it."

## Constraints

- Read-only. The collector runs git read commands and reads `~/.claude/projects/*.jsonl`; Jira is read with GETs
  only. Nothing is written, committed or posted. To share the status, the user copies it.
- Only your activity: commits are filtered by author, sessions are your local Claude Code sessions.
- Sub-agent work (`isSidechain`) is skipped; the main session's prompts and replies already describe it.
