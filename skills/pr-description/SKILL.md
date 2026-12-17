---
name: pr-description
description: Write or rewrite a pull request title and description in short, plain English that non-native speakers read easily — what the PR does and why, not a tour of the diff. Uses the repo's own PR template, the branch diff, the commits, the Jira ticket and linked PRs as context. No Jira link in the body (the ticket key is in the title). Use whenever a PR is created or its description must be updated. Usage: /pr-description [<pr-number | branch>] [--post]
---

# pr-description

Write the PR title and description. Draft first; post only with `--post` or when the user asks.

## Step 0 — Load env

```bash
eval "$(python3 .claude/tools/env_exports.py)"
```

`JIRA_WORKSPACE` is the Jira project key (for example `ABC`). Never hardcode a key: always use `$JIRA_WORKSPACE`.

## Step 1 — Gather context (read, don't guess)

- The PR (number or branch): base branch, current title and body, commits. GitHub: `gh api repos/<owner>/<repo>/pulls/<n>`. Bitbucket: the `bb_pr_fetch.sh` tool. Azure DevOps: the `azure-devops` MCP server, `repo_pull_request` with `action: "get"` (`python3 .claude/tools/azure_repo.py parse-url <url>` gives the coordinates).
- The diff against the base: `git diff --stat <base>...<head>`, then read the important files.
- The ticket `$JIRA_WORKSPACE-<n>`, from the branch name or title. Use `/get-jira-task` when the reason for the change isn't clear from the code.
- Linked PRs (same ticket, stacked branches) and the deploy or merge order between them.
- Test results from an actual run in this session or in CI. Never invent counts.
- Docs in the diff (`*.md`, ADRs, READMEs, glossary): run the `doc-review` self-check (`../doc-review/references/self-check.md`) on them before you write the body. Tell the user what it finds; don't post the PR over an open finding without their go-ahead.
- A project recipe, if one exists (for example `docs/recipes/pr-description.md`), for repo-specific templates and rules. Project rules win over this file.

## Step 2 — Title

`<type>($JIRA_WORKSPACE-<n>): <what it does>`. Conventional Commits type, imperative, lower case, no period, at most ~70 characters. The key in the title is the Jira link, so the body has none.

## Step 3 — Body

Use the repo's template (`.github/pull_request_template.md`, any case, or the team template named in the project recipe). Keep its headings and checklist, and fill every section. With no template, use `## What?`, `## Why?`, `## How to verify`.

Writing rules:

- **Simple English.** Short sentences, common words, active voice. One idea per bullet. No idioms, no filler ("This PR aims to…", "comprehensive", "robust", "seamlessly", "it's worth noting").
- **Straight to the point.** Start with what changes for the user, the system or the data, and why it is needed. Don't recap the diff file by file; name a file or function only when the reviewer needs it.
- **Short.** First line: one plain sentence of what the PR does, the one you would post in the team's review channel. Then at most 3–4 bullets a reviewer must know (new fields, new errors, a removed rule, why a side change is needed). About 10 lines without SQL and checklists. No rule-by-rule walkthrough, call flow or list of unchanged things: reviewers call that "an AI wall of text". Cut anything the reviewer can see in the diff in seconds.
- **Why.** Give the reason when the context shows it: the ticket, a bug, a reviewer request, a limit of a third party. A refactor that moves or removes logic says in plain words what was wrong with the old place (two copies of one rule that can disagree), where the rule lives now, and the decision behind it (the analysis or the discussion), so a reviewer who was not there understands it. Reviewers reject a body that lists calls and caches but not why.
- **Say what does not change** only when a reviewer would otherwise worry (a breaking-looking contract change), in one line.
- **Order and dependencies.** Which PR or migration must go first, in one or two lines. Same repo `#<n>`, other repo `owner/repo#<n>`. A prerelease or dev pin in the diff (`-dev.`, `-rc.`, a git ref) gets its own line: which PR it waits for, and that the released version replaces it before merge. Without that line a reviewer asks whether the pin is a mistake.
- **DB changes:** the SQL, whether it locks or rewrites a table, and whether it is breaking.
- **Checklist:** tick only what is really there; no sub-bullets, no local test counts (CI shows them). How to verify: one or two checks in a deployed environment.
- **Only true lines:** nothing that is not on the branch yet (a pending version bump, a placeholder); add it when it lands.
- **No Jira link** and no `[KEY]: https://…` reference lines. No secrets, tokens, customer data or full payloads.

Before you finish, reread the body and delete every sentence that doesn't help the reviewer decide or test.

## Step 4 — Show, then post

Show the title and body to the user. Post only with `--post` or a clear yes. Pass both through a JSON file, never inline in the command or through a shell heredoc: a `'` in the title breaks a single-quoted argument, `$(…)` in a double-quoted one runs, and a body line equal to a heredoc delimiter ends it and runs the rest as shell. Create a work directory and note the path it prints:

```bash
WORK_DIR=$(mktemp -d) && echo "$WORK_DIR"
```

Write `<WORK_DIR>/title.txt` and `<WORK_DIR>/body.md` with the Write tool, using the literal path printed above (shell variables don't survive between commands, so each command below starts by setting `WORK_DIR` to it). Then build the JSON files:

```bash
WORK_DIR="<path printed above>"
python3 - "$WORK_DIR" <<'PY'
import json, sys
d = sys.argv[1]
title, body = open(f"{d}/title.txt").read().strip(), open(f"{d}/body.md").read()
json.dump({"title": title, "body": body}, open(f"{d}/github.json", "w"))
json.dump({"title": title, "description": body}, open(f"{d}/bitbucket.json", "w"))
PY
```

- GitHub: `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> --input "$WORK_DIR/github.json"`. `gh pr edit` needs the `read:org` scope, which many tokens lack.
- Bitbucket:
  ```bash
  WORK_DIR="<path printed above>"
  . .claude/tools/curl_auth.sh   # credentials go through a pipe, never the command line
  curl -sS --fail-with-body -K <(curl_basic_auth "$BITBUCKET_EMAIL" "$BITBUCKET_API_TOKEN") \
    -X PUT -H "Content-Type: application/json" --data @"$WORK_DIR/bitbucket.json" \
    "https://api.bitbucket.org/2.0/repositories/$BITBUCKET_WORKSPACE/$BITBUCKET_REPO_SLUG/pullrequests/<id>"
  ```
- Azure DevOps: the `azure-devops` MCP server reads PRs, but its PR write tools are denied in `settings.json.template`, so post with the Azure CLI (`az` with the `azure-devops` extension). The `@` form reads a value from a file, so no text passes through the shell:
  ```bash
  WORK_DIR="<path printed above>"
  AZURE_DEVOPS_EXT_PAT="$AZURE_DEVOPS_PAT" az repos pr update --id <id> \
    --org "https://dev.azure.com/$AZURE_DEVOPS_ORG" \
    --title @"$WORK_DIR/title.txt" --description @"$WORK_DIR/body.md"
  ```
  To open a PR: `az repos pr create --draft --org "https://dev.azure.com/$AZURE_DEVOPS_ORG" --project "$AZURE_DEVOPS_PROJECT" --repository <repo> --source-branch <branch> --target-branch <default branch> --title @"$WORK_DIR/title.txt" --description @"$WORK_DIR/body.md"`. Check for the token with `[ -n "$AZURE_DEVOPS_PAT" ]`, not with the names `env_exports.py` prints: it prints no line for a secret the session already holds. Without `AZURE_DEVOPS_PAT`, drop the `AZURE_DEVOPS_EXT_PAT=` prefix; `az` then needs a sign-in in this session. Check it with `az account show`. If it fails, ask the user to type `! az login --allow-no-subscriptions` in the prompt; a plain `az login` saves nothing for an account without an Azure subscription. The token goes through the environment, never argv.

Then `rm -rf "<path printed above>"`.

Report the PR link after posting.
