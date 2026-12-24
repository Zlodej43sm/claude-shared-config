---
name: grill-review
description: Grill your own change the way your team's reviewer will, before you ask for review. Loads the project's reviewer profile and past review lessons (pointed to by the root CLAUDE.md / AGENTS.md), reads the whole diff and the PR text as that reviewer, asks the standing questions of every file (real production path, who calls each new method or job, input each test is about, product choices made alone, guard names, short log facts, why each step, history of touched lines, lean contract, effects written), and closes each answer in code (every place it holds) or in the PR text, with open product questions named and linked. Ends with a table of questions, answers and where each landed, plus any new standing question for the project's reviewer docs. Use after the checks pass and before the review request, or when asked to "grill", "grill review", "reviewer pass", "review it like <reviewer>", "what will the reviewer ask" or "pre-review". Any stack. Generic - the questions' homes live in the project's docs. Edits the working tree and draft files only; never commits, pushes or posts unless asked. Usage: /grill-review [<base-ref>] [--reviewer=<name>] [--pr=<number>] [--dry-run]
---

# grill-review — answer the review before it happens

Generic: no project data lives here. The project says who its reviewers are, what they ask and where each rule lives; this skill is the order to ask in and the way to close each answer. `self-review` trims over-engineering and duplicates; `backend-review` reviews someone else's code; this skill is the last pass of your own change, through your reviewer's eyes.

## Input (`args`)
| Arg | Default | Does |
|---|---|---|
| `<base-ref>` | the PR's destination, else `origin/<default branch>` | diff base |
| `--reviewer=<name>` | the profile the project marks as main reviewer | whose questions to ask |
| `--pr=<number>` | the PR of the current branch, if any | read its text and threads too |
| `--dry-run` | off | report only; change nothing |

## Step 0 — load the reviewer
1. From the root `CLAUDE.md` / `AGENTS.md` (workspace, then repo) open: the reviewer profile(s), the project's reviewer-pass or pre-review recipe if it has one, the per-PR review-lesson files, the coding and test standards they link. A project recipe's question table replaces the default table of Step 2; keep its homes.
2. Read the last review threads of that reviewer in this repo (`gh pr list --search "reviewed-by:<login>" --state merged --limit 10`, then their comments) when no profile exists, and note the questions that repeat.
3. Read the plan or ticket: acceptance criteria and product decisions already taken (and by whom).

## Step 1 — read as the reviewer
1. Fetch, then `git diff <base>...HEAD` plus the working tree. Read every file top to bottom, tests, fixtures and features included, and the PR text and open threads if `--pr`.
2. For each hunk ask "what does this mean, and do we need it?" A line you cannot justify in one sentence goes, or its reason goes into the PR text.
3. Make sure the checks were run on this head (the project's pre-push list); if not, run them first and note the counts.

## Step 2 — ask the standing questions
Default table (the project's recipe wins):
| Question | Answer lives in |
|---|---|
| Where does each trigger come from in production (caller, order, sync or event)? Does each test follow that path? | test + PR "How" |
| Is this decision ours, or owned by another system (rules engine, provider, upstream service)? Does a test vary what that system decides? | code, tests |
| Does each test send only the input it is about, and does its title say action and outcome in the file's form? | tests |
| Who calls each new method, job or endpoint, and why is it exposed? | PR "How" |
| Which product choice does the code make alone? Was the owner asked, with data? | PR "Open questions" + link |
| Does each guard name say the decision, not a state word that covers more? | code |
| Is each new log line a short fact, and each comment replaced by a name? | code |
| Why this step, layer, file, check or extraction? What breaks if it goes? ("A sibling flow does it" is not a reason.) | code or PR |
| When a read fails, what does the last rule see? Never the case that grants most. | code + PR |
| A guard, call or skip is removed: what else did it protect? | code |
| Is a touched line I didn't write explained by its history (`git log -S '<line>'`)? | PR or reply |
| Is the contract lean: names, nullability and placement copied from siblings? | code |
| Does every new stored value or effect get written or logged? | code |
| Does a primary read, lock or extra call run on every request? Which production cases need it? | code |
| Is there a case nobody agreed on (its own PR)? Is every agreed outcome tested? | code, PR text |
| Are the new test titles and names clear when read alone, without the code? | tests, code |
| Does the caller repeat a rule the called service already owns (a status set, an eligibility check)? | code |
| Is every claim in the PR text still true on this head? | PR text |

## Step 3 — close each answer
- **Code answer:** change it now, in every place it holds (code, unit test, functional test, fixtures, shared setup rows); rerun the project's checks. Not in `--dry-run`.
- **After any fix:** reread the PR text against the code; rewrite each sentence the fix made untrue.
- **Text answer:** write it into the PR description draft (the project's PR-text recipe, else `pr-description`), so it is answered before it is asked.
- **Open product question:** draft the message to the owner first; the PR names the question and links the thread.
- **Bot comments** on the PR: check each against the head; a stale one gets a short decline reply draft (with the project's AI-reply prefix, if any).

## Step 4 — report
- One table: `question → answer → where it landed (file:line, PR text, owner thread)`, nothing left blank.
- Checks before and after, and the files changed.
- Drafts: PR description, replies, owner message, as files the user posts.
- Each question the reviewer may still ask that no doc holds: propose it as a new row for the project's reviewer recipe or lesson file (added only when the user agrees).

Done when every row has an answer, the PR text holds the text answers, and a reread of the diff raises no new question. Nothing is committed, pushed or posted unless the user asks.
