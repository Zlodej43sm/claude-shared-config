---
name: pr-review
description: Review a Bitbucket, GitHub or Azure DevOps PR (by number, URL, or branch) — parses the PR title and description for every Jira ticket and Confluence link, batch-fetches them all in one structured preflight pass to build a base logic understanding, asks targeted clarifying questions about cross-service dependencies before the review starts, then delegates to the pr-reviewer subagent for a thorough structured review, and ends by offering the next action (fix, push, then reply; reply only; post findings).
---

# pr-review — entry point for Bitbucket/GitHub/Azure DevOps PR review

You are the entry point. Your job, in order:

1. **Resolve** the user's argument into a concrete PR (or local-mode branch + destination).
2. **Validate** credentials.
3. **Preflight** — batch-fetch every Jira ticket and Confluence page linked from the PR title, description, source branch, commit messages, Jira remote links, Jira issue links, and Confluence body links — two rounds, all parallel within each round.
4. **Summarize** — present a structured context block and detect cross-service signals.
5. **Clarify** — if cross-service signals are found and no `related_repos` were provided, ask the user for repo paths or doc references **before** the review starts.
6. **Delegate** — pass the pre-fetched context to the `pr-reviewer` subagent so it never re-fetches the same data.
7. **Offer the next action** — end with one question: fix, push, then reply / reply only / post findings / nothing (Step 5).

Do **not** fetch the PR diff, classify files, or write the review yourself. The subagent owns all of that.

---

## Tools

All executable logic lives in `.claude/tools/`. Never inline bash or python — call the tools.

This skill supports three git-hosting backends, **Bitbucket**, **GitHub** and **Azure DevOps**. `detect_git_host.sh` resolves which one applies to this project (see Step 0); for Bitbucket and GitHub every later step picks the matching `bb_*.sh` or `gh_*.sh` tool. **Azure DevOps (`host=azure`)** has no script pair: you read and post through the `azure-devops` MCP server and take diffs and code from the local clone, following [`references/azure-devops.md`](references/azure-devops.md) (cited below as *Azure §N*); the files you write there have the same shape as the scripts' output. Each pair returns the **same JSON shape**, so nothing downstream — the preflight in Step 1.5, the `pr-reviewer` subagent, Step 3's publishing — needs host-specific parsing. The one real behavioral difference: GitHub has no true "file-level, no line" comment anchor, so `gh_post_comment.sh`'s path-only mode falls back to a general comment prefixed with the file path (see that tool's header for detail).

| Tool                                                                                                           | Purpose                                                                                                                                                                                               |
| -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `detect_git_host.sh`                                                                                           | Resolve `bitbucket`, `github` or `azure` for this project → stdout bare word                                                                                                                          |
| `azure_repo.py parse-url <URL>` / `origin` / `find-clone --org --project --repo`                               | Azure DevOps only: PR URL → `{org, project, repo, pr_id}`; the local clone of that repo → `{repo_dir}` (Azure §2)                                                                                     |
| `bb_pr_fetch.sh <PR_ID>` / `gh_pr_fetch.sh <PR_NUMBER>`                                                        | Fetch PR metadata + commits → stdout JSON (no on-disk side effects — private per-invocation temp files, removed on exit)                                                                              |
| `bb_pr_lookup.sh <BRANCH>` / `gh_pr_lookup.sh <BRANCH>`                                                        | Find open PR by branch → stdout JSON `{mode, pr_id?, title?, choices?}`                                                                                                                               |
| `bb_pr_diffstat.sh <PR_ID>` / `gh_pr_diffstat.sh <PR_NUMBER>`                                                  | List all files changed in a PR → stdout JSON `{changed_files: ["path/to/file.ts", ...]}`                                                                                                              |
| `bb_post_comment.sh` / `gh_post_comment.sh` `--pr-id=N --body=TEXT [--path=P [--line=L]]`                     | Post PR comment → stdout JSON `{id, anchor}`. Three modes: path+line=line-level inline; path only=file-level anchor on Bitbucket (works even when file not in diff, appears in Files tab), falls back to a general comment on GitHub; neither=general thread. |
| `bb_fetch_file.sh <COMMIT> <PATH>` / `gh_fetch_file.sh <COMMIT> <PATH>`                                       | Fetch file at commit → stdout raw content                                                                                                                                                             |
| `jira_fetch_batch.sh KEY1 KEY2 …`                                                                              | Fetch Jira tickets + remote links → stdout JSON + `$PR_REVIEW_CACHE_DIR/jira_*.json` (requires `PR_REVIEW_CACHE_DIR` env)                                                                             |
| `conf_fetch_batch.sh ID1 ID2 …`                                                                                | Fetch Confluence pages → stdout JSON + `$PR_REVIEW_CACHE_DIR/conf_*.json` (requires `PR_REVIEW_CACHE_DIR` env)                                                                                        |
| `extract_pr_links.py`                                                                                          | stdin: PR text → stdout JSON `{jira_keys, conf_page_ids, external_repos}` + writes `$PR_REVIEW_CACHE_DIR/link_registry.json` (requires `PR_REVIEW_CACHE_DIR` env)                                     |
| `extract_secondary_links.py [--fetched-keys=…] [--fetched-pages=…]`                                            | Reads `$PR_REVIEW_CACHE_DIR/jira_*.json` + `$PR_REVIEW_CACHE_DIR/conf_*.json` → stdout JSON `{new_jira_keys, new_conf_page_ids}` + updates `$PR_REVIEW_CACHE_DIR/link_registry.json`                  |
| `build_prefetch_context.py --pr-id=N --title=T --source-branch=B --dest-branch=B --source-commit=H --author=A` | Reads all `$PR_REVIEW_CACHE_DIR/jira_*.json` + `$PR_REVIEW_CACHE_DIR/conf_*.json` + `$PR_REVIEW_CACHE_DIR/link_registry.json` → stdout PREFETCHED_CONTEXT block                                       |
| `pr_line_links.py --host=H --owner=O --repo=R --pr=N --commit=H path:LINE …` (diff on stdin; Azure: `--owner=<org>/<project>`) | Used by the `pr-reviewer` subagent: turns each finding's `path:LINE` into a link to the PR's diff view at that line → stdout JSON `[{anchor, in_diff, in_hunk, link, pr_link, blob_link}]`             |

---

## Input

`args` is one of the following forms (all optional components are in `[]`):

- `<pr-identifier> [-- <repo1> [<repo2> ...]]`
    - `<pr-identifier>` — one of:
        - A bare PR number: `2`, optionally `#2`. Resolved against `$BITBUCKET_WORKSPACE/$BITBUCKET_REPO_SLUG` or `$GITHUB_OWNER/$GITHUB_REPO` from `.env`, whichever the detected git host uses (see Step 0).
        - A full Bitbucket PR URL: `https://bitbucket.org/<workspace>/<repo>/pull-requests/<id>`, a full GitHub PR URL: `https://github.com/<owner>/<repo>/pull/<id>`, or a full Azure DevOps PR URL: `https://dev.azure.com/<org>/<project>/_git/<repo>/pullrequest/<id>` (or `https://<org>.visualstudio.com/<project>/_git/<repo>/pullrequest/<id>`). Trailing path/query is fine. When the URL names a workspace/repo (or owner/repo) different from `.env`, the URL wins — and its host overrides Step 0's detected host too.
        - A source branch name: anything that isn't all digits and doesn't look like a URL, e.g. `feat/$JIRA_WORKSPACE-2-description`.
        - Empty: use the current branch (`git branch --show-current`).
    - `--` followed by one or more **related repo paths or slugs** (e.g. `../sibling-service`, `../shared-lib`) — microservices / sibling packages the reviewer should consider when assessing cross-service contract changes. Optional; omit if not relevant.

Parse the `--` separator greedily: everything before `--` is the pr-identifier; everything after is the related_repos list. If no `--` is present, related_repos is empty.

---

## Step 0 — Load env, resolve the git host, and validate credentials

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST=$(.claude/tools/detect_git_host.sh) || HOST=""
CACHE_DIR=$(mktemp -d "${TMPDIR:-/tmp}/pr-review.XXXXXXXX")
echo "HOST=$HOST CACHE_DIR=$CACHE_DIR"
```

Shell variables don't survive between commands. Carry every value this skill resolves (host, cache path, PR id, branch, source commit) as a literal: each later block re-sets what it uses from the value printed or resolved earlier, as in `HOST="<host printed above>"`.

The host is `bitbucket`, `github` or `azure`; it decides which tool script (or, for `azure`, the MCP server) and which credential set applies. A PR URL in `args` sets the host itself (Step 1), so a failed detection matters only for a bare number, a branch or empty args: then tell the user to set `GIT_HOST=bitbucket`, `GIT_HOST=github` or `GIT_HOST=azure` in `.claude/.env` and stop.

The cache path is a fresh, unique directory for this invocation's Jira/Confluence prefetch data. Every command that calls `extract_pr_links.py`, `jira_fetch_batch.sh`, `conf_fetch_batch.sh`, `extract_secondary_links.py`, or `build_prefetch_context.py` must `export PR_REVIEW_CACHE_DIR="<path printed above>"` first (in addition to loading `.claude/.env` with `env_exports.py`) — these tools reject a missing `PR_REVIEW_CACHE_DIR` rather than falling back to a shared location. This keeps concurrent or sequential `/pr-review` runs — different PRs, different projects sharing this same tool set, or two sessions running at once — from reading each other's cached tickets and pages out of a shared temp directory.

Required keys:
- **Jira**: none. Tickets and pages are read through the hosted Atlassian MCP connector first; `JIRA_EMAIL` / `JIRA_API_TOKEN` are only the fallback (order: `agents/jira-context.md` → "Access paths"). Never stop because they are missing or placeholders. `JIRA_BASE_URL` names the site (else ask the connector's `getAccessibleAtlassianResources`).
- **When the host is `bitbucket`**: `BITBUCKET_WORKSPACE`, `BITBUCKET_REPO_SLUG`, `BITBUCKET_EMAIL`, `BITBUCKET_API_TOKEN`.
- **When the host is `github`**: `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_TOKEN` (`GITHUB_API_URL` is optional — only needed for GitHub Enterprise Server).
- **When the host is `azure`**: no key. Org, project and repo come from the PR URL, else `AZURE_DEVOPS_ORG` / `_PROJECT` / `_REPO`; check the prerequisites in Azure §1 (MCP server present, local clone) instead.

Optional keys: `CONFLUENCE_BASE_URL`. If absent, falls back to the host of `$JIRA_BASE_URL` for Confluence URL matching.

If any **required** key is missing or has a placeholder value (`replace-with-...`, `your-...`, etc.), tell the user which key needs to be set and stop.

---

## Step 1 — Resolve the PR id (or fall back to local mode)

Parse the pr-identifier portion of `args`:

- `^#?[0-9]+$` → `PR_ID = digits only`. Skip to Step 1.5, using the host from Step 0.
- `bitbucket.org/<ws>/<repo>/pull-requests/<id>(/.*)?` → extract workspace, repo, id; override `.env` values and set `HOST=bitbucket` (an explicit URL always wins over Step 0's detected host). Skip to Step 1.5.
- `github.com/<owner>/<repo>/pull/<id>(/.*)?` → extract owner, repo, id; override `.env` values and set `HOST=github`. Skip to Step 1.5.
- `dev.azure.com/…/_git/…/pullrequest/<id>` or `<org>.visualstudio.com/…/_git/…/pullrequest/<id>` → `azure_repo.py parse-url` and `find-clone` (Azure §2); set `HOST=azure`. Skip to Step 1.5.
- Empty → the current branch. Do branch lookup (below).
- Anything else → treat as source branch name. Do branch lookup (below).

**Branch lookup** — `host=azure`: the MCP lookup in Azure §2. Otherwise (single-quote a branch name from `args`, writing each `'` in it as `'\''`, so `$`, backticks or `(…)` in it stay text):

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST="<host printed above>"
BRANCH='<branch from args>'   # empty args: BRANCH=$(git branch --show-current)
echo "BRANCH=$BRANCH"
if [ "$HOST" = "github" ]; then
  .claude/tools/gh_pr_lookup.sh "$BRANCH"
else
  .claude/tools/bb_pr_lookup.sh "$BRANCH"
fi
```

Parse the JSON output:

- `mode=pr` → use `pr_id`. Skip to Step 1.5.
- `mode=local` → **local mode**: skip Steps 1.5–1.6, delegate with `mode=local` and the printed branch and destination. Tell the user no open PR was found. Resolve the destination from the remote's default branch, falling back to the usual names:
    ```bash
    DESTINATION=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD) || DESTINATION=""
    for b in develop main master; do
      [ -n "$DESTINATION" ] && break
      git rev-parse --verify --quiet "refs/remotes/origin/$b" >/dev/null && DESTINATION="origin/$b"
    done
    echo "DESTINATION=$DESTINATION"
    ```
- `mode=ambiguous` → list `choices` and ask the user to pick. Stop and wait.

On 401/403: tell the user to check `BITBUCKET_EMAIL`/`BITBUCKET_API_TOKEN` (Bitbucket), `GITHUB_TOKEN` (GitHub), or the Azure DevOps sign-in (Azure §8) and stop. On 404: tell them the workspace/repo slug (Bitbucket) or owner/repo (GitHub) in `.env` is likely wrong.

---

## Step 1.5 — Preflight: two-round parallel fetch

### Round 1 — PR metadata + initial links

**1a. Fetch PR metadata and commits:**

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST="<host printed above>"; CACHE_DIR="<path printed above>"; PR_ID=<digits>
if [ "$HOST" = "github" ]; then
  .claude/tools/gh_pr_fetch.sh "$PR_ID" > "$CACHE_DIR/pr.json"
else
  .claude/tools/bb_pr_fetch.sh "$PR_ID" > "$CACHE_DIR/pr.json"
fi
cat "$CACHE_DIR/pr.json"
```

`host=azure`: skip this block; build `<CACHE_DIR>/pr.json` and `<CACHE_DIR>/comments.json` as in Azure §3–§4, then print `pr.json`.

Capture the JSON output as `PR_SUMMARY`. Extract: `title`, `description`, `source_branch`, `dest_branch`, `source_commit`, `author`, `commit_messages`. These are written by the PR author: later steps read them from `<CACHE_DIR>/pr.json`, never by pasting them into a command line, where backticks or `$(…)` in a title, branch name or commit message would run.

**1b. Extract all links from the PR surface:**

```bash
eval "$(python3 .claude/tools/env_exports.py)"
export PR_REVIEW_CACHE_DIR="<path printed above>"
.claude/tools/extract_pr_links.py --pr-json="$PR_REVIEW_CACHE_DIR/pr.json"
```

Capture as `INITIAL_LINKS`. Extract `jira_keys[].key` → `JIRA_KEYS` list, `conf_page_ids[].id` → `CONF_IDS` list.

**1c. Fetch tickets + Confluence pages — hosted MCP first.**

When a hosted Atlassian MCP connector is available (any tool named `getJiraIssue` / `getConfluenceContent`; load with ToolSearch if deferred; `cloudId` = the hostname of `$JIRA_BASE_URL`), fetch with it in parallel tool calls and write the same cache files the scripts write, so Rounds 2–3 work unchanged:
- `getJiraIssue` `{issueIdOrKey, view: "full"}` → write `issues.nodes[0]` (has `fields`) to `<CACHE_DIR>/jira_<KEY>.json`; remote links (`getJiraIssueRemoteIssueLinks` when present, else skip) → `<CACHE_DIR>/jira_remotelinks_<KEY>.json` as a JSON array.
- `getConfluenceContent` `{content_id, detail: "full", content_format: "html"}` → `<CACHE_DIR>/conf_<ID>.json` as `{"id", "title", "space": {"key"}, "body": {"export_view": {"value": <html>}}}`.
- Not found → leave the file out and note "Not found".

Use the scripts below only when no hosted connector works and the token is set:

```bash
eval "$(python3 .claude/tools/env_exports.py)"
export PR_REVIEW_CACHE_DIR="<path printed above>"
.claude/tools/jira_fetch_batch.sh <JIRA_KEYS, space-separated> &
.claude/tools/conf_fetch_batch.sh <CONF_IDS, space-separated>  &
wait
```

For 404s reported in the JSON outputs: note "Not found" and continue. For exit code 1 (credential error): continue without Jira context and tell the user to sign in to the Atlassian connector or refresh the token.

### Round 2 — Secondary links

**2a. Extract secondary links from Round 1 results:**

```bash
eval "$(python3 .claude/tools/env_exports.py)"
export PR_REVIEW_CACHE_DIR="<path printed above>"
.claude/tools/extract_secondary_links.py \
  --fetched-keys='<JIRA_KEYS, comma-separated>' \
  --fetched-pages='<CONF_IDS, comma-separated>'
```

Capture as `SECONDARY`. Extract `new_jira_keys[].key` → `NEW_KEYS`, `new_conf_page_ids[].id` → `NEW_IDS`.

**2b. Fetch any new items (skip if both lists are empty), same order as 1c:**

```bash
eval "$(python3 .claude/tools/env_exports.py)"
export PR_REVIEW_CACHE_DIR="<path printed above>"
.claude/tools/jira_fetch_batch.sh <NEW_KEYS, space-separated> &
.claude/tools/conf_fetch_batch.sh <NEW_IDS, space-separated>  &
wait
```

For 404s: note "Not found (secondary link)" and continue.

### Round 3 — Build the context block

```bash
eval "$(python3 .claude/tools/env_exports.py)"
export PR_REVIEW_CACHE_DIR="<path printed above>"
.claude/tools/build_prefetch_context.py --pr-id=<digits> --pr-json="$PR_REVIEW_CACHE_DIR/pr.json"
```

Capture the full output (everything from `---PREFETCHED_CONTEXT_START---` to `---PREFETCHED_CONTEXT_END---`) as `PREFETCHED_CONTEXT`.

Note `source_commit` from `pr.json` for Step 3 (`host=azure`: also `dest_commit` and `repo_dir`, and keep `comments.json`'s content for Step 2), then clean up — nothing downstream re-reads the cache directory (the subagent only ever sees the `PREFETCHED_CONTEXT` text passed in its prompt):

```bash
rm -rf "<path printed above>"
```

---

## Step 1.6 — Clarify cross-service scope (interactive)

**Run this step only when BOTH conditions are true:**

1. The `CROSS-SERVICE SIGNALS:` section in `PREFETCHED_CONTEXT` lists at least one signal.
2. `related_repos` (from `args`) is empty.

Present the full `PREFETCHED_CONTEXT` block to the user as a code block, then ask:

> **Pre-fetched context for PR #\<id\>: \<title\>**
>
> \[paste the full context block here\]
>
> ---
>
> I found the following cross-service signals:
> \[list the signals\]
>
> To include a cross-service impact assessment in the review, you can provide:
>
> - **Related repo paths** — local paths like `../consumer-service`
> - **Additional Confluence docs** — paste any contract or schema-registry page URL
> - **Bitbucket/GitHub/Azure DevOps slugs** — a sibling repo name if the full path isn't available locally
>
> Reply with any of the above, or **"proceed"** to continue without them.

**Wait for the user's reply.** Paths/URLs/slugs → append to `related_repos`/`extra_docs`; proceed to Step 2. `"proceed"` or empty → proceed without additional context.

**If no cross-service signals were found**, skip this step entirely.
**If `related_repos` was already provided** in `args`, skip this step entirely.

---

## Step 2 — Delegate to the `pr-reviewer` subagent

Use the Agent tool with `subagent_type: "pr-reviewer"`. Do **not** pass credentials in the prompt.

**PR-mode prompt template:**

```
Review this <Bitbucket|GitHub|Azure DevOps> PR. Resolved values from the entry-point skill:

  host:          <bitbucket|github|azure — the host from Step 0 or the URL>
  workspace:     <BITBUCKET_WORKSPACE; GITHUB_OWNER when host=github; <org>/<project> when host=azure>
  repo:          <BITBUCKET_REPO_SLUG, or GITHUB_REPO when host=github>
  pr_id:         <PR_ID>
  base_url:      host=bitbucket -> https://api.bitbucket.org/2.0/repositories/<workspace>/<repo>/pullrequests/<pr_id>
                 host=github    -> <GITHUB_API_URL, default https://api.github.com>/repos/<workspace>/<repo>/pulls/<pr_id>
                 host=azure     -> none
  azure:         host=azure only — org: <org>, project: <project>, repo_dir: <REPO_DIR>,
                 source_commit: <source_commit>, dest_commit: <dest_commit>,
                 reviewers: <reviewers from pr.json>, comments_json: <the content of comments.json>
  mode:          pr
  related_repos: <comma-separated list, or "none">
  extra_docs:    <comma-separated Confluence URLs from Step 1.6, or "none">

The following context was pre-fetched by the entry-point skill in a parallel preflight pass.
Use it directly — do NOT re-fetch these Jira tickets or Confluence pages.

<PREFETCHED_CONTEXT>

Because the Jira ticket and Confluence pages are already above, skip the Jira-fetch and Confluence-fetch portions of your Step 1 and the entirety of your Step 1b. Build your AC checklist and logic spec directly from the PREFETCHED_CONTEXT block. Then run Steps 2 through 4 as normal and return the structured review as your final message. If the diff touches migrations or other DDL, apply the project's DB checklist item by item (found in Step 0b: repo or workspace-root CLAUDE.md, or a doc it points to) and include the `## DB checklist` table.
```

**Local-mode prompt template:**

```
Review the current branch against its destination. Resolved values from the entry-point skill:

  branch:        <BRANCH>
  destination:   <DESTINATION>
  mode:          local
  related_repos: <comma-separated list, or "none">

There is no open PR for this branch. Run your standing review procedure in local mode (skip PR-mode-only API calls) and return the structured review as your final message.
```

Surface the subagent's returned message **verbatim**. Do not paraphrase, summarize, or wrap it.

In PR mode every finding with a file anchor must carry a `PR line:` (or `PR file:`) link to the PR's diff view, built by `pr_line_links.py`. If findings come back without them, or with links to the file in the repo (`/blob/…`) instead of the PR, send the subagent back (SendMessage) to add them before you surface the review.

After surfacing the review, write it to a markdown file:

- PR mode: `.claude/reviews/pr-<PR_ID>.md`
- Local mode: `.claude/reviews/<BRANCH-with-slashes-replaced-by-dashes>.md`

Create `.claude/reviews/` if it doesn't exist (`mkdir -p`). Tell the user the file path once it's written.

---

## Step 3 — Publish findings as PR comments (only when user explicitly requests)

Execute this step **only** when the user explicitly asks to publish, post, or push comments. Never post automatically after a review.

Skip entirely in local mode.

### 3a — Resolve source commit

Use the `source_commit` noted in Step 1.5. If it is gone, re-run `bb_pr_fetch.sh <PR_ID>` (or `gh_pr_fetch.sh <PR_ID>` when the host is `github`; Azure §3 when it is `azure`) and read `.source_commit` from the JSON output. It must match `^[0-9a-f]{7,40}$`; carry it as a literal.

### 3b — Parse findings from the saved review

From `.claude/reviews/pr-<PR_ID>.md`, extract every `Cx` finding header and body. Classify:

- **Inline candidates** — header has `` `path/to/file.py:LINE` `` (explicit line number).
- **File-only candidates** — header has `` `path/to/file.py` `` with no `:LINE`.
- **True general candidates** — header has no file path. A finding about other repositories (fan-out, leftovers in a sibling repo) is also posted as a general comment, even when its header names a line in this PR.

**Comment body transformation:** post the body alone, in plain text, so it reads like a comment the user wrote: drop the header (`Cx`, path:line, emoji, severity) and the `PR line:` / `PR file:` link line, since the comment already sits on that line; keep `Same pattern:` and `To fix (not in the PR):` links and any `suggestion` block. Strip any meta-framing, bold, headings and "How it can fail" / "Solution proposal" labels.

**Skip what a reviewer already said.** A finding the review lists under `## Already flagged` (or one that says "same point as <reviewer>'s comment") is not posted again: it only adds noise to the thread. When the user is the PR author, "post" / "post all" usually means *answer the reviewers*, not *add review comments to my own PR*. If every finding is already flagged, or the user is the author, do not post findings; go to Step 5 and ask how to answer instead.

**Pick and confirm before posting.** Propose only the `blocking`, `should-fix`, `test-gap` and `question` findings; leave `suggestion` and `nit` out unless the user names them. Show the exact text of each proposed comment and post only the ones the user keeps, with the user's edits. The user reviews the code themself; this step only saves typing.

### 3b.5 — Gate: fetch the PR diffstat

Before resolving any line anchor, fetch the set of files actually changed in this PR (`host=azure`: the diffstat command in Azure §6):

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST="<host printed above>"; PR_ID=<digits>
if [ "$HOST" = "github" ]; then
  .claude/tools/gh_pr_diffstat.sh "$PR_ID"
else
  .claude/tools/bb_pr_diffstat.sh "$PR_ID"
fi
```

Capture the `changed_files` array as `DIFF_FILES`. This is the **authoritative gate** for all anchor decisions below: a file not in `DIFF_FILES` cannot receive an inline comment — Bitbucket will silently create a misanchored comment that appears detached from the diff view; GitHub instead rejects the post outright (422) if the line isn't part of a diff hunk.

### 3c — Resolve and verify all line anchors

**Mandatory before posting any inline comment.** Bitbucket silently accepts out-of-range line numbers and produces unanchored (invisible) comments; GitHub is stricter and returns a hard error, but only for lines outside the diff — a line that's in the file but in the wrong hunk position can still land on the wrong code, so the same verification applies to both hosts.

**Diffstat gate (apply first to every finding with a file path):**

- If the finding's file is **not** in `DIFF_FILES` → post a **file-level comment**: pass `--path` but **omit** `--line`. On Bitbucket the comment is anchored to the file in the Files tab; on GitHub, `gh_post_comment.sh` falls back to a general comment prefixed with the file path, since GitHub has no true file-only anchor. Either way, do not attempt to resolve a line number for these.
- If the finding's file **is** in `DIFF_FILES` → proceed to the line-range checks below.

Fetch the file at the source commit via `bb_fetch_file.sh` or `gh_fetch_file.sh` depending on the host (same raw-content output either way); `host=azure`: `git -C '<REPO_DIR>' show '<source_commit>:<path>'` in place of `"$FETCH_FILE" '<source_commit>' '<path>'` below. Every fetch below runs in one block that starts with these lines. The path comes from the PR and the keyword from finding text: single-quote both, writing each `'` in them as `'\''`, so a quote, `$` or backtick in them stays text.

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST="<host printed above>"
if [ "$HOST" = "github" ]; then
  FETCH_FILE=".claude/tools/gh_fetch_file.sh"
else
  FETCH_FILE=".claude/tools/bb_fetch_file.sh"
fi
```

**For inline candidates (explicit `file:LINE`, file is in diff):**

```bash
"$FETCH_FILE" '<source_commit>' '<path>' | wc -l
```

- `line > total_lines` → keyword-search the file for a distinctive term from the finding body:
    ```bash
    "$FETCH_FILE" '<source_commit>' '<path>' | grep -nF -- '<keyword>'
    ```
    Use the matched line. If no match, anchor to line 1. On GitHub, a review comment must land on a line that is actually part of the PR's diff hunks — if the matched line falls outside any hunk, the post in 3d will be rejected (422); fall back to a general comment noting the file and intended line in that case.
- `line <= total_lines` → spot-check: fetch the file, confirm expected code appears near that line. If not, run keyword search.

**For file-only candidates (no line number, file is in diff):**

1. Fetch the file as above.
2. Search for 2–3 distinctive keywords from the finding body.
3. Use the first match line, or line 1 if no match.

**Keyword heuristics by finding type:**

| Finding type                                 | Keyword to search                   |
| -------------------------------------------- | ----------------------------------- |
| Missing `from __future__ import annotations` | line 1 directly                     |
| Test-gap — missing class                     | `class Test` + class name           |
| Missing `.env.example` entry                 | the env var name                    |
| Logic error in a function                    | the function name (`def func_name`) |
| Convention violation in a method             | the method name                     |

### 3d — Post comments

Step 1.5 removed its cache directory, so create one for the comment bodies and note the path it prints:

```bash
BODY_DIR=$(mktemp -d) && echo "$BODY_DIR"
```

Write each finding's body to its own file (`C1.md`, `C2.md`, …) in that directory with the Write tool, using the literal path printed above, never through the shell: finding bodies quote the PR's code, and a line in it equal to a heredoc's delimiter ends the heredoc and runs the rest as shell, while a double-quoted `--body="…"` runs its backticks and `$(…)`. Quote `--path='<path>'` as in 3c.

```bash
eval "$(python3 .claude/tools/env_exports.py)"
HOST="<host printed above>"; PR_ID=<digits>; BODY_DIR="<path printed above>"
if [ "$HOST" = "github" ]; then
  POST_COMMENT=".claude/tools/gh_post_comment.sh"
else
  POST_COMMENT=".claude/tools/bb_post_comment.sh"
fi

# Inline comment
"$POST_COMMENT" --pr-id="$PR_ID" --body-file="$BODY_DIR/C1.md" --path='<path>' --line=<LINE>

# General comment (no file reference)
"$POST_COMMENT" --pr-id="$PR_ID" --body-file="$BODY_DIR/C1.md"
```

`host=azure`: post with the MCP calls in Azure §7 instead of `$POST_COMMENT` (the body is the file's text; a file not in `DIFF_FILES` gets a general comment that starts with the file path, since Azure DevOps cannot anchor a comment to a file outside the PR).

Report each posted comment's `id` and `anchor` to the user.

---

## Step 4 — Offer related-repo follow-up (when applicable)

If the surfaced review contains an `## Open Questions — Related Services` section **and** `related_repos` was empty, ask the user:

> The review found cross-service contract changes that may affect other services. Would you like me to re-run the review with access to those services? You can provide repo paths like:
>
> `/pr-review <pr-identifier> -- ../sibling-service`

Do this **after** writing the review file. If `related_repos` was already provided, skip.

---

## Step 5 — Offer the next action (always, at the end)

Close every PR-mode review with **one** `AskUserQuestion` that offers the concrete next steps, so the user picks one instead of typing "post all" and leaving you to guess. Ask it after Step 4 and after the review file is written. In local mode, offer only "fix locally" and "nothing".

**Who is asking.** The user is the PR author when `pr.json`'s `author` equals `git config user.name` (compare case-insensitively; with GitHub, also the login). If you can't tell, offer both sets of options.

**Author, with open reviewer comments** (the review's `## Reviewer Comments` has a `→ Fix` or `→ Reply` verdict). Offer these options:

| Option | What happens |
|---|---|
| **Fix, push, then reply** (recommended when any verdict is `Fix`) | Run `/answer-pr-comments <pr> --fix` (the same reviewer name filter, if any). It edits on the checked-out source branch, runs the checks, shows the diff and replies, and commits, pushes and posts after one confirmation. The reply then names the real pushed sha. |
| **Reply now, fix later** | `/answer-pr-comments <pr>`: replies only ("Agreed, will drop X in this PR"). Never use "Fixed" or "Dropped in <sha>" wording in this case. |
| **Push back** | Only when the review's verdict on a comment is "disagree". Post the drafted reply with its evidence, through `/answer-pr-comments <pr>`. |
| **Nothing for now** | Stop. The review file holds the draft replies. |

**Not the author** (a review of someone else's PR):

| Option | What happens |
|---|---|
| **Post the new findings** (recommended when there are `blocking` / `should-fix` findings) | Step 3, with its skip-already-flagged and pick-and-confirm rules. |
| **Post all findings, including suggestions and nits** | Step 3 with every finding not already flagged. |
| **Re-run with related repos** | Step 4's command, when the review has open cross-service questions. |
| **Nothing for now** | Stop. |

**Self-learning.** When the project keeps a review-lessons loop (its or the workspace-root `CLAUDE.md` points to review-lesson or reviewer-profile docs), mention in the same question, or as a short note after the chosen action, that this round's comments are to be logged and turned into rules there. `/answer-pr-comments --fix` already does this in its F6 step 4. For the other options, offer it as a follow-up.

Before offering "Fix, push, then reply", check that the PR's branch is the one checked out in the local clone and that it is not behind origin. If it is not checked out, say which branch to check out and offer the option anyway.

---

## What NOT to do

- **No inline bash/python.** All executable logic lives in `.claude/tools/` (for `host=azure`, plus the `azure-devops` MCP calls in Azure §2–§7). If you need a new operation, call an existing tool or ask the user to create one — do not embed code in this skill.
- **No diff fetching.** The diff, diffstat, commits, and file reads belong to the subagent (for `host=azure` it reads them from the local clone; you only fetch the commits into it, Azure §3).
- **No double-fetching.** Pass `PREFETCHED_CONTEXT` to the subagent verbatim; never re-fetch.
- **No git mutations.** Only `git branch --show-current` (read-only), and for `host=azure` the `git fetch` of Azure §3, which updates remote-tracking refs only. Fixes, commits and pushes happen only through `/answer-pr-comments --fix`, chosen in Step 5, and that skill asks for its own confirmation.
- **No "Fixed in <sha>" before the push.** A reply that names a change is posted only after that change is on the PR's branch.
- **No token leaks.** Never put credentials in the subagent prompt; the subagent re-reads `.env`.
- **No posting without line verification.** Never call `bb_post_comment.sh`/`gh_post_comment.sh` with `--line`, or create an Azure DevOps line comment, before running Step 3c.
- **No re-reviewing.** If the subagent returned a review, your job is done.
- **No blocking on cross-service questions.** Step 1.6 is one round of clarification. If the user says "proceed", proceed.
