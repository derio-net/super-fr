<!-- fr:journal-schema=5 -->
# Journal: 2026-11-30-epics-kind-and-verbs

<!-- fr:journal kind=decision scope=plan id=plan-scope-one-of-four created=2026-11-29T23:54:24+00:00 -->
### plan-scope-one-of-four · decision · This run delivers plan 1 of the spec's four (R1-R11, R19, R26); plans 2 to 4 are later runs

The spec's Design H names four plans, each one PR. This run's PR carries the spec and plan 1: the epic kind, the epic journal scope with journal 5, the logical references, the spec link and the offline verbs. The rows of plans 2 to 4 stay not-implemented, tracked by derio-net/super-fr#1658.

<!-- fr:journal kind=discovery scope=plan id=p1-epic-public-names created=2026-11-30T02:04:02+00:00 phase=1 -->
### p1-epic-public-names · discovery · Phase 1's public names for phase 2: fr.epic.model and the validator (phase 1)

`fr.epic.model`: `parse_epic(text) -> Epic`, `EpicError(ValueError)`, `brief_first_paragraph(epic)`,
`needs_cycle(sub_features) -> tuple[str, ...] | None` (ids walked, first repeated last), constants
`SECTIONS`, `DECISION_HEADERS`, `SUB_FEATURE_HEADERS`, `OPEN_QUESTION_HEADERS`. Dataclasses `Decision(id, text,
journal)`, `SubFeature(id, slug, issue, needs, builds)`, `OpenQuestion(id, question, blocks)` each carry
`line` (compare=False); `Epic` has `schema`, `issue`, `title`, the three tuples, `sections`,
`section_order`, plus `front_matter`, `title_line`, `section_lines` (compare=False). An empty `Issue` cell
is `None`. A section with no table parses as an empty tuple; a wrong header, a missing delimiter or a row
with the wrong cell count raises `EpicError` naming the line. Unknown `## ` sections are allowed by the
validator (only the six known ones are checked for presence, order and repeats).
Validator: `fr.artifacts.structure.validate_epic(path) -> list[str]`. Registry: kind `epic`, stamp
`fr_schema` written at the top of the front matter (`_read_epic_stamp` / `_write_epic_stamp`).
Journal: `fr.journal.model.is_epic_material(entry)` (epic scope, or `supersedes`/`imported` set) is the
schema-5 test; `IMPORTED_RE` the `imported=` grammar; `JournalEntry.supersedes` / `.imported`.

<!-- fr:journal kind=decision scope=plan id=p1-epic-journal-no-orphan-check created=2026-11-30T02:04:02+00:00 phase=1 -->
### p1-epic-journal-no-orphan-check · decision · fr journal add --scope epic is exempt from the orphan check, like debug (phase 1)

The plan's test adds an epic decision with no epic file present, and fr-wayfinding records the brief
before the file exists (R22). So `_orphan_refusal` treats `epic` as owning its slug, as `debug` does.
Phase 2's `fr epic check` is where a journal whose epic is missing would be reported, if wanted.

<!-- fr:journal kind=decision scope=plan id=p1-record-journal-item-tokens created=2026-11-30T02:04:02+00:00 phase=1 -->
### p1-record-journal-item-tokens · decision · JournalItem gains supersedes and imported with no record version bump (phase 1)

`fr journal add` writes through a one-entry step record, so the two tokens had to reach
`fr.record.model.JournalItem` and `fr.record.apply`. This moves no record version: `JournalEntry` accepts
the tokens only on an epic-scope decision, and no workflow step emits `journal:epic`, so no record FILE
this fr accepts can carry them, and no released fr can meet one. If a later phase lets a step emit
`journal:epic`, that phase moves the record kind (12 -> 13) with a stamp-only hop.

<!-- fr:journal kind=discovery scope=plan id=p1-plan-differences created=2026-11-30T02:04:02+00:00 phase=1 -->
### p1-plan-differences · discovery · Where the code differed from the plan, and what else moved (phase 1)

- `fr migrate artifacts --yes` migrated the 24 journals but did not commit (this context does not
  auto-commit); the migration was committed by hand as its own commit, `chore(fr): migrate artifacts`.
- `tests/fixtures/run_verdict/evidence/plan_journal_entries-ok.json` captures a `JournalEntry` repr; it
  was recaptured with the two new fields.
- Tests that pinned journal 4 as the end were relaxed or moved to 5: test_journal_lens.py (three),
  test_migration_runner.py (the repo-wide stamp expectation), tests/scenarios/wave-queue-closeout-migrates.sh.
- `imported=` together with `decided_by` is refused (Design B: a copied decision may not claim the operator).
- `epic` was added to `BORN_AFTER` in test_artifact_registry.py (no pre-resolver locator) and seeded in
  test_validate_artifacts.py's `seed_good_repo` (missing-field case: a removed `## Vocabulary`).
- The `fr journal` help line now names `epic`; README.md and docs/reference/cli.md were regenerated, and the
  stale-docs check moved three `reviewed` stamps (fr-debugging, ops, cli).
- AGENTS.md gained a short `fr/epic` bullet beside the journal 5 text.
- The fast tier caught test_tripwire_artifact_kinds: a four-scope literal names three artifact kinds
  (spec, plan, epic), so `SCOPE_DIRS` and `_validate_scope` now derive from `get_args(JournalScope)`.
  Phase 2 must not write a runtime literal holding three of the registry's kind names either.
- The fast tier ran with `-n 8`, not the brief's `-n 2`: on this loaded host `-n 2` measured 2% in six
  minutes. Same selection, more workers.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T02:04:02+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

Four table rows and one fragment; the table is already the one source the shell names derive from, so there was nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-30T02:04:02+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The scope and tokens reuse the existing one-kind token table (its scope slot widened to a tuple), so no second rule path was left to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T02:04:02+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

The hop is the journal_lens pattern verbatim and the schema-5 test is one shared predicate (is_epic_material) read by the hop, the validator and the writer; nothing duplicated.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-11-30T02:04:02+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

T6 is itself the quality gate (format, lint, types, docs, acceptance); it changed formatting only.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-11-30T02:51:48+00:00 phase=1 -->
### p1-review · review · Phase 1 reviewed by an independent reviewer: eight findings, all in scope, all fixed (phase 1)

A separate reviewer read `9f888f59a..HEAD` against R1-R5, the plan and the artifact
rules. It confirmed the journal stamps are stamp-only, the 1 to 5 chain is asserted hop
by hop, an epic append stamps 5, and no parser input escapes as a traceback (25
malformed epics probed). It judged leaving the record kind's version alone sound: no
record file this fr accepts can hold the two tokens. Eight findings, p1-r1 to p1-r8.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · validate_epic does not refuse an epic `issue:` (or qualified Issue cells) in a repo other than the checkout's, as R3 requires (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _table drops rows after a break silently and does not check the delimiter's cell count (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · a repeated section is reported at the first heading's line, and no test covers repeated sections or duplicate S/Q ids (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · `fr journal add --scope epic` skips the orphan check for every entry, not only --input (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · IMPORTED_RE writes the scope list as a regex literal instead of deriving it from JournalScope (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · acceptance row epic-artifact-kind is at ci while R1's placement refusals and its scenario do not exist, and its note claims journal 5 (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · the ops/trust.py comment gives the wrong reason for leaving epic journals in the trusted tree (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-11-30T02:51:48+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · validate_epic accepts any sub-feature slug (e.g. `../x y`) (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: validate_epic does not refuse an epic `issue:` (or qualified Issue cells) in a repo other than the checkout's, as R3 requires (phase 1)

validate_epic reads the checkout's origin (`fr._hosts.origin_slug`) and refuses an `issue:` or a qualified Issue cell in another repo, case-insensitively; with no readable origin it keeps the agree-with-each-other rule. Three tests in test_epic_validate.py. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _table drops rows after a break silently and does not check the delimiter's cell count (phase 1)

`_table` raises EpicError on a table line after the table ended (fenced lines aside) and on a delimiter whose cell count is not the header's. Two tests. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: a repeated section is reported at the first heading's line, and no test covers repeated sections or duplicate S/Q ids (phase 1)

`Epic.heading_lines` keeps every heading's line; the validator reports the repeat's own line. Tests for a repeated section and duplicate S and Q ids. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: `fr journal add --scope epic` skips the orphan check for every entry, not only --input (phase 1)

Only an epic `--input` entry (the brief) or an existing journal is exempt; any other epic entry needs `epics/<slug>.md` and is refused with the known epics otherwise. Two tests. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: IMPORTED_RE writes the scope list as a regex literal instead of deriving it from JournalScope (phase 1)

IMPORTED_RE is built from `get_args(JournalScope)`; a test walks the scope list. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: acceptance row epic-artifact-kind is at ci while R1's placement refusals and its scenario do not exist, and its note claims journal 5 (phase 1)

The row is back at not-implemented with a note naming what it waits on; phase 2's row step (02.yaml T6) now moves it to ci with the placement refusal test and the scenario. Commits cfb4dde11, 2551173c3.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: the ops/trust.py comment gives the wrong reason for leaving epic journals in the trusted tree (phase 1)

The comment now says an epic journal holds operator decisions, not run evidence, so it stays trusted. Commit 7d04c688b.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-11-30T02:51:48+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: validate_epic accepts any sub-feature slug (e.g. `../x y`) (phase 1)

Sub-feature slugs are checked against the logical reference grammar (no `/`, `:`, `#`, whitespace, no leading dot). Parametrised test. Commit 7d04c688b.

<!-- fr:journal kind=decision scope=plan id=p2-ready-port created=2026-11-30T04:52:13+00:00 phase=2 -->
### p2-ready-port · decision · An issue's state enters fr.epic only through the IssueStates port (phase 2) (phase 2)

`fr.epic.ready.IssueStates.state(ref) -> "open" | "closed" | None` takes the Issue
cell as written (`#n` or `owner/repo#n`); `None` means unreadable. `OfflineIssues`
reads nothing, so an epic with an issue and `--offline` refuses `--ready` and `close`
with `cannot read <ref>`. The command module adapts `view_issue` (qualifying a bare
`#n` with the checkout's origin) and treats any forge failure as unreadable. The
forge plan's groups (index, sub-issue links) add functions beside `_readiness`.

<!-- fr:journal kind=decision scope=plan id=p2-close-default-branch created=2026-11-30T04:52:13+00:00 phase=2 -->
### p2-close-default-branch · decision · fr epic close --yes refuses on the default branch (phase 2) (phase 2)

The spec says only "moves and commits". The repo's standing rule is no automatic
commit on the default branch, so `close --yes` refuses there (exit 2) when
`head_on_default_branch` is true; the preview works anywhere. A repo whose default
ref cannot be read counts as off the default branch, as `fr journal` does.

<!-- fr:journal kind=discovery scope=plan id=p2-plan-differences created=2026-11-30T04:52:13+00:00 phase=2 -->
### p2-plan-differences · discovery · Where phase 2 differed from the plan, and what else moved (phase 2) (phase 2)

- The row `epic-artifact-kind` had been edited IN PLACE by phase 1's review fix (levels
  and notes), but its fragment had already merged to main with PR #1805, so
  `fr acceptance check` refused it. The in-place hunk was restored to origin/main's
  bytes and the same levels and notes were applied through `fr acceptance set-status`
  (amendments). All four row moves carry `--feature 2026-11-29-epics-architect`.
- `tests/unit/test_smoke_cli.py` parametrises over every top-level command, so
  registering `epic` added its round trip with no edit there.
- `epic` is not in `READ_ONLY_COMMANDS`; test_migration_trigger.py gained one test
  pinning that (and `EXEMPT_COMMANDS`).
- T3's refactor (one function per rule group) and T4's shared `undelivered` helper were
  written that way from the first green, so those REFACTOR steps changed no code.
- New modules beyond the plan's list: `fr/epic/create.py` (slug grammar and the empty
  scaffold, kept out of the command module so the engine stays testable) and
  `tests/unit/epic_helpers.py` (shared fixtures).
- `fr epic check` reports a spec whose `epic:` key is malformed (`spec-link-malformed`)
  on every epic's check, since a malformed value names no epic.
- `fr epic create` writes the epic file before the journal, as the journal writer
  requires; it does not commit.
- The scenario writes its two operator decision entries by hand: `--answered-by operator`
  is verified against a harness transcript the fixture lacks.
- The fast tier's first run caught two tripwires: `LOGICAL_KINDS` is now derived from a
  `Literal` type (a runtime literal naming three artifact kinds is refused), and the
  epic paths come from `paths.below` and `paths.kind_dir`, never a raw join of
  `KIND_DIRS`. Fixed in a code commit, then the tier was run again.
- Writing-standard check ran against the pinned blog-craft: no FAIL; remaining warnings
  are `refuses` (the page's verb for the check's output, used across the docs).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T04:52:13+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

One closed-set anchor check beside the existing candidate lookup; nothing duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T04:52:13+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

Two small readers over one shared spec scan; no second rule path.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-11-30T04:52:13+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

The four verbs are thin over the engine, and the placement refusal is already one helper every verb calls first.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t6 created=2026-11-30T04:52:13+00:00 phase=2 -->
### no-refactor-p2-t6 · discovery · no-refactor-because P2.T6 (phase 2)

A scenario script and row moves; no product code changed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t7 created=2026-11-30T04:52:13+00:00 phase=2 -->
### no-refactor-p2-t7 · discovery · no-refactor-because P2.T7 (phase 2)

A guide page and doc stamps; the quality gate itself is the cleanup.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-11-30T05:43:57+00:00 phase=2 -->
### p2-review · review · Phase 2 reviewed by an independent reviewer: six findings, all in scope, all fixed (phase 2)

A separate reviewer read `e5bd975ca..3fc9326f3` against R6-R11, R19 and R26, the plan
and the repo rules, and reproduced each finding in a scratch repository. It confirmed
the layering of `fr.epic`, that `epic` stays out of `READ_ONLY_COMMANDS`, the checked
`D`/`S` anchors, the R6/R7 decision rules, the R10 ready logic, R11 status and the
placement refusal on all four verbs. It judged the decision `p2-close-default-branch`
unsound as written: a verb that commits must treat "cannot tell" as the default
branch (`fr.git.default_branch_answer`), and p2-r4 corrects it. Six findings, p2-r1 to
p2-r6.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · fr epic check never refuses a spec whose `epic:` key names an epic that does not exist (R9), while epic-spec-link is at ci (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · a malformed spec key is reported once per epic, under unrelated epics, and missed when no live epic exists (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · close --yes is not atomic (a failed second git mv leaves a staged half move) and commits the operator's uncommitted edits (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · close's default-branch guard uses head_on_default_branch, which reads an unknown default ref as off the branch; no test reaches the refusal (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · create overwrites an existing epic journal and writes the epic before the journal with no undo (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-11-30T05:43:57+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · create --title with a newline writes an epic that fails validate_epic (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: fr epic check never refuses a spec whose `epic:` key names an epic that does not exist (R9), while epic-spec-link is at ci (phase 2)

`fr.epic.check.check_spec_links` refuses a live spec whose key names no epic, live or archived (`spec-link-unresolved`); `fr epic check` runs it once per command. An archived spec is frozen and only its grammar is read. Unit tests, a CLI test and a step in the epics scenario; the row gained the unit test as a level ref. Commits 2a3e83dff, d11247397.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: a malformed spec key is reported once per epic, under unrelated epics, and missed when no live epic exists (phase 2)

Malformed keys moved out of `_cross_file` into `check_spec_links`, printed once on a `specs:` line, with or without a live epic. Two tests. Commit 2a3e83dff.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: close --yes is not atomic (a failed second git mv leaves a staged half move) and commits the operator's uncommitted edits (phase 2)

Before any move, `close --yes` refuses a source that is untracked or differs from HEAD; a failed `git mv` or commit moves the earlier files back. Tests for an uncommitted journal, a changed epic and a failing commit hook, each asserting HEAD and `git status` unchanged. Commit 2a3e83dff.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: close's default-branch guard uses head_on_default_branch, which reads an unknown default ref as off the branch; no test reaches the refusal (phase 2)

`close --yes` reads `default_branch_answer` and refuses on True and on None. Tests pin both answers and the no-remote case. This corrects decision `p2-close-default-branch`. Commit 2a3e83dff.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: create overwrites an existing epic journal and writes the epic before the journal with no undo (phase 2)

`create_epic` refuses when a live or archived journal exists for the slug, checks everything before writing, writes through `write_text_atomic`, and removes the epic file when the journal cannot be written. Test asserts the journal bytes are unchanged. Commit 2a3e83dff.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-11-30T05:43:57+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: create --title with a newline writes an epic that fails validate_epic (phase 2)

`create_epic` refuses a title that is empty or holds a line break. Test. Commit 2a3e83dff.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-11-30T05:46:17+00:00 -->
### lens-review · review · Lens review under docs-accuracy: five findings, all in scope, all fixed

One reviewer read the feature's whole diff under the docs-accuracy lens: `docs/epics.md`
line by line against `fr/epic`, `commands/epic_cmd.py`, `validate_epic`, the journal
model and the logical references, plus the changed lines of the other touched pages,
AGENTS.md and the versioning rule, and the run's shape file. Four claims on the epics
page were imprecise and the shape file named one anchor form wrongly.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T05:46:17+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/epics.md says status --offline prints a dash in the issue column; a sub-feature with no issue prints `no issue`

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T05:46:17+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/epics.md omits that the front-matter `issue` must be owner/repo#n

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-30T05:46:17+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · docs/epics.md says an orphan has no later superseding entry; the check counts a superseding entry in any position

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-11-30T05:46:17+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/epics.md says --ready --offline always refuses; it refuses only for needed sub-features that have an issue

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-11-30T05:46:17+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · the shape file names the logical anchor `#S<slug>`; the code accepts `#D<n>` and `#S<n>`

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T05:46:17+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/epics.md says status --offline prints a dash in the issue column; a sub-feature with no issue prints `no issue`

The page now says a sub-feature with an issue shows a dash offline and one without shows `no issue`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T05:46:17+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/epics.md omits that the front-matter `issue` must be owner/repo#n

The page now gives the front-matter form, `<owner>/<repo>#<n>`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-30T05:46:17+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: docs/epics.md says an orphan has no later superseding entry; the check counts a superseding entry in any position

The page now says no other entry supersedes it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-11-30T05:46:17+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/epics.md says --ready --offline always refuses; it refuses only for needed sub-features that have an issue

The page now limits the offline refusal to needed sub-features that have an issue.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-11-30T05:46:17+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: the shape file names the logical anchor `#S<slug>`; the code accepts `#D<n>` and `#S<n>`

The shape file now reads `#S<n>`.
