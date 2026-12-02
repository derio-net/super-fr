---
fr_schema: 3
---
# Hygiene sweep: one lenient journal reader, public spec_table names, wider guards, one falsy list, current docs

## Background

Batch `hygiene-sweep` collects ten small findings that earlier lens and phase reviews filed
out of scope (waves 25–27). None changes what an operator runs. Each one removes a duplicate,
widens a guard that was narrower than its purpose, or corrects text that no longer matches
the code.

**One lenient journal reader (#1727).** `journal_entries(repo_root, scope, slug)`
(`packages/fr/src/fr/plan_review/journal.py:12`) reads a journal read-resolved (active, else
archived), and a missing or unparseable journal holds no entries. It sits in `plan_review`,
so `record/gates.py:54` imports the self-review package only to read a plan journal. The
issue names four hand-rolled copies. Reading them shows only one is a true copy:

- `archive_followups._entries` (`archive_followups.py:103`): missing, unparseable or
  unreadable (`OSError`) gives no entries. A copy.
- `ops/holds._journal_entries` (`ops/holds.py:69`), not named by the issue: the same rule,
  `OSError` included. A copy.
- `ops/evidence._entries(path)` (`ops/evidence.py:115`), not named by the issue: missing or
  unparseable gives no entries (no `OSError`). A copy, called with a read-resolved path
  (`:148`) and with every globbed plan journal (`:144`).

`archive_followups` needs the resolved path as well as the entries (it stores the path in
each `OpenEnd` and `OwedEnd`, `archive_followups.py:121`, `:390`), and `ops/evidence` reads
globbed paths that no slug names. So the shared reader has two levels: `entries_at(path)`, the
lenient read of one file, and `journal_entries(repo_root, scope, slug)`, which resolves the
path and calls it.
- `usage/compare._read_journal` (`usage/compare.py:137`): a missing journal is `None` (the
  page shows `—`, not zero), and an unparseable one raises.
- `record/pr_body` (`record/pr_body.py:945`): raises `UnreadableJournalError` in strict mode.
- `triage/ledger.closeout_read` (`triage/ledger.py:344`): an unparseable journal raises
  `TriageError`.

The last three fail closed on purpose, so they keep their own reads (decision q1).

**spec_table's underscore names (#1732).** `plan_ops.py:63`, `plan_rework.py:21` and
`migrate.py:760` import `_SPEC_TABLE_HEADER_RE`, `_append_spec_row`, `_ensure_section_text`
and `_validate_spec_section` from `fr.spec_table`. They crossed modules through `plan_ops`
before the split (#1518), and the split kept the underscores.

**The durability guard skips `plan_review/` (#1733).**
`tests/unit/test_run_durability.py::test_no_plain_write_text_in_the_cursor_and_plan_writers`
lists `plan_ops.py`, `_plan_io.py`, `spec_table.py`, `plan_rework.py` and `run/model.py`.
`plan_review/` came out of `plan_ops.py` and writes nothing today, so the guard's gap is
latent.

**Naive-as-UTC readers outside `parse_as_utc` (#1725).**
`tests/unit/test_triage_timestamps.py::test_only_the_utc_owner_holds_the_naive_as_utc_body`
fails only on an exact copy of `fr.utc_time.parse_as_utc`'s body. Three readers do the same
job with a different body: `run/telemetry.parse_timestamp` (`run/telemetry.py:230`,
converts to UTC), `triage/pacing_state._parsed` (`triage/pacing_state.py:58`, raises on a bad
value; `_parsed_or_none` and `_from_json` rely on that) and `triage/quota.budget_from_json`
(`triage/quota.py:51`, converts to UTC). Decision q2: route all three through
`parse_as_utc` and widen the guard.

**Two falsy lists (#1800).** `artifacts/trigger.py:200` defines `_SKIP_FALSY`, the same set as
`fr.ci_env.CI_FALSY` (`ci_env.py:36`), and `trigger.py:234` tests `FR_SKIP_MIGRATION` against
it by hand. The module already imports `ci_truthy` and uses it for `FR_NON_INTERACTIVE`.

**A board render failure is swallowed (#1757).** `Supervisor._refuse`
(`triage/supervise.py:168`) calls `on_refusal` (render the board once after a crash loop) and
drops any exception with a bare `pass`. The operator then sees no board and no reason.

**Stale text.**
- #1767: `docs/explainers/01-fr-goal.md`, "What is the quiet placement?", says
  `fr settings init --quiet` creates an orphan `fr` branch holding a root `settings.yaml`, and
  that the switch is that file on `origin/fr`. Since S1 the switch is `.fr/settings.yaml` on
  the orphan `fr-config` branch. Before fr 9.2, `init --quiet` also writes the old copy on
  `fr` (`commands/settings_cmd.py:122`), and both branches are pushed. The protection advice
  names the `fr` branch where the policy now comes from `fr-config`. The stealth passage
  already says `<target-dir>/.fr/settings.yaml` on `<branch>-config`, so it stays.
- #1756: `docs/triage/README.md:30` says `fr triage state export|import` "copies exactly the
  rest". It copies only the durable set, `state_sync.DURABLE_FILES` and `DURABLE_DIRS`
  (`triage/state_sync.py:68`).
- #1799: `artifacts/commit._default_branch`'s docstring (`artifacts/commit.py:176`) lists four
  sources and says steps 1–2 live in `fr.git.remote_default_ref`. That resolver
  (`git.py:282`) now has three sources (remote HEAD, the CI-named default, remote well-known
  names), and `_default_branch` adds an unborn HEAD, `init.defaultBranch` when that branch
  exists, and local well-known names.
- #1795: already fixed. The archived spec `2026-11-28-s1-followups` R1 now ends "Every Python
  reader below asks it; the shell and TypeScript readers apply the same rule to their own
  release version (R7)". That is the scoping sr-12 asked for (resolution `sr-12-resolved`:
  rewritten with sr-1's fix). Archived specs are frozen. The PR closes #1795 and cites this;
  no file changes.

## Requirements

| ID | Requirement |
|---|---|
| R1 | `fr.journal` exports two lenient readers: `entries_at(path)`, the entries of the journal file at *path*, or no entries when it is missing, unparseable or unreadable (`OSError`); and `journal_entries(repo_root, scope, slug)`, which is `entries_at` of the read-resolved path. `record/gates.py` and `plan_review/journal.py` import `journal_entries` from there, `plan_review/journal.py` no longer defines it, and `_spec_journal_entries`'s docstring no longer restates the missing-or-unparseable rule. |
| R2 | `archive_followups`, `ops/holds` and `ops/evidence` read their journals through these readers: `archive_followups` keeps resolving the path its end records hold and calls `entries_at`; `ops/holds` calls `journal_entries`; `ops/evidence` calls `entries_at` for both its resolved and its globbed paths. Their private copies (`archive_followups._entries`, `ops.holds._journal_entries`, `ops.evidence._entries`) are gone. `usage/compare._read_journal`, `record/pr_body`'s journal read and `triage/ledger.closeout_read` keep their fail-closed reads unchanged. |
| R3 | The `fr.spec_table` names other modules use are public: `SPEC_TABLE_HEADER_RE`, `append_spec_row`, `ensure_section_text` and `validate_spec_section`. `plan_ops`, `plan_rework` and `migrate` import those names, and no module outside `spec_table.py` imports an underscore name from `fr.spec_table`. |
| R4 | The plain-`write_text` guard covers every module of `fr/plan_review/`, found by a glob, so a module added there later is covered without editing the list. |
| R5 | `run/telemetry.parse_timestamp`, `triage/pacing_state._parsed` and `triage/quota.budget_from_json` read through `fr.utc_time.parse_as_utc`. Each keeps its contract: `parse_timestamp` and `budget_from_json` return the instant converted to UTC; `_parsed` returns `None` for a non-string and raises `ValueError` for a string it cannot read. |
| R6 | A test fails when any function under `packages/*/src/` other than `fr.utc_time.parse_as_utc` both calls `fromisoformat` and calls `.replace(tzinfo=...)`. After R5 no function trips it. |
| R7 | `artifacts/trigger.py` decides `FR_SKIP_MIGRATION` with `fr.ci_env.ci_truthy`, and `_SKIP_FALSY` is gone. The values that mean "do not skip" are unchanged: unset, empty, `0`, `false`, `no` and `off`, case and surrounding space ignored. |
| R8 | When the supervisor's board render after a refusal raises, the supervisor says so: one `transient` line, through the supervisor's own `_say` (stderr and `drive.log`), naming the board and the error (the error's message, or its type name when the message is empty). The failure still never stops the supervisor. The older `_best_effort` line (`supervise.py:153`) gets the same empty-message fallback. |
| R9 | `docs/explainers/01-fr-goal.md` describes the quiet switch as `.fr/settings.yaml` on the orphan `fr-config` branch, wherever it describes the switch: the "What is the quiet placement?" passage (what `fr settings init --quiet` creates and pushes, including the old copy on `fr` before fr 9.2; that it builds `fr-config` from an existing old `fr` switch rather than refusing; that fr fetches both branches and reads `fr-config` first; that `fr-config` is the branch to protect for policy) and the placement-move passage that says the switch is a commit on `fr`. The `fr settings init --quiet` option help says the same. |
| R10 | `docs/triage/README.md` says that `fr triage state export\|import` copies only the durable set (the files `judgements.yaml`, `origins.yaml` and `subsystems.yaml`, and the directories `board/`, `backlog/`, `issues/`, `origins/`, `architecture/`, `history/`, `snapshots/` and `authored-src/`). Everything else in the state directory stays in the state directory or the state ref. |
| R11 | `artifacts/commit._default_branch`'s docstring describes what the function does: it first asks `fr.git.remote_default_ref` (whose own docstring lists its sources), then, in order, the branch an unborn HEAD names, `init.defaultBranch` only when that branch exists locally, and the local well-known names. It refuses when a remote exists and none of these resolves. |

## Design

### Files

- `packages/fr/src/fr/journal/model.py` (or a new `fr/journal/read.py`, re-exported from
  `fr/journal/__init__.py`): `entries_at(path)` (the lenient read of one file, catching
  `JournalParseError` and `OSError`) and `journal_entries`, moved from `plan_review/journal.py`
  and now `entries_at(resolve_journal_read_path(...))`. `entries_at`'s docstring states the
  lenient rule once and points readers that must fail closed at `resolve_journal_read_path`
  and `parse_journal`.
- `plan_review/journal.py`, `record/gates.py`, `archive_followups.py`, `ops/holds.py`,
  `ops/evidence.py`: call sites. In `archive_followups.py`, `_ends_in` and `owed_ends` keep
  `path = resolve_journal_read_path(...)` (the end records store it) and call
  `entries_at(path)`; `_entries` goes. In `ops/holds.py`, `_journal_entries(repo_root, spec)`
  becomes `journal_entries(repo_root, "spec", spec_slug_of(spec))` at its one caller. In
  `ops/evidence.py`, `_entries` goes and both its uses call `entries_at`.
- `spec_table.py`: rename the four names (R3). The test-only names stay private
  (`_CANONICAL_HEADER_LINE`, `_CANONICAL_HEADER_SEPARATOR`). Tests that import the renamed
  four follow the rename.
- `tests/unit/test_run_durability.py`: the parametrize list becomes the fixed modules plus
  `sorted((_SRC / "plan_review").glob("*.py"))`. The test id stays the relative path.
- `run/telemetry.py`, `triage/pacing_state.py`, `triage/quota.py` (R5):
  - `parse_timestamp`: `at = parse_as_utc(value)`, then `at.astimezone(UTC)` when it is not `None`.
  - `_parsed`: `None` for a non-string. Otherwise `parse_as_utc(value)`, and `ValueError`
    naming the value when that is `None`.
  - `budget_from_json`: `parse_as_utc(str(data["reset"]))`, `None` (an unusable record) when
    that is `None`, else `.astimezone(UTC)`.
- `tests/unit/test_triage_timestamps.py` (R6): a new AST scan over `packages/*/src/**/*.py`.
  For each function (nested ones included), it fails when the body holds a call whose
  attribute is `fromisoformat` and a call `.replace(...)` with a `tzinfo` keyword. It skips
  only `fr/src/fr/utc_time.py::parse_as_utc`. A unit test feeds the scan small sources (a
  copy, a renamed copy, a reader that only calls `fromisoformat`, a `datetime(..., tzinfo=UTC)`
  constructor) so the heuristic is pinned.
- `artifacts/trigger.py` (R7): `if ci_truthy(environ, SKIP_ENV_VAR): return True`; delete
  `_SKIP_FALSY`.
- `triage/supervise.py` (R8): in `_refuse`, `except Exception as err:  # noqa: BLE001`, then
  `self._say("transient", f"the board was not rendered after the refusal: {str(err) or type(err).__name__}")`.
  An exception is always truthy, so `err or ...` would never fall back; `_best_effort`'s line
  (`:153`) switches to `str(err) or type(err).__name__` too. `_say` already swallows its own
  `OSError`.
- Docs (R9–R11): `docs/explainers/01-fr-goal.md` (both quiet-switch passages),
  `docs/triage/README.md`, the `artifacts/commit.py` docstring, and the `--quiet` option help in
  `commands/settings_cmd.py`. The explainer's `reviewed` stamp gains a note.
- `.changes/feat-batch-hygiene-sweep.yaml`: `bump: patch`.

### What does not change

The fail-closed journal readers (R2's list), the `parse_aware` contract and its guard, every
CLI line and exit code, and `FR_SKIP_MIGRATION`'s meaning.

## Design shape

```
packages/fr/src/fr/
  journal/                 + entries_at(path)         (lenient: missing/bad/OSError → [])
                           + journal_entries          = entries_at(resolve(...)); moved from plan_review
  plan_review/journal.py   - journal_entries          (imports it from fr.journal)
  record/gates.py          ~ import from fr.journal
  archive_followups.py     - _entries                 → entries_at(path)   (path kept for the end records)
  ops/holds.py             - _journal_entries         → journal_entries
  ops/evidence.py          - _entries                 → entries_at(path)   (resolved and globbed paths)
  usage/compare.py           (unchanged: missing → None, bad → raise)
  record/pr_body.py          (unchanged: strict → raise)
  triage/ledger.py           (unchanged: bad → TriageError)
  spec_table.py            ~ _SPEC_TABLE_HEADER_RE, _append_spec_row,
                             _ensure_section_text, _validate_spec_section → public
  plan_ops.py, plan_rework.py, migrate.py   ~ use the public names
  utc_time.py                parse_as_utc  ← the one naive-as-UTC reader
  run/telemetry.py         ~ parse_timestamp   = parse_as_utc(...).astimezone(UTC)
  triage/pacing_state.py   ~ _parsed           = parse_as_utc(...) or raise ValueError
  triage/quota.py          ~ budget_from_json  = parse_as_utc(...).astimezone(UTC)
  artifacts/trigger.py     - _SKIP_FALSY       → ci_truthy(environ, SKIP_ENV_VAR)
  triage/supervise.py      ~ _refuse: bare pass → _say("transient", ...); str(err) or type name
  artifacts/commit.py      ~ _default_branch docstring
  commands/settings_cmd.py ~ --quiet option help: fr-config/.fr/settings.yaml
tests/unit/
  test_run_durability.py   ~ guard list + plan_review/*.py (glob)
  test_triage_timestamps.py + fromisoformat & .replace(tzinfo=) scan
docs/explainers/01-fr-goal.md   ~ quiet (both passages): fr-config/.fr/settings.yaml
docs/triage/README.md           ~ export copies the durable set only
```

## Verification

strategy: none
settle.conflicts: report — batch hygiene-sweep: the wave driver owns this PR's mergeability
settle.ci: report — batch hygiene-sweep: the wave driver owns this PR's CI

- hygiene-supervisor-reports-board-render-failure: none — (R8) CI unit test: a renderer that raises after a refusal produces one `transient` line in stderr and `drive.log`, and the supervisor carries on.

## Test Plan

None: every requirement is proven by CI tests or by reading the changed text before merge;
no row needs a released build.

## Out of scope

- Converting the three fail-closed journal readers (decision q1).
- Any change to `parse_aware` or to readers that use only `fromisoformat` without a naive
  fallback.
- Editing the archived s1-followups spec (#1795 is already fixed there; archives are frozen).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-02-hygiene-sweep | `derio-net/super-fr` | `2026-12-02-hygiene-sweep` | — |
