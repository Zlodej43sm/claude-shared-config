# Pre-PR self-review checklist (grouped by the kind of feedback reviewers give)

Generic. Run it before opening a PR and after every push; `backend-review` uses the same groups. Each line is a question; a "no" is a finding. The project's docs add concrete forms per group.

## 1. Architecture and layering
- Business decisions in models, providers run one query against one resource, handlers stay thin?
- No read-then-write in a model; a full-entity upsert is one `ON CONFLICT` statement?
- Data and the status it implies written in one statement, and no status and data pair possible that should not exist (tests covering such a pair are the sign)? Each event or step copied from a sibling flow still needed here?
- With a read/write split (replicas), does every read that follows a write in the same request, or decides a write that a stale value would make wrong, use the primary? Does every other read moved to the primary have real production cases behind it?
- Each component does only what its type may do (owns data / orchestrates / consumes / adapts)?
- No one-line wrapper around an existing client call; the handler's flow not split into internal helpers with return-value protocols?
- A new provider or model wrapper on a table that already has one: could the existing `get…` take an optional filter, or the existing `update…` take partial changes, instead?
- A model that needs raw rows reads the providers, not another model's API response (no `Date` → string → `Date` round trip, no second query to recover a value the first model hid)? Queries counted on every path, the fewest kept?
- A security/fraud/eligibility rule enforced by the operation that performs the action (not only a preflight `can…` method), through one shared function, on every entry point that reaches it? Fails closed when its input is missing, and a caller handles "not found" itself rather than forwarding `undefined`?

## 2. Contracts and API design
- Request and response schemas built from the entity schema; cross-entity fields reuse the owning entity's field schema?
- New optional request field: same nullability form as its siblings (`.nullish()` when a caller may send `null`)? No `.optional()` in front of a coercion (`null` → epoch or `0`)?
- A caller sends `null` only for "looked, there is none" and leaves the field out when it did not look or the read failed (no `?? undefined`)? A rule that depends on the difference tests for `undefined` first?
- A key sent to a third party renamed or added: changed there in every environment before deploy, PR description updated?
- Breaking or stricter change (partial → full, optional → required, removed/renamed field) identified, every caller checked, release order stated? "Caller sends every field" verified by compiling each caller against the new types (a field covered only by a schema default still breaks the caller's types when request types are the schema's output)? The caller compiled against the published package version, not a local build of the provider's branch (the base may have moved and changed transitive pins)?
- Version bump stated with impact and risk (project's versioning doc)? New optional field, deprecation = minor; making a field mandatory once every caller sends it = minor; major only for a disruptive change.
- A check moved from a caller to a service follows three releases (optional fields; the caller passes them on every path, internal call sites included, with no code-only first call; mandatory after)? The mandatory step changes the contract, scenarios and tests only, and an internal caller that sends fewer fields keeps calling the same model?
- A field the caller doesn't send yet: optional now, release order (service → caller → confirm no other caller omits it → required in a follow-up release) in the PR, follow-up ticket linked? Services release one by one, so a mandatory field shipped first fails the caller in prod; each step must work with what is in prod and roll back alone. `.nullish()` kept only for a value a caller can lack?
- No strict validation against another service's enum unless the pins stay aligned (checking one value → compare a string)?
- Edge cases (empty input, not found, duplicates) behave like the sibling methods? A sibling that reads the same entity checks a flag or end date (`isActive`, `validTo`) this path skips: same rule applied, or the difference stated, or the question asked?
- Response field and description named after the operation, in the project's form, else the SKILL.md §10 default (`upserted<Entities>`, `Returns the upserted <entities>`)?
- Every new response field has a consumer linked in the PR, or describes the returned record and is already loaded? A nullable field says what `null` means?
- Contract lean: no `.describe()` on self-explaining fields, no new or reworded method/response description the task doesn't need, no `refine` that callers already respect?
- New request fields flat, with the contract's existing actor prefix (`<actor>Email`, `<actor>PhoneNumber`) and the source entity's word; no nested object with generic keys? Field names say what they hold, not how the caller selected it (the service stays agnostic)?
- A field newly read from a cached or not-yet-released upstream response: missing normalised once to `null` (or the cache key changed), no `!== null` on a value that can be `undefined`?
- Public API fields named and typed like their sibling types, additive, end inclusion stated? A consumer of a period end uses the provider's boundary rule in its check and in the date it shows?
- No prerelease pin of another component left at merge; recompiled against the released version?
- A new item (service, setting, route, group, worker) appears everywhere its closest sibling appears? Grep the sibling's name across the repo: config and local override files, build options, test case tables and maps, the e2e runner's dependencies, and the docs that list the siblings.
- Local or test setup follows the other service's deployed contract (who creates the database, privileges, secrets, build-time CA, run modes such as a service on the host)? Otherwise the difference is written down on both sides.
- A constraint only stated in a comment (allowed characters, ordering, "set once") is either enforced by a check or answered in the PR with why it can't be?
- User-facing sentences one translation key each (ICU `select`/`plural`), dates shown in the owning entity's time zone?

- Handler, assertion and single-caller model use the contract's request and response types, with no local type of the same shape? A model with several callers, one of which sends fewer fields, owns its input type in the layer's types file, and the method stays strict through request validation? A shape shared by the contract and code is one entity schema, named by its domain, not two copies; a similar schema of another shape stays separate? A moved type updates every consumer in the change, even outside the diff?

## 3. Data validity and consistency
- Business value ranges encoded in the schema (positive amounts, non-empty names, max lengths)? A deleted model check moved into the schema?
- Ordering keys: their precision known (e.g. timestamps truncated to milliseconds), ties defined, and the same tie rule used in the model and in SQL?
- Late, duplicated and redelivered messages handled idempotently? An undo after a failed step (cancel, delete, rollback) skips a row an earlier call created?
- A one-time reward checked by counting the reward itself, through a generic count, without the entity being processed?
- For each failed read: what does the last rule see, and can it be taken for the case that grants most? Does a clean-up touch only rows its own flow can create?
- Time-dependent decisions (expiry, windows) taken after the cache read, on raw cached data?
- Period ends: inclusive or exclusive stated, matching the repo's existing pair, compared the same way everywhere (`<` vs `<=`), stored in a form the column's precision can't round across the boundary?
- Sync from an external source: absent key clears, malformed value keeps the stored one and is logged, missing target row logged and skipped, only changed rows written with previous and new values logged? External date strings parsed strictly (ISO 8601 with offset)?
- Schema library used only at the input boundary, with the third party's required fields from its documented model? No defensive check for a state the source's contract forbids?

## 4. Tests (see the `test-design` skill)
- Can each tested case happen in production (the path that leads to its state is known)?
- Each test proves one unique behaviour at the lowest level; no duplicates, no implied tests, no schema-library tests at any entry point (methods, API and webhook routes with an invalid payload → 400, consumers), none of a shared schema's transform (trim, lower-case)?
- Failure tests assert the reason (error code/message/fields) and nothing unrelated?
- Model-only logic proven by unit tests; functional fixtures clean? Unit tests mock the providers, not a sibling model, and assert results, not the order of `mockResolvedValueOnce` calls?
- No test of a downstream service's validation or of generated API docs? Mocked collaborator responses carry realistic values? One scenario per event type the endpoint handles?
- A date or threshold rule tested on each side of the boundary, with constants named by their side?
- A service in front of a rules engine: do tests prove what it forwards and how it records the answer, not the engine's rules (no scenario named after a partner or campaign on a method that only forwards)? Does each scenario follow the real production path (caller, order, sync or event) and send only the input it is about?

## 5. Naming
- Each new or renamed test and scenario title copies the form of the titles already in its file (then sibling files, then the repo's most common form)? `Should …` / `should …` only where there is nothing to copy (test-design Step 3).
- Scenario titles name the condition as the caller sees it and the asserted fields, "stored" not "existing"; the actors in the contract's words, one rule per title (an allowed scenario every condition it proves), no input detail or caller choice, params matching the title?
- Unit test titles name the exact outcome and the condition as a domain fact, no "fail"/"wrap"/"handle", no list of calls that do not happen?
- Function names state everything the function does; provider/model/handler names follow the project's forms?
- Error/reason codes subject first like their enum's other values (`<SUBJECT>_HAS_<STATE>`)? Test case labels use the field's words?
- Every new column/field name grepped against the repo: same word and pair as the existing concept (`valid_from`/`valid_to`), no new synonym, same boundary semantics (exclusive end)?
- No name readable two ways: `latest…` for the most recent occurrence, `last…` only for a position (`lastPage`) or a fixed term (`lastName`)? A third-party key (session attribute, event field) renamed in the code is renamed in that system's rules too?
- After a rename in review: the old word grepped across all stacked PRs (fields, files, functions, types, constants, log prefixes), only a third party's own keys left?
- Collection names say exactly what they hold (the filter that produced them, no "valid" on a set that keeps invalid entries)? File names short, extending an existing module's family instead of chaining qualifiers?

## 6. Code organisation and readability
- One job per function; pure helpers with their own tests where the project keeps them, else the SKILL.md §10 default (`helpers/`); trivial single-use logic inline?
- No comments added (JSDoc or line comments): every reason carried by a name (function, constant, variable, test title), and a comment kept only where a reviewer asked for one?
- Touched types and signatures brought up to the standards; untouched code left alone; dead code from the change removed: for every removed or migrated call, each removed symbol grepped, and a class, repository or client left with no members deleted with its wiring, mocks and fixtures ("Can this file be removed?")?
- Every extracted function or file reused, test-worthy or a named domain conversion (otherwise inlined)? Shared constants and error classes generic, not per route or per flow? No magic literals in conditions; lists and types derived from one `as const` dictionary?
- Lookup maps built only from the rows they are read with, not from merged result sets?
- Guard clause first, then the main path? A mapper takes the non-null value (the caller handles `null`)? A cache or dedupe key built like two sibling keys, with no new marker constant or hash?
- Each new file, module or split function: would reusing or replacing a type have fixed the same problem? A new module only for logic that differs, never for a caller that sends fewer fields; a structure agreed in an earlier review kept?
- A rule a sibling module already implements (expiry, eligibility window) moved to one shared helper in `helpers/` with its own test, not copied; a helper used from one place inlined?
- A helper, provider or client imports no method contract type (`<Method>Request`): it declares the fields it reads inline, all mandatory, and the model does the missing-value checks? A needed type in the project's types file, not at the top of a model or helper? No helper for a primitive comparison; counts checked by truthiness? An object parameter that callers build is a named `<Function>Params` in the layer's types file, never `Parameters<typeof fn>[0]` or a second copy of the shape?
- Exported list constants typed `readonly T[]` and copied into responses? Constant names state what the set holds (`COUNTRIES_WITHOUT_<FEATURE>`)?
- No lookup table between enums whose values match (pass through, handle the exception, one test over the source enum)? In a composite: assertions decide and read through the repositories (a query only when shared or composing reads; "absent" errors → `null` in the repository), pure conversions in util, constants in the constants file, request and response types from the types package?

## 7. Errors and logging (details: `logging.md`)
- Project error classes with `cause`; static messages; one log per failure?
- The logger's error key actually serialises the error (stack, cause)? If the lint rule and the logger disagree, did someone check a production log line? The key that keeps the stack wins, with a lint exception naming the reason, and the rule gets fixed.
- Every effect a third party applied is written or logged; a recovered result keeps its original dates; lock keys use a canonical form?
- Env config (JSON) checked by a schema at load?
- No secrets or personal data in new log lines?
- Each new log message a short fact (`[method] Cannot reopen an open session`), not a guessed cause plus its consequence?
- One error path unless the caller needs two? A test-only side effect (CI trigger) never changes the response? Existing log lines kept; new ones log only the needed fields (no whole objects or payloads), and none duplicates a log the framework writes?
- Each new `catch`: does no caller that awaits the promise already handle the error, and is the lost value logged?
- Each rule written as named conditions (`hasSameEmail`), a bare literal default (`0`) a named constant, no test that repeats a conversion already proven in its own unit test?
- A renamed or flattened personal-data field masked in the request and outgoing log transforms (the platform default compares exact lowercase names), with a test?

## 8. PR and review process
- Before the review request: CI green, none of your own code comments left open? The PR text names what callers and operators will see (a new reason on an existing path, a logging change)?
- "CI will check it" backed by a check run on the head (a PR into a feature branch may run none)? A test waiting for a provider's unreleased change names it and the pin to replace?
- PR description re-read against the code after every push (defaults for missing fields, test counts, release order)? It says where a new rule is not enforced and lists manual steps before the production release (third-party config with exact values)?
- Reviewer pass (`grill-review`) done before the request: every file read as the reviewer would, each "why" answered in code or in the PR text (who calls a new method or job and why it is exposed; why a step copies its sibling flows; why an old line works the way it does, from `git log -S`)? Each business choice the code makes alone (what the user gets, what is skipped) raised with the product owners, with data, and linked from the PR?
- Every review thread answered; "done" only for pushed code ("in the next push" otherwise)?
- A removed guard: everything that ran after it checked, and the whole functional suite run?
- When two reviewers disagree, the choice follows the more specific/newest convention, and both threads say what was done and why?
- Shared functions only extended (an entry added to their list), not rewritten in this PR? Description short: one plain sentence, then 3–4 bullets?
- Only the events and inputs the ticket needs? Code feeding data other teams rely on kept as is, with type gaps closed at the call site?
