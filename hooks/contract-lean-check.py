#!/usr/bin/env python3
"""PreToolUse (Bash) hook: before `git commit` or `git push`, scans the lines the
change adds for patterns reviewers keep rejecting, and asks the user before
the command runs.

Checked on added lines only:
- a Zod `.describe(` (field descriptions: the name should say it);
- a `.refine(` / `.superRefine(` (keep contracts lean);
- a `description` line in a method config (`methods/<name>/config.ts`);
- a `type` / `interface` declared in `models/` or `helpers/` outside `types.ts`;
- a helper, provider or client importing a method contract (`…/dist/methods/…`): a
  contract change would ripple into it, so it declares the fields it reads itself;
- a class declared with an empty body (what a migration leaves behind: delete it with its wiring);
- an `it.each` / `test.each` over a named list declared above it (the cases belong inline);
- an upper-case constant declared at the top of a file that is not a constants file
  (constants live in the layer's `constants.ts`);
- a new `.feature` step that asserts a schema validation error (`… -> <field> Required`);
- a new `.feature` scenario title that names an input detail (a different case,
  whitespace) or a caller's lookback window: titles state the rule;
- a comment line in a `.ts` / `.js` file, tests included (`//`, `/* … */`, JSDoc):
  names carry the reason; tool directives (`eslint-…`, `@ts-…`, `/// <reference`) pass;
- `Parameters<typeof …>` in source code: an object parameter its callers build is a
  named `<Function>Params` type in the layer's types file;
- `z.coerce.<type>(…).optional()` in a contract or schema file: `null` passes `.optional()` and is coerced into a
  valid value (1970-01-01, 0); an optional field a caller may null is `.nullish()`.

Commit: the staged files against the merge base with the remote default
branch, so a line put back as it was on the base is not flagged. Push: the
branch against that merge base. The repo is the command's `cd <dir>` / `git -C <dir>`,
else the tool call's cwd. Anything unexpected (not a repo, no remote) is a
silent no-op, never a block. Project-agnostic: rules for when an exception is
fine live in the project's coding-standards docs.
"""
import json
import os
import re
import shlex
import subprocess
import sys

DOC_HINT = (
    "Keep it only if the project's coding-standards allow it (siblings do the same, "
    "the refine changes the outcome); otherwise remove it before committing."
)


def run(args, cwd):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def repo_dir(command, cwd):
    tokens = []
    try:
        tokens = shlex.split(command)
    except ValueError:
        pass
    for i, token in enumerate(tokens[:-1]):
        if token in ("cd", "-C") and not tokens[i + 1].startswith("-"):
            path = os.path.expanduser(tokens[i + 1])
            return path if os.path.isabs(path) else os.path.join(cwd, path)
    return cwd


def branch_base(repo):
    head = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo).strip()
    for candidate in [head, "origin/master", "origin/main"]:
        if candidate:
            base = run(["git", "merge-base", candidate, "HEAD"], repo).strip()
            if base:
                return base
    return ""


CONTRACT_IMPORT = re.compile(r"""from\s+['"][^'"]*/dist/methods/""")
CONTRACT_OWNERS = re.compile(r"(^|/)(helpers|providers|clients)/")
TEST_EACH_NAMED = re.compile(r"\b(it|test|describe)\.each\(\s*[A-Za-z_]\w*\s*\)")
TOP_LEVEL_CONSTANT = re.compile(r"^(export\s+)?const\s+[A-Z][A-Z0-9_]{2,}\b")
EMPTY_CLASS = re.compile(r"^\s*(export\s+)?(default\s+)?class\s+\w+[^{]*\{\s*\}\s*;?\s*$")
SCENARIO_TITLE = re.compile(r"^\s*Scenario( Outline)?:")
SCHEMA_ERROR_STEP = re.compile(r"error message:\s*\".*->\s*\w+\s+(Required|Invalid\b[^\"]*)\"")
COMMENT_LINE = re.compile(r"^\s*(//|/\*|\*(\s|/|$))")
TOOL_DIRECTIVE = re.compile(r"^\s*(//\s*(eslint|@ts-|prettier-ignore|istanbul|c8)|///\s*<reference|/\*\s*(eslint|istanbul|c8|prettier-ignore))")
DERIVED_PARAMS = re.compile(r"\bParameters<typeof\s")
CONTRACT_PATH = re.compile(r"(^|/)(packages/types|schemas?|methods)/")
COERCE_OPTIONAL = re.compile(r"\bz\.coerce\.\w+\([^)]*\)(\.\w+\([^)]*\))*\.optional\(\)")
LONG_LOG_MESSAGE = re.compile(r"\blogger\.(info|warn|error|debug)\(.*['\"`](\[[^\]]*\]\s*)?[^'\"`]{70,}['\"`]")
LONG_LOG_LINE_ALONE = re.compile(r"^\s*['\"`]\[\w+\]\s*[^'\"`]{70,}['\"`],?\s*$")
COERCE_DATE_UNTYPED = re.compile(r"\bz\.coerce\.date\(\)")
NEW_METHOD_CONFIG = re.compile(r"/methods/[^/]+/config\.ts$")
TITLE_DETAIL = re.compile(
    r"\b(different|upper|lower|mixed)[- ]?case\b|\bcase[- ]insensitive|"
    r"\b(trailing|leading) (space|whitespace)|\bwhitespace\b|\blookback\b",
    re.IGNORECASE,
)


def findings_from_diff(diff):
    findings = []
    path = ""
    new_file = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            new_file = False
            continue
        if line.startswith("new file mode"):
            new_file = True
            continue
        if line.startswith("+++ b/"):
            path = line[6:]
            if new_file and NEW_METHOD_CONFIG.search(path):
                findings.append(f"{path}: new method; say in the PR who calls it and why it is exposed (an event handled elsewhere still needs the method)")
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        text = line[1:]
        if path.endswith((".ts", ".js")) and COMMENT_LINE.match(text) and not TOOL_DIRECTIVE.match(text):
            findings.append(f"{path}: comment added; give the reason a name and delete it — {text.strip()[:80]}")
        if "__tests__" in path:
            if path.endswith(".test.ts") and TEST_EACH_NAMED.search(text):
                findings.append(f"{path}: it.each over a named list; inline the cases — {text.strip()[:80]}")
            continue
        if path.endswith(".feature"):
            if SCENARIO_TITLE.match(text) and TITLE_DETAIL.search(text):
                findings.append(f"{path}: scenario title names an input detail or a caller's window — {text.strip()[:80]}")
            if SCHEMA_ERROR_STEP.search(text):
                findings.append(f"{path}: scenario asserts a schema validation error; the schema library already guarantees it (exception: one scenario per method for a field the change makes required) — {text.strip()[:80]}")
            continue
        if not path.endswith((".ts", ".js")):
            continue
        if TOP_LEVEL_CONSTANT.match(text) and not re.search(r"(^|/)constants(\.ts|/)", path):
            findings.append(f"{path}: constant declared outside a constants file — {text.strip()[:80]}")
        if CONTRACT_OWNERS.search(path) and CONTRACT_IMPORT.search(text):
            findings.append(f"{path}: imports a method contract; declare the fields it reads inline — {text.strip()[:80]}")
        if DERIVED_PARAMS.search(text):
            findings.append(f"{path}: parameter type derived with Parameters<typeof …>; name it in the layer's types file — {text.strip()[:80]}")
        if CONTRACT_PATH.search(path) and COERCE_OPTIONAL.search(text):
            findings.append(f"{path}: `.optional()` after `z.coerce`; `null` becomes 1970-01-01 or 0, use `.nullish()` — {text.strip()[:80]}")
        if LONG_LOG_MESSAGE.search(text) or LONG_LOG_LINE_ALONE.match(text):
            findings.append(f"{path}: long log message; state the fact briefly, without a guessed cause — {text.strip()[:80]}")
        if CONTRACT_PATH.search(path) and COERCE_DATE_UNTYPED.search(text):
            findings.append(f"{path}: `z.coerce.date()` without a type argument; with zod 4 its type is unknown, copy the siblings' form (`z.coerce.date<Date>()`) — {text.strip()[:80]}")
        if EMPTY_CLASS.match(text):
            findings.append(f"{path}: class with an empty body; if a migration left it, delete it with its wiring and mocks — {text.strip()[:80]}")
        if ".describe(" in text:
            findings.append(f"{path}: new `.describe(` — {text.strip()[:80]}")
        if re.search(r"\.(super)?[Rr]efine\(", text):
            findings.append(f"{path}: new refine — {text.strip()[:80]}")
        if re.search(r"/methods/[^/]+/config\.ts$", path) and re.search(r"\bdescription\b", text):
            findings.append(f"{path}: method/response description added or changed")
        if (
            re.search(r"(^|/)(models|helpers)/", path)
            and not path.endswith("types.ts")
            and re.match(r"\s*(export\s+)?(type|interface)\s+\w+", text)
        ):
            findings.append(f"{path}: type declared outside a types.ts file — {text.strip()[:80]}")
    return findings


def main():
    data = json.load(sys.stdin)
    command = (data.get("tool_input") or {}).get("command", "")
    is_commit = re.search(r"\bgit\b[^;&|]*\bcommit\b", command)
    is_push = re.search(r"\bgit\b[^;&|]*\bpush\b", command)
    if not (is_commit or is_push):
        return
    repo = repo_dir(command, data.get("cwd") or os.getcwd())
    if not os.path.isdir(repo) or not run(["git", "rev-parse", "--git-dir"], repo):
        return
    base = branch_base(repo)
    if is_commit:
        diff = run(["git", "diff", "--cached", "--unified=0"] + ([base] if base else []), repo)
    else:
        diff = run(["git", "diff", "--unified=0", base, "HEAD"], repo) if base else ""
    findings = findings_from_diff(diff)
    if not findings:
        return
    reason = "Lean-code check found:\n- " + "\n- ".join(findings[:15]) + "\n" + DOC_HINT
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


if __name__ == "__main__":
    main()
