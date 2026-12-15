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

<!-- fr:journal kind=decision scope=plan id=p2-layout-members created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-layout-members · decision · The layout gained the members the other modules asked for (phase 2)

Layout: path_in(root, kind, name) (a directory in hand, not an id), shown(feature, name, recorded=), features_dir, record_dir(feature), bookkeeping(feature, owner|base|heads), epic_root, feature_for_branch (checked, for a directory), slug_of_branch (unchecked, for a message), linked_out(). Module functions: file_rel(kind, file), archived_rel(rel), shown_name, tree_of(placement, base) (Tree: tops, by_branch, in_entry, holds, feature_dir_of, feature, ledger, epics), layout_over(root, placement), record_glob, readme_layout_text, readme_done_text. TodayTree is reached only through tree_of/Tree.

<!-- fr:journal kind=decision scope=plan id=p2-path-in-departs-from-feature-id created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-path-in-departs-from-feature-id · decision · path_in takes a directory where the brief said to ask path(kind, feature=fid) (phase 2)

logical, epic close, refs (below_root), closeout, preserve, rename, local and the epic root hold a directory (a feature root, the epic root, a worktree), not an id, so path_in(root, kind, name) is the member they ask; it is a Layout member so a layout with other shapes maps the directory itself. layout_over(root, placement) is the same for a root that is not a product checkout (the fr worktree, a tracking clone, one feature's directory with REPO). Callers that hold an id (apply, plan_rework, settings, epic status) ask path(kind, feature=fid).

<!-- fr:journal kind=decision scope=plan id=p2-tripwire-shape created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-tripwire-shape · decision · The tripwire exempts per (module, function) and takes another object's .below() for its own (phase 2)

layout_offences flags a resolver path-builder call, a dir constant or layout name (layout_at, TodayTree, id_of_rel), a features/ledger/moved__ spelling, a join with a kind path and an f-string that joins a kind's folder to a name. A call to .below/.kind_dir on anything but `paths` is not the resolver's (Moved.below of the config migrations was a false positive; self-tested). feature_at and fragment_after_merge answer from a path alone for validators and are the layout's own functions. PERMANENT_SITES holds nine (module, function) sites that read a tree that is repo by construction (the product checkout, its history, a tree exported from it); an unused entry fails, and a new offending function in the same module fails. PERMANENT_LAYOUT holds only root_rename.py; PERMANENT_LAYOUT_NAMED the legacy modules. PENDING_LAYOUT is empty and test_no_module_is_left_pending keeps it so.

<!-- fr:journal kind=decision scope=plan id=p2-guards-checked created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-guards-checked · decision · Every guard of 1b798f7f8 still acts at the same place or earlier (phase 2)

Lost and restored: close_out's features/<id> containment (resolve and is_relative_to), now in TodayLayout._below (a link out of the features is a SettingsError, close_out refuses with "no feature root"; tests in test_layout.py and test_closeout_quiet.py, red first). Checked and unchanged or stricter: checked_feature_id in change read/write, archive_cmd (now also refuses a link), gate_cmd, triage ledger, quiet (check_feature_id, acts_for_problem, rehome), drift, move (checked_owner, bookkeeping_problems); closeout._close_out_id and the owner check; apply_cmd's archived-plan resolve; closeout_cmd's fragment folder resolve and toplevel containment; migrate_cmd owned_below; pickup's resolve; preserve._safe; refs' per-kind resolve; usage backfill._below_owner (home_of of the resolved target: a target outside its feature's root has no home); registry.own_feature (resolve kept); move's ledger resolve and inside() of a feature id in the validation tree. Only stricter: features() leaves a linked-out directory out and linked_out() names it for fr validate artifacts; backfill._held_usage reads such a feature as holding nothing.

<!-- fr:journal kind=discovery scope=plan id=p2-hand-over-for-phase-3 created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-hand-over-for-phase-3 · discovery · What phase 3 must know about the converted callers (phase 2)

run.held.journals_of_run now takes scope and slug instead of rels (run/held.py is deleted in phase 4, R24). fr.record.model.records_dir stays a thin layout wrapper because tests patch it. change.write.fragment_id takes layout=. plan_rework's helpers take (layout, fid). refs.PLAN_ROOTS and SPEC_ROOTS became PLAN_KINDS and SPEC_KINDS. Fixtures that patched artifact_root now patch layout_for with layout_at(tmp) (only how a test finds a file; no expected value changed).

<!-- fr:journal kind=discovery scope=plan id=p2-hand-over-for-phases-4-and-5 created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-hand-over-for-phases-4-and-5 · discovery · What phases 4 and 5 turn over (phase 2)

TodayLayout must serve repo only in phase 4: every placement member (features_dir, record_dir, bookkeeping, epic_root, path_in over a placement root, layout_over, linked_out, tree_of/Tree and its tops, by_branch, in_entry, holds, feature_dir_of, shown_name, record_glob, readme_*_text) is where the new two-deep ids, the after-merge files inside the feature's directory and the single feature.yaml land. Callers name no directory, so they need no change. layout_over(root, REPO) is the one spelling for a feature's own directory (merged._stealth_heads, quiet.read_run_plan_slugs, epic root); layout_at stays only in the PERMANENT_SITES functions and root_rename.

<!-- fr:journal kind=discovery scope=plan id=p2-wrapped-paths-flake-under-xdist created=2026-12-13T16:38:35+00:00 phase=2 -->
### p2-wrapped-paths-flake-under-xdist · discovery · Two tests that compare a long scratch path with rich output flake under -n 3 (phase 2)

test_models_cmd TestModelsSetClosesTheLoop::test_set_names_the_file_it_changed and test_repos_cmd::test_an_old_path_config_counts_as_existing fail in the full run because rich wraps the pytest-NN/popen-gwN path across lines; each passes alone. Neither touches this phase's code.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-13T16:38:35+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

a test-only task: the scanner was reshaped while it was written (the f-string rule, the per-site exemptions, the method-call rule), nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-13T16:38:35+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

each commit is mechanical, formatted and type-checked; no second cleanup pass was left

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · A feature's id was taken from a directory's name or position at six sites the tripwire cannot see (phase 2)

closeout.py (froot.name), run/closeout.py and ops/placement.py (parent.parent), ArtifactCheckout.features_rel, placement_writes._fragment_dirs, gatebackfill/trackers.py (parts[0]). All wrong as soon as an id is two directories deep.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · _pin_walks and _fragment_dirs assume a flat features directory and lose walks silently under another layout (phase 2)

ops/placement.py and ops/placement_writes.py list one level of `features` and `ledger`; an empty listing reads as no walks.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The names and joins of OWNER, BASE, HEADS and merged.yaml live outside the layout, and Layout.bookkeeping gives a path (phase 2)

product.py, merged.py, move.py, commit.py, quiet.py. A layout with one feature.yaml cannot answer `the path of the base`.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The layout scanner misses several forms of building or taking apart a path (phase 2)

Path(root, 'features'), joinpath, parts, import alias, getattr, parent.parent, split, the FEATURE_* constants, feature_roots.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · features_dir is documented as never joined, and two callers join it (phase 2)

artifacts/validate.py and placement/move.py.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · fold has no guard against being used for pending rows outside repo (phase 2)

It is public, include_pending defaults to true, and a permanent exemption of the tripwire rests on it being `repo` only.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · A linked-out feature is dropped silently where a guard relied on seeing it, and change/read leaks a raw SettingsError (phase 2)

fr apply's archived-plan refusal no longer sees a plan named through a linked feature; located() lets the layout's SettingsError out.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · New Layout members and module functions have no direct test, and no test holds two layouts to one contract (phase 2)

record_dir, features_dir, Tree.holds, shown_name and others are tested through callers only.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=out -->
### p2-r9 · finding [open] (reviewer: out of scope) · TodayTree and the view split names with partition and assume one id segment (phase 2)

Not part of the Layout protocol; assigned to phase 4.

<!-- fr:journal kind=finding scope=plan id=links-in-the-fr-branch-are-followed created=2026-12-13T17:25:45+00:00 phase=2 state=open review_scope=out -->
### links-in-the-fr-branch-are-followed · finding [open] (reviewer: out of scope) · A symlink committed on the placement branch is followed (phase 2)

Readers of many features follow it (paths.feature_roots; registry.own_feature fails open), and writers follow one below a real feature directory (a linked kind folder, a linked merged.yaml). Needs: containment of the final path, writers that refuse a linked target, and validation that names nested links.

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2026-12-13T17:25:45+00:00 phase=2 -->
### review-phase-2 · review · Review of phase 2: 9 findings, 8 in scope (phase 2)

Raised p2-r1 to p2-r9. p2-r1 to p2-r8 fixed with tests, p2-r9 refuted. The run added one out-of-scope note of its own.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-13T17:25:45+00:00 phase=2 lens=security step=review-phase -->
### lens-security-1 · lens · the placement branch is input from whoever can push to it, and this change moves the code that follows its paths and links (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: A feature's id was taken from a directory's name or position at six sites the tripwire cannot see (phase 2)

Each site now carries the id or asks the layout: close_out passes fid, Layout.home_of answers for stealth, tree_around replaces features_rel, JournalsRead.features names the holder, layout.feature_holding replaces paths.feature_of_artifact. The tripwire flags a feature directory taken apart.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: _pin_walks and _fragment_dirs assume a flat features directory and lose walks silently under another layout (phase 2)

_pin_walks lists every file once below the tree's places and asks the tree which are acceptance fragments and which were recorded after a merge; _fragment_dirs asks the layout for its features.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The names and joins of OWNER, BASE, HEADS and merged.yaml live outside the layout, and Layout.bookkeeping gives a path (phase 2)

New fr/artifacts/bookkeeping.py owns the four files; Layout.bookkeeping(feature) gives values and recording methods (claim, add_head, snapshot, restore), and every reader and writer uses it. The README text is unchanged.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The layout scanner misses several forms of building or taking apart a path (phase 2)

The scanner flags each of these, with one self-test per form and tests of code it must spare. It finds the sites of p2-r1 and p2-r3 in the old code. Not seen, and said so in its docstring: a path split by hand or a directory listed in a variable no rule knows.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: features_dir is documented as never joined, and two callers join it (phase 2)

linked_out gives id and path; the move asks Layout.emitted.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: fold has no guard against being used for pending rows outside repo (phase 2)

fold refuses (FoldError) when pending rows are asked for and the checkout keeps its artifacts off the product branches.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: A linked-out feature is dropped silently where a guard relied on seeing it, and change/read leaks a raw SettingsError (phase 2)

fr apply judges the path as given and where it leads; located() gives FragmentProblemError again. A test for each.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: New Layout members and module functions have no direct test, and no test holds two layouts to one contract (phase 2)

tests/unit/test_layout_contract.py runs every member over every layout in LAYOUTS without naming a directory, and fails when a member of the protocol is not covered; phase 3 adds its layout there.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=refuted resolves=p2-r9 -->
### p2-r9-resolved · finding [refuted] · resolves p2-r9: TodayTree and the view split names with partition and assume one id segment (phase 2)

No defect at this commit: names in a ref's tree are reached only through tree_of, the single place that selects a tree, and journal entry p2-hand-over-for-phases-4-and-5 gives this exact work to phase 4, where the second tree is written.

<!-- fr:journal kind=finding scope=plan id=links-in-the-fr-branch-are-followed-resolved created=2026-12-13T17:25:45+00:00 phase=2 state=open resolves=links-in-the-fr-branch-are-followed out_of_scope=true -->
### links-in-the-fr-branch-are-followed-resolved · finding [out-of-scope] · resolves links-in-the-fr-branch-are-followed: A symlink committed on the placement branch is followed (phase 2)

The same code is on origin/main; this change did not cause it and the layout does not decide it.

<!-- fr:journal kind=decision scope=plan id=p3-d1 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d1 · decision · CleanLayout lives in clean_layout.py (with clean_names.py and clean_index.py), re-exported from layout.py (phase 3)

The plan names artifacts/layout.py. Putting 1,000 lines beside TodayLayout would cross the module budget and make an import cycle (the clean modules import layout's Home, Want, FEATURE_FILE). layout.py now answers `CleanLayout` and `clean_over` lazily through __getattr__, and the three modules are in _LAYOUT_HOMES of the paths tripwire with the reason. Nothing selects the clean layout; only tests build one.

<!-- fr:journal kind=decision scope=plan id=p3-d2 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d2 · decision · Names never contain `--`; the fork name is `<owner>-<name>` of the R2 name (phase 3)

`--` separates a feature id from a plan or run, so a name keeps single dashes (runs of unsafe characters and dashes collapse to one). The plan's example `alice-fix-x` is the fork `alice` with a branch whose R2 name is `fix-x`. A name taken (index, disk or any old id) gets `-2`.

<!-- fr:journal kind=decision scope=plan id=p3-d3 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d3 · decision · feature_of_branch is the unmerged feature else the newest; feature_for_branch allocates a new directory when only merged ones exist (phase 3)

Mirrors today's pair. The month of a new feature is the month it is first written in (month callable of the layout). A feature.yaml that does not parse leaves the feature listed with no branch, base or heads; its problems are in layout.problems() and no writer writes over it.

<!-- fr:journal kind=decision scope=plan id=p3-d4 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d4 · decision · What the clean layout refuses (phase 3)

One rule, `clean_layout.unlinked(top, path)`: a path must lie below the layout's root by its text (an absolute path, a NUL, an empty, `.`, `..` or `.git` component is refused first) and no component below the root may be a link, dangling or not, inside the same feature or out of it, `features`, a month, a feature, a kind folder, a file, or `epics`/`repo` pointing at `.git`. The root itself and what lies above it may be reached through links. It guards path, path_in, record_dir, after_merge, emitted, held, the bookkeeping reads and writes (feature.yaml and after-merge/merged.yaml; a write whose target is a link is refused). The index uses the same rule: a linked features directory lists nothing and is named, a link where feature.yaml belongs is a problem, a linked month or feature is in linked_out, and repo/formerly.yaml is read by the same helper; a file that cannot be read or is not UTF-8 is a problem naming the file, never an exception. emitted refuses a cursor path in another feature when a feature is given. Formerly.paths are judged by unsafe_path when parsed. A layout is a snapshot, but its own bookkeeping writes drop what it read.

<!-- fr:journal kind=decision scope=plan id=p3-d5 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d5 · decision · An id two features hold is refused naming both, including a live id another feature held before (phase 3)

R9. `_resolve` and `_owner` raise AmbiguousIdError when an old id in one feature's formerly equals the id of a different live feature (features, spec, plans, runs, debug); the feature that holds both is no clash. `Index.problems()` reports the same collision under the holder, so fr validate artifacts can name it later. owner_of_row fails closed (RowUnknownError naming the feature and its problem) while any other feature's feature.yaml is missing or invalid; no other answer does.

<!-- fr:journal kind=decision scope=plan id=p3-d6 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-d6 · decision · Contract test generalised, not weakened (phase 3)

test_layout_contract.py runs every assertion over TodayLayout and CleanLayout. What differs is data in an Impl record (how a layout is built, the names a feature's artifacts take, what is recorded after a merge, what a test writes and holds); TODAY_NAMED and today's expectations are unchanged. The `shown` check reads layout.name_of(layout.emitted('', feature=own)) instead of the branch slug. Two other changes: an ids-equal-slug assumption became per-layout names, and archived kinds (run-archived) are only in today's list because the clean layout keeps no archive.

<!-- fr:journal kind=decision scope=plan id=p3-d7 created=2026-12-13T18:12:07+00:00 phase=4 -->
### p3-d7 · decision · Hand-over: the clean layout's tree half and commit-file readers are not built (phase 4)

The tree test of the contract (tree_of) is skipped for the clean layout (has_tree=False) and CleanLayout.files, recorded, holders and every raise NotImplementedError naming phase 4: they need the clean tree and the placement readers turned over, which is phase 4's. read_git already gives the features, branches and every old id from one ls-tree and one cat-file; frozen_commits works through merged.frozen_commits and RefHistory with top `features/<month>`, entry `<name>`, and is checked against git's own `git log -1 --before` on a converted branch of 600 features (a merge commit whose first parent is the old tip) with a process count that does not grow with the features.

<!-- fr:journal kind=discovery scope=plan id=p3-f1 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-f1 · discovery · A cached layout goes stale after a write through its own bookkeeping (phase 3)

The phase 2 contract test reads features() after add_head. Resolving an id now reads the index (for R9's live-id check), so a layout cached it before the write. CleanBookkeeping takes a `changed` callback and the layout forgets its index and features after its own write.

<!-- fr:journal kind=discovery scope=plan id=p3-f2 created=2026-12-13T18:12:07+00:00 phase=3 -->
### p3-f2 · discovery · merged.frozen_commits answers per feature, not by raising, when the branch ref is gone (phase 3)

A missing ref gives (None, why) for every feature, not ViewUnreachable; the test pins that. Only a history git cannot run raises.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-13T18:12:07+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

feature_kind.py, its registry entry and validator were written once and small; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-13T18:12:07+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

names, index and layout were split into clean_names, clean_index and clean_layout while writing (the 99030c8b8 and 7dfc03a40 commits reworked the link rule into one `unlinked`); nothing left to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-13T18:12:07+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

the git index reuses merged.frozen_commits and RefHistory unchanged; no second history reader exists, so there was nothing to clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · A hostile feature.yaml raises a raw exception that breaks the whole index, and no read has a size cap (phase 3)

Deep nesting raises RecursionError out of problems_of; index, read_git, bookkeeping and validation all stop.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · An invalid feature.yaml reads as `no feature for this branch`, and a second directory is made (phase 3)

feature_of_branch gives None and feature_for_branch gives `-2`.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · held() follows links that path() refuses (phase 3)

spec.md, a plan journal, the evidence directory and the epics.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · repo/formerly.yaml is parsed and never used, and emitted() places an unknown old path in the own feature (phase 3)

A phantom path for docs/…/evidence/a.txt.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · A new feature's name ignores converted run ids, case and length (phase 3)

A later feature can take the id of a converted run, differ from another by case alone, or be 300 characters long.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · Digits of the branch's own name are read as a clash number (phase 3)

feat/release-3 merged twice gives the older feature.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · Run and debug names are not validated (phase 3)

run-² raises ValueError, run-0002 and run-1 are accepted, a slash makes two artifacts share a path.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · A checkout and its commit give different indexes (phase 3)

A submodule, a linked invalid month; also a directory of links only.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · claim cannot write the fork, so a fork's feature is never found again (phase 3)

The only writer drops what the lookup needs.

<!-- fr:journal kind=finding scope=plan id=p3-r10 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r10 · finding [open] (reviewer: in scope) · One path with a .git component blinds every reader, and the index cache is unbounded (phase 3)

read_git refuses the whole commit.

<!-- fr:journal kind=finding scope=plan id=p3-r11 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=in -->
### p3-r11 · finding [open] (reviewer: in scope) · An old id nobody held resolves to a directory that does not exist (phase 3)

2026-11-05-never-design gives features/2026-11/05-never-design/.

<!-- fr:journal kind=finding scope=plan id=p3-r12 created=2026-12-13T18:26:56+00:00 phase=3 state=open review_scope=out -->
### p3-r12 · finding [open] (reviewer: out of scope) · owner_of_row refuses every row while another feature.yaml is invalid (phase 3)

Documented as p3-d5; phase 4 may want a lenient read of `spec:`.

<!-- fr:journal kind=review scope=plan id=review-phase-3 created=2026-12-13T18:26:56+00:00 phase=3 -->
### review-phase-3 · review · Review of phase 3: 12 findings, 11 in scope (phase 3)

Raised p3-r1 to p3-r12. p3-r1 to p3-r11 fixed with tests (tests/unit/test_clean_layout_hostile.py), p3-r12 refuted. The reviewer suggested two lenses that this repository does not have (untrusted input, id grammar); the security lens already in the set covers the first, and p3-r5 to p3-r11 were the second.

<!-- fr:journal kind=discovery scope=plan id=p3-review-hand-over created=2026-12-13T18:26:56+00:00 phase=3 -->
### p3-review-hand-over · discovery · What the phase 3 review changed for phases 4 and 5 (phase 3)

Lookups of the clean layout now refuse where they used to answer: feature_of_branch and feature_for_branch raise SettingsError when an invalid feature.yaml may be the branch's, and held() raises on a link. Callers turned over in phase 4 must let that reach the operator, never read it as none. fork is on CleanLayout's lookups and CleanBookkeeping.claim only: the Layout and Bookkeeping protocols and TodayLayout do not have it, and the change fragment and release readers (phase 5) need it. Any other layout read of a commit still goes through view._refuse_unsafe, which refuses a whole read for one bad path; read_git no longer does.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: A hostile feature.yaml raises a raw exception that breaks the whole index, and no read has a size cap (phase 3)

One loader turns whatever YAML raises into a problem of that file (a bad date or tag raised too), and a file over 256 KiB (repo/formerly.yaml: 1 MiB) is refused before it is read, on disk and from a commit.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: An invalid feature.yaml reads as `no feature for this branch`, and a second directory is made (phase 3)

The index keeps the branch an invalid file names. A lookup of that branch, or of one whose name the directory has when no branch can be read, is refused naming the file; a valid unmerged feature still answers, and an invalid merged one stops no new work.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: held() follows links that path() refuses (phase 3)

Every listed file and folder passes the same rule as path(): a link is refused by name, not skipped, because a skipped journal reads as one with no findings.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: repo/formerly.yaml is parsed and never used, and emitted() places an unknown old path in the own feature (phase 3)

emitted reads it (a path both a feature and the repository held is refused), and a path that starts with no name a feature's directory holds is refused, naming a broken repo/formerly.yaml.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: A new feature's name ignores converted run ids, case and length (phase 3)

Index.unavailable lists every id that is taken, compared without case, with what the month's directory holds; a name is cut at 100 characters.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: Digits of the branch's own name are read as a clash number (phase 3)

The number counts only after the name the branch gives; a name a conversion gave is the oldest.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: Run and debug names are not validated (phase 3)

A run number is canonical ASCII from 2, and a run, debug or epic name is one segment.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: A checkout and its commit give different indexes (phase 3)

Both now agree, held by one test over all of these and a linked features or repo directory.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: claim cannot write the fork, so a fork's feature is never found again (phase 3)

CleanBookkeeping.claim takes fork and refuses a claim by another owner.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r10 -->
### p3-r10-resolved · finding [fixed] · resolves p3-r10: One path with a .git component blinds every reader, and the index cache is unbounded (phase 3)

The path is a problem of the feature that holds it and its files answer nothing; the last 8 commits are kept.

<!-- fr:journal kind=finding scope=plan id=p3-r11-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=fixed resolves=p3-r11 -->
### p3-r11-resolved · finding [fixed] · resolves p3-r11: An old id nobody held resolves to a directory that does not exist (phase 3)

An id that starts with a whole date is refused unless a feature has it, had it or was just given it; -design is dropped when the bare id is a feature.

<!-- fr:journal kind=finding scope=plan id=p3-r12-resolved created=2026-12-13T18:26:56+00:00 phase=3 state=refuted resolves=p3-r12 -->
### p3-r12-resolved · finding [refuted] · resolves p3-r12: owner_of_row refuses every row while another feature.yaml is invalid (phase 3)

Deliberate (p3-d5, R24): the broken file may be the one that says it delivered this spec, so the owner is not known until it is repaired. The refusal names the file.

<!-- fr:journal kind=decision scope=plan id=p4-d1 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d1 · decision · Readers and writers have separate entry points: layout_for(read_only=True) is the clean layout, layout_for and layout_as_written stay on the old form (phase 4)

The plan's "TodayLayout serves `repo` only" cannot hold while writers write the old form, so the split is an explicit argument. `layout_for(root, read_only=True)` under quiet and stealth gives a `CleanLayout` over the built commit (`fr.placement.unconverted.reader_layout`). `layout_for(root)` (writers) and `layout_as_written(root)` (a reader that must see the old form, read-only) keep today's layout; `layout_as_written` is the one name to search for. Turned over in this phase: the acceptance fold (check, status, effective, report) and the debt report, the two readers R20 names by their result. A command that writes rows (`set-status`, `amend`, `add`, the record engine, deliver's `local` stamps) judges its write by the fold in the form it writes, `fold.effective_as_written`: the names and paths it prints and edits are then those on disk. See p4-d1-hand-over for the rest.

<!-- fr:journal kind=discovery scope=plan id=p4-d1-hand-over created=2026-12-14T00:45:16+00:00 phase=5 -->
### p4-d1-hand-over · discovery · Hand-over: what still reads the old form, and what to delete (phase 5)

Still on the old form through `layout_as_written` or `ArtifactView`, because what they read is written in the same command by a writer that is still on it: closeout (plan sweep default), usage/features, gatebackfill, triage/gitseam and triage/ledger, run/adopt, run/cursors, placement/ledger, `fr spec show` (spec_locate), acceptance/check `_in_view` and its workflow-coverage warnings, acceptance_cmd's fragment lookups, logical's defaults, epic/{speclink,status} and the epic journal scope, change/read, artifacts/validate, `read_journals`' default, triage/wave_driver_archive, `fold_outside_with`, `effective_as_written` and its four callers. `grep -rn layout_as_written packages/fr/src` lists them; when writers write the clean layout, the function and these calls go, and `layout_for` needs no `read_only` split of form.
Tests that pin the old owner machinery (`_moved_owner`, `_synthetic`, `moved_cursors`) now ask for the old layout explicitly, through `_fold_as_written` in test_placement_merged.py (used by test_ledger_gate_claims.py), `_as_written` in test_fold_git_calls.py and one monkeypatch of `fold._quiet_root`: delete them with that machinery. The clean rule for each is in test_placement_join.py and test_unconverted_read.py.
On a detached checkout the clean layout has no own feature, so `held(kind)` without `feature=` refuses there.

<!-- fr:journal kind=decision scope=plan id=p4-d2 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d2 · decision · A reader sees unpushed and uncommitted files; history questions use the pushed branch only (phase 4)

The files read are those of the checkout as it stands: unpushed commits of the `fr` worktree, and files not committed yet, which become a commit no ref names (written through a temporary index, so neither the real index nor the checkout is touched). Where a merged feature froze, and what was recorded after, is judged from the pushed branch, as before. Cost: one build (about 2 s on this repo) for each changed state of the checkout. Tested in test_unconverted_read.py.

<!-- fr:journal kind=decision scope=plan id=p4-d3 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d3 · decision · What the conversion refuses, by the file's name (phase 4)

One bad file anywhere on an unconverted branch stops the acceptance fold and the debt report for everybody until it is fixed there, where the old reader skipped it with a notice. That is the plan's "a failed build is a refusal that names the file, never an empty tree"; after the conversion a bad file is again only its own feature's problem.
Refused with the file named, and nothing read: a file no rule covers (all of them are named); a link, a gitlink or an odd mode (100755 is kept); a name with a backslash or a control character (the real branch holds none); an id outside ASCII or otherwise not one id segment; YAML that does not parse, is over the size cap, holds an alias or nests too deep, in a cursor, plan meta, fragment, closed.yaml or merge record. An empty or wrongly typed value names nothing. Lines of BASE and HEADS that are no full sha are dropped, as the old reader ignored them. Nothing parsed is copied into what is written: fr's own files are built as closed-world models and validated, and each written feature.yaml and formerly.yaml is read back in a test.

<!-- fr:journal kind=decision scope=plan id=p4-d4 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d4 · decision · How old directories join into features where section D leaves room (phase 4)

A run with no spec never shares a feature with one that has a spec. The directory of a real branch with no run is that branch's own feature; of several specs in it, the branch's is the one its rows or plan are for, else the first. What nothing in such a directory joins (another spec, or rows of a spec nobody has, such as a mistyped origin) is a feature of its own by rule 6, with the directory's branch, base and heads like any other part, and named for its title. `Layout.own_parts` names all the parts of the checkout's branch, so a branch that works on two specs still reads the rows of both. Rows recorded after a merge for a spec that no feature has are still an error (rule 8). A file left over in a `moved/` directory is an error, and so are two spec journals of one spec. A second copy of a spec stays with its own branch. What a file names (a cursor's `emitted`, a plan's spec) is read from its frozen version when it changed after the merge, because section D puts that version in its place. Epics' closed.yaml is split into one file per epic. The month of a journal with no date in its name comes from its first entry.

<!-- fr:journal kind=decision scope=plan id=p4-d5 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d5 · decision · Rows first written after their feature merged are not merged; legacy rows stand at their directory's recorded merge (phase 4)

An acceptance fragment first written after its feature merged keeps its own date and is not part of the merged state. Legacy rows (`repo/legacy-acceptance.yaml`) count as of the merge recorded for the old directory that held them; with no such record they are owed (p4-d9). This repo's legacy rows have a record. A legacy row is no feature's in the clean layout, so a gated walk recorded for one after the merge waits for a label that cannot be told (R24) and stays owed, with a notice. A feature whose merge commit is not in the clone yet is remembered in the cache entry (`needs`), and the conversion is built again once it arrives.

<!-- fr:journal kind=decision scope=plan id=p4-d6 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d6 · decision · Determinism and the cache (phase 4)

Author, committer, dates and zone are fixed; objects are written as one pack fr makes itself, through `git index-pack`; the default branch's name is an input and part of the cache key. An entry under `~/.cache/fr/converted/` is trusted only while the store holds every object of the commit, its first parent is the tip asked about and no merge it lacked has arrived. 64 entries are kept; a cache that cannot be written costs the next reader a build. No ref names the built commit, so `git gc` may drop it, and it is then built again. The commit messages take no commit template of the repository (`test_git_policy_templates.py` names the exemption): a setting would change the ids.

<!-- fr:journal kind=discovery scope=plan id=p4-timing created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-timing · discovery · The build on a clone of this repo's fr branch takes about 2 seconds (limit 30) (phase 4)

Measured on a local clone of `fr` at 6df018c28 with the product's history at a6110eb64, on the operator's host at load 17 to 40: the build alone 1.9 to 2.2 s, 431 features, no file uncovered, no merge missing. A whole reader layout (build and copy) 2.3 to 2.9 s, again in the same process about 0.6 s. Three runs in three processes gave the same commit id.
Old and new code over that clone give the same 1,007 acceptance rows, order, contested, retired, revisions and notices, the same `acceptance check` and `status` output but for the one line, the same 51 owed items and the same 14 archivable plans. The fold took 2.2 to 2.9 s (7.3 to 9.8 s before), the debt report 10.9 to 15.0 s (15.6 to 19.8 s before).

<!-- fr:journal kind=discovery scope=plan id=p4-debt-names created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-debt-names · discovery · The debt report names a moved plan by its run's real branch (phase 4)

The only difference in `fr debt --offline` on the real data: an archivable plan's command, merge date and age now come from the branch its run had (`feat/...`) and not from `moved/...`, which follows from section D. Plans and journals keep their former names in the report until the branch itself is converted.

<!-- fr:journal kind=finding scope=plan id=p4-registry-tests created=2026-12-14T00:45:16+00:00 phase=4 state=fixed review_scope=in -->
### p4-registry-tests · finding [fixed] (reviewer: in scope) · test_artifact_registry.py did not know the `feature` kind phase 3 registered (phase 4)

Three tests failed since phase 3's kind was added, and not from this phase. The kind is now in the table of kinds that live only on the placement branch.

<!-- fr:journal kind=decision scope=plan id=p4-d7 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d7 · decision · Which gate holds a row is judged from what each feature said when it merged; what cannot be read is unknown, never none (phase 4)

`placement/as_merged.py` gives the names a spec had, who delivered it and the runs that emitted it, all read at each feature's own frozen commit in one batch. A gate is unknown (`RowUnknownError`) when a name or a `spec` key changed after the merge, when two features claim one name, when a feature.yaml or a run cannot be read (also one that emitted something that is no path), or when a deliverer is not merged. Every merged cursor is parsed once (200 of them on the real copy, about 1 s), so nothing is skipped by a text search first. A run in flight that emitted the spec makes the gate unknown only when no merged run of that spec is known. A spec with no run anywhere is held by no default, as in today's layout.
Two answers differ from today's layout on made-up branches, both stricter or by section D rule 3: a run that merged after the moved feature that holds its spec owns the row, and a directory copied in later makes the owner unknown.

<!-- fr:journal kind=decision scope=plan id=p4-d8 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d8 · decision · acceptance_merged is the value of the file's first version in the whole history (phase 4)

`placement/rows_stand.py` reads `formerly.acceptance_merged`, and `acceptance_merged` of repo/formerly.yaml, from the first version of the file in the branch's history, also where a merge would hide it from `git log`. A later change is a notice and is not followed. It stays true after phase 7's move as long as the move writes the value in the commit that creates the file, and for a file made by hand (its first version has none, so one added later is not followed). The value is checked against `formerly.merge_records` when every joined directory left a record. The whole history is needed, so `refhistory.whole` refuses a shallow clone for every history read, by name and with the fix (`FoldHistoryError` in the fold). Every workflow of this repo that reads `fr` already checks out with `fetch-depth: 0`, and fr's own fetches are not shallow; nothing had to be corrected.
Limit: whoever pushes a NEW feature file with such a value, or rewrites the branch's history, is believed, as one who adds a label by hand is.

<!-- fr:journal kind=decision scope=plan id=p4-d9 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d9 · decision · Rows whose merge cannot be told stay in the fold as contested, and no in-place edit of them passes (phase 4)

`contested` is the state that fits: it is debt whatever the status says, every debt reader knows it, and it needs no new status. The cases: two first versions that differ, a first version that is not valid, a merge the merge records contradict, a merge this clone does not hold, a joined directory whose heads merged with no record of it, a feature.yaml that is not valid when no merge is known, and legacy rows whose repo/formerly.yaml names no merge. The rows are read as they stood at the earliest merge known (the feature's own or a candidate's), else as the last version of the fragment has them; every other row that any version of it ever had is added (p4-d10), and rows of other features that it amends are contested too. A row that another feature defines as well stays the other's, so one such feature breaks no read. A notice names the feature, the reason and the rows; a contested row of this kind is never shown as waiting for a label only. `own_merged_fragments`, and so `merged_row_ids` and `outside_merged_row_edits`, raise for the branch's own feature. The lists of what a gate still owes judge a row by its status, for a contested row of this kind as for any other; `fr debt`, `fr acceptance status` and the digest are what show it.
Today's layout leaves the legacy rows out of the fold when their directory has not merged; the reader now shows them as debt. On the real copy no feature is in this state and no row changes (163 have rows that merged apart from the run, all with a recorded merge this clone holds).

<!-- fr:journal kind=decision scope=plan id=p4-d10 created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-d10 · decision · The tip says where to look or adds a suspicion; it never takes a merged row, an owed state or a gate away (phase 4)

What now reads the history, each case first shown by a failing test: the legacy rows when their file is gone; the fragment of a feature whose merge cannot be told, every version of it; an amendment changed or taken out of a ledger after it was pushed, whose row is then contested (a change of its `base` alone is none, that is a rebase); and what says that a feature merged. For the last, every version of `base`, `heads` and the merge records must put the merge at one place, judged by the same rules as at the tip; two places, or a merge that an earlier version knew and the tip does not, make the feature's rows owed at the earliest of them. This found a case nobody had named: deleting or changing `after-merge/merged.yaml` of a squash-merged feature took all its rows out of the fold. fr only adds heads and records, so a normal history agrees with itself.
Four gaps a review found in that rule, each closed with a failing test first. (1) A live head of a branch name used again may not put the merge later: rows are owed when the feature's merge is later than any place a version or a record names, also when git found it. (2) `branch` and `fork` are compared too, since they choose the live refs and the pull request whose labels count: unset then set is normal, any other difference makes the rows owed, and no label is read for such a feature. (3) The quick reader of old versions is gone, because YAML ends a line at \r, NEL, LS and PS and it did not; every distinct version is parsed whole, at 0.5 ms each (431 files in 0.21 s; only a feature with several versions is read, so a year of pushes costs about half a second). (4) `base` is compared like `branch`, so a merge known by a live head alone is not hidden by a later base.
`formerly.merge_records` has one new optional key, `merged`: the merge the old directory's own record named. The check for a joined directory that merged with no record reads it from the first version of `feature.yaml`, and reads `after-merge/merged.yaml` no more: a record added there later would have hidden the case. The `feature` kind is at version 1 and in no release, so no migration is owed. ENGINE is 3.
`tests/unit/test_tip_removes_nothing.py` holds the rule: over a made branch with each way a row can stand, and over the conversion of an old one, it deletes each of those files, makes it unreadable, and removes or changes each value in it that is no prose, one edit at a time, with live product branches (one that alone says its feature merged, one used again and merged later) and a forge where another feature's pull request has passed both gates. Nothing a single edit does is exempt. Not tried, and named there: an added ledger amendment, a whole directory deleted, two files changed together. Taking out any one of the mechanisms makes it fail (tried for seven).

<!-- fr:journal kind=discovery scope=plan id=p4-none-or-unknown created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-none-or-unknown · discovery · Every empty answer this phase added was judged: there is none, or cannot be told (phase 4)

Changed to a refusal or to visible debt: a shallow clone; a default branch whose history cannot be read (was "no feature is merged"); a merge or pushed branch that cannot be read in frozen_commits (was a notice); a file a tree names whose object is missing, in the conversion, in what was recorded after a merge and in `every` (was empty or skipped); a merge record that names a commit this clone lacks (was the run's own merge, taken silently); a joined directory that merged with no record; a run cursor that emitted a spec that is no path (was ignored); an unreadable first version of a feature.yaml; an old directory with no branch that became several features, for the checkout that owns it (was "no feature").
Kept as "there is none", on purpose: no pushed commit of a feature at or before its known merge (its rows came later, with a notice); a commit that deleted a file; a file that names nothing; a version of a fragment, a feature.yaml or a merged.yaml that was never valid, beside others that were; a cache entry that is not whole (it is built again); an id no feature has.

<!-- fr:journal kind=decision scope=plan id=p4-limit-pushers created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-limit-pushers · decision · Accepted limit: one who can push fr and rewrites both `heads` and `spec` of a feature, or deletes a whole directory, changes what is judged (phase 4)

Accepted by the coordinator. Since p4-d10 a rewrite of `heads`, `base` or the merge records alone is found, when an earlier version knew the merge. Today's layout has the same limit for ordinary rows, whose merge is judged by HEADS at the tip and whose directory takes its rows with it. For MOVED rows today's layout is stricter: `moved_cursors` reads from history which runs the move made, so a run whose directory was deleted later still makes the owner ambiguous (`test_a_run_hidden_after_the_move...`), while the conversion does not see it and the remaining run's pull request owns the row. Phase 5 deletes `moved_cursors`; nothing after it restores that.

<!-- fr:journal kind=discovery scope=plan id=p4-gates-compared created=2026-12-14T00:45:16+00:00 phase=4 -->
### p4-gates-compared · discovery · Which gate holds each row is the same under both layouts on the real copy (phase 4)

All 1,043 rows of merged features, judged with today's layout and with the reader's, with the gate remap of the configuration branch: 933 have no gate, 101 have one with a known owner (98 tester, 3 devops), 9 have one with an unknown owner (7 tester, 2 devops), none has an unknown gate. No row's gate, owner state or owner branch changed. No real row reaches the default of a run's shape, so that rule is proven by the tests alone, not by this comparison.

<!-- fr:journal kind=discovery scope=plan id=p4-hand-over-writers created=2026-12-14T00:45:16+00:00 phase=5 -->
### p4-hand-over-writers · discovery · Hand-over: what the writers must keep for the readers' judgements (phase 5)

`acceptance_merged` and `formerly.spec` are believed only as the first version of the file says, or as it stood at the merge: write them in the commit that creates the file, never later. A writer that makes `repo/legacy-acceptance.yaml` must write repo/formerly.yaml's `acceptance_merged` in the same commit or before, or every legacy row is contested. `Layout.rows_merged` returns a MergedView, whose features may carry `rows_untold`. When the writers turn over, `own_merged_fragments` begins to refuse in deliver and the record engine for a feature whose merge cannot be told; that is intended.

<!-- fr:journal kind=discovery scope=plan id=p4-hand-over-take-over created=2026-12-14T00:45:16+00:00 phase=5 -->
### p4-hand-over-take-over · discovery · Conflict to settle: `fr run adopt <spec> --take-over` (R7) changes `branch`, which the reader now takes for an edit (phase 5)

Every writer there is now was checked. `claim` writes `branch`, `fork` and `base` once and refuses another; `add_head` only adds; the conversion writes the file once; `fr isolation rename` refuses under quiet and stealth. The move (phase 7) writes the first version and need not change it. One planned writer does: the take-over of P5.T2 records a new branch over an abandoned one, and needs a new `base` too. As the reader is, the rows of such a feature are contested from then on, in every view. It is not worked around here. Two ways that keep the rule: the take-over moves the spec into a new feature directory, whose file starts with the new branch, or the file keeps the branches given up as a list that only grows and the reader compares with. The second needs a rule for who may add to it, since an added entry would excuse an edit.

<!-- fr:journal kind=discovery scope=plan id=p4-hand-over-move created=2026-12-14T00:45:16+00:00 phase=7 -->
### p4-hand-over-move · discovery · Hand-over: the move writes acceptance_merged in the commit that makes the file (phase 7)

See p4-d8. The same commit must give each entry of `formerly.merge_records` its `merged` (p4-d10): without it the rows of a joined feature are contested once that part's heads are on the default branch. A move that makes feature.yaml first and adds the value later leaves the rows at the run's own merge, with a notice. `spec` of a feature that has merged may not change either (p4-d7).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-14T00:45:16+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

join.py is new and was reshaped while its rules were written (one function per rule); nothing was left to clean after the last green run

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-14T00:45:16+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

convert.py reuses RefHistory, merged.frozen_commits and the bookkeeping's own checks; no second history reader and no duplicate was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-12-14T00:45:16+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

the duplicates found (two journal joins, checkout-shaped trees asked through layout_at) were folded into convert.joined_journal and layout_over while going green

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · An unpushed feature can take a merged feature's name in one conversion only, and that feature's merged rows vanish (phase 4)

The checkout and the pushed branch are converted apart and matched by new id, while a name depends on the whole tree. Reproduced: a new fix/b with a run takes 2026-12-b from the merged feat/b, whose rows are then gone.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · A fragment deleted from a merged old directory loses its merged rows in the conversion, though the frozen version is known (phase 4)

Reproduced: OLD {r1, r2}, NEW {}, nothing contested. With the legacy fragment deleted the whole read is refused.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · Any stray untracked file in the shared fr worktree makes the fold and the debt report refuse (phase 4)

Reproduced with .DS_Store, an editor's swap file and another session's .fr-tmp.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · With commit dates that go back, the converted tip holds an older version of a file (phase 4)

A version dated as the feature's first commit goes into that commit, past the guard against skewed clocks. Reproduced.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · Two ledger roots recording into one spec's journal or fragment make the whole branch unreadable and unconvertible (phase 4)

fr's own writes after a merge reach it when two branches delivered one spec. Reproduced.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · One feature.yaml in the clean form on an unconverted branch hides every old feature's rows and debt without a notice (phase 4)

Reproduced. The reverse, an older fr pushing after the conversion, is as silent.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · A directory whose files all go to repo/ keeps neither its old id nor its bookkeeping (phase 4)

moved__legacy is the one of 618 old ids on the real branch that resolves to nothing.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · Of two ledger fragments for the legacy rows the later overwrites the earlier one's amendments (phase 4)

Reproduced: a retired row comes back.

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · A file named `... blob` that was deleted and added again crashes the build with a traceback (phase 4)

cat-file's answer for a missing name is split on spaces and read as a blob.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · An equal duplicate of a repo/ file is dropped without keeping its old path (phase 4)

The same audit live and archived: the archived path resolves to nothing.

<!-- fr:journal kind=finding scope=plan id=p4-r11 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r11 · finding [open] (reviewer: in scope) · settings.yaml stays at the converted root against R1, with no recorded decision (phase 4)

R1 leaves four names there.

<!-- fr:journal kind=finding scope=plan id=p4-r12 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r12 · finding [open] (reviewer: in scope) · Two quadratic loops in convert.py (phase 4)

Every file is scanned for every directory, and `twice` is computed again for each late file.

<!-- fr:journal kind=finding scope=plan id=p4-r13 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r13 · finding [open] (reviewer: in scope) · Nothing ties ENGINE to what is built (phase 4)

A rule changed without raising it leaves stale cached conversions.

<!-- fr:journal kind=finding scope=plan id=p4-r14 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r14 · finding [open] (reviewer: in scope) · Ten section D, skew and cache rules have no test (phase 4)

Breaking each in a scratch copy leaves the phase's tests green.

<!-- fr:journal kind=finding scope=plan id=p4-r15 created=2026-12-14T03:37:01+00:00 phase=4 state=open review_scope=in -->
### p4-r15 · finding [open] (reviewer: in scope) · test_tip_removes_nothing.py takes about 4 minutes on 4 workers and is missing from .test_durations (phase 4)

pytest-split cannot balance it.

<!-- fr:journal kind=review scope=plan id=review-phase-4 created=2026-12-14T03:37:01+00:00 phase=4 -->
### review-phase-4 · review · Review of phase 4: 15 findings, all in scope (phase 4)

Raised p4-r1 to p4-r15, all fixed (42e2573eb..565d65294). The reviewer reproduced 11 with failing tests. It suggested a compatibility lens, for the time between the merge and the conversion; this repository has no such lens, and the reason the errors lens is in the set already names that time. While fixing, one more was found and fixed: what was recorded after a merge was read from git's simplified history, which passes over one side of a merge commit (test_no_merge_hides_what_was_recorded).

<!-- fr:journal kind=decision scope=plan id=take-over-and-the-reader created=2026-12-14T03:37:01+00:00 phase=5 -->
### take-over-and-the-reader · decision · A changed branch, fork or base is a take-over unless an earlier one merged (phase 5)

R7 lets a branch take over the feature of one that was given up, and P5.T2 writes it. The reader (rows_stand._moved) used to call every such change an edit. It now judges each version that says another branch, fork or base alone, by its base, heads, the merge records and where its branch is now. When one of those merged, the rows are contested; when none did, the tip counts. Two limits stay: a new branch that goes on from the abandoned branch's own commits lands the old heads with it, and its rows read contested, which is the safe side; and a squash merge that no record holds yet cannot be seen here, so a `branch` changed by hand to another merged branch could ask that one's pull request for the labels. The writer of P5.T2 clears the heads and base it takes over, and its refusal of a merged feature must ask the forge, so that no squash merge is taken over.

<!-- fr:journal kind=discovery scope=plan id=p4-review-hand-over created=2026-12-14T03:37:01+00:00 phase=5 -->
### p4-review-hand-over · discovery · What the phase 4 review changed for phases 5 to 7 (phase 5)

forms.forms_of is the one answer to which layout a tree is in: the writers of phase 5 (R21) and the convert command of phase 6 use it, and each says what it does for BOTH. join.covered(path) asks of a name alone whether a rule places it. FeatureFile versions matter now: the conversion writes one commit for each thing feature.yaml ever said, and rows_stand reads them all, so a writer never rewrites branch, fork or base but for a take-over. repo/formerly.yaml has features and merge_records.

<!-- fr:journal kind=discovery scope=plan id=ledger-evidence-has-no-place created=2026-12-14T03:37:01+00:00 phase=6 -->
### ledger-evidence-has-no-place · discovery · An evidence file in an old ledger refuses the whole conversion (phase 6)

ledger/<id>/docs/acceptance/evidence/<file> is covered by no rule, so a committed one is refused by name and every read with it. fr writes none there and the real branch has none (its 13 are in feature directories). Phase 6 decides: place it with the feature's evidence below after-merge/, if CleanLayout has a home for it, or keep the refusal and say in it what to do.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: An unpushed feature can take a merged feature's name in one conversion only, and that feature's merged rows vanish (phase 4)

The pushed tree is converted first and the checkout's conversion is given its names (placement/pins.py), matched by old directory and by what a feature is made of; the pins are in the cache key. test_unconverted_read.py, test_placement_pins.py.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: A fragment deleted from a merged old directory loses its merged rows in the conversion, though the frozen version is known (phase 4)

What a merge froze and the tip lacks comes back: fragments, specs, cursors, plan files and journals. Records, usage files and epics stay gone. The property of test_tip_removes_nothing.py now runs on the old branch too. 0 files come back on the real copy.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: Any stray untracked file in the shared fr worktree makes the fold and the debt report refuse (phase 4)

An untracked file no rule covers is left out and named in a notice, fr's own temp names are passed over in silence, and files that go while they are read are read again, up to five times. A committed one is still refused by name.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: With commit dates that go back, the converted tip holds an older version of a file (phase 4)

Only a file's first version goes into the first commit. A test with shuffled dates holds the converted tip to the old tip.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: Two ledger roots recording into one spec's journal or fragment make the whole branch unreadable and unconvertible (phase 4)

Journal parts follow each other in the order they were begun, and amendments are one list in the order they were recorded. Two files of any other kind must be equal, else they are refused by name.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: One feature.yaml in the clean form on an unconverted branch hides every old feature's rows and debt without a notice (phase 4)

placement/forms.py tells both layouts from the names. A pushed tree that holds both is refused and the directories are named; old-layout work that only the checkout holds over a clean branch is named and not read.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: A directory whose files all go to repo/ keeps neither its old id nor its bookkeeping (phase 4)

repo/formerly.yaml has features and merge_records, and such an id is refused as belonging to no feature. On the real copy 610 ids resolve, 7 are refused as ambiguous with every candidate named, and 1 belongs to no feature.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: Of two ledger fragments for the legacy rows the later overwrites the earlier one's amendments (phase 4)

The amendments of all of them are one list, in the order recorded.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: A file named `... blob` that was deleted and added again crashes the build with a traceback (phase 4)

The answer is taken only when its first field is a full id and it does not end in ` missing`.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: An equal duplicate of a repo/ file is dropped without keeping its old path (phase 4)

Every old path of equal copies is kept.

<!-- fr:journal kind=finding scope=plan id=p4-r11-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r11 -->
### p4-r11-resolved · finding [fixed] · resolves p4-r11: settings.yaml stays at the converted root against R1, with no recorded decision (phase 4)

It goes to repo/settings.yaml and its old path is kept.

<!-- fr:journal kind=finding scope=plan id=p4-r12-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r12 -->
### p4-r12-resolved · finding [fixed] · resolves p4-r12: Two quadratic loops in convert.py (phase 4)

Versions are grouped by directory once and the places are counted once. No test of its own; a build of the real copy takes 1.6 to 1.9 s.

<!-- fr:journal kind=finding scope=plan id=p4-r13-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r13 -->
### p4-r13-resolved · finding [fixed] · resolves p4-r13: Nothing ties ENGINE to what is built (phase 4)

ENGINE is 4, pinned with the fixture's commit id by test_the_engines_number_names_what_it_makes.

<!-- fr:journal kind=finding scope=plan id=p4-r14-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r14 -->
### p4-r14-resolved · finding [fixed] · resolves p4-r14: Ten section D, skew and cache rules have no test (phase 4)

Each has a test now. The executor broke the new code in 44 more places, and 6 for the property test; each that still applied fails a test.

<!-- fr:journal kind=finding scope=plan id=p4-r15-resolved created=2026-12-14T03:37:01+00:00 phase=4 state=fixed resolves=p4-r15 -->
### p4-r15-resolved · finding [fixed] · resolves p4-r15: test_tip_removes_nothing.py takes about 4 minutes on 4 workers and is missing from .test_durations (phase 4)

Many edits share one read: 170 s of summed call time with the old-branch property included, 980 s before. 470 entries were added to .test_durations and none changed; they are estimates from a loaded host, divided by the ratio that existing tests showed, until CI refreshes them.

<!-- fr:journal kind=decision scope=plan id=p5-command-classes created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-command-classes · decision · Each command is READS, EITHER, DRIVERS or PATHS in placement/modes.py (phase 5)

cli.py asks `fr.placement.modes` before a command runs. A command in none of the sets writes, so a new command is refused on an unconverted branch until somebody classifies it. tests/unit/test_unconverted_refusal.py pins the literal list of writers. A writer refuses BOTH and OLD, names the old directories and `fr placement convert`, exits 2 and changes nothing; on EMPTY it starts the clean layout. `fr isolation up` still works on an unconverted branch, since it writes no artifact. `fr ops`' records are the one exception: they go to the old plan journal through placement/old_layout.py.

<!-- fr:journal kind=decision scope=plan id=p5-own-feature created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-own-feature · decision · A checkout's own feature: the unmerged one of its branch, else the newest merged, else a free name (phase 5)

The merged one stays the branch's own until a command starts work again (`Layout.start`), so gates and close-out after the merge read what they recorded. What git alone can tell decides that merge; a squash merge nobody recorded leaves `fr run start` saying the branch already has a run. The feature is claimed explicitly by `run start`, `run adopt`, `plan create`, `journal add`, `change add`, `acceptance add` and `settings paths`, and every refusal comes before a directory is made. The default branch starts no feature. The claim is pushed at once; under quiet one that cannot be pushed stays in this clone with a notice, under stealth it is refused.

<!-- fr:journal kind=decision scope=plan id=p5-run-id-is-the-features created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-run-id-is-the-features · decision · Under quiet and stealth `fr run start --run-id` may only be the feature's next run id (phase 5)

`fr run start` takes no spec, so R6's refusal there is about `--run-id`: another branch's feature is refused and that branch named, and any id other than the next one of this branch's feature is refused with the right one named. A spec or plan of another feature is refused when a step emits it. `fr run adopt` is where a second branch asks for a spec, and where `--take-over` is.

<!-- fr:journal kind=decision scope=plan id=p5-take-over-as-run-2 created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-take-over-as-run-2 · decision · A take-over keeps the first branch's files and goes on as the next run (phase 5)

The writer records the new branch and fork, and resets base and heads. A run the first branch left stays as it is, so the adopted run is `<feature>--run-2`. The refusal asks the forge as well as git, and refuses when the forge cannot be asked.

<!-- fr:journal kind=decision scope=plan id=p5-same-name-gets-a-number created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-same-name-gets-a-number · decision · Two branches of one name no longer refuse each other: the second feature is `<name>-2` (phase 5)

Under the old layout `feat/a__b` and `feat__a/b` shared an id and fr refused (gh#1419). R2 numbers the second one instead.

<!-- fr:journal kind=decision scope=plan id=p5-after-merge-writes created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-after-merge-writes · decision · What a journal, a usage file or an acceptance amendment records after the merge goes to after-merge/ (phase 5)

The merge git knows decides. For `fr ops`' records an unreadable forge files the record in the main journal and says so on stderr, since losing a closure is worse than a file that changes after the merge. Usage is read from after-merge/usage/ first, then the run's own; a backfill writes to after-merge/usage/.

<!-- fr:journal kind=decision scope=plan id=p5-artifact-pin-is-strict created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-artifact-pin-is-strict · decision · Evidence the branch carried at the artifact pin counts for nothing, also across a rename or a conversion (phase 5)

A pin taken in the old layout, or before a plan's directory was renamed, still excludes what it held: entries are matched by plan id and op id, never by path.

<!-- fr:journal kind=decision scope=plan id=p5-old-form-of-the-move created=2026-12-14T10:57:39+00:00 phase=7 -->
### p5-old-form-of-the-move · decision · Until phase 7 the moves write and read the old form, through placement/old_layout.py (phase 7)

A move onto a branch in the clean layout is refused, so a tree never becomes both. One strict xfail in tests/unit/test_placement_product_push.py waits for phase 7.

<!-- fr:journal kind=decision scope=plan id=p5-decisions-name-a-plan-by-any-name created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-decisions-name-a-plan-by-any-name · decision · `phase-split-`, `tier-` and `skeleton-override-` decisions may use a plan's id, folder or former name (phase 5)

A skill writes `phase-split-widget-p2` for the folder, fr's own hints print the id, and a converted plan has its old slug. All three count (`fr.plan_review.journal.plan_names`).

<!-- fr:journal kind=decision scope=plan id=p5-migrate-makes-the-worktree created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-migrate-makes-the-worktree · decision · `fr migrate artifacts` makes the placement's worktree when there is none (phase 5)

Both for the preview and with `--yes`, except on a detached HEAD. Without it the old settings copy on `fr` was not found, and its move to `fr-config` silently did nothing.

<!-- fr:journal kind=decision scope=plan id=p5-epic-root-rename-is-gone created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-epic-root-rename-is-gone · decision · An epic root below the old docs/superpowers/ is the old layout, refused until it is converted (phase 5)

The epic-root step of the artifact-root rename is deleted with its test: `fr placement convert` reads that tree. `fr repair` and the root rename find nothing on a placement branch.

<!-- fr:journal kind=decision scope=plan id=p5-freeze-check created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-freeze-check · decision · `fr validate artifacts` names a file of a merged feature that differs from its merge, outside after-merge/ (phase 5)

It exempts a converted feature's acceptance.yaml whose rows came after the merge in one version, and it needs the full history outside `repo`, so a shallow clone is refused and not passed. On this repository's own branch it takes 2.7 s.

<!-- fr:journal kind=discovery scope=plan id=p5-silent-readers-found created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-silent-readers-found · discovery · Three readers still globbed the old directories and answered `nothing` without an error (phase 5)

The PR body's section of discharged issues, the usage report's classification of a command by path, and the refusal that named no journal file. The whole unit suite found them, not the tests of the changed files; all three are fixed. A reader that lists a directory should ask the layout (`held`, `journal_files`), because an old path that is not there reads as an empty answer.

<!-- fr:journal kind=discovery scope=plan id=p5-stealth-limits created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-stealth-limits · discovery · Under stealth only a workspace knows the tracking repository (phase 5)

The base clone and a detached checkout find no run, spec or plan of it (R11 holds from a workspace). Heads are recorded with the next run write, not at `fr push`. Both are as before this plan.

<!-- fr:journal kind=discovery scope=plan id=p5-never-started-spec-reads-as-merged created=2026-12-14T10:57:39+00:00 phase=6 -->
### p5-never-started-spec-reads-as-merged · discovery · A spec nobody started that the move to quiet carried converts to a merged feature (phase 6)

Example on the real branch: `2026-12-gates-and-queue`. It has no branch, but the move wrote a merge record for it (`moved: true`), so it has after-merge/merged.yaml, base and heads, and it reads as merged: `fr run adopt` refuses it. The spec's Design shape shows it as a spec with no branch yet (R7), and quiet-cutover R45 let `fr run adopt` start such a plan. The refusal is left as it is; whether the conversion should drop that record is the operator's to say.

<!-- fr:journal kind=discovery scope=plan id=p5-for-the-conversion created=2026-12-14T10:57:39+00:00 phase=6 -->
### p5-for-the-conversion · discovery · What phase 6's conversion must keep (phase 6)

`acceptance_merged` and `formerly.spec` belong in the first version of a file only. A writer that creates repo/legacy-acceptance.yaml writes repo/formerly.yaml's `acceptance_merged` in the same commit or before it. A renamed plan is found by `formerly.plans: {folder: old id}`; a folder used again makes the old id ambiguous, which is refused. A file below both artifact roots of one old feature is refused (JoinError). A crafted `branch`, `base` or `heads` makes feature.yaml invalid, with a notice that names it. A row of repo/legacy-acceptance.yaml belongs to no PR, so its walk stays owed (R24). old_layout.py is not frozen or pinned yet.

<!-- fr:journal kind=discovery scope=plan id=p5-left-for-the-move created=2026-12-14T10:57:39+00:00 phase=7 -->
### p5-left-for-the-move · discovery · Left for phase 7 (phase 7)

Four scenarios fail until the move writes the clean layout: placement-quiet, placement-stealth, cutover-rehearsal and placement-move-and-drift. The first two only use old ids (`--slug 2026-11-12-q`, `--run-id r-s`, `FR_SPECS_DIR`); the two whole runs of placement-stealth passed with the new ids in a scratch copy. The pages still describe the move's old form in 01-fr-goal.md (the move sections) and in the acceptance rule (`moved/<slug>`). `_synthetic`'s writers are in move.py.

<!-- fr:journal kind=discovery scope=plan id=p5-left-for-the-release-phase created=2026-12-14T10:57:39+00:00 phase=8 -->
### p5-left-for-the-release-phase · discovery · Left for phase 8 (phase 8)

The README text of the placement branch (`readme_layout_text`) and scripts/changes.py's `fragment_id` still describe the old layout. The skills still name `$FR_SPECS_DIR` and dated slugs; `fr settings paths --shell` now gives `FR_FEATURE`, `FR_FEATURE_DIR`, `FR_SPEC_FILE`, `FR_PLANS_DIR` and `FR_ARTIFACT_ROOT`. The session-start acceptance nag reads `FR_ACCEPTANCE_DIR`, which quiet and stealth no longer give, so it is silent there. AGENTS.md still says `ledger/<feature-id>/`.

<!-- fr:journal kind=decision scope=plan id=p5-one-commit-for-t1-to-t3 created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-one-commit-for-t1-to-t3 · decision · T1, T2 and T3 are one commit, and T4 another (phase 5)

The writers, the ownership rules and the readers by id share their files and their fixtures: a commit after T1 alone would hold writers of the clean layout beside readers that search the old one, with a red suite.

<!-- fr:journal kind=decision scope=plan id=p5-index-reads-changed-features-only created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-index-reads-changed-features-only · decision · The index of a checkout is read again only for the features whose files changed (phase 5)

Every layout takes a new snapshot of 430 features, and `fr status` took 81 of them: 19.9 s against 9.2 s before. An entry is now kept per process under its files' stat (inode, size, mtime, ctime), and not at all while a file is younger than two seconds.

<!-- fr:journal kind=discovery scope=plan id=p5-timings created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-timings · discovery · Timings on a throwaway clone of the real branch, 431 features, host load 13 to 18 (phase 5)

Code of main on the old branch, then this phase's on the converted one. Writers: `fr isolation up` 5.6 s and 3.6 s, `fr run start` 4.9 s and 5.9 s (it now claims the feature with a push), `fr plan create` 3.2 s and 3.0 s. Readers: `fr acceptance check` 49.5 s and 21.0 s, `fr acceptance status` 15.4 s and 8.7 s, `fr debt --offline` 20.0 s and 18.3 s, `fr status` 8.0 s and 12.0 s, `fr validate artifacts` about 7.5 s and 11 to 13 s (it now compares merged features with their merge). One run each, so read them as sizes.

<!-- fr:journal kind=discovery scope=plan id=p5-what-the-real-conversion-shows created=2026-12-14T10:57:39+00:00 phase=6 -->
### p5-what-the-real-conversion-shows · discovery · Seen when this repository's own branch is read converted (phase 6)

`fr debt` counts the same 104 items and the acceptance matrix is the same. `fr status` lists 62 owed artifacts and not 44: where a closed and an unclosed old feature are joined, the whole feature is open, so its spec, journal, run and debugging notes are all listed. A spec whose plan went to another feature (`2026-11-queue-gaps-1677`) is listed as `held live ... unresolved locally`: the owed check reads one feature at a time. The four old notes of docs/fr/debugging/ become debug journals with no stamp, so `fr validate artifacts` calls them stale at version 1 and fails without `--allow-migratable`, and `fr migrate artifacts` does not touch a merged feature. CI passes the flag.

<!-- fr:journal kind=decision scope=plan id=p5-stray-files created=2026-12-14T10:57:39+00:00 phase=5 -->
### p5-stray-files · decision · A file that is no file of a feature is read by nobody, and fr validate artifacts names it (phase 5)

A stray file in runs/<name>/ had the run's own role, so it replaced the cursor for readers of the pushed branch (found by a security review at 87a9a261f). Now role_of gives it no role, and file_role, for whoever lists a commit, gives none either to a file where a folder belongs. Nothing reported such a file before in a clean tree, except the freeze check in a merged feature and the conversion's "it has no place" refusal for an old one; so validation names each one, after-merge/late/ excepted, which a conversion writes. Two paths that still meet on one artifact are refused with both names, except a journal's two parts and a usage file priced again. tests/unit/test_stray_files.py holds it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-14T10:57:39+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

the clean-up was part of the work: the writers ask one layout, and the classes of commands moved to placement/modes.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t3 created=2026-12-14T10:57:39+00:00 phase=5 -->
### no-refactor-p5-t3 · discovery · no-refactor-because P5.T3 (phase 5)

the task is itself a deletion: run/held.py, ledger_read.py and the search and guess code are gone

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t4 created=2026-12-14T10:57:39+00:00 phase=5 -->
### no-refactor-p5-t4 · discovery · no-refactor-because P5.T4 (phase 5)

tests, scenarios and pages; no code of its own to clean

<!-- fr:journal kind=decision scope=plan id=p6-never-started-spec-has-no-branch created=2026-12-14T10:59:59+00:00 phase=6 -->
### p6-never-started-spec-has-no-branch · decision · A spec nobody started converts to a feature with no branch and no merge record (phase 6)

Supersedes the open point of p5-never-started-spec-reads-as-merged. The approved spec decides it: R7 (a spec with no run waits with no branch) and the Design shape, which draws gates-and-queue as 'a spec nobody started'. Asked for by the S3 cutover session; checked on origin/fr on 2026-12-14.
The test must be positive evidence, never 'no run' or 'moved: true' alone: 19 old directories have a spec, no run in them, moved: true and no closeout, and most were delivered. Never started means all of: no run anywhere in the joined feature, merged.yaml only from the move (moved: true, no closeout, no archived), a plan whose steps are all unticked, and no row past not-implemented. On the branch exactly two match: 2026-12-09-gates-and-queue (S4, #1952: 56 steps open, 14 rows not-implemented) and 2026-12-09-quiet-cleanup-and-default (S5, #1953: 19 steps open, 5 rows not-implemented). 2026-12-09-epics-off-repo (S2) has no run but closeout: true, so it stays merged; 2026-11-29-epics-architect and 2026-07-23-hermes-agent-compat have no run but ticked steps, so they stay merged too. 2026-06-11-bridge-dispatch-hardening and 2026-06-11-migration-drift-scanner have neither plan nor rows: cannot tell, so the conversion keeps their record and names them in its report.
R16 still holds, and is the trap here: what counts as merged must not change, so the 19 rows of the two specs must stay in the matrix and in the debt. Drop branch, base, heads and after-merge/merged.yaml, but keep formerly.acceptance_merged, which freezes the rows alone. R17's comparison must expect exactly this difference (these features no longer merged) and no other, with the rows compared as before.
Tests: one on the real branch naming the three specs of the request and the reported ones; fr run adopt of a converted never-started spec succeeds, records its branch, and its rows are still amended and not edited in place.

<!-- fr:journal kind=decision scope=plan id=p7-move-keeps-never-started-specs-open created=2026-12-14T11:00:04+00:00 phase=7 -->
### p7-move-keeps-never-started-specs-open · decision · The move writes a spec nobody started with no branch and no merge record (phase 7)

The same rule as p6-never-started-spec-has-no-branch, by the same function, for the repos that move later: no branch, base, heads or after-merge/merged.yaml; acceptance_merged keeps its merged rows merged; a spec it cannot classify keeps its record and is named in the move's report. A test: move a repo with one delivered, one never-started and one unclassifiable spec, then fr run adopt the never-started one.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · A name race is never renumbered when the local fr branch has unpushed commits (phase 5)

The name was picked from this checkout alone, which cannot be fast-forwarded while it is ahead. The offline fallback then kept the taken name, and every session's `fr push` was blocked by it.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · A refused `fr run adopt` leaves the feature claimed, and `--take-over --supersede` writes without `--yes` (phase 5)

The claim was pushed before adoption's own refusals ran.

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · After the merge `fr plan edit` and `fr change add` still write the frozen part (phase 5)

R5 says nothing else in the directory changes; `fr validate artifacts` failed afterwards on fr's own write.

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · `fr status` and `fr validate artifacts` read every feature again for each plan (phase 5)

The stamp of the own feature and the resolution of spec refs read the whole index each time, so the cost grew with plans times features.

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r5 · finding [open] (reviewer: in scope) · A claim that cannot be pushed is a traceback in `fr run adopt`, and a spec on the pushed branch is invisible while the local one is ahead (phase 5)

PushRefusedError was not caught, and the lookup read this checkout alone.

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r6 · finding [open] (reviewer: in scope) · A debug journal on a merged feature's branch is refused with a message that makes no sense (phase 5)

The journal has no place below after-merge/, and the refusal spoke of a kind.

<!-- fr:journal kind=finding scope=plan id=p5-r7 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r7 · finding [open] (reviewer: in scope) · `fr spec status --all` prints nothing outside a feature and heads every block `spec.md` (phase 5)

It listed the specs held in the checkout's own feature only.

<!-- fr:journal kind=finding scope=plan id=p5-r8 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=in -->
### p5-r8 · finding [open] (reviewer: in scope) · Three docstrings describe the layout before this phase (phase 5)

acceptance/fold.py, artifacts/clean_layout.py and artifacts/bookkeeping.py.

<!-- fr:journal kind=finding scope=plan id=p5-r9 created=2026-12-14T13:31:37+00:00 phase=5 state=open review_scope=out -->
### p5-r9 · finding [open] (reviewer: out of scope) · A refused `fr plan rework` leaves the folder it made (phase 5)

`append_spec_row` can refuse after the folder is written.

<!-- fr:journal kind=review scope=plan id=review-phase-5 created=2026-12-14T13:31:37+00:00 phase=5 -->
### review-phase-5 · review · Review of phase 5: 9 findings, 8 in scope and fixed, 1 out of scope (phase 5)

Raised p5-r1 to p5-r9 over 565d65294..624bd80b6; the fixes are 555d14bc4..39c1d8e38. The fixes exposed four more defects, fixed with them: `fr plan rework` never found its parent under stealth, `fr usage backfill` failed outside `repo`, a kept answer outlived this process's own write (made by the fix of p5-r4), and a stealth run resumed after its merge wrote the frozen part.

<!-- fr:journal kind=discovery scope=plan id=p5-guard-limits created=2026-12-14T13:31:37+00:00 phase=8 -->
### p5-guard-limits · discovery · What the guard of a merged feature does not see (phase 8)

frozen.refuse asks git and the merge records, never the forge, so a squash merge that nobody recorded is not refused; under stealth neither is a merge whose pushed head no step recorded. `fr validate artifacts` names the change once the merge is recorded. The writers of after-merge/ (the ledger, the close-out, `fr ops`) do not pass the guard. After the merge `fr run resolve` is refused too, so a run merged before its deliver step closed keeps an open cursor; close-out under quiet and stealth does not ask for that step. In the test over every command, the 24 of the group OTHER are only held to leave what merged as it was, and some stop before they would write.

<!-- fr:journal kind=discovery scope=plan id=p5-index-reads-left created=2026-12-14T13:31:37+00:00 phase=8 -->
### p5-index-reads-left · discovery · Writing commands and fr triage still read the index for each plan they parse (phase 8)

one_reading covers the read-only commands. The triage group is left out because its driver can run for days and has to see what changed. On 431 features, with the load the same: `fr status` 8.4 s before, 7.2 s after; `fr validate artifacts` 9.1 s before, 8.1 s after. The rest is not index reads and was not profiled.

<!-- fr:journal kind=discovery scope=plan id=p5-converted-branch-differences created=2026-12-14T13:31:37+00:00 phase=6 -->
### p5-converted-branch-differences · discovery · Three things to explain on the converted real branch before R17 can pass (phase 6)

`fr status` lists 62 owed items there against 44 before; 2026-11-queue-gaps-1677 shows as held live; four old debug notes are version 1 journals and fail `fr validate artifacts` without --allow-migratable. Phase 6 finds the cause of each: a difference the conversion made is fixed, and one that was there before is named in the report.

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: A name race is never renumbered when the local fr branch has unpushed commits (phase 5)

555d14bc4. A name is free only when this checkout and the fetched branch both have it free, a branch whose other clone started its feature takes up that directory, and a push replays when the fetched tip stands beside local commits. test_feature_start_race.py.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: A refused `fr run adopt` leaves the feature claimed, and `--take-over --supersede` writes without `--yes` (phase 5)

cbfc032fc. Every refusal comes before the claim, the claim is the last thing before the run is written, and a superseding take-over is a preview without `--yes`. A plain take-over leaves the first run and starts the feature's next one (R10). test_feature_ownership.py.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: After the merge `fr plan edit` and `fr change add` still write the frozen part (phase 5)

b1871bbdf and 39c1d8e38. placement/frozen.refuse is the one guard, asked where fr commits and before any effect where a cursor is loaded to be written, at `run start`, `change add` and `verification set`. test_merged_feature_writes.py goes through every writing command under quiet and stealth, and fails when a new command is not placed in it.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: `fr status` and `fr validate artifacts` read every feature again for each plan (phase 5)

ecf2798af and 37140c133. A command that only reads answers from one reading: 78 and 71 index passes became 1 on the 431 features. Kept answers end with a write of this process, a commit or a new directory. test_index_reads.py counts the passes.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r5 -->
### p5-r5-resolved · finding [fixed] · resolves p5-r5: A claim that cannot be pushed is a traceback in `fr run adopt`, and a spec on the pushed branch is invisible while the local one is ahead (phase 5)

cbfc032fc. Both are refusals that say what to do; a claim that lost names the new owner. test_a_claim_that_lost_names_the_owner, test_a_claim_that_cannot_be_pushed_is_refused, test_a_spec_that_another_host_pushed_is_named_while_this_clone_is_ahead.

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r6 -->
### p5-r6-resolved · finding [fixed] · resolves p5-r6: A debug journal on a merged feature's branch is refused with a message that makes no sense (phase 5)

b1871bbdf. It goes to the branch's next feature when the checkout holds the merge, else the refusal says that the feature has merged and where to write. test_merged_feature_writes.py.

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r7 -->
### p5-r7-resolved · finding [fixed] · resolves p5-r7: `fr spec status --all` prints nothing outside a feature and heads every block `spec.md` (phase 5)

ff9c4e3ff. It lists every spec of the branch, each headed by its id. test_spec_status_placements.py.

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=fixed resolves=p5-r8 -->
### p5-r8-resolved · finding [fixed] · resolves p5-r8: Three docstrings describe the layout before this phase (phase 5)

6f5ebaeaa and ecf2798af. The texts are right, and effective_as_written, which had become the same as effective, is deleted.

<!-- fr:journal kind=finding scope=plan id=p5-r9-resolved created=2026-12-14T13:31:37+00:00 phase=5 state=open resolves=p5-r9 out_of_scope=true -->
### p5-r9-resolved · finding [out-of-scope] · resolves p5-r9: A refused `fr plan rework` leaves the folder it made (phase 5)

The order is the same on main: the folder is written before append_spec_row can refuse. This change did not cause it.

<!-- fr:journal kind=decision scope=plan id=p6-oracle-928 created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-oracle-928 · decision · The oracle is the released fr 9.2.8, not 9.2.5 (phase 6)

9.2.8 is the last fr that writes the old layout. On the fixture it gives byte-identical answers to 9.2.5 and is about ten times faster, so the captured answers, the scenarios and the op rehearse-conversion use it.

<!-- fr:journal kind=decision scope=plan id=p6-modules created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-modules · decision · The conversion command is three modules (phase 6)

placement/convert_check.py compares a conversion with the old branch, placement/convert_run.py is the command, placement/straggler.py folds an older fr's late work in. old_layout.py is frozen and pinned by its sha; it shares git plumbing with the rest, never a rule.

<!-- fr:journal kind=decision scope=plan id=p6-never-started created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-never-started · decision · When a spec counts as never started (phase 6)

A feature that only the placement move's record says merged, whose spec and plans no run names, whose plan has steps and none of them done, and whose rows are all not-implemented, gets no branch and is not merged: 2026-12-gates-and-queue and 2026-12-quiet-cleanup-and-default on the real branch. A spec with no plan whose steps could say is named as one fr cannot tell about and keeps its merge record (2026-06-bridge-dispatch-hardening, 2026-06-migration-drift-scanner). Acceptance rows of all four stay merged.

<!-- fr:journal kind=decision scope=plan id=p6-ledger-evidence created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-ledger-evidence · decision · Evidence of a ledger root stops the conversion (phase 6)

A file recorded under ledger/ with no place of its own in the clean layout is refused. The message says to move it to features/<feature>/ and convert again; a test follows that and the conversion then completes. The real branch has none.

<!-- fr:journal kind=decision scope=plan id=p6-migratable-stale created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-migratable-stale · decision · Four debug notes become stale, migratable journals (phase 6)

plugin-cache-symlink-installpath, gc-ancestry-and-multitag-reap, install-uv-tool-flaky and spec-table-header-guard are version-1 journals that the released fr never validated, because it never read docs/fr/debugging. The spec makes them debug features, so fr validate artifacts now reads them: the strict command names these 4 as stale, and --allow-migratable, which CI passes, accepts them. This is not a new failure under R17. The op and the scenario pass --allow-migratable.

<!-- fr:journal kind=decision scope=plan id=p6-real-copy-from-refs created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-real-copy-from-refs · decision · The real-copy scenario is made of the checkout's own refs (phase 6)

It takes the newest first-parent commit of origin/fr in the old layout, and origin/main as of that commit's date, into a bare repository with no remote, so it needs no network to the forge for the branch and works after the real conversion too. Without origin/fr, origin/fr-config, origin/main or the tag v9.2.8 it fails and says what to fetch. It never skips.

<!-- fr:journal kind=decision scope=plan id=p6-row-placements created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-row-placements · decision · The scenarios run quiet; unit tests run both placements (phase 6)

Row fr-branch-convert says a quiet or stealth branch. The scenarios convert a quiet branch; tests/unit/test_placement_convert_refuses.py and tests/unit/test_straggler.py run the command under stealth too, so the row cites both.

<!-- fr:journal kind=discovery scope=plan id=p6-stealth-fold-guard created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-stealth-fold-guard · discovery · Under stealth the fold of late work was pushed without the privacy guard (phase 6)

convert_run._push asked nothing in its stealth branch. It now calls _refuse_visible before the compare-and-swap push, and the early call in convert stays. Tested through fold_in and refuse_writing for a more visible tracking repository and for an unreadable visibility (the remote tip does not move), and for the allowed case. Every later sender of that commit asks first: stealth.commit_and_push and stealth.push_pending call check_privacy, convert refuses, stealth.sync pushes nothing.

<!-- fr:journal kind=discovery scope=plan id=p6-fold-in created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-fold-in · discovery · How an older fr's late work is folded in (phase 6)

fold_in takes every session's old-form work at once, because the shared worktree has one HEAD, as one commit with one parent; the folded commits stay reachable only by the reflog. A fold of something already pushed is pushed at once. Uncommitted old-form files are refused. Readers and fr validate artifacts refuse a branch that is in both layouts.

<!-- fr:journal kind=discovery scope=plan id=p6-shared-worktree-name created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-shared-worktree-name · discovery · Two clones of one directory name share the fr worktree's path (phase 6)

On the real copy the command landed its push and then exited 2, because the shared worktree belonged to another clone. It now refuses first, and a push that landed is always reported as landed. Readers do not check that ownership: a reader in one clone can read the fr worktree of another clone of the same name. That was so before this plan and is not fixed here.

<!-- fr:journal kind=discovery scope=plan id=p6-conversion-defects created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-conversion-defects · discovery · Conversion defects the checks found, fixed (phase 6)

Four spec journals whose name is not their spec's; a feature git shows as merged with no merge record; stealth heads in runs/*.stealth.json; the check itself failed on gate-passes files.

<!-- fr:journal kind=discovery scope=plan id=p6-status-differs created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-status-differs · discovery · fr status owes 58 items after the conversion where the released fr says 44 (phase 6)

Rows, debt and gates are the same; the owed close-outs are counted per feature and a run is now in one feature with its plan. 14 more runs are owed for that. The two never-started specs and their journals are gone, and run-state-ci-cost is closed by its own record while its second plan stays owed. queue-gaps-1677 is owed because only one of its two joined halves was closed. Four debug notes from docs/fr/debugging and two joined debug journals are new. Two defects were fixed on the way: a spec whose plan is in another feature was called cross-repo, and a feature with no branch was told to run fr archive --all, which cannot run under quiet; it is now fr archive --branch <feature id>.

<!-- fr:journal kind=discovery scope=plan id=p6-plan-review-ids created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-plan-review-ids · discovery · Two readers of a plan missed the spec after the conversion (phase 6)

proportionality compared rows with the id in the plan's meta alone, so a row added after the conversion, which cites the new id, served no ask; it now asks spec_ref_of. And a plan read through the local conversion of an unconverted branch is in no git checkout, so fr plan self-review left out every check that needs the checkout; the parser now asks unconverted.product_of. Both have a test that failed first.

<!-- fr:journal kind=discovery scope=plan id=p6-unnameable-gate-owner created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-unnameable-gate-owner · discovery · One merged feature with no commit before its merge makes every gate owner unknown (phase 6)

In the clean layout the owner of a gate is read from the frozen files. A merged feature with no commit on fr before its merge makes that cannot be told, and the conversion then refuses and pushes nothing. The real branch has none; another repository's could.

<!-- fr:journal kind=discovery scope=plan id=p6-rename-detection created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-rename-detection · discovery · An older fr's replay can put an edit into another file (phase 6)

When two old files are identical, git's rename detection in the older fr's rebase may apply its edit to the clean file of the other one. fr cannot see that afterwards; a session's work is safest when it is pushed before the conversion.

<!-- fr:journal kind=discovery scope=plan id=p6-hold-any-age created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-hold-any-age · discovery · An open queue hold stops the conversion whatever its age (phase 6)

The release ignores a hold older than 24 hours; the conversion does not, because a landing that stopped half-way is under way for it.

<!-- fr:journal kind=discovery scope=plan id=p6-tripwire-users created=2026-12-14T17:10:15+00:00 phase=7 -->
### p6-tripwire-users · discovery · For phase 7: the old-layout tripwire still lists the move and the drift check (phase 7)

tests/unit/test_old_layout.py USERS lists who may import the old layout. Phase 7 rewrites placement/move.py and placement/drift.py and takes their entries out; spec_locate.py names a file on an unconverted branch, so phase 7 decides whether its entry stays. The scenarios placement-quiet, placement-stealth, cutover-rehearsal and placement-move-and-drift and one strict xfail in tests/unit/test_placement_product_push.py fail until then.

<!-- fr:journal kind=discovery scope=plan id=p6-real-copy-cost created=2026-12-14T17:10:15+00:00 phase=8 -->
### p6-real-copy-cost · discovery · For phase 8: the real-copy scenario is the longest test (phase 8)

It takes more than five minutes on this host alone and needs git tags and all branches, which the test shards have (fetch-depth 0). .test_durations has no figure for the four new scenarios; refresh it from a green CI run, and expect the CI time-budget watcher to name ci.yml if one shard exceeds 240 seconds.

<!-- fr:journal kind=discovery scope=plan id=p6-push-posture-and-template created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-push-posture-and-template · discovery · Two standing rules the new code had missed (phase 6)

The broad run found them: the push of convert_run._push had no posture in fr.git_policy.sites (it is exempt, like the other pushes of the placement branch), and the commit that folds an older fr's work in bypassed the repository's commit template. The conversion itself stays outside the template on purpose: the same tip gives the same commits on every machine.

<!-- fr:journal kind=decision scope=plan id=p6-search-rule-kept-frozen created=2026-12-14T17:10:15+00:00 phase=6 -->
### p6-search-rule-kept-frozen · decision · The frozen reader keeps the old search rule (phase 6)

tests/unit/test_run_found_anywhere.py (R24) refuses moved_cursors anywhere in fr. placement/old_layout.py keeps it, because the check compares with what the old rule said (R14), so that one file is exempt there and test_old_layout.py limits who may import it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-12-14T17:10:15+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

the old reader is a frozen copy, pinned by its sha: nothing in it may be tidied

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t2 created=2026-12-14T17:10:15+00:00 phase=6 -->
### no-refactor-p6-t2 · discovery · no-refactor-because P6.T2 (phase 6)

refactored while green: the check and the command were split into convert_check.py and convert_run.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t3 created=2026-12-14T17:10:15+00:00 phase=6 -->
### no-refactor-p6-t3 · discovery · no-refactor-because P6.T3 (phase 6)

straggler.py was written as a module of its own and nothing was left to clean after it passed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t4 created=2026-12-14T17:10:15+00:00 phase=6 -->
### no-refactor-p6-t4 · discovery · no-refactor-because P6.T4 (phase 6)

the four scenarios share _fr_branch.sh and _fr_branch_says.py from the start; nothing more to clean

<!-- fr:journal kind=finding scope=plan id=p6-r1 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r1 · finding [open] (reviewer: in scope) · The conversion asks for a queue hold, a landing or a close-out only before the build and the check (phase 6)

Minutes pass between that question and the push. What started meanwhile, without moving the branch yet, was converted over, which R18 refuses.

<!-- fr:journal kind=finding scope=plan id=p6-r2 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r2 · finding [open] (reviewer: in scope) · The fold moves the shared checkout away from a commit made while it was built (phase 6)

`git reset --keep` ran without asking whether HEAD was still the commit the fold was made of. A plain `git commit` made meanwhile was then on no branch, its file was gone from the disk and the fold said it succeeded. R21 says never lost.

<!-- fr:journal kind=finding scope=plan id=p6-r3 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r3 · finding [open] (reviewer: in scope) · The check only counts ambiguous old names, so a false `formerly` entry passes (phase 6)

A feature.yaml that claimed another feature's run, or an old directory it never came from, gave no problem. The old reference would have been refused as ambiguous afterwards, against R9.

<!-- fr:journal kind=finding scope=plan id=p6-r4 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r4 · finding [open] (reviewer: in scope) · Two gate readings that fail for different reasons compare as the same (phase 6)

A failure became the name of its exception type, and such a run still counted as compared.

<!-- fr:journal kind=finding scope=plan id=p6-r5 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r5 · finding [open] (reviewer: in scope) · The steps printed when both sides changed a file cannot be followed in that order (phase 6)

The clean file is not in a checkout that is still in the old layout, and every writing command of the clone stays refused meanwhile.

<!-- fr:journal kind=finding scope=plan id=p6-r6 created=2026-12-14T18:44:52+00:00 phase=6 state=open review_scope=in -->
### p6-r6 · finding [open] (reviewer: in scope) · The frozen reader of the old layout takes answers from live helpers that its pin does not cover (phase 6)

feature_id, bookkeeping_in, emitted_specs and _as_current were imported, against its docstring.

<!-- fr:journal kind=review scope=plan id=review-phase-6 created=2026-12-14T18:44:52+00:00 phase=6 -->
### review-phase-6 · review · Review of phase 6: 6 findings, all in scope and fixed (phase 6)

Raised p6-r1 to p6-r6 over 39c1d8e38..e3bc2a6c6; the fixes are ce34dbde9..81c8d4ab0. No critical finding. On a scratch clone of the real branch the reviewer's own run of the check found no problem. The fixes were not reviewed again by the reviewer; the orchestrator read them.

<!-- fr:journal kind=discovery scope=plan id=p6-terminal-safe-messages created=2026-12-14T18:44:52+00:00 phase=6 -->
### p6-terminal-safe-messages · discovery · What the conversion and the fold print goes through forms.plain (phase 6)

Names and texts of the branch are data: a name that is not printable is shown by its escapes and gets no command to copy. c4a6f9d41 and d2046b5ed; test_nothing_of_the_branch_changes_what_the_terminal_shows and test_a_name_that_is_not_printable_is_shown_as_one_and_gets_no_command.

<!-- fr:journal kind=discovery scope=plan id=p6-not-measured created=2026-12-14T18:44:52+00:00 phase=8 -->
### p6-not-measured · discovery · The cost this phase adds to an ordinary command is not measured (phase 8)

refuse_writing now calls fold_in, which fetches under the lock, so a writing command on an unconverted branch fetches before it is refused. Ordinary reading commands were not timed against 9.2.8 after phase 6. Measure both before the release phase closes. Most of the conversion's own time is the check: 232 s of it in the review, 136 s of that the gates.

<!-- fr:journal kind=finding scope=plan id=p6-r1-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r1 -->
### p6-r1-resolved · finding [fixed] · resolves p6-r1: The conversion asks for a queue hold, a landing or a close-out only before the build and the check (phase 6)

ce34dbde9. Asked again beside the unpushed work, under the lock, just before the push. The path that folds in old directories pushed beside the clean ones does not ask, and its docstring says why: every reader refuses a branch in both layouts, so a landing waits for the fold. test_what_starts_to_land_while_the_conversion_is_made_is_in_the_way, test_the_command_folds_a_pushed_old_directory_whatever_is_landing.

<!-- fr:journal kind=finding scope=plan id=p6-r2-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r2 -->
### p6-r2-resolved · finding [fixed] · resolves p6-r2: The fold moves the shared checkout away from a commit made while it was built (phase 6)

2ee882f5b and 81c8d4ab0. The move takes git's own index lock before it reads HEAD and moves HEAD only from the expected commit; when HEAD has moved the fold is made again, three times at most, then refused by name. 81c8d4ab0 fixes a defect of that fix: the clean-up also deleted an index.lock that another git command had taken after fr's had become the index. test_a_commit_made_there_while_the_fold_is_made_is_folded_too, test_commits_that_keep_coming_stop_the_fold_and_stay, test_a_commit_that_lands_as_the_checkout_moves_is_kept, test_the_lock_of_the_git_command_that_comes_next_is_left_alone.

<!-- fr:journal kind=finding scope=plan id=p6-r3-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r3 -->
### p6-r3-resolved · finding [fixed] · resolves p6-r3: The check only counts ambiguous old names, so a false `formerly` entry passes (phase 6)

63b8a36c9. A stage of its own proves every `formerly` claim from the old tree, and an ambiguous name is accepted only where at least two old directories held it. 1557 old names are proved on the real copy, none of them ambiguous. test_an_old_name_a_feature_never_had_is_refused, test_a_name_that_one_old_directory_had_is_not_ambiguous_afterwards.

<!-- fr:journal kind=finding scope=plan id=p6-r4-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r4 -->
### p6-r4-resolved · finding [fixed] · resolves p6-r4: Two gate readings that fail for different reasons compare as the same (phase 6)

63b8a36c9. The message is kept, with what must differ between the two sides made alike. Another message is a problem; the same failure on both sides gets a line of its own and does not count as compared. No gate fails on the real branch. test_two_gate_readings_that_fail_for_other_reasons_are_refused, test_the_same_failure_on_both_sides_is_told_and_is_no_comparison.

<!-- fr:journal kind=finding scope=plan id=p6-r5-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r5 -->
### p6-r5-resolved · finding [fixed] · resolves p6-r5: The steps printed when both sides changed a file cannot be followed in that order (phase 6)

7b86e9018, 343a26bda and d2046b5ed. The refusal prints numbered steps with their commands for both cases, and the tests run the printed commands. d2046b5ed keeps what the steps save below the repository's git directory instead of the shared temporary directory, and prints no command when a name of the branch is not printable. test_the_steps_for_a_file_both_sides_changed_work_in_the_order_printed, test_the_steps_for_an_old_file_pushed_again_work_where_the_clean_one_is_not, test_the_steps_keep_nothing_where_another_user_can_write.

<!-- fr:journal kind=finding scope=plan id=p6-r6-resolved created=2026-12-14T18:44:52+00:00 phase=6 state=fixed resolves=p6-r6 -->
### p6-r6-resolved · finding [fixed] · resolves p6-r6: The frozen reader of the old layout takes answers from live helpers that its pin does not cover (phase 6)

8711533aa. The deciding helpers are inlined and the pin is updated once. Git access, today's migrations and the writer of the old form stay live, and the docstring says so. The answers still equal those of fr 9.2.8. test_no_rule_of_today_decides_what_it_says.

<!-- fr:journal kind=decision scope=plan id=p7-moves-out-stay created=2026-12-14T18:55:21+00:00 phase=7 -->
### p7-moves-out-stay · decision · A move out of a clean branch keeps working (phase 7)

The orchestrator's decision, from the spec and the present behaviour; the operator may change it. Quiet to stealth is R22's --to stealth: both sides are clean, so a feature's directory goes over as it is, and the refusal while a quiet feature is unmerged stays. To repo (the whole repository, --run and migrate-branch) the spec is silent, so what works today goes on working: one inverse from the clean layout to the repo placement's paths serves all three. The original names come from formerly, else the ids of the feature and its plans are the names; a place that is taken, or a name that would be ambiguous, is refused by name. The present refusals stay (a ledger, now what is recorded in after-merge/ and repo has no place for; an epic root). Out of an unconverted branch every move refuses and names fr placement convert. The page goes on saying that a way back is not supported for the cut-over.

<!-- fr:journal kind=decision scope=plan id=p7-one-engine-two-inputs created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-one-engine-two-inputs · decision · The move gives join.py an old tree it builds from the repository, and asks it twice (phase 7)

No rule of join.py or convert.py is copied. move_tree.py turns the product's files into the old
tree that join reads. Whose a file is was guessed file by file, before the features are known, so
once join has said them the input is put right and join is asked again (`Source.regroup`): a part
that went into several features is taken apart and each piece is dated by its own files, and the
close-out is judged over all files of a feature. ENGINE is 8, so a state file of an older engine
starts the copy afresh. The unused old-form writers and `refuse_beside_clean` are deleted.

<!-- fr:journal kind=discovery scope=plan id=p7-real-history-found-four-faults created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-real-history-found-four-faults · discovery · Moving a copy of this repository found faults that no small test had (phase 7)

The first move of a copy of this repository was refused by the move's own verification, in 373
things and then in 12. Causes: the check did not know what merged before the artifact root was
renamed; a branch name used again gave the older feature the later merge; the notes of
`debugging/` shared one merge; the close-out of a feature made of two pieces was read from one of
them. Each has a small test now. A note of `debugging/` gets an artifact kind only in the clean
layout, so an older stamp that a migration moves passes there, as it does in the conversion.

<!-- fr:journal kind=discovery scope=plan id=p7-path-with-newline created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-path-with-newline · discovery · A path with a newline became several entries of git's index (security) (phase 7)

The index was written from lines, so a `formerly.paths` value with a newline added entries of its
own to the commit of a move back, which was pushed before it was checked. Fixed in commit
77cd03534: NUL-ended records, a path holding NUL refused, control characters refused in
`feature_kind._relative` and `move_git.foreign` (names printed through `forms.plain`), an
unreadable feature.yaml refused by name, and the way back checked before any push, in the whole
move and in a single branch's. Only control characters (Unicode Cc) are refused: U+2028 ends no
line for git, and a conversion test keeps such a name. The real `fr` branch and this repository
hold no such path, and no artifact kind's version moved. The same newline-joined index input is
in `fr/triage/gitseam.py` (`commit_tree_from_paths`), for triage state; it is not changed here.

<!-- fr:journal kind=discovery scope=plan id=p7-run-history-published created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-run-history-published · discovery · A run that left stealth published its private history (security) (phase 7)

`fr placement move --run` from stealth to quiet replayed every version of the run's files onto the
product's `fr` branch. Fixed in commit 77cd03534: it writes what is at the tip, in one step, with
fr's own message, dated by the merge commit, or by the workspace's HEAD for a run not merged. The
check accepts that one step and refuses any commit that holds a file the tip does not. A merged run
is refused when its files changed after the merge, or when it has records made after the merge
other than merged.yaml: what was true at its merge is then told only by the private history. Quiet
to stealth keeps its history; `check_privacy` holds there when the repository is named and at the
push itself, tested with a more visible and an unreadable one.

<!-- fr:journal kind=decision scope=plan id=p7-verify-before-publish created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-verify-before-publish · decision · Nothing leaves the machine before the copy is checked (phase 7)

The copy step builds objects only, verify checks that commit, and the switch publishes it. A move
back to `repo` pushes its branch only after verify. After the copy alone nothing is on the remote,
so no other command is refused then. Features the destination had are kept, and rows are compared
for the source's only; a feature published already with other content is refused with a way out.
Merge records and close-outs are checked as well. A conversion keeps no state file: it builds its
whole result before it publishes.

<!-- fr:journal kind=decision scope=plan id=p7-ways-back created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-ways-back · decision · One inverse serves every move out of a clean branch (phase 7)

move_back.py serves `--to repo`, `--run` and fr's drift repair. Archived artifacts return at their
live paths (spec 2026-12-09-epics-off-repo R12), a name made anew under quiet returns under the
feature's id, and commits of the local `fr` branch that were not pushed go along. Files changed
later on the default branch are left by the remove step, and named.

<!-- fr:journal kind=decision scope=plan id=p7-branch-in-flight created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-branch-in-flight · decision · migrate-branch gives a branch a feature of its own (phase 7)

A branch that only changed another feature's plan writes in its own feature, never in one that
merged, and its partial copy does not take the plan's old name from the feature that has the plan.
A branch that has a feature keeps it; a file with no name there is refused. A branch in flight that
holds a whole copy of a spec nobody started gets its own feature beside the open one, as before, and
adoption then refuses the two whole plans.
It builds git objects and git updates the shared worktree, so a link where the feature goes is
refused, by git when it is untracked and by fr when it is on the branch (tested for the month, the
feature and the file).

<!-- fr:journal kind=decision scope=plan id=p7-old-layout-users created=2026-12-14T22:21:45+00:00 phase=7 -->
### p7-old-layout-users · decision · old_layout.py stays frozen, and spec_locate.py stays a user of it (phase 7)

move.py and drift.py left the list of users. spec_locate.py stays: it finds specs on a branch that
is not converted. A merged run whose merge has no record and no merge commit of its own (a squash
or a rebase) is not seen as merged by `--run` from stealth, and goes as a run in flight.

<!-- fr:journal kind=decision scope=plan id=p7-cutover-release-waits created=2026-12-14T22:21:45+00:00 phase=8 -->
### p7-cutover-release-waits · decision · The release part of the cutover rehearsal is a strict expected failure until P8.T1 (phase 8)

cutover-rehearsal.sh runs whole but for what the release scripts must find on `fr`
(CUTOVER_RELEASE=off). test_cutover_rehearsal_with_its_release runs that too, marked
xfail(strict): scripts/changes.py still reads a fragment where the old layout had it. When P8.T1
lands the test passes and the mark fails the suite: remove the mark, the variable and the first
test's override. The adoption part uses a third spec, since adoption is for a spec nobody started
and one spec is one feature (R7).

<!-- fr:journal kind=discovery scope=plan id=p7-left-for-the-pages created=2026-12-14T22:21:45+00:00 phase=8 -->
### p7-left-for-the-pages · discovery · What the pages and later work should know of the move (phase 8)

01-fr-goal.md's move sections, the acceptance pages and the acceptance rule are current. Two facts
for the rest: a move back to `repo` leaves the configuration on `fr-config` (as before this phase),
and a spec that has no plan and no row is said to be undecided and keeps its merge record (two in
this repository: 2026-06-bridge-dispatch-hardening, 2026-06-migration-drift-scanner).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t1 created=2026-12-14T22:21:45+00:00 phase=7 -->
### no-refactor-p7-t1 · discovery · no-refactor-because P7.T1 (phase 7)

refactored while green: the move was split into move_tree, move_write, move_check, move_back, move_branch and move_git, and the old-form writers were deleted

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t2 created=2026-12-14T22:21:45+00:00 phase=7 -->
### no-refactor-p7-t2 · discovery · no-refactor-because P7.T2 (phase 7)

refactored while green: which command finishes a move is decided in resume.py alone, read by the trigger, the placement check and the move's own messages

<!-- fr:journal kind=finding scope=plan id=p7-r1 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r1 · finding [open] (reviewer: in scope) · migrate-branch gives a branch that edited a merged feature's file that feature's old name too (phase 7)

A branch in flight that changed a merged feature's spec, spec journal, debug journal or run wrote the same old id a second time. The name then meant two features, and fr acceptance check, fr debt and fr spec show failed for anyone who fetched fr, while the command reported success.

<!-- fr:journal kind=finding scope=plan id=p7-r2 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r2 · finding [open] (reviewer: in scope) · migrate-branch refuses any branch that adds or changes an audit, loose evidence or legacy.yaml (phase 7)

repo/formerly.yaml was claimed as another feature's file, so every such branch was refused: a regression against the old layout.

<!-- fr:journal kind=finding scope=plan id=p7-r3 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r3 · finding [open] (reviewer: in scope) · The feature is written without branch when the cursor names main or fr (phase 7)

The join read the cursor's own branch, so a run started on main or fr gave a feature no branch, and the branch lost track of its own work.

<!-- fr:journal kind=finding scope=plan id=p7-r4 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r4 · finding [open] (reviewer: in scope) · A move resumed after its switch never names artifacts that reached the default branch after the copy (phase 7)

Files merged to main after the copy were removed silently or left with no word.

<!-- fr:journal kind=finding scope=plan id=p7-r5 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r5 · finding [open] (reviewer: in scope) · A stopped --run move can be finished from another checkout (phase 7)

The state did not record its workspace, so a resume elsewhere left the run's own workspace marked stealth.

<!-- fr:journal kind=finding scope=plan id=p7-r6 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r6 · finding [open] (reviewer: in scope) · verify never compares a feature's branch with the source's cursors (phase 7)

A copy that gave a feature the wrong branch, or none, verified clean.

<!-- fr:journal kind=finding scope=plan id=p7-r7 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r7 · finding [open] (reviewer: in scope) · _same_rows never reads Effective.awaiting, debt or gates (phase 7)

Rows that waited for something else after the move compared equal.

<!-- fr:journal kind=finding scope=plan id=p7-r8 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r8 · finding [open] (reviewer: in scope) · A source change between the push of fr and the switch leaves the command unable to finish (phase 7)

Three one-step refusals left no way through.

<!-- fr:journal kind=finding scope=plan id=p7-r9 created=2026-12-15T01:12:31+00:00 phase=7 state=open review_scope=in -->
### p7-r9 · finding [open] (reviewer: in scope) · quiet to stealth publishes before refuse_live_quiet (phase 7)

A feature that became live between the check and the publish was published to the tracking repository.

<!-- fr:journal kind=review scope=plan id=review-phase-7 created=2026-12-15T01:12:31+00:00 phase=7 -->
### review-phase-7 · review · Review of phase 7: 9 findings, all in scope and fixed (phase 7)

Raised p7-r1 (critical) to p7-r9 over 81c8d4ab0..2ce15fb08, plus a note that a round trip loses an empty .gitkeep (fixed in 4e33f7095). The fixes are e3ac4093e..467f48695. The reviewer held: hand-broken feature.yaml files are refused, the round trip is byte-equal. The fixes were not reviewed again by the reviewer; the orchestrator read them and ran the placement and tripwire tests and the move scenarios.

<!-- fr:journal kind=discovery scope=plan id=p7-branch-change-of-unstarted-spec created=2026-12-15T01:12:31+00:00 phase=7 -->
### p7-branch-change-of-unstarted-spec · discovery · A branch that worked on a merged but never-started spec gets a feature of its own (phase 7)

Its ticks of that plan are kept beside the plan, not applied. migrate-branch now reads the fold twice: 14 s on the real-size copy for both a 2-file and a 97-file branch.

<!-- fr:journal kind=finding scope=plan id=p7-r1-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r1 -->
### p7-r1-resolved · finding [fixed] · resolves p7-r1: migrate-branch gives a branch that edited a merged feature's file that feature's old name too (phase 7)

e3ac4093e, 62dac475d, 467f48695. Each file is sorted by the feature that holds it; a changed file of another feature stays as it is and the branch's version is kept in the branch's own feature at evidence/changed-elsewhere/, with no name, and named to the person. Before the commit is given away, _as_before reads it back and refuses when the branch has another feature, any name means something else, a new layout problem appears or another feature's rows fold differently. Archived files of a merged feature are found by their live path. test_placement_branch_names.py: test_a_changed_file_of_another_feature_takes_no_name_from_it (7 kinds x 2), test_an_archived_file_of_another_feature_is_that_features_too, test_names_that_changed_are_refused_before_anything_is_written, test_a_name_that_may_be_an_unreadable_features_is_refused.

<!-- fr:journal kind=finding scope=plan id=p7-r2-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r2 -->
### p7-r2-resolved · finding [fixed] · resolves p7-r2: migrate-branch refuses any branch that adds or changes an audit, loose evidence or legacy.yaml (phase 7)

e3ac4093e. repo/formerly.yaml is merged; new shared files go to their place in repo/; a shared file the placement branch did not change since the base is updated in place; one changed on both sides, and any change of the legacy rows, is kept beside and named with the fr command that records it. test_a_new_audit_and_a_new_piece_of_evidence_go_beside_those_that_are_there, test_a_change_of_a_shared_file_that_nobody_else_made_goes_to_its_place, test_a_shared_file_that_changed_on_both_sides_is_kept_beside_and_named, test_a_change_of_the_legacy_rows_changes_no_row_that_is_there, test_a_new_epic_goes_among_the_epics.

<!-- fr:journal kind=finding scope=plan id=p7-r3-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r3 -->
### p7-r3-resolved · finding [fixed] · resolves p7-r3: The feature is written without branch when the cursor names main or fr (phase 7)

e3ac4093e. The join reads each cursor with branch set to the workspace's branch, and _as_before checks the branch owns exactly the written feature. test_the_feature_has_the_workspaces_branch_whatever_its_cursor_names[main|fr|feat/one|feat/inflight].

<!-- fr:journal kind=finding scope=plan id=p7-r4-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r4 -->
### p7-r4-resolved · finding [fixed] · resolves p7-r4: A move resumed after its switch never names artifacts that reached the default branch after the copy (phase 7)

bb2752c7c, 4e33f7095. The remove step fetches and compares the default branch's tip with the copied commit: a file that only moved is removed, new or changed files and late configuration stay and are named, and for quiet a command list that carries them is printed (the test runs it word for word); for stealth the same move again carries them. A .gitkeep is named as not carried. test_what_came_after_the_copy_is_named_and_what_is_printed_carries_it, test_a_file_that_only_moved_after_the_copy_is_removed, test_configuration_that_came_after_the_copy_is_named, test_to_stealth_the_same_move_again_carries_what_came_later, test_a_file_that_only_keeps_a_directory_is_named_and_not_carried.

<!-- fr:journal kind=finding scope=plan id=p7-r5-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r5 -->
### p7-r5-resolved · finding [fixed] · resolves p7-r5: A stopped --run move can be finished from another checkout (phase 7)

bb2752c7c, da2a0d713. The state records workspace and branch; a resume from another checkout is refused naming the directory; an older state is accepted only in a stealth workspace on the same tracking ref; a vanished workspace gets the exact fr isolation up line; the run is not taken off the tracking repository unless the destination holds it. test_a_stopped_run_is_finished_in_its_own_workspace_only, test_a_state_without_its_workspace_is_judged_by_the_marker, test_a_state_without_its_workspace_is_not_another_stealth_runs, test_a_workspace_that_is_gone_is_made_again_and_the_run_is_not_lost, test_a_run_is_not_removed_while_its_branch_does_not_have_it.

<!-- fr:journal kind=finding scope=plan id=p7-r6-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r6 -->
### p7-r6-resolved · finding [fixed] · resolves p7-r6: verify never compares a feature's branch with the source's cursors (phase 7)

4e33f7095. of_repo compares each feature's branch with the branches its own cursors name, ignoring main, master, fr, the default branch and names that get no feature. The throwaway move of this repository still verifies clean. test_verify_names_what_is_wrong_with_a_copy_and_nothing_is_published[another-branch|no-branch|a-branch-nobody-names].

<!-- fr:journal kind=finding scope=plan id=p7-r7-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r7 -->
### p7-r7-resolved · finding [fixed] · resolves p7-r7: _same_rows never reads Effective.awaiting, debt or gates (phase 7)

4e33f7095. awaiting is compared per row; the docstring states what is compared and why debt and gates follow from rows, files checked by bytes, merges and branches. test_what_a_row_waits_for_is_compared_too.

<!-- fr:journal kind=finding scope=plan id=p7-r8-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r8 -->
### p7-r8-resolved · finding [fixed] · resolves p7-r8: A source change between the push of fr and the switch leaves the command unable to finish (phase 7)

bb2752c7c, da2a0d713, 7924237f8. When fr's tip is exactly this move's copy the copy is redone with new features as plain commits (no force, no delete); a changed published file ends the move with the published copy and the remove step names what came later. An fr left by an earlier attempt gets every step printed, quoted; the tests run them. _put_aside is declared an exempt git-policy site. test_the_same_command_finishes_when_the_source_changed_after_the_push, test_a_branch_that_is_in_the_way_is_put_aside_by_the_printed_commands, test_a_tracking_branch_that_is_in_the_way_is_left_by_the_printed_commands.

<!-- fr:journal kind=finding scope=plan id=p7-r9-resolved created=2026-12-15T01:12:31+00:00 phase=7 state=fixed resolves=p7-r9 -->
### p7-r9-resolved · finding [fixed] · resolves p7-r9: quiet to stealth publishes before refuse_live_quiet (phase 7)

bb2752c7c. refuse_live_quiet runs again right before _publish. test_a_feature_that_became_live_is_not_published_to_the_tracking_repository.

<!-- fr:journal kind=discovery scope=plan id=p8-cost-measured created=2026-12-15T01:36:56+00:00 phase=8 -->
### p8-cost-measured · discovery · Cost of ordinary reading commands against 9.2.8, measured on a scratch clone (phase 8) (phase 8)

A scratch clone of this repository (`fr` branch still in the OLD layout, so the new code
reads it through a conversion made in memory), host load about 4.5, wall clock, two runs each,
installed 9.2.8 against this branch's code:
`fr debt --offline` 15.2 and 16.2 s against 15.3 and 15.4 s (no change);
`fr acceptance status --brief` 11.6 and 11.4 s against 8.8 and 8.8 s (faster);
`fr status` 6.9 and 7.1 s against 15.1 and 14.1 s (about twice as long). The `fr status` figure is
the conversion made at each read of an unconverted branch (it prints that it did so); once the
branch is converted the phase 5 timings stand (7.2 s against 8.4 s on 431 features). Nothing is
grossly worse, so nothing was changed. Not measured: a writing command's fetch before it is
refused (p6-not-measured), and a converted branch under this load.

<!-- fr:journal kind=discovery scope=plan id=p8-test-durations-left created=2026-12-15T01:36:56+00:00 phase=8 -->
### p8-test-durations-left · discovery · .test_durations was not refreshed (phase 8) (phase 8)

A refresh runs every test, scenarios included, about 20 minutes of CI time and hours on this
host (p6-real-copy-cost): not cheap. The five new scenarios and the test files of phases 3 to 8 have no figure;
refresh it from a green CI run's `durations-shard-<n>` files as AGENTS.md says
(`scripts/split_check.py merge`). A stale file only makes the shards less balanced.

<!-- fr:journal kind=discovery scope=plan id=p8-epic-key-window created=2026-12-15T01:36:56+00:00 phase=8 -->
### p8-epic-key-window · discovery · The spec's epic key is in: epic-key-dangles starts now (phase 8) (phase 8)

`epic: metadata-off-product-branch#S6` is in the spec's front matter (commit 39fc84dd1 on
`fr`). Any `fr epic save` that leaves S6 out is refused until the op `epic-s6` adds it, so
the PR body should say so.

<!-- fr:journal kind=discovery scope=plan id=p8-nag-asks-fr created=2026-12-15T01:36:56+00:00 phase=8 -->
### p8-nag-asks-fr · discovery · The acceptance nag no longer asks for a directory (phase 8) (phase 8)

Under quiet and stealth the nag (bash hook and nag.ts) skips its own look at the checkout and
asks `fr acceptance status --brief` whether there are rows; a repo with none answers with an
error and no output, so it stays silent. `FR_ACCEPTANCE_DIR` is no longer read; the field
`acceptanceDir` in marker.ts is left in place, unused by the nag.

<!-- fr:journal kind=discovery scope=plan id=p8-fragment-reading created=2026-12-15T01:36:56+00:00 phase=8 -->
### p8-fragment-reading · discovery · How the release scripts find a fragment in the clean layout (phase 8) (phase 8)

scripts/changes.py asks the old path first (a file at the merge commit), then reads every
`features/<month>/<name>/feature.yaml` at that commit in one `git cat-file --batch` and takes
the feature whose `branch` and `fork` equal the PR's; of several (a branch name used again)
the newest change of a `change.yaml` is taken, and `is_fresh` judges it as before.
`_commit_before` now follows first parents. A fork's PR never gets this repository's
fragment of the same branch name, because `fork` must be equal, None included.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t1 created=2026-12-15T01:36:56+00:00 phase=8 -->
### no-refactor-p8-t1 · discovery · no-refactor-because P8.T1 (phase 8)

the fragment lookup is one function (fragment_path_at) that both scripts call, so release.py and check-change-fragment.py cannot disagree; there was nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t2 created=2026-12-15T01:36:56+00:00 phase=8 -->
### no-refactor-p8-t2 · discovery · no-refactor-because P8.T2 (phase 8)

the README text stayed in layout.py beside the layout it describes, and README_DIRECTORIES names what a test holds it to; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t3 created=2026-12-15T01:36:56+00:00 phase=8 -->
### no-refactor-p8-t3 · discovery · no-refactor-because P8.T3 (phase 8)

edits were to prose and mirrors only; the sync scripts regenerated the mirrors, so there was no code to clean

<!-- fr:journal kind=finding scope=plan id=p8-r1 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r1 · finding [open] (reviewer: in scope) · A sed backup of a scenario is committed (phase 8)

tests/scenarios/cutover-rehearsal.sh-e, the pre-edit copy of the scenario, was added in 7a92dd778.

<!-- fr:journal kind=finding scope=plan id=p8-r2 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r2 · finding [open] (reviewer: in scope) · The fr-acceptance skill names a variable fr does not print under quiet and stealth (phase 8)

$FR_ACCEPTANCE_FRAGMENTS_DIR is empty there, so the skill's init step read as always due.

<!-- fr:journal kind=finding scope=plan id=p8-r3 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r3 · finding [open] (reviewer: in scope) · marker.ts reads FR_ACCEPTANCE_DIR into an unused field (phase 8)

Dead code reading a key fr no longer prints under quiet.

<!-- fr:journal kind=finding scope=plan id=p8-r4 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r4 · finding [open] (reviewer: in scope) · fr status orders open features by plan name, not by the feature's month and name as the README says; R25's state command is not named (phase 8)

in_progress held plan names, so the order was the plan's date prefix.

<!-- fr:journal kind=finding scope=plan id=p8-r5 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r5 · finding [open] (reviewer: in scope) · changes.py reads every feature.yaml again for each released PR (phase 8)

ls-tree, cat-file over all features and a git log per match, once per PR.

<!-- fr:journal kind=finding scope=plan id=p8-r6 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=in -->
### p8-r6 · finding [open] (reviewer: in scope) · feature_claim takes the last of a duplicated key where fr refuses the file (phase 8)

A feature.yaml fr rejects would still be claimed by the release script.

<!-- fr:journal kind=finding scope=plan id=p8-r7 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=out -->
### p8-r7 · finding [open] (reviewer: out of scope) · fr status is about twice as slow on a still-unconverted branch (phase 8)

The in-memory conversion at each read of an unconverted branch (R20) comes from phase 5 and 6, not from this phase; it ends when the branch is converted. Measured in p8-cost-measured.

<!-- fr:journal kind=finding scope=plan id=p8-r8 created=2026-12-15T04:41:24+00:00 phase=8 state=open review_scope=out -->
### p8-r8 · finding [open] (reviewer: out of scope) · .test_durations is not refreshed (phase 8)

The new scenarios have no figure; a refresh runs every test and takes hours on this host. Not caused by this phase's change; refresh from a green CI run's durations-shard files (p8-test-durations-left).

<!-- fr:journal kind=review scope=plan id=review-phase-8 created=2026-12-15T04:41:24+00:00 phase=8 -->
### review-phase-8 · review · Review of phase 8: 8 findings, 6 in scope and fixed, 2 out of scope (phase 8)

Raised p8-r1 to p8-r8 over 467f48695..59ecd403f and the spec commit 39fc84dd1. The fixes are 09c51d2ba..2c3bdea28. The reviewer suggested the docs-accuracy lens, which the repo already requires for page changes. The fixes were not reviewed again by the reviewer; the orchestrator ran the touched tests, the release scenarios, ruff, mypy, the sync checks and fr docs check.

<!-- fr:journal kind=discovery scope=plan id=p8-writing-cost-measured created=2026-12-15T04:41:24+00:00 phase=8 -->
### p8-writing-cost-measured · discovery · A writing command on an unconverted branch refuses in about a second (phase 8)

Scratch clone, local-path origin: fr journal add on an unconverted branch refused in 1.2 s and 0.9 s with this branch (the placement branch is in the old layout; fr placement convert), against 6.7 s and 2.0 s for 9.2.8 refusing for another reason. Not like for like, and a network fetch is not measured. Closes what p6-not-measured asked.

<!-- fr:journal kind=discovery scope=plan id=p8-agent-variable-gap created=2026-12-15T04:41:24+00:00 phase=8 -->
### p8-agent-variable-gap · discovery · fr-spec-reviewer names $FR_SPEC_JOURNALS_DIR, which fr does not print under quiet (phase 8)

plugins/super-fr/agents/fr-spec-reviewer.md line 33. Editing an agent moves the agents kind (version, pin, migration, wheel copy, mirror), so it is left for its own change; the tripwire's KNOWN list holds it and fails once it is fixed.

<!-- fr:journal kind=discovery scope=plan id=p8-record-text-stale created=2026-12-15T04:41:24+00:00 phase=8 -->
### p8-record-text-stale · discovery · The implement record of phase 8 predates the review fixes (phase 8)

Its refactor and journal text say the nag left acceptanceDir in marker.ts, which e765e87a8 removed.

<!-- fr:journal kind=finding scope=plan id=p8-r1-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r1 -->
### p8-r1-resolved · finding [fixed] · resolves p8-r1: A sed backup of a scenario is committed (phase 8)

09c51d2ba and a6ebf5bcd (own_artifacts mark). Deleted; tests/unit/test_tripwire_scenario_files.py fails on any file under tests/scenarios/ that is not a script or a known helper and on any tracked -e, .orig, .bak or .rej file: test_every_top_level_file_of_the_scenarios_is_a_script_or_a_known_helper, test_no_backup_suffix_is_tracked_anywhere.

<!-- fr:journal kind=finding scope=plan id=p8-r2-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r2 -->
### p8-r2-resolved · finding [fixed] · resolves p8-r2: The fr-acceptance skill names a variable fr does not print under quiet and stealth (phase 8)

0fb32eb65 and a6ebf5bcd (no literal path, 120 lines). The skill names docs/acceptance/features/ under repo and acceptance.yaml in $FR_FEATURE_DIR under quiet and stealth, and asks fr acceptance status whether there are fragments. Two more stale variables fixed (fr-brainstorming, fr-progress); mirrors regenerated. Tripwire test_skills_name_printed_variables.py#test_no_skill_agent_or_rule_names_a_variable_that_only_repo_prints, whose KNOWN list holds one agent entry (see p8-agent-variable-gap).

<!-- fr:journal kind=finding scope=plan id=p8-r3-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r3 -->
### p8-r3-resolved · finding [fixed] · resolves p8-r3: marker.ts reads FR_ACCEPTANCE_DIR into an unused field (phase 8)

e765e87a8. Removed; bun test 501 pass.

<!-- fr:journal kind=finding scope=plan id=p8-r4-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r4 -->
### p8-r4-resolved · finding [fixed] · resolves p8-r4: fr status orders open features by plan name, not by the feature's month and name as the README says; R25's state command is not named (phase 8)

191efa72b. PlanSweep.features maps a plan to its feature; status sorts by the feature's month and name, then the plan name. The README names fr spec status for one feature's state. test_status_sweep.py#test_open_features_come_first_by_the_features_month_and_name, test_placement_readme.py#test_each_directory_of_the_tree_is_explained_in_plain_words.

<!-- fr:journal kind=finding scope=plan id=p8-r5-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r5 -->
### p8-r5-resolved · finding [fixed] · resolves p8-r5: changes.py reads every feature.yaml again for each released PR (phase 8)

2c3bdea28. One ls-tree per PR; claims cached by blob id, so each feature.yaml is read once per release in one cat-file batch; git log only when several features match. test_changes_clean_layout.py#test_the_git_work_per_pr_does_not_grow_with_the_features.

<!-- fr:journal kind=finding scope=plan id=p8-r6-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=fixed resolves=p8-r6 -->
### p8-r6-resolved · finding [fixed] · resolves p8-r6: feature_claim takes the last of a duplicated key where fr refuses the file (phase 8)

2c3bdea28. A repeated top-level key makes the file no claim. test_a_key_written_twice_makes_the_file_no_claim, test_a_feature_written_twice_is_not_found.

<!-- fr:journal kind=finding scope=plan id=p8-r7-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=open resolves=p8-r7 out_of_scope=true -->
### p8-r7-resolved · finding [out-of-scope] · resolves p8-r7: fr status is about twice as slow on a still-unconverted branch (phase 8)

The in-memory conversion at each read of an unconverted branch (R20) comes from phase 5 and 6, not from this phase; it ends when the branch is converted. Measured in p8-cost-measured.

<!-- fr:journal kind=finding scope=plan id=p8-r8-resolved created=2026-12-15T04:41:24+00:00 phase=8 state=open resolves=p8-r8 out_of_scope=true -->
### p8-r8-resolved · finding [out-of-scope] · resolves p8-r8: .test_durations is not refreshed (phase 8)

The new scenarios have no figure; a refresh runs every test and takes hours on this host. Not caused by this phase's change; refresh from a green CI run's durations-shard files (p8-test-durations-left).

<!-- fr:journal kind=finding scope=plan id=links-in-the-fr-branch-are-followed-resolved-2 created=2026-12-15T04:41:39+00:00 phase=2 state=open resolves=links-in-the-fr-branch-are-followed tracked_by=https://github.com/derio-net/super-fr/issues/2027 answered_by=operator -->
### links-in-the-fr-branch-are-followed-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2027] · resolves links-in-the-fr-branch-are-followed: A symlink committed on the placement branch is followed (phase 2)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2027.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A month or features directory that cannot be listed reads as empty

clean_index._scan and clean_layout._names_in returned [] on any OSError, so an unreadable directory read as no features.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · The move reads an unreadable plan or cursor as having no key

move_tree's _yaml_key and _named_plans swallowed YAML and decoding errors, so the files went to the wrong feature.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · The release script reads a git failure as no fragment

scripts/changes.py ignored git's exit status when listing and reading origin/fr.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The check of a move back into the product has no test

to_product and run_to_product refusals were never exercised.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Several refusals of the move check are never made to fire

of_repo/of_features refusals (mode, two sources at one place, merge, freeze) had no injected failure.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The old-layout reader is compared with the released fr on one world only

old_answers compared fold, debt and gates, not gate passes in ledgers.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-15T06:42:19+00:00 state=open review_scope=out -->
### l-tests-r4 · finding [open] (reviewer: out of scope) · The convert-check unit tests stub the stages

The unit tests of the convert check replace its stages with stubs.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The printed carry commands take a file name as a pathspec pattern

carry_commands printed git checkout/rm without --literal-pathspecs, so a name like a*.md moved others too.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-15T06:42:19+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · The straggler's printed push steps do not quote the remote, ref or commit

A ref with shell syntax ran when the printed steps were pasted.

<!-- fr:journal kind=review scope=plan id=review-lens-1 created=2026-12-15T06:42:19+00:00 -->
### review-lens-1 · review · Lens review: docs-accuracy none; errors 3, tests 4, security 2; 8 in scope and fixed, 1 out of scope

One reviewer per lens over a6110eb64..a6ebf5bcd with the shape file. docs-accuracy raised none (side note: fr spec show's help described the old slug; fixed in d556522e6). The fixes are ec14cd066..4fd5199c5, plus be605908a (the real-copy scenario allows only the S6 link op epic-s6 adds, decision d-epic-s6-after). Fixes were not re-reviewed; the orchestrator ran 147 unit files (3394 passed, 113 skipped), 17 move/convert/release scenarios (passed), ruff, mypy, the three sync checks and fr docs check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A month or features directory that cannot be listed reads as empty

ec14cd066, 4fd5199c5. Only a missing directory holds nothing; any other OSError raises a SettingsError naming the directory. test_clean_layout.py#test_a_month_that_cannot_be_listed_is_refused_by_name, #test_a_month_that_is_not_there_holds_nothing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: The move reads an unreadable plan or cursor as having no key

c5cc4e5cd. Unreadable _meta.yaml or cursors are collected and the move refuses by path, writing nothing. test_placement_move_run_plan_colocated.py#test_a_plan_or_cursor_that_cannot_be_read_is_refused_by_path.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: The release script reads a git failure as no fragment

68d12a519. GitReadError on a failed listing or a blob the batch does not give; release.py refuses, check-change-fragment.py exits 2. test_changes_clean_layout.py#test_a_listing_git_cannot_give_is_said_not_missed, #test_a_blob_the_batch_does_not_give_is_an_error, test_release_script.py#test_a_fragment_listing_git_cannot_give_refuses_the_release, test_change_fragment_gate.py#test_quiet_exits_two_when_git_cannot_list_origin_fr.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The check of a move back into the product has no test

79a18939f. tests/unit/test_placement_move_back_verify.py: every refusal message fires (7 cases); each test failed with its message suppressed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Several refusals of the move check are never made to fire

35cc8cea9. tests/unit/test_placement_move_verify_refusals.py; the mode test found a real gap (a migrated file's mode was not compared), fixed in the same commit. _only_now still has no injected test (noted).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The old-layout reader is compared with the released fr on one world only

501c5b5ba, 6444db177. Gate passes in ledgers (one in a joined feature's part) added to the captured world, recaptured from fr 9.2.8 with every earlier answer byte-identical; the conversion now homes a joined part's gate pass (bug found). A stealth branch is not captured: the released fr reads it only from a stealth workspace the capture cannot build.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The printed carry commands take a file name as a pathspec pattern

835036a51. git --literal-pathspecs in both. test_placement_resume.py#test_the_carry_commands_move_a_file_named_like_a_pattern_and_no_other.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-15T06:42:19+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: The straggler's printed push steps do not quote the remote, ref or commit

9d9d38eab. shlex-quoted; a non-printable ref gets no command. test_straggler.py#test_a_ref_in_the_steps_is_quoted_for_the_shell, #test_a_ref_that_is_not_printable_gets_no_command.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-15T06:42:19+00:00 state=open resolves=l-tests-r4 out_of_scope=true -->
### l-tests-r4-resolved · finding [out-of-scope] · resolves l-tests-r4: The convert-check unit tests stub the stages

The stages are proven by the scenarios fr-branch-convert, fr-branch-convert-refuses and fr-branch-convert-real-copy, which run them end to end; stubbing them in the unit tests is the design of those tests, not a gap this change opened.

<!-- fr:journal kind=finding scope=plan id=p5-r9-resolved-2 created=2026-12-15T06:44:42+00:00 phase=5 state=open resolves=p5-r9 tracked_by=https://github.com/derio-net/super-fr/issues/2029 -->
### p5-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2029] · resolves p5-r9: A refused `fr plan rework` leaves the folder it made (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2029.

<!-- fr:journal kind=finding scope=plan id=p8-r7-resolved-2 created=2026-12-15T06:44:54+00:00 phase=8 state=open resolves=p8-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2030 -->
### p8-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2030] · resolves p8-r7: fr status is about twice as slow on a still-unconverted branch (phase 8)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2030.

<!-- fr:journal kind=finding scope=plan id=p8-r8-resolved-2 created=2026-12-15T06:45:05+00:00 phase=8 state=open resolves=p8-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2031 -->
### p8-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2031] · resolves p8-r8: .test_durations is not refreshed (phase 8)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2031.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved-2 created=2026-12-15T06:45:18+00:00 state=open resolves=l-tests-r4 tracked_by=https://github.com/derio-net/super-fr/issues/2032 -->
### l-tests-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2032] · resolves l-tests-r4: The convert-check unit tests stub the stages

Filed at deliver as https://github.com/derio-net/super-fr/issues/2032.

<!-- fr:journal kind=discovery scope=plan id=deliver-ci-misses-own-amendments created=2026-12-15T07:21:09+00:00 -->
### deliver-ci-misses-own-amendments · discovery · Under quiet, a PR's own acceptance amendments are invisible to its CI check

acceptance-report.yml runs fr acceptance check on a detached checkout, so read_space builds a feature-less snapshot of origin/fr and the fold reads only merged features (fold.py _working_fragments reads the caller's own parts; a snapshot has none). The same holds at a6110eb64 (main). This branch renamed or removed six test anchors cited by merged rows (phase 5, 49d6911cc) and amended the rows in its own fragment; fr acceptance check passes in the workspace, but the PR's matrix job keeps reporting the six anchors until the feature merges. matrix is not a gate check (gate_checks: [ci-ok]). Fixing it means telling a snapshot which feature the PR is (its head branch), which is outside this layout change.

<!-- fr:journal kind=discovery scope=plan id=post-deliver-inflight-port created=2026-12-15T10:47:25+00:00 -->
### post-deliver-inflight-port · discovery · After delivery: merged #2033 and v9.2.9; the in-flight excuse and the per-file readers now read the clean layout

Requested by the driving session after deliver. Merged origin/main (#2033, then release v9.2.9) by merge commit. Ported fr.artifacts.inflight to features/<yyyy-mm>/<name>: the id is <month>-<name>, the branch comes from feature.yaml, an unconverted origin/fr is read through its in-memory conversion, and anything it cannot judge (no feature root, no branch, git judging neither way) stays a strict Doubt (cd5a53ea8, 9229befc2). tests/unit/old_answers.py and fr.placement.convert_check now read each file on its own and name the ones they cannot read, so the real-copy convert scenario passes beside omp-harness's version-13 cursor (dfb5dba23, e7d1edf4f, a2660977e, 77b1fe8ab). Not covered: inflight under stealth.

<!-- fr:journal kind=decision scope=plan id=op-trust-1 created=2026-12-15T14:21:05+00:00 decided_by=operator -->
### op-trust-1 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 1ef748829741376f456ad722df65c10fc024df3ccba876258db5f25f7eb98330

<!-- fr:journal kind=decision scope=plan id=gate-stage-1 created=2026-12-15T14:21:40+00:00 -->
### gate-stage-1 · decision · DevOps stage 1 done: pre-merge ops

head: 1f24e4caff8141e4c9cfcd2730d4a4b8322e51a2
pre-merge ops closed on chore/ops-2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=plan id=post-deliver-ops-gap-fold-port created=2026-12-15T14:34:46+00:00 -->
### post-deliver-ops-gap-fold-port · discovery · After delivery: merged main (#2036, v9.2.10) and ported its quiet ops-gap fold to the clean layout

Merge 863a8951f: seven docs conflicts, each one reviewed stamp line; main's 2026-12-15 entry kept ahead of ours. #2036's _pinned_matrix used co.features_rel, paths.pushed_space and Path(co.feature_rel).name, which this branch had removed or which name only the slug; fold_feature_tree called _outside_fold(space=) and _working_fragments(<Path>). Fix 141f31beb: the pin is read through PlacementView.on_disk (through the in-memory conversion for an old-layout pin), the run's feature comes from feature_at (<yyyy-mm>-<name>), fold_feature_tree takes that layout and reads the tree's fragments through a repo layout over it. Found on the way: a converted cursor keeps its spec's old name, so stage 1 refused 'spec is not on the artifact branch'; _head_paths now names the run's spec itself. test_ops_gap_quiet_fold: fixtures moved to placement_product plus to_clean, each case on a clean pin and an old pin, quiet and stealth; assertions unchanged; a new case names the month-and-name feature.

<!-- fr:journal kind=decision scope=plan id=gate-stage-1-2 created=2026-12-15T15:28:23+00:00 -->
### gate-stage-1-2 · decision · DevOps stage 1 done: pre-merge ops

head: 141f31beb89682835864a2ab5c4edb60a43d2f8b
pre-merge ops closed on chore/ops-2026-12-12-fr-branch-layout

<!-- fr:journal kind=decision scope=plan id=op-trust-2 created=2026-12-15T15:31:46+00:00 decided_by=operator -->
### op-trust-2 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 2e3c2e2b4368f86189facf388bcef18062e4a92fa95b5cb7ccf5e63c89da710e

<!-- fr:journal kind=decision scope=plan id=op-trust-3 created=2026-12-15T15:49:02+00:00 decided_by=operator -->
### op-trust-3 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 0d1a6cef9ce5b40db1df4d364c3a0dbda34a5cbc8d875e43562d0ae04468f7fc

<!-- fr:journal kind=decision scope=plan id=gate-stage-3 created=2026-12-15T15:53:53+00:00 -->
### gate-stage-3 · decision · DevOps stage 3 done: verify-merge, rebase, ready

merge verified; chore/ops-2026-12-12-fr-branch-layout reset to main; ready

<!-- fr:journal kind=op scope=plan id=op-rehearse-conversion-1 created=2026-12-15T16:11:55+00:00 -->
### op-rehearse-conversion-1 · op · op rehearse-conversion: proof

op: rehearse-conversion
result: proof
reason: mirror rehearsal: the same; validate passed; log ~/rehearse-conversion-2026-12-15.log
phase: post-merge
attested_by: operator
