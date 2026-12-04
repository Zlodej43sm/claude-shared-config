# roadmap.json format

One file per roadmap: `.claude/roadmaps/<slug>/roadmap.json` in the project (or workspace root).
`tools/roadmap.py` reads it, checks it, renders `index.html` next to it, and updates statuses.
It holds project values (repo paths, ticket keys, names), so it stays in the project, never in the
shared config repo.

## Top level

| Field | Required | Meaning |
|---|---|---|
| `title` | yes | Page title, a name of two to four words ("Google Yums roadmap"). |
| `slug` | yes | Folder name and the `/roadmap tick <slug>` key. Lower case, dashes. |
| `subtitle` | no | Eyebrow line: ticket keys, version, date. |
| `lead` | no | One or two sentences: what the roadmap takes from where to where. |
| `updated` | yes | `YYYY-MM-DD`; the tool sets it on `tick` and `status --write`. |
| `launch` | no | Last node of the critical path ("Go live, 5 January"). |
| `here_title`, `here_note` | no | Override the "you are here" headline; add one sentence of context. |
| `path_note` | no | One sentence under the critical path (slack, what moves the date). |
| `root` | no | Base for relative repo paths; a relative `root` is read from the JSON's folder (`"../../.."` = the project root). Default: the directory the tool runs in. |
| `repos` | no | `{alias: path}` for evidence checks. Paths relative to `root`, or absolute. |
| `phases` | yes | List of phases, in order. |
| `risks` | no | Short strings: what can slip and what it moves. |
| `sources` | no | Strings with `[label](https://…)` links: where the roadmap comes from. |
| `footer` | no | Effort totals and the date assumption. |
| `published_url` | no | The page's shared URL, reused on every republish. |
| `tick_command` | no | Command prefix the page copies. Default `/roadmap tick <slug>`. |

## Phase, step, task

```json
{ "id": "2", "title": "Foundations", "dates": "7–11 December",
  "steps": [
    { "id": "2.2", "title": "Service PR", "owner": "you", "days": 4.25,
      "critical": true, "tags": ["parallel"], "note": "One sentence of context.",
      "tasks": [
        { "id": "2.2.1", "title": "**Contract.** New `X` type, run `npm run build:types`",
          "status": "todo", "needs": ["1.2.1"], "note": "optional",
          "evidence": [ { "type": "commit", "repo": "svc", "pattern": "TICKET-1 contract" } ] }
      ] } ] }
```

- Ids are `phase.step.task` and unique. `needs` lists task or step ids; a step counts as done
  when all its tasks are done.
- `owner` is `you` or a name / team. A task without `owner` takes its step's owner (default `you`).
  Tasks owned by others show under "Waiting for others", never under "Next".
- `status`: `todo`, `doing`, `waiting` (on someone), `blocked`, `done`. `done_on` is set by the tool.
- Text fields accept `` `code` ``, `**bold**` and `[label](https://…)`; everything else is escaped.

## Evidence

All entries of a task must hold for `status` to report it as proved. Only `status --write` saves it.

| `type` | Fields | Holds when |
|---|---|---|
| `branch` | `repo`, `pattern` | a local or remote branch name contains `pattern` |
| `commit` | `repo`, `pattern` | a commit message on any branch matches `pattern` (case-insensitive) |
| `file` | `repo`, `path`, `contains`, optional `ref` | the file (at `ref`, else the working tree) contains the text |
| `pr` | `repo`, `head`, optional `state` (`open` or `merged`, default `merged`), optional `author` (default `@me`) | one of the author's last 200 PRs has a head branch containing `head`, in that state; `open` also accepts merged. Needs a signed-in `gh`; `status --no-pr` skips it |

Use evidence for tasks that end in code (a file content, a commit, a PR). Tasks that end in a
person's answer, a meeting or a setting in a third-party tool have none: the skill checks them from
their sources (ticket status, comments) or the user ticks them.
