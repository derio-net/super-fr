<!-- fr:journal-schema=5 -->
# Journal: 2026-12-07-readers-and-closeout

<!-- fr:journal kind=discovery scope=plan id=p1-scanner-list created=2026-12-07T20:22:18+00:00 phase=1 -->
### p1-scanner-list · discovery · the R2 scanner's list when phase 1 added it, against the spec's audit table (phase 1)

PENDING_READERS as the extended scanner gives it over packages/*/src (13 modules):
fr/archive.py, fr/closeout.py, fr/commands/acceptance_cmd.py, fr/commands/push_cmd.py,
fr/debt/engine.py, fr/gatebackfill/candidates.py, fr/gatebackfill/trackers.py,
fr/isolation/local.py, fr/isolation/preserve.py, fr/triage/cursor.py,
fr/triage/ledger.py, fr/triage/plan_overlap.py, fr/usage/compare.py.

What the scanner flags: a `/` join of a placement-bound constant (or a loop variable over
one, or over a literal tuple of them) to a root the resolver did not give; and an artifact
path built from such a constant (the name, `str()`/`Path()`/`.as_posix()` of it, a `/` or
`+` chain, an f-string, or a local assigned one, judged per function scope) passed to a
git read (`show`, `list_dir`, `snapshot_paths`, `exists_at`, `first_add`, `_last_commit`,
`read_file_at_ref`, any `git*` call) or placed in a `["git", ...]` argv.

Audit-table modules the scanner does NOT flag, because they build no path for git by these
forms (they compare diff paths with a constant, or pass a path through a helper or a
return value the AST cannot follow): triage/drift.py, triage/collect.py,
triage/batch_drive.py, triage/wave_driver_items.py, gatebackfill/delivery.py,
ops/gate.py, acceptance/fold.py (its FRAGMENTS_REL is derived two hops from KIND_DIRS).
Their phases still convert them; they are simply not tracked by the list.

Flagged but not in the audit table: commands/acceptance_cmd.py (the retired matrix read at
a ref), commands/push_cmd.py (debug journals added on the branch), isolation/preserve.py
(a run cursor at the default ref). placement/quiet.py `read_run_plan_slugs` was flagged by
the loop rule and converted in place to `paths.below(feature_root, kind)` (its root is a
feature root by construction), so it is not listed.

<!-- fr:journal kind=owed scope=plan id=pending-readers-unplanned created=2026-12-07T20:22:18+00:00 phase=1 -->
### pending-readers-unplanned · owed · five PENDING_READERS entries no phase of this plan converts (phase 1)

what: convert fr/archive.py, fr/isolation/local.py, fr/isolation/preserve.py, fr/commands/acceptance_cmd.py and fr/commands/push_cmd.py to read artifacts through fr.artifacts.view or the resolver, and remove them from PENDING_READERS in tests/unit/test_tripwire_artifact_paths.py
why: R2 holds every reader to the view; these five still build an artifact path for git by hand, and isolation/local.py is a held module (1734 of 1735 lines) no phase here may grow
how: a later plan converts each module, and the tripwire's only-shrinks test fails until its entry is removed
owed_key: plan:2026-12-07-readers-and-closeout#p1

<!-- fr:journal kind=discovery scope=plan id=p1-files-at-still-empty created=2026-12-07T20:22:18+00:00 phase=1 -->
### p1-files-at-still-empty · discovery · placement.merged.files_at still answers {} when its ref cannot be read (phase 1)

T2.S3 moved files_at onto the view's _ls/_cat and had to keep every test unedited, so it
catches the view's refusal (ViewUnreachable is a SettingsError) and returns {} as before.
That is the R3 pattern the view refuses; its one reader is acceptance/fold.py, which phase 4
rewrites (`_merged_outside`, `_outside_fold`). ops.placement.ArtifactCheckout keeps raising
GitError from list_files and materialise (the view's refusal is re-raised as GitError).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-07T20:22:18+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the skeleton task is one function and one dataclass; task 2 replaced its show_at_commit read with the shared _ls/_cat helpers, which is the clean-up

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-07T20:22:18+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the refusal is one exception class, one context manager and one message builder over the reads task 2 already shared; nothing duplicated was left

<!-- fr:journal kind=owed scope=plan id=pending-readers-unplanned-fold created=2026-12-07T20:33:02+00:00 phase=1 -->
### pending-readers-unplanned-fold · owed · acceptance/fold.py joins PENDING_READERS and no phase of this plan converts its tip listing (phase 1)

what: convert fr/acceptance/fold.py's own-tip fragment reads (`_tip_fragments` ls-tree of FRAGMENTS_REL, the cat-file read beside it) to fr.artifacts.view, and remove it from PENDING_READERS in tests/unit/test_tripwire_artifact_paths.py
why: review p1-r3 made the R2 scanner follow FRAGMENTS_REL = FRAGMENTS_DIR.as_posix() and git argvs that start with a subcommand, which flags fold.py; phase 4 adds the ledger read to the fold but does not move this listing, so it joins the five modules pending-readers-unplanned names
how: a later plan converts the listing, and the tripwire's only-shrinks test fails until the entry is removed
owed_key: plan:2026-12-07-readers-and-closeout#p1

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · view.show / features() with an explicit commit= git lacks answer absent instead of refusing (phase 1)

cat-file --batch prints 'missing' and exits 0; _commit never verified a given sha (R3).

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _cat crashes with ValueError on a missing path holding exactly one space (phase 1)

'sha:a b missing' split into 3 tokens and int(b'missing') ran.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · R2 tripwire false negatives: derived constants, git argv by subcommand, variable KIND_DIRS key (phase 1)

acceptance/fold.py FRAGMENTS_REL and its ls-tree argv escaped the scanner.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · ArtifactCheckout.show lets ViewUnreachable escape instead of GitError (phase 1)

_at_pin/record_pin catch only GitError, so the exit-2 StageFailed refusal was lost.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · acceptance row artifact-view-one-reader set to ci while PENDING_READERS still exempts modules (phase 1)

Reviewer: the ci status hides that not every reader goes through the view yet.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-07T21:43:03+00:00 phase=1 state=open review_scope=out -->
### p1-r6 · finding [open] (reviewer: out of scope) · merged.files_at still returns {} when its ref cannot be read (phase 1)

Pre-existing behaviour the refactor preserved; journalled for phase 4 (p1-files-at-still-empty).

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-07T21:43:03+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 6 findings (5 in scope, 1 out); r1-r4 fixed with tests, r5 refuted, r6 out of scope (phase 1)

Independent reviewer over f9b610b37..d19f328cb against spec R1-R3 and plan phase 1. Fixes in f6f13bccb..b2f337e50; fast tier green after the last commit (11927 passed, 119 skipped).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: view.show / features() with an explicit commit= git lacks answer absent instead of refusing (phase 1)

_commit verifies a given commit with rev-parse --verify and refuses; tests test_a_commit_git_lacks_is_refused_by_show_and_features and test_under_repo_a_commit_git_lacks_is_refused_too (f6f13bccb..b2f337e50).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _cat crashes with ValueError on a missing path holding exactly one space (phase 1)

_cat skips missing/ambiguous lines and parses with rsplit; test test_a_missing_path_with_a_space_is_absent_not_a_crash.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: R2 tripwire false negatives: derived constants, git argv by subcommand, variable KIND_DIRS key (phase 1)

Tripwire binds derived constants to a fixed point, a variable KIND_DIRS key and git argv by subcommand; three self-tests added; acceptance/fold.py joins PENDING_READERS and its gap is owed as pending-readers-unplanned-fold.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: ArtifactCheckout.show lets ViewUnreachable escape instead of GitError (phase 1)

ArtifactCheckout.show converts the view's refusal to GitError like its siblings; test test_the_ops_artifact_checkout_turns_a_git_failure_of_show_into_git_error.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=refuted resolves=p1-r5 -->
### p1-r5-resolved · finding [refuted] · resolves p1-r5: acceptance row artifact-view-one-reader set to ci while PENDING_READERS still exempts modules (phase 1)

The row's evidence is the tripwire, which enforces the invariant as stated (no new raw reader; PENDING_READERS only shrinks) and runs in CI, so ci is the honest automation status; plan step P1.T4.S3 sets it so. The unconverted remainder is not hidden: later phases of this plan convert most of PENDING_READERS, and the rest is recorded as owed entries pending-readers-unplanned and pending-readers-unplanned-fold, which fr debt counts and deliver refuses until they are filed.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-07T21:43:03+00:00 phase=1 state=open resolves=p1-r6 out_of_scope=true -->
### p1-r6-resolved · finding [out-of-scope] · resolves p1-r6: merged.files_at still returns {} when its ref cannot be read (phase 1)

Not caused by this change: files_at returned {} on an unreadable ref before the refactor, which kept it so existing tests stay unedited. Phase 4 rewrites fold, its only reader (journal discovery p1-files-at-still-empty).

<!-- fr:journal kind=discovery scope=plan id=p2-checkout-view created=2026-12-07T23:09:37+00:00 phase=2 -->
### p2-checkout-view · discovery · the readers take their view from Checkout.view(), with the view as a defaulted parameter (phase 2)

`gitseam.Checkout.view()` returns `fr.artifacts.view.view_for(path)`; `fr.triage.runview`
holds the three shared helpers (`view_of`, `commit_for`, `triage_errors`) and `intent_anchor`.
A converted reader takes `view=None` and defaults to `checkout.view()`, so a fake clone
supplies its own `view()` (tests/unit/fake_view.py: `FakeView`, `DriveView`). Under `repo`
a read passes the product ref (or the PR's head oid) as `commit=`; under quiet and
stealth the view reads its own ref and the product ref names nothing there.

<!-- fr:journal kind=discovery scope=plan id=p2-pin-tests-t3 created=2026-12-07T23:09:37+00:00 phase=2 -->
### p2-pin-tests-t3 · discovery · P2.T3.S1 are pins, the GREEN of P2.T3.S2 is empty (phase 2)

Once task 1 mapped `ViewUnreachable` to `TriageError`, `release_cmd.owed_rows_reader`
(which already returns None on a `TriageError`) and `triage_drive_loose._read` (which
reports a repo-level `TriageError` once per repo) needed no change.
`test_under_quiet_the_owed_rows_reader_reads_the_fr_branch` and
`test_an_unreadable_fr_branch_reads_unknown` passed on first run and stand as pins.

<!-- fr:journal kind=discovery scope=plan id=p2-drift-through-clone created=2026-12-07T23:09:37+00:00 phase=2 -->
### p2-drift-through-clone · discovery · drift reads the cursor through the driver's clone, not the forge (phase 2)

The drift check used to read each cursor named in the PR's diff through the forge
(`read_file_at_ref`). It now reads the run cursor of the head branch from the clone's view
(`drift.cursor_for`, `branch_cursors`; under `repo` at the PR's head oid). A repo with no
clone is reported once and skipped. The driver-level drift tests serve the cursors through a
fake view (`_views` autouse fixture); the forge `read_file_at_ref` fake is no longer reached.

<!-- fr:journal kind=discovery scope=plan id=p2-anchor-views created=2026-12-07T23:09:37+00:00 phase=2 -->
### p2-anchor-views · discovery · collect_facts takes anchor_views, the clone lookup for an off-branch anchor (phase 2)

`collect._anchor_pr` falls back to `runview.intent_anchor(view, head_ref)` (spec, spec
journal, plan `_meta.yaml`, debug journal) only when the diff names none and the repo's view
is not `repo`; with no clone the anchor stays "no matching intent file". The lookup is
`anchor_views`, threaded through `collect_facts`, `collect_into` and `recollect` like
`cursor_at`, and filled by `WaveDriver.view_of_repo`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-07T23:09:37+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the ledger's reads were rewritten onto the view in one pass (read_cursors, the snapshot helper, closeout_read); no duplicated or dead code was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-07T23:09:37+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the diff-based drift path (cursor_paths, pick_cursor) was deleted in the green step itself, and the readers share runview's two helpers; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=p2-review-substitutions created=2026-12-07T23:25:23+00:00 phase=2 -->
### p2-review-substitutions · discovery · phase 2 review: a drive pass is not scenario-able, drift now needs a clone, and the exit's config comes from the config space (phase 2)

p2-r4: a drive pass needs a forge; the scenario stays release status, and the driver's loose-ledger read is covered end to end on a real quiet clone (test_the_drivers_loose_ledger_reads_the_quiet_row_and_refuses_without_origin_fr). The cloud-triage-version-drift scenario now serves cursors from the clone's commit (DRIFT_HEAD) since drift reads the clone's view, not the forge. p2-r1: ConfigSpace.snapshot copies fr-config's tip into the exit's snapshot, dropping its placement switch. p2-r9: intent_anchor's up to four listings per anchorless non-repo PR are kept (bounded, once per collect); the plan read is narrowed with view.files(below=) and the view is cached per repo per pass.
