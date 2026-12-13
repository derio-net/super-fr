<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=plan id=slow-frozen-lookup created=2026-12-13T08:17:57+00:00 phase=3 -->
### slow-frozen-lookup · discovery · fr starts one git log for each feature to find its frozen commit: about 70 s for 614 features here, and one command asks several times (phase 3)

Measured 2026-12-13; one pass over the history takes 0.76 s. Phase 3 replaces it.

<!-- fr:journal kind=discovery scope=plan id=frozen-lookup-2024 created=2026-12-13T11:17:29+00:00 phase=3 -->
### frozen-lookup-2024 · discovery · Reuse #2024's RefHistory and frozen_commits: slow-frozen-lookup's method is wrong (phase 3)

slow-frozen-lookup proposed one git log --name-only pass. That lists no file for a merge commit and differs from git's path walk, and the conversion creates a merge. PR #2026 landed fr.placement.refhistory.RefHistory and merged.frozen_commits, held to git on random histories. Phase 3 extends them to features/<month>/<name> and tests them on a converted branch.

<!-- fr:journal kind=discovery scope=plan id=rehearsal-compares-text created=2026-12-13T11:17:32+00:00 phase=6 -->
### rehearsal-compares-text · discovery · The op rehearse-conversion diffs text output of 9.2.5 and the new fr (phase 6)

Any wording change would fail it. Phase 6 makes the op and the real-copy scenario compare row ids with their statuses, debt keys and gates instead of printed text, and runs the op's commands once against a throwaway mirror. Also check that the real-copy scenario can run in CI: it needs the network and the newest unconverted commit.

<!-- fr:journal kind=discovery scope=plan id=epic-key-dangles created=2026-12-13T11:27:21+00:00 phase=8 -->
### epic-key-dangles · discovery · The spec's epic key dangles until the op epic-s6 adds S6 (phase 8)

epic/check.py reports spec-link-dangling for a spec key whose sub-project the epic lacks, so from the commit that adds 'epic: metadata-off-product-branch#S6' any fr epic save that leaves S6 out is refused. The key has to be in before the merge, because the spec freezes then. Add it in the last commit of phase 8, and say so in the PR body, so the window is short.

<!-- fr:journal kind=discovery scope=plan id=month-is-the-history-top created=2026-12-13T11:27:24+00:00 phase=3 -->
### month-is-the-history-top · discovery · RefHistory already reads features/<month>/<name>: pass features/<month> as its top (phase 3)

RefHistory.shown and last take (top, entry) and group a diff by the first path part below top. With top 'features/2026-12' and entry '<name>' nothing in refhistory.py has to change; only merged.frozen_commits and its callers split the path. One diff-tree runs for each month, not for each feature.

<!-- fr:journal kind=decision scope=plan id=layout-is-a-snapshot created=2026-12-13T13:08:37+00:00 phase=1 -->
### layout-is-a-snapshot · decision · A layout answers from what it read first; take a new one after a write (phase 1)

`TodayLayout` reads the features and the commits they are frozen at once and keeps them,
which is what keeps gh#2024's git call counts (`tests/unit/test_fold_git_calls.py` is
unchanged). A caller asks for one layout per question. `CleanLayout` should promise the same.

<!-- fr:journal kind=decision scope=plan id=layout-names-are-the-layouts created=2026-12-13T13:08:37+00:00 phase=1 -->
### layout-names-are-the-layouts · decision · `files()`, `holders()` and `name_of()` speak the layout's own names, never a relative path rebuilt by a caller (phase 1)

`files()` is keyed by a name that `id_of` and `home_of` take back, and holds only artifacts
of the kind asked for. `holders(kind)` gives ordered (artifact name, feature id) pairs. An
id is opaque: `tests/unit/test_layout_injected.py` uses an in-memory layout whose id is
`2026-12/widget`, two directories deep and no branch's slug.

<!-- fr:journal kind=decision scope=plan id=gated-rows-through-run-exit created=2026-12-13T13:08:37+00:00 phase=1 -->
### gated-rows-through-run-exit · decision · `gated_rows` takes no layout; `run_exit(layout=)` does (phase 1)

`fr.ops.holds.gated_rows` reads no artifact itself: it judges the `Exit` it is given. The
injected test gives the layout to `run_exit` and checks `gated_rows` over the answer,
instead of adding a parameter nothing reads.

<!-- fr:journal kind=discovery scope=plan id=phase-1-outside-files created=2026-12-13T13:08:37+00:00 phase=1 -->
### phase-1-outside-files · discovery · Two source files outside the phase's `files:` changed: placement/ledger_read.py (new) and run/held.py (phase 1)

`ledger_read.py` holds the ledger's batched git reader, moved out of
`acceptance/ledger_fold.py` so that the layout can use it without importing the fold.
`held_by_run` in `run/held.py` takes the layout because `run_exit` reaches another
feature's plan through it; without it an injected layout stops there. Eight pages under
`docs/` got a `reviewed` stamp, as `fr docs check` asks (the plan's closing step names them).

<!-- fr:journal kind=discovery scope=plan id=phase-1-red-order created=2026-12-13T13:08:37+00:00 phase=1 -->
### phase-1-red-order · discovery · The injected-layout test was red for three readers only; the fold's were already converted (phase 1)

`test_layout_injected.py` failed first on `plan_sweep`, `compute` and `run_exit` (no
`layout` argument). Its fold, ledger and `Admission` cases passed on their first run,
because that code was converted before the test was written. They were not seen to fail.

<!-- fr:journal kind=discovery scope=plan id=phase-1-tests-touched created=2026-12-13T13:08:37+00:00 phase=1 -->
### phase-1-tests-touched · discovery · One existing test and two tripwires changed, none in what it expects of fr (phase 1)

`test_placement_move.py::test_one_command_judges_the_moved_features_once` wraps the private
`merged._Judge.__call__`, whose arguments changed; its wrapper now records the feature's id,
and its assertions are the same. `test_tripwire_artifact_paths.py` got stricter: it
reads `repo_rel(<kind>)` as the path it is, so a constant built from it is still caught when
it is joined to a raw root or given to git. `test_tripwire_artifact_root.py` exempts the new
`test_layout.py`, which writes every path out on purpose.

<!-- fr:journal kind=discovery scope=plan id=phase-2-left-to-convert created=2026-12-13T13:08:37+00:00 phase=1 -->
### phase-2-left-to-convert · discovery · What still builds a path by hand after phase 1, for phase 2 (phase 1)

- `closeout.py`: `close_out` joins `FEATURES_DIR` to an id to check that the root is no
  link out of the tree, and `_close_out_id` takes a branch or an id.
- `run/held.py`: `journals_of_run`. `ops/placement.py`: `_stealth` (walks up to
  `features/`) and the acts-for check, which compares `feature_id(...)`.
- `acceptance/logical.py`: `resolve` takes a tuple of feature roots. The paths in it come
  from the layout, but its callers (`acceptance/check.py`, `epic/*`, `gatebackfill`) pass roots.
- `placement/ledger.py` and `ledger_read.py` use `ledger_root`; `artifacts/registry.py`
  (locators, `own_feature`) and the migrations `matrix_fragments`, `record_status_split`
  and `config_migration`; `gatebackfill`, `triage`, `commands/*`.
- `PENDING_READERS` is unchanged. `root_rename.py` needed no change: it moves the old root,
  which no layout describes.

<!-- fr:journal kind=finding scope=plan id=change-add-pushes-fr created=2026-12-13T13:08:37+00:00 phase=1 state=fixed review_scope=in -->
### change-add-pushes-fr · finding [fixed] (reviewer: in scope) · `fr change add` was not run: under quiet it always pushes the whole `fr` branch, and this phase may not push (phase 1)

`fr.change.write._quiet` commits the fragment and then calls `atomic_push` with no way to
opt out. The push publishes every local commit on the shared `fr` branch, not only the
fragment's (four of them when this was written), and may re-run a failed gate on a PR. The
brief says both that the command is meant and that nothing may be pushed, so the executor
stopped there. Fixed by the orchestrator, which may push `fr`: it ran the command with the
INSTALLED fr 9.2.8 (fr commit 217e8d7c6), not `uv run fr`, because the code under test must
never write the real `fr` branch. The command, with that one change:

    fr change add --bump minor --summary 'the `fr` branch has one directory for each feature, filed by month and name; `fr placement convert --yes` converts an existing quiet or stealth branch, and fr writes to it only after that'

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-13T13:08:37+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the module an earlier executor left was reviewed and reworked: answers keyed by the layout's own names, frozen commits read once, docs that say an id is opaque

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-13T13:08:37+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the rules for a moved row's owner left the fold's ledger reader for the layout; the path helpers they replaced are deleted

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-13T13:08:37+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the task is itself a mechanical refactor; the view's, the validators' and the closeout's own path helpers are deleted

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-13T13:37:59+00:00 phase=1 -->
### p1-review · review · Phase 1 reviewed: no behaviour change found on real data; six findings in scope, all fixed (phase 1)

Findings p1-r1 to p1-r6. The reviewer ran old and new code on a scratch clone holding this
repo's `main`, `fr` and `fr-config` and got identical results for the fold, debt, the sweep,
validation and `check`, with level git call counts. Not checked by the reviewer: the whole
suite, CI, a real stealth repo, a real `repo` one, the devops gate end to end, and any
command that writes.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r1 · finding [fixed] (reviewer: in scope) · The phase 2 hand-over list is incomplete, and the planned tripwire does not see phase 1's new names (phase 1)

Sites in ops, view, closeout, commit and structure still join today's paths through
`repo_rel`, `layout_at`, `TodayTree` and `feature_at`, which P2.T1.S1 did not look for.
With an id two directories deep, `_pin_walks` would silently find no walk recorded after a
merge. Fixed in the plan: P2.T1.S1 holds those names, and also `FEATURES_DIR`, `LEDGER_DIR`
and `EPIC_ROOT_DIR`, which the orchestrator found unheld too; P2.T2.S1 names the files.
The sites are in `phase-2-hand-over`.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r2 · finding [fixed] (reviewer: in scope) · A layout kept over a write filed its old answer in `_VIEWS` under the new stamp (phase 1)

No caller did so. `TodayFeature.stamp` is now part of the snapshot and is taken before the
branch, the base and the heads, and the protocol says so. Seen red first:
`test_layout.py::test_a_layout_kept_over_a_write_gives_no_later_one_its_old_answer`.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r3 · finding [fixed] (reviewer: in scope) · The fold needs `id_of` to take back what `rel` gives, and the protocol did not say so (phase 1)

The protocol states the rule, and `test_layout.py` checks it for every kind under the three
placements. The injected layout keeps it and is now tested with a feature of its own (a
pending row, and an in-place edit kept out), seen red first. The pair `acceptance/check.py`
(`layout.rel`) and `acceptance/logical.py` (`repo_rel`) is in `phase-2-hand-over`.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r4 · finding [fixed] (reviewer: in scope) · `logical._resolve` built a layout for each candidate of each feature root (phase 1)

One for each root now. Over 618 roots an unresolved reference costs 14.8 ms of CPU, from
17.8 ms.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r5 · finding [fixed] (reviewer: in scope) · `ledger_read._plain` held the characters U+2028 and U+2029 instead of their escapes (phase 1)

The escapes are back, as before the move.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-13T13:37:59+00:00 phase=1 state=fixed review_scope=in -->
### p1-r6 · finding [fixed] (reviewer: in scope) · AGENTS.md said "one git call" and that `read_ledgers` takes `layout=` (phase 1)

It now says that the number of git calls does not grow with the features, and that
`read_ledgers` and `merged_features` take a space or a layout.

<!-- fr:journal kind=discovery scope=plan id=phase-2-hand-over created=2026-12-13T13:37:59+00:00 phase=2 -->
### phase-2-hand-over · discovery · Beyond `phase-2-left-to-convert`: more sites that assume today's paths or an id of one directory (phase 2)

Add these to the list in `phase-2-left-to-convert` (review p1-r1, each checked in the code):
- `ops/placement.py`: `features_rel` (the parent of `feature_rel`) and `tree`, which is
  built from it; `_owner`; `_pin_walks`, which lists `features/` one level deep; `journal_rels`.
  `_pin_walks` decides which walks count inside a gate, so it must refuse, never find nothing.
- `ops/placement_writes.py`: `_fragment_dirs` (one level), `stage_owned`.
- `closeout.py`: `_read_feature` takes `layout_at(froot)` of a quiet feature root.
- `artifacts/view.py`: `ArtifactView._root` (the directory is the checked branch slug),
  `features()` (one level), `_tree.split` (one segment). `artifacts/commit.py`:
  `TodayTree(...).owner_file`. `artifacts/structure.py`: `validate_change` compares the file's
  name with `feature_at`. `artifacts/registry.py`: `own_feature` and the `ledger/*/` locators.
- `acceptance/check.py` compares `layout.rel(...)` with references that
  `acceptance/logical.py` spells with `repo_rel(...)`: the two must change together.
- Through `FEATURES_DIR`, `LEDGER_DIR`, `EPIC_ROOT_DIR` or `checked_feature_id`:
  `spec_locate.py`, `change/{read,write}.py`, `usage/backfill.py`, `epic/{speclink,root}.py`,
  `commands/{archive,epic,gate}_cmd.py`, `run/held.py`, `triage/{ledger,wave_driver_archive}.py`,
  `placement/{quiet,stealth,drift,readme,ledger_read}.py`. In `placement/move.py` only the
  source side stays.

<!-- fr:journal kind=discovery scope=plan id=applied-record-stays-tracked created=2026-12-13T13:37:59+00:00 -->
### applied-record-stays-tracked · discovery · Under quiet, a resolve deletes an applied record that was committed, and does not commit the deletion

Seen with fr 9.2.8 after `implement-phase phase/1`: the record was committed in the `fr`
worktree, as its template asks; the resolve's commit holds the journal, the plan and the
cursor, and leaves the record as an uncommitted deletion. Not caused by this change. The
orchestrator commits each deletion by path. It matters to phase 4: a tip may hold a record
of a step that is done, and the conversion must file it with its run, not fail on it.
