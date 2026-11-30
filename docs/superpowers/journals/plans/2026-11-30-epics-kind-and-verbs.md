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
