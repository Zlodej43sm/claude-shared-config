---
name: test-design
description: Rules for writing and reviewing tests in any language or stack (backend, frontend, infrastructure/DevOps, scripts, data pipelines) so every test is unique and necessary - no duplicates, no tests implied by other tests, no tests of what a library, framework or tool already guarantees, each behaviour proven once at the lowest level that can prove it, and every new test or scenario named in the form the tests around it already use (should-form only when there is none). Use whenever you add, change, plan or review tests, and before finishing any implementation that touches tests. Generic - project test conventions come from the project's own docs.
---

# test-design — every test unique, every test needed

Generic and reusable: no project data lives here. Read the project's test conventions first (root `CLAUDE.md` / `AGENTS.md` and the docs it points to); they decide tools, folders and naming. This skill decides **which** tests exist.

## The rule

A test exists only if it proves a behaviour that **no other test proves** and that **no tool already guarantees**. Identify each test by the triple *(subject, condition, expected outcome)*; two tests with the same triple — at any level, in any language — are duplicates.

## Step 1 — inventory before writing
1. Find the existing tests for the code you touch (search by subject name, method, route, resource, module) at every level: unit, integration/functional, contract, end-to-end, infrastructure checks.
2. Write down what each one proves as triples. This is the coverage map.
3. For each new behaviour, check the map. Add a test only for a triple that is missing.

## Step 2 — what not to test
- **Library, framework, language and tool guarantees:** schema/type validation (types, required fields, enums, formats, integer checks) at any entry point — service methods, API and webhook routes (an invalid payload only to get the framework's 400), message consumers, job arguments — a shared schema's transform that runs before your code (trim, lower-case, defaults), ORM or query-builder mechanics, framework routing or serialisation, cloud/provider APIs, container or orchestrator schemas, template syntax, what the compiler, type checker, linter, formatter, `validate`/`plan` step or CI policy check already enforces.
- **Implied behaviour:** a case that a combination of existing tests already proves (A proves "link new", B proves "move existing" ⇒ "link existing" is covered).
- **The same behaviour at two levels:** prove it once, at the **lowest level that can prove it** (a conversion with its own unit test is not asserted again in its caller's test):
  - pure logic, branching, mapping, normalisation, de-duplication, sorting → unit;
  - queries, persistence, concurrency conditions in the database, wiring between layers, real serialisation → integration/functional;
  - agreements between services → contract tests;
  - only critical user journeys → end-to-end;
  - infrastructure: configuration rules → static/policy checks; behaviour of a deployed resource → one smoke check per deploy path.
  A higher-level test is justified only when it adds something the lower one can't (a real database, real wiring, the real contract) — and then it asserts that addition, not the lower-level logic again.
- **Rules a test double copies:** a rule the real store or library enforces (a status filter in the query, a unique constraint, authentication of encrypted data) is proven against the real thing. A test on top of an in-memory fake proves only that the caller maps the outcome: one case per outcome, not one per input the rule distinguishes — varying those inputs there tests the fake.
- **Copies with different data:** variants of the same behaviour are one parameterised test (table/each/outline), not N copies. Two parameterised tests with the same body are one test with one table. A standalone test whose setup is already a row in a table is that row: add its extra assertion to the row's check (search the file for the setup call before writing a new test).
- **Implementation details:** private helpers already exercised through their caller's tests, call order that isn't part of the contract, log lines, snapshot dumps of large objects.
- **Other components' rules:** another service's input validation (mock its error only if your code reacts to it in a specific way), the validity of generated API documentation (the tooling owns it).

## Step 3 — shape of each test
- One behaviour per test; its name states subject, condition and outcome. A title with no `when …` is incomplete unless the outcome holds for every input: the condition is the one the test sets up (`does not read X when the diner can afford a rate`). Short domain words over field names (`the highest rate`, not `the rate with the highest yumsCost`); `only <outcome>` when the result leaves something out.
- **A new name copies the naming form of the tests around it.** Before you write or rename a test, read the titles already in that file (feature-file scenarios, `describe`/`it`/`test` titles) and copy their form: opening words, tense, subject, how the outcome and condition are phrased. A feature file whose scenarios read `<Subject> is not allowed when …` gets `<Subject> is not allowed when <new condition>`, not `Should reject …`; a unit file of `returns <CODE> when …` gets `returns <OTHER_CODE> when …`, not `should return …`.
  - A new file copies its sibling files (same folder, then same module), then the form most of the repo uses (tally the first word of the existing titles).
  - Only when there is nothing to copy does the default apply: the project's naming doc, else `should <outcome> [when <condition>]` (`Should …` in scenario titles).
  - The file's form wins over the project's default form, and the default never justifies renaming untouched tests (a drive-by change). A test whose assertion you change keeps the file's form.
- **A title states the rule in the contract's words:** actors named as the request fields name them, one rule per title (an allowed case lists every condition it proves), no input detail (case, whitespace, format) and no choice the caller makes (a period, a status). The test's params match its title. A condition the title names is an input the code under test reads; if the code ignores it, the test is the case without it (a duplicate) and the title claims a rule that does not exist.
- **A service in front of a rules engine:** tests prove the inputs it forwards and how it records the engine's answer, not the engine's business rules. A scenario follows the real production path (which caller, in which order, sync or through an event) and sends only the input it is about.
- **Titles are exact:** a feature title says what the code does and why, naming the third party and the limit it works around; a condition reads `when <flag> is set`; a value that is not a number is `invalid`, not `out of range`. The title holds for every row of a table-driven test.
- **A batch job's selection is proven in one run:** the item it must process sits next to the items it must skip, and the test asserts the stored value the next run selects on (the marker column, the cursor): changed on the processed item, unchanged on every skipped item and in a dry run. Log counts alone do not prove the next run skips the item.
- **Pin randomness and assert exact outputs:** mock the random source to a fixed value, assert the exact value passed on for each item, and assert the bounds the code asks for once. A range assertion passes for many wrong values.
- **A limit or take test checks which items are kept** (the first, the oldest), not only how many.
- **Titles use what the code checks:** the column's meaning (a reward date in the future), not a business guess it does not test (a meal ahead).
- **A title names the call it checks and the outcome in full words** (`should call <client method> with …`, `should return 0 <field> when …`), not a vague verb (`write one row`, `grant nothing`). A test value with a meaning gets a name like its neighbours (`NON_<X>_ID` next to `<X>_ID`), not a bare literal.
- **A title gives the business result and the condition as a fact of the domain:** `when no <entity> is found`, not `when <service> returns null`; `when the <actor> is not eligible`, not the mocked answer. It lists no call that does not happen (the test shows it), unless the test is about that call. For a worker or a batch job it gives the business result, not the queue mechanics (acks, skips).
- **Only cases that can happen:** for each case, name the real path that leads to its state. A state the code or its callers cannot produce gets no test; if a test needs such a state, the design allows a wrong state and is fixed first.
- **A title is clear without the code.** Read the new titles alone, in one list. No word only the authors use (`reconcile`, `bank the points`), no vague outcome (`untouched`), no implementation detail (`overriding only …`): say what is saved, sent, counted or returned, and by whom. Use the domain's own names for its variants, and drop what the test shows by itself (`even when it is 0`).
- **Agreed outcomes are tested as a set:** when the product owners agreed on several variants (three kinds of code), each gets its test or the PR says where it is proven.
- Fixtures are minimal and clean: only the data the behaviour needs, already in normalised form unless normalisation is the behaviour.
- **One builder per fixture type:** tests build a record through one shared factory with overrides (`<entity>Record({ status })`), so a new field is one change; a test that needs extra fields spreads them on top.
- **A negative test uses an input only your rule rejects.** An input every implementation refuses (an all-zero authentication tag, data that fails for every key, a value invalid in two ways) still fails when your rule is gone. Build the input that would be accepted without the rule (the real tag cut short, a value encrypted fresh and read with another id), and remove the rule once to see the row fail. A refusal also gets its neighbours: the refused input sent together with the accepted one, and for a refusal limited to one kind of caller, that caller's allowed case (the field null or absent).
- A failure test asserts **why** it failed (error type/code/message or the invalid fields), not just "failed"; no unrelated side-effect checks after it.
- Assertions check the observable outcome of that behaviour; don't re-assert what a sibling test already asserts.
- Mocked collaborator responses carry realistic values (what the collaborator really returns), not empty placeholders.
- **A placeholder that only means "some other id" looks fake** (`UNRELATED_TAG_ID = 9999`), never a plausible real id a reader may take for a real record. A constant table gets one test only when nothing else pins its values to a third party (other tests import the same table, so they pass with a wrong entry).
- When one entry point handles several event types, each type gets its own test, so the test list shows which events it answers.
- **Paths a stub can't prove get one check on the real artifact.** When a behaviour depends on the real runtime (signal delivery through the init process, the real migration or build tool, a real lock or timeout, the files in the built image), the lowest level that can prove it is the real artifact. Walk the ticket's acceptance criteria and every path of the code (success, failure, disabled by flag, stopped mid-run, contended, restarted): each gets one automated check there, or the PR says why not. A stubbed unit test, a manual run or a doc paragraph is not that proof.
- **Force rare paths deterministically:** hold the lock, inject the failing input or bad URL, stop at a known point. Don't rely on timing or data size to reach a timeout or a race.
- **Every wait has a deadline and slack:** each poll or `until` loop in a test or CI script gives up after a bounded time with a message naming what it waited for; a forced timeout leaves seconds of margin (hold a lock well past the timeout), not a near race. A wait matches the item the test created by its own id, never "the first one received". A fake server the test starts answers every request, including one it cannot read, and listens on the configured port, failing fast when there is none.
- **Overlapping conditions:** where two events can overlap (a stop signal and a failure, a timeout and a retry), state the expected outcome (exit code, final state) and test it.
- **Sibling instances get the same assertions:** a check made on one instance (exit code after stop, state after restart) is made on the others in the same test.
- **A guard check runs today and is tight:** a test that enforces a repo rule (file shape, naming, migration format) does not skip until matching files exist. Put the check in a function and test it on sample inputs: one that passes, one that fails, and the edge a loose pattern gets wrong (the keyword in a comment, on the wrong line). Anchor the pattern where the rule says (first and last statement).
- Time-dependent logic runs on a fixed clock (fake timers restored after each test, or the project's fixed-clock test step), never on the real date, so the test does not change result when the calendar passes the boundary.

## Step 4 — clean up what you touch
- In files you change, delete or merge tests that duplicate each other or test library guarantees; say so in the PR (the "Tests" line: added / removed / why).
- Don't add a test only to raise coverage; coverage follows unique behaviours.
- Tests remove what they create (temp dirs and files, containers, networks, rows) in `afterEach` / `after-script`, also when they fail.
- In a file you changed substantively, remove pre-existing tests of library guarantees too. In a file you touched only for fixtures or mocks, leave them and list them in the PR (or a ticket) for a follow-up, so the PR stays on topic.

## Step 5 — self-check before finishing
Produce (in the plan, PR or review) a table: `test → triple proven → why no other test or tool covers it`. Any row you can't fill is removed. In a review, report each duplicate as should-fix with the test that already covers it.
