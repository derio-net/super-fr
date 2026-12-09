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

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · under quiet the ledger's exit overlays configuration from the product ref, which holds no .fr/ (phase 2)

Remap, gates off, repo strategies and the runbook were ignored under quiet, so R4's 'as under repo' failed. The plan step prescribed the product-ref overlay.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · cursor-named spec and plan paths were not held to their kind directories (phase 2)

A cursor on the unreviewed fr branch could copy fr-branch files into configuration locations of the snapshot, around the reviewed fr-config tier. Raised by the automated security review (S2) and confirmed by the reviewer; '..' and absolute paths were already neutralised.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=out -->
### p2-r3 · finding [open] (reviewer: out of scope) · the ledger reads the fr branch tip under quiet, not a commit anchored to the merged PR (phase 2)

Raised by the automated security review (S1).

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · quiet-readers.sh covers only fr release status, not fr triage drive pass (phase 2)

P2.T3.S3 asks for both, and the refusal without origin/fr.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · the blockers test asserted a tautology on an empty journal (phase 2)

test_triage_ledger_quiet.py:92-103 could not fail.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · the drift driver test's read assertion was built by the fixture itself (phase 2)

test_triage_drift.py:259-262, 327-330 could not fail.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · _drift listed the run cursors up to three times and the third read escaped the try (phase 2)

Up to 9 git processes per batch; a ViewUnreachable escaped _drift. drift.py's docstring named the deleted pick_cursor.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Checkout.view() SettingsError unmapped at two queue sites; view_of_repo turned it into no clone (phase 2)

wave_driver_queue.py:654, :714; wave_driver_reach.py:195-208.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · avoidable reads: every live plan per batch, view rebuilt per call, up to four anchor listings (phase 2)

plan_overlap.py:155; wave_driver_reach.view_of_repo; runview.intent_anchor.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-07T23:58:26+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · with no clone the off-branch anchor read 'no matching intent file' instead of unread (phase 2)

collect.py:453-459; P2.T2.S2 asks for unread.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-07T23:58:26+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 10 findings (9 in scope, 1 out); all in-scope fixed, two with a part refuted (phase 2)

Independent reviewer over b7021d52a..eeb203edd against spec R4, the d-review-view trust model and plan phase 2, also weighing the automated security review's S1 and S2. Fixes in 9f6ab1f57..7f35e25e2; fast tier green after the last commit (15337 passed, 119 skipped).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: under quiet the ledger's exit overlays configuration from the product ref, which holds no .fr/ (phase 2)

Under quiet and stealth the exit's .fr/ and runbook come from the config space tip (ConfigSpace.snapshot); test test_the_exit_reads_the_configuration_of_the_config_space (9f6ab1f57).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: cursor-named spec and plan paths were not held to their kind directories (phase 2)

_within refuses a spec outside spec/spec-archived and a plan outside plan/plan-archived before the snapshot; test test_a_cursor_naming_a_path_outside_its_kind_directory_is_refused, both readers (9f6ab1f57).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=open resolves=p2-r3 out_of_scope=true -->
### p2-r3-resolved · finding [out-of-scope] · resolves p2-r3: the ledger reads the fr branch tip under quiet, not a commit anchored to the merged PR (phase 2)

Not caused by this change: the spec (section D, the fr branch stays unreviewed) and decision d-review-view make the fr branch tip the source of a quiet feature's artifacts, and R4's rows-walked pass needs walks that land on fr after the merge, so anchoring the read to the merge-time fr commit would break R4. For a merged PR outside a batch, _run_text already checks the cursor records that PR.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: quiet-readers.sh covers only fr release status, not fr triage drive pass (phase 2)

The driver's ledger read is proven end to end on a real quiet clone, reading the row and refusing without origin/fr: test test_the_drivers_loose_ledger_reads_the_quiet_row_and_refuses_without_origin_fr. A drive pass inside the scenario would need a fake gh with captured routes for that repo, so the scenario stays on fr release status (discovery p2-review-substitutions).

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: the blockers test asserted a tautology on an empty journal (phase 2)

test_with_blockers_the_plan_and_its_ops_are_read_from_the_fr_branch asserts the exact blockers, one op and one unwalked row (bdf63acda).

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: the drift driver test's read assertion was built by the fixture itself (phase 2)

The drift test asserts the reads a recording FakeView.asked saw, kind, branch and head commit per read.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: _drift listed the run cursors up to three times and the third read escaped the try (phase 2)

_drift reads the run files once inside the try and passes them to cursor_for and branch_cursors; read count asserted in test_a_pass_rehomes_only_the_run_on_another_major_once; docstring fixed (40e7591f3).

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Checkout.view() SettingsError unmapped at two queue sites; view_of_repo turned it into no clone (phase 2)

Both queue sites go through _run_found/_batch_run, which catch the view's SettingsError; view_of_repo raises a TriageError with the reason; test test_a_view_that_cannot_be_made_is_said_with_its_reason_not_as_no_clone.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: avoidable reads: every live plan per batch, view rebuilt per call, up to four anchor listings (phase 2)

view.files(below=) reads one plan folder (test_files_below_reads_only_that_folder_of_the_kind) and the view is cached per repo per pass. intent_anchor's up to four listings are kept: it runs once per anchorless PR per collect, after forge calls that cost far more.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-07T23:58:26+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: with no clone the off-branch anchor read 'no matching intent file' instead of unread (phase 2)

With no clone the reason is 'no clone of <repo>: intent not read'; test test_a_quiet_prs_anchor_is_its_spec_when_the_diff_names_none.

<!-- fr:journal kind=discovery scope=plan id=p3-owed-scratch-tree created=2026-12-08T01:45:43+00:00 phase=3 -->
### p3-owed-scratch-tree · discovery · the owed predicates run over each merged feature's tree laid out in a scratch directory (phase 3)

Outside `repo`, `closeout.owed_artifacts` reads the kinds the predicates use
(journal, spec, spec-archived, plan-archived, run) of every feature through
`view.every`, lays each merged feature's files out as under `repo` in a temporary
directory and runs the existing `_owed_*` predicates on it with every file counted as
on the ref (a merged feature is on the default ref by definition, R17). `repo` is
untouched. `Owed` gains `feature` (empty under `repo`); its `path` is in the feature's
root and `clear` is `fr archive --branch <owner>`. `fr archive --all` skips an owed
item that has a feature, since it is refused outside `repo` anyway. A feature whose
`merged:` record agrees (archived) is left out, as `_feature_sweep` does.

<!-- fr:journal kind=discovery scope=plan id=p3-features-scratch-files created=2026-12-08T01:45:43+00:00 phase=3 -->
### p3-features-scratch-files · discovery · gate backfill's file-based readers get a view-read file through a per-process scratch directory (phase 3)

`find_spec`, `_plan_dir` and `render._unticked` return paths their callers read as
files. `gatebackfill/features.py` writes what the view returned into one scratch
directory per process (`<kind>/<feature id>/<name>`, removed at exit) and answers its
path, so no caller changed shape and no worktree is read. History for a plan
(`_age_days`, `by_commit`'s `first_add`) is asked of `view.repo` and `view.ref` with
the feature prefix on the path. `by_commit` outside `repo` maps the plan to a PR
through the feature's `OWNER` branch (`prs_by_head`), because the fr branch holds no
merge commit. `run.cursors.every_cursor` is the every-feature cursor read;
`all_cursors`, `find_run` and `locate_run` still mean this checkout's run.

<!-- fr:journal kind=discovery scope=plan id=p3-usage-every-feature created=2026-12-08T01:45:43+00:00 phase=3 -->
### p3-usage-every-feature · discovery · usage compare and backfill read by the owning feature, writes land below it only (phase 3)

`fr/usage/features.py` memoises `view.every(kind)` per (repo, commit, kind), so a
compare over many runs reads each kind once; `ArtifactView.tip()` names the commit.
`compare` loads a run's cursor, usage file, plan folder and plan journal from the
feature that holds the run; `backfill` and `refresh_archived` read every feature's
archived cursors and write a missing usage file to
`<feature root>/docs/superpowers/implemented/usage/` in the placement worktree
(`paths.feature_root` of that feature) and nowhere else; a file already in the
working tree counts as existing, so a second run writes nothing.

<!-- fr:journal kind=discovery scope=plan id=p3-debt-merge-age-pin created=2026-12-08T01:45:43+00:00 phase=3 -->
### p3-debt-merge-age-pin · discovery · the merge age of an archivable plan already came from the feature's merge commit (phase 3)

`compute` already dated an archivable plan by `sweep.merged_commits` (the merge
commit `merged_features` gives), so the quiet merge-age test of P3.T1.S1 passed on
first run and stands as a pin; the stale loop still uses the plan path's history in
the placement repository for an unmerged plan, which has no merge commit.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-08T01:45:43+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the journal, spec and run reads were rewritten onto the view in the green step, and the owed predicates are reused unchanged over a scratch tree, so no duplicated or dead code was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-08T01:45:43+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

each reader gained one view branch beside its unchanged repo branch, with the shared lookups in gatebackfill/features.py; nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · closeout wrote view tree paths into scratch with no containment check; the view's listing rejected no unsafe component (phase 3)

closeout.py:556-558 wrote (root / rel) for every file of view.every(); view._ls returned ls-tree names as they are, so a crafted tree on origin/fr with a '..' or '.git' component could write outside the scratch root. Raised by the automated security review and confirmed by the reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · gatebackfill features.materialised wrote kind/feature/name/rel from the tree unchecked (phase 3)

gatebackfill/features.py:71-76, same class as p3-r1. Raised by the automated security review and confirmed by the reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · a journal's raw directory name was printed unquoted as --scope in a copyable fr journal resolve command (phase 3)

gatebackfill/trackers.py:221-223 fell back to the parent directory name, which the unreviewed fr branch controls. Raised by the automated security review and confirmed by the reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · owed predicates under quiet judged done by the repo-shaped implemented/ layout and omitted the live plan kind (phase 3)

closeout._owed_in_features: a merged quiet feature's spec read as a false 'held live (spec)' and its owed spec, journals and run never fired; the test fixture planted plan-archived, a folder quiet never writes.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · usage backfill under quiet read only run-archived, so a feature merged after the move was never backfilled (phase 3)

usage/backfill.py:85-99: a silent zero; the fixture planted run-archived.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · printed commands named a deleted scratch spec path (also posted to tracker bodies) and paths absent from the caller's checkout (phase 3)

candidates.find_spec returned the /tmp materialised path, printed by render.py and trackers.py; plan and journal commands named paths the caller's checkout does not hold under quiet.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-08T02:34:46+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · tracker bodies printed gate pass --run <id> for another feature's run, which gate pass refused (phase 3)

gate_cmd._run_for resolved --run through find_run, this checkout only.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-08T02:34:46+00:00 phase=3 -->
### review-p3 · review · phase 3 review: 7 findings, all in scope, all fixed (phase 3)

Independent reviewer over the phase 3 code against spec R5 and plan phase 3, also weighing three automated security findings (all confirmed: p3-r1, p3-r2, p3-r3). The reviewer had no shell and reviewed the files' end state rather than the diff. Fixes in 4619f6701..37f013a4a; fast tier green after the last commit (15734 passed, 119 skipped).

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: closeout wrote view tree paths into scratch with no containment check; the view's listing rejected no unsafe component (phase 3)

view._ls refuses (ViewUnreachable) any component that is empty, '.', '..' or casefolds to .git, so every, files, features and snapshot inherit it; closeout also checks resolve().is_relative_to(root) before each write. Tests test_p3_r1_a_tree_path_that_leaves_the_root_or_plants_dot_git_is_refused (a real crafted tree) and test_p3_r1_a_tree_path_leaving_the_scratch_root_is_refused_by_the_consumer (4619f6701, 4df4963d9).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: gatebackfill features.materialised wrote kind/feature/name/rel from the tree unchecked (phase 3)

materialised checks unsafe_path and is_relative_to on the scratch root; test test_p3_r2_a_materialised_file_cannot_leave_the_scratch_directory (3b1ec60e9).

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: a journal's raw directory name was printed unquoted as --scope in a copyable fr journal resolve command (phase 3)

A journal whose directory is no known scope is skipped and the printed scope is shlex-quoted; test test_p3_r3_a_journal_in_a_directory_that_is_no_scope_prints_no_command (3b1ec60e9).

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: owed predicates under quiet judged done by the repo-shaped implemented/ layout and omitted the live plan kind (phase 3)

plan is a feature kind; a merged quiet feature with no merged record owes its live spec, journals and run, cleared by fr archive --branch, and no spec reads as held. The fixture now has the quiet shape; test test_p3_r4_a_merged_quiet_feature_with_a_live_plan_is_owed_not_held (4df4963d9).

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: usage backfill under quiet read only run-archived, so a feature merged after the move was never backfilled (phase 3)

Under quiet a run of a feature merged_features reports merged counts as archived (legacy run-archived still read); quiet-shaped fixture; test test_p3_r5_the_run_of_a_feature_merged_after_the_move_is_backfilled_not_silently_skipped (5abda316e).

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: printed commands named a deleted scratch spec path (also posted to tracker bodies) and paths absent from the caller's checkout (phase 3)

Printed commands name <spec> or <plan-dir> plus a comment naming the owning feature and branch, never a scratch path; test test_p3_r6_a_printed_command_never_names_a_scratch_path (3b1ec60e9).

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-08T02:34:46+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: tracker bodies printed gate pass --run <id> for another feature's run, which gate pass refused (phase 3)

_run_for falls back to every_cursor when find_run misses; test test_p3_r7_the_run_a_backfill_command_names_resolves_for_the_gate_pass (37f013a4a).

<!-- fr:journal kind=decision scope=plan id=p4-ledger-slug-to-feature created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-ledger-slug-to-feature · decision · A spec slug names a merged feature by the fragment or spec that feature holds at the placement ref (phase 4)

`fr.placement.ledger.target` maps `--feature <slug>` to the feature whose root holds
`<slug>.yaml` (fragment) or `<slug>[-design].md` (spec), read through the artifact
view. A slug no other feature holds stays on today's path (the caller's own root);
a feature that holds it but has not merged is refused, naming its branch.

<!-- fr:journal kind=decision scope=plan id=p4-ledger-verb-path-only created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-ledger-verb-path-only · decision · Ledger routing applies to the verb path (run_id None), never to a run's step record (phase 4)

`apply_record` routes to a ledger root only for `fr acceptance set-status/amend`
without a run; a run's step record keeps writing its own feature's fragment, which
is pending on its own branch until it merges.

<!-- fr:journal kind=decision scope=plan id=p4-ledger-order-by-record-time created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-ledger-order-by-record-time · decision · A ledger amendment is ordered by its fr commit's time against the product's first-parent line (phase 4)

Position = (first-parent index of the last product commit at or before the fr
commit's time, floored at the feature's merge position, 1, commit time, commit
index); frozen amendments are (pos, 0, 0, 0). Placing every ledger amendment only
"after the feature's frozen ones" would let a later-merged feature's frozen
amendment overwrite a walk that was recorded before it merged (and contest it
wrongly). The R17 base/contested rules run unchanged over that order.

<!-- fr:journal kind=decision scope=plan id=p4-gated-walk-every-instance created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-gated-walk-every-instance · decision · A ledger walk on a gated row counts only when every held instance of its gate is passed (phase 4)

The fold cannot tell which environment instance a ledger walk belongs to, so it is
conservative: a PR holding instances of the gate must have all of them passed; a PR
holding none needs `gate:<g>-passed`. Unread labels (no forge, a failed read) keep
the row as it was with a notice saying they could not be read.

<!-- fr:journal kind=decision scope=plan id=p4-move-carries-ledger created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-move-carries-ledger · decision · A placement move to repo appends a feature's ledger amendments to its fragment; gate-passes.yaml is not carried (phase 4)

`_carry_ledger` appends each ledger fragment's amendments after the frozen ones in
the feature's same-named fragment (created with no rows when absent) and refuses any
other ledger file, except `gate-passes.yaml`, which repeats the merged PR's
gate-pass comments (the forge stays the gate ledger). After a move to `repo`, a
carried walked amendment no longer faces the label check: the repo fold has no
ledger to gate.

<!-- fr:journal kind=decision scope=plan id=p4-walks-owed-closeout created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-walks-owed-closeout · decision · An owed gate closes no issue its rows cite, and an untagged step falls to the run's effective gate (phase 4)

`_collected_member` excludes an owed gate's rows from the issues the close-out PR
closes, since their walks are still owed and the tracker carries them. `ran_steps`
gives an untagged step the effective gate `fr.ops.testplan.effective_step_gate`
would (devops when it passed, else tester), reading the merged PR's passed gates
as the run's exit gates. `--walks owed` on `fr gate pass` is held only by ops,
never by the gate's rows or steps.

<!-- fr:journal kind=discovery scope=plan id=p4-fragment-kind-second-home-no-bump created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-fragment-kind-second-home-no-bump · discovery · The acceptance-fragment kind gained the ledger locator with no version bump (phase 4)

No file changed shape: a ledger fragment is an ordinary fragment with no rows, and
an older fr never lists `ledger/`, so it refuses nothing. The kind lists the ledger
locator first and the feature-root locator last (`locators`, content stamp, order
meaningless) with a `roots` callable; `validate_fragment` refuses rows in a ledger
root.

<!-- fr:journal kind=discovery scope=plan id=p4-t1-red-only created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-t1-red-only · discovery · P4.T1.S1's "today's behaviour first" substep was not run on its own (phase 4)

The wanted-behaviour tests were written directly and seen to fail (RED) before the
ledger root existed; the separate pass-on-today's-code substep was skipped.

<!-- fr:journal kind=discovery scope=plan id=p4-files-at-refuses created=2026-12-08T04:58:53+00:00 phase=4 -->
### p4-files-at-refuses · discovery · Owed p1-r6 done: files_at raises ViewUnreachable on an unreadable ref (phase 4)

`fr.placement.merged.files_at` now refuses with ViewUnreachable when the pushed ref
is absent or the read fails, instead of returning {}; the fold turns it into a
FoldError. Test: tests/unit/test_placement_merged.py.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-08T04:58:53+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

fr.placement.ledger is new and holds the target and commit seam alone; apply.py's change is one branch on the verb path, and its fragment folder was later moved onto the resolver's `below` (tripwire) in the T4.S3 commit series

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-08T04:58:53+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the ledger read and the gate admission live in their own module, fr.acceptance.ledger_fold, so fold.py only gained the position normalisation and one admit hook; nothing duplicated to fold together

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-12-08T04:58:53+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

the three marker readers now share parse_gate_pass, which removed the prefix matching each kept; the gate-pass file model sits in fr.verification.gate_passes beside the marker it repeats

<!-- fr:journal kind=decision scope=plan id=p4-move-carries-only-what-the-fold-counts created=2026-12-08T05:21:42+00:00 phase=4 -->
### p4-move-carries-only-what-the-fold-counts · decision · A placement move carries exactly the ledger fragments and amendments the quiet fold counts, else refuses (supersedes p4-move-carries-ledger) (phase 4)

Supersedes p4-move-carries-ledger, which as built appended every ledger amendment and dropped ledger rows silently, so an unlabelled gated walk counted after a move to repo (review p4-r7). The move carries the fold's own verdict: the ledger fragments read_ledgers parsed and admitted, minus the amendments the gate condition refused, never bytes re-read from the moving ref. It refuses, naming each file or row and why, while any of a feature's ledger files was dropped or not read, or had an amendment kept out. gate-passes.yaml is still not carried: it repeats the PR's gate-pass record.

<!-- fr:journal kind=decision scope=plan id=p4-ledger-gate-judged-before-by-owner created=2026-12-08T05:21:44+00:00 phase=4 -->
### p4-ledger-gate-judged-before-by-owner · decision · The ledger gate is judged from the row before the amendment, with the owning PR's labels, failing closed (supersedes p4-gated-walk-every-instance) (phase 4)

Supersedes p4-gated-walk-every-instance after review p4-r1..r3. On a row whose strategy before the amendment names a post-merge gate, a ledger amendment that leaves a debt status or retires the row counts only when the merged PR owning the row has passed every instance of that gate it holds; one that changes verify never counts; a strategy that does not resolve counts as gated. The labels are the ledger feature's own only when that feature created the row or its frozen fragments amend it, else the owning feature's.

<!-- fr:journal kind=decision scope=plan id=p4-ledger-bad-files-dropped created=2026-12-08T05:21:46+00:00 phase=4 -->
### p4-ledger-bad-files-dropped · decision · A ledger file the fold cannot trust is dropped whole with a notice, never a FoldError (phase 4)

Review p4-r6: the fr branch is unreviewed, so a ledger fragment that defines rows, does not parse, names another repo or a feature its owner's frozen root does not hold, or sits nested or not as .yaml, is dropped with a notice (as an unreadable ledger root already was) and listed in Effective.ledger_dropped; raising would let one planted file break every view.

<!-- fr:journal kind=decision scope=plan id=p4-move-refuses-ledger created=2026-12-08T05:31:21+00:00 phase=4 -->
### p4-move-refuses-ledger · decision · A move away from quiet refuses while a ledger exists (phase 4)

Operator, 2026-12-08 (spec decision d-quiet-one-way: repo -> quiet is one-way, moving back to repo is not supported): a move away from quiet refuses while a ledger exists instead of carrying it. Supersedes p4-move-carries-ledger and p4-move-carries-only-what-the-fold-counts.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · ledger admission judged the post-amendment row and gated only the move to walked (phase 4)

fold.py:838 / ledger_fold.py:205-209: a ledger set-status that changed verify, moved a gated row to manual/ci/scheduled, or retired it cleared the gate with no label. Raised by the automated security review and confirmed.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · a gated ledger walk read the labels of the ledger's feature, not the row's owner (phase 4)

ledger_fold.py:210: one feature's passed label could walk another feature's row. Raised by the automated security review and confirmed.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · _row_gate failed open on StrategyError (phase 4)

ledger_fold.py:242-243. Raised by the automated security review; its working-tree half was refuted (usable_bytes reads only the reviewed configuration tip).

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · close-out trusted walks and tracker from any comment author (phase 4)

batch_closeout.py:308 gate_pass_read, used at triage_batch_cmd.py:2041. Raised by the automated security review and confirmed.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · pass_gate counted any author's marker as already posted (phase 4)

labels.py:313: a planted old-form marker suppressed fr's walks=owed comment. Raised by the automated security review and confirmed.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · ledger fragment rows entered the fold without admission; a bad ledger file could break every view (phase 4)

read_ledgers kept frag.rows (fold.py:645, :768). The automated security review added two cases folded in here: a parse failure, and a fragment naming another repo or feature.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · a move to repo carried walks the quiet fold refused and dropped ledger rows (phase 4)

placement/move.py:653 _carry_ledger. The automated security review added two follow-ups on the carry (validator differential, re-read of a moving ref). The operator then ruled the move back unsupported (spec decision d-quiet-one-way), which removes the carry.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · an unreadable placement ref let a merged feature's status change land in the caller's own root (phase 4)

placement/ledger.py:56 swallowed ViewUnreachable (R3).

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · with forge comments off, walks owed left no record close-out read (phase 4)

labels.py:313 comment=False; gate-passes.yaml was written but never read, so close-out recorded every step ran.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-08T06:14:04+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · rule, explainer and reference named gate:<gate>-passed where the code requires every held instance's label (phase 4)

.claude/rules/acceptance-matrix.md, docs/explainers/fr-acceptance.md, docs/reference/acceptance-matrix.md.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-12-08T06:14:04+00:00 phase=4 -->
### review-p4 · review · phase 4 review: 10 findings, all in scope, all fixed (phase 4)

Independent reviewer over dcdf29d..610f6858b against spec R6, R7 and plan phase 4, weighing five automated security findings (four confirmed, one partly). Three more automated findings on the fixes were folded into p4-r6 and p4-r7. The reviewer confirmed the gate-pass kind is born correctly and the ledger locator needs no stamp bump. Fixes in 5b996e766..f78d60d80; fast tier green on eb079afca (18014 passed, 119 skipped).

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: ledger admission judged the post-amendment row and gated only the move to walked (phase 4)

The gate is judged from the pre-amendment row; every op that clears a debt status or retires a gated row needs the label; a change to verify is refused. Tests test_p4_r1_every_ledger_change_that_clears_a_gated_row_needs_the_label and test_p4_r1_a_ledger_amendment_never_moves_a_gated_rows_strategy (5b996e766).

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: a gated ledger walk read the labels of the ledger's feature, not the row's owner (phase 4)

Labels come from the PR owning the row unless this feature created or amended it. Test test_p4_r2_a_ledger_root_cannot_clear_another_features_row_with_its_own_label (5b996e766).

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: _row_gate failed open on StrategyError (phase 4)

A StrategyError fails closed with a notice. Test test_p4_r3_a_strategy_that_does_not_resolve_fails_closed (5b996e766).

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: close-out trusted walks and tracker from any comment author (phase 4)

gate_pass_read trusts only viewer_login() or trusted_author comments. Test test_p4_r4_a_strangers_gate_pass_marker_sets_neither_evidence_nor_walks (07c05cc27).

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: pass_gate counted any author's marker as already posted (phase 4)

Only fr's own identical marker stands for the pass. Test test_p4_r5_only_fr_s_own_identical_marker_stands_for_the_pass (f748b57c4).

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: ledger fragment rows entered the fold without admission; a bad ledger file could break every view (phase 4)

read_ledgers drops, with a notice, a fragment with rows, a file that does not parse, a fragment naming another repo or feature, and nested or non-yaml files. Tests test_p4_r6_a_ledger_fragment_that_defines_rows_is_dropped_with_a_notice, test_p4_r6_a_ledger_file_that_does_not_parse_is_dropped_with_a_notice, test_p4_r6_a_ledger_fragment_naming_another_identity_is_dropped_with_a_notice (5b996e766, 466957c0b).

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: a move to repo carried walks the quiet fold refused and dropped ledger rows (phase 4)

Per operator decision d-quiet-one-way, a move away from quiet refuses while any merged feature has a ledger on fr, naming the features, before any state is written; the carry code is removed (plan decision p4-move-refuses-ledger). Test test_p4_r7_a_move_to_repo_refuses_while_a_feature_has_a_ledger (eb079afca).

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: an unreadable placement ref let a merged feature's status change land in the caller's own root (phase 4)

_features_of_slug raises LedgerRefused naming the placement and ref. Test test_p4_r8_an_unreadable_placement_ref_refuses_never_writes_to_the_own_root (5b996e766).

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: with forge comments off, walks owed left no record close-out read (phase 4)

Close-out reads ledger/<fid>/gate-passes.yaml as a source of owed; --walks owed is refused when comments are off and no quiet ledger record can be written. Tests test_p4_r9_walks_owed_with_comments_off_and_no_ledger_is_refused, test_p4_r9_under_quiet_with_comments_off_the_ledger_records_owed_before_the_swap, test_p4_r9_owed_comes_from_the_latest_comment_or_the_ledger_record, test_p4_r9_the_closeout_read_takes_owed_walks_from_the_ledger_root (c55eff28b).

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-08T06:14:04+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: rule, explainer and reference named gate:<gate>-passed where the code requires every held instance's label (phase 4)

The three pages name every held instance's passed label; test tests/unit/test_ledger_gate_wording.py (302a75c14).

<!-- fr:journal kind=decision scope=plan id=p5-one-commit-under-the-lock created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-one-commit-under-the-lock · decision · A quiet close-out writes everything inside atomic_push's record callback (phase 5)

The journal write-backs of filed findings, the `merged:` record, `record_head` and the
feature's repriced usage files are written and committed inside the `record()` callback
`git_policy.push.atomic_push` runs under `quiet.fr_worktree_lock`, so the close-out is one
commit and one push of `fr`. A refused push takes the commit back and restores the files,
and the refusal says nothing of it is left on `fr`. A record that IS committed on local
`fr` but missing at the ref (an earlier push refused, or an `fr archive --branch`) is pushed
by the next call, which then answers `already`.

<!-- fr:journal kind=decision scope=plan id=p5-held-versus-refused created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-held-versus-refused · decision · Held is a state, refused is an error (phase 5)

`close_out` returns `held` (CLI exit 1, each reason and its `fr closeout outcome` command,
nothing written) for what a person resolves: a step with no outcome, an unreadable cursor,
spec or journal, a filing failure, no forge configured. It raises `CloseOutRefused` (exit 2)
for what is wrong with the call: repo placement, an unsafe or unknown feature id, a feature
that has not merged, a filed journal path outside the feature root.

<!-- fr:journal kind=decision scope=plan id=p5-stealth-issues created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-stealth-issues · decision · Stealth files findings exactly as repo does under forge.issues off (phase 5)

Stealth forces `forge.issues: off` (QUIET_FORGE, R24: nothing of fr reaches the target), so
"exactly as the repo close-out" is the repo close-out under that setting: nothing filed, the
findings stay in the journal, and the close-out says so in a notice. The parity test
compares against `fr archive --issues`' own code (`archive_issue_args`, `select`,
`file_open_ends`) on a repo fixture with the same journal text, under issues on (quiet) and
off (stealth).

<!-- fr:journal kind=decision scope=plan id=p5-nothing-to-walk-rule created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-nothing-to-walk-rule · decision · No detector existed; a step whose text starts with Nothing to walk is n/a (phase 5)

`fr.spec.declares_nothing_to_walk` reads the step text after its tag and pointers
(`TestPlanStep.text`) and matches a leading `Nothing to walk`, case-insensitively.
`deliver` (a `pr`-emitting step resolved done) appends `test-plan-step-<n>` as n/a for each
such step without an outcome, and leaves a recorded one alone. Documented on
docs/explainers/fr-exit-gates.md.

<!-- fr:journal kind=discovery scope=plan id=p5-t3-tests-were-pins created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-t3-tests-were-pins · discovery · T3's RED tests passed on first run (phase 5)

The findings path (#1883) and the per-feature usage filter were built during T1 GREEN,
because the T1 test already required the finding to be filed; the T3 tests therefore went
green at once and act as pins (quiet and stealth parity, b byte-identical, repricing from b
writes below a only). `usage.backfill.refresh_archived` gained `feature=` and refuses a
target not below its owner.

<!-- fr:journal kind=discovery scope=plan id=p5-no-pending-readers created=2026-12-08T10:24:04+00:00 phase=5 -->
### p5-no-pending-readers · discovery · No PENDING_READERS entry was converted in this phase (phase 5)

closeout.py was never listed; the remaining entries (acceptance fold, archive,
acceptance_cmd, push_cmd, isolation local/preserve) are untouched by phase 5. The row
closeout-no-pr stays unwired until phase 8 wires the driver and gate walkers to close_out;
closeout-held-is-loud's "not started again until the cause changes" is the driver's hold
key, also phase 8.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-08T10:24:04+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

close_out was built from the parts that exist (archive_followups.ends_of and file_open_ends, placement.merged.parse_cache/append_record, ledger.commit_stealth), each extracted as it was needed during GREEN; nothing duplicated was left to fold after it went green

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-12-08T10:24:04+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

the held result is one dataclass and one branch of the CLI, and the deliver rule is one detector in fr.spec plus one write in run/deliver.py; neither left duplication or a seam to clean

<!-- fr:journal kind=decision scope=plan id=p5-closeout-record-and-lock created=2026-12-08T10:41:39+00:00 phase=5 -->
### p5-closeout-record-and-lock · decision · Supersedes p5-one-commit-under-the-lock: only the close-out's own record answers already, and its second read, filing and writes run under the lock (phase 5)

Review p5-r1, p5-r3, p5-r6, p5-r8 withdraw the part of p5-one-commit-under-the-lock that read any merged: record (an fr archive --branch one included) as closed out. Only a record the close-out wrote (closeout: true on the merged.yaml record) answers already. merged.yaml is no registered artifact kind, and every reader (parse_cache, the placement move's validator) reads only merged/head/pr, so the optional flag reads under every released fr: no stamp, no migration. Under quiet, inside atomic_push's record() (the fr worktree lock): read the local record again (a second close-out answers already), check every finding's journal entry is on disk (else refuse before any issue, naming git merge --ff-only origin/fr), file the findings, then write and commit; one push. Under stealth the same runs in commit_and_push's commit step under the tracking worktree's lock, and a refused push restores the same files. A close-out record committed but not pushed is pushed by the next call, which answers already. Two hosts racing still each hold only their own lock: the filing dedups by its marker, and merged.yaml then holds two equal close-out records, which read as one.

<!-- fr:journal kind=decision scope=plan id=p5-review-holds-and-names created=2026-12-08T10:41:42+00:00 phase=5 -->
### p5-review-holds-and-names · decision · Phase 5 review: a gate's step is never n/a at deliver; a run is named by its checked file name; a spec-less run holds; filed issues are named (phase 5)

p5-r2: declares_nothing_to_walk holds only for a step no gate owns (no gate tag, no op or probe pointer) that starts with the words Nothing to walk on a word boundary. p5-r5: the run id in a printed fr closeout outcome command is the cursor's file name, checked by validate_run_id and shell-quoted; a cursor whose run: field disagrees holds. p5-r7: a run with no emitted spec is checked against its plan's _meta.yaml spec; one naming none holds, except a debugging run (emits debug; no Test Plan) or a repo with the Test Plan off. p5-r4: a hold or refusal after filing names the issues it filed (CloseOutRefused.filed, CloseOut.filed) and says nothing was recorded on the placement branch; the next run reuses them by their marker.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · a merged record written by fr archive --branch made close_out answer already, skipping the outcome check and the filing (phase 5)

closeout.py _closed_already: under quiet archive_cmd._record_merged appends merged.yaml with no Test Plan check and no filing, so R9/R11 were bypassed for that feature.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · Nothing to walk n/a applied to gate-tagged steps and could discharge a post-merge gate (phase 5)

spec.py declares_nothing_to_walk ignored step.gate; deliver's n/a entry counted as the step's outcome in ops.holds. The prefix also lacked a word boundary.

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · concurrent close-outs duplicated issues, merged records and deferrals (phase 5)

The already check and filing ran outside fr_worktree_lock; merged.append_record does not dedup.

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · a filing hold or refused push after filing had created issues while CLI and docs said nothing was written (phase 5)

closeout_cmd.py held output, 01-fr-goal.md and AGENTS.md; result.filed was not printed.

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r5 · finding [open] (reviewer: in scope) · held output printed --run from an unvalidated cursor field (phase 5)

closeout.py _read_feature used state.run from the fr branch in a pasteable command.

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r6 · finding [open] (reviewer: in scope) · write_back raised StopIteration when the local fr worktree lagged origin/fr (phase 5)

archive_followups.py next() with no default, after issues were already filed.

<!-- fr:journal kind=finding scope=plan id=p5-r7 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r7 · finding [open] (reviewer: in scope) · a run cursor with no emitted spec got no Test Plan check and no notice (phase 5)

closeout.py _read_feature failed open.

<!-- fr:journal kind=finding scope=plan id=p5-r8 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r8 · finding [open] (reviewer: in scope) · stealth wrote outside the lock and a crash-left local commit answered already forever (phase 5)

closeout.py _commit_close_out stealth branch never pushed a pending tracking commit.

<!-- fr:journal kind=finding scope=plan id=p5-r9 created=2026-12-08T11:34:08+00:00 phase=5 state=open review_scope=in -->
### p5-r9 · finding [open] (reviewer: in scope) · the deliver n/a rule had no test outside the repo placement (phase 5)

tests/unit/test_run_deliver_nothing_to_walk.py covered repo only.

<!-- fr:journal kind=review scope=plan id=review-p5 created=2026-12-08T11:34:08+00:00 phase=5 -->
### review-p5 · review · phase 5 review: 9 findings, all in scope, all fixed (phase 5)

Independent reviewer over 542d153..931c5aa59 against spec R8-R12 and plan phase 5. It confirmed one commit and one push under the lock, safe path segments for ids read from the branch, issue reuse trusting fr's own account only, safe_load, no third-party names, and the other three plans untouched. Fixes in 7ea70d762, e74f73753, 0d91b76b3, a3c8e59d7 with plan decisions p5-closeout-record-and-lock and p5-review-holds-and-names; fast tier green on 0d91b76b3 (18720 passed, 119 skipped).

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: a merged record written by fr archive --branch made close_out answer already, skipping the outcome check and the filing (phase 5)

The close-out's merged record carries closeout: true and only that answers already; an archive --branch record no longer counts (7ea70d762). merged.yaml is no registered kind and its readers ignore unknown keys.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: Nothing to walk n/a applied to gate-tagged steps and could discharge a post-merge gate (phase 5)

A step with a gate tag, op or probe pointer is never n/a, and the match ends on a word boundary; tagged cases asserted False in test_run_deliver_nothing_to_walk.py; fr-exit-gates.md updated (e74f73753).

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: concurrent close-outs duplicated issues, merged records and deferrals (phase 5)

The re-read, filing and writes run under the placement lock; a second close-out answers already with no second issue or record (7ea70d762). A cross-host race leaves the marker dedup keeping issues single.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: a filing hold or refused push after filing had created issues while CLI and docs said nothing was written (phase 5)

Filed issues are printed on held and on refused; CLI, 01-fr-goal.md and AGENTS.md say nothing recorded on the placement branch (7ea70d762, 0d91b76b3).

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r5 -->
### p5-r5-resolved · finding [fixed] · resolves p5-r5: held output printed --run from an unvalidated cursor field (phase 5)

The run id comes from the checked cursor file name, validate_run_id and shlex.quote; a disagreeing run field holds (7ea70d762).

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r6 -->
### p5-r6-resolved · finding [fixed] · resolves p5-r6: write_back raised StopIteration when the local fr worktree lagged origin/fr (phase 5)

A missing local journal entry refuses before any filing with CloseOutRefused naming git merge --ff-only origin/fr (7ea70d762).

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r7 -->
### p5-r7-resolved · finding [fixed] · resolves p5-r7: a run cursor with no emitted spec got no Test Plan check and no notice (phase 5)

Falls back to the plan's _meta.yaml spec; a run naming no spec holds, except a debug run or a repo with the Test Plan off (7ea70d762).

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r8 -->
### p5-r8-resolved · finding [fixed] · resolves p5-r8: stealth wrote outside the lock and a crash-left local commit answered already forever (phase 5)

Stealth writes run inside commit_and_push's commit step under the tracking lock; stealth.push_pending pushes an unpushed close-out commit on the next call (7ea70d762).

<!-- fr:journal kind=finding scope=plan id=p5-r9-resolved created=2026-12-08T11:34:08+00:00 phase=5 state=fixed resolves=p5-r9 -->
### p5-r9-resolved · finding [fixed] · resolves p5-r9: the deliver n/a rule had no test outside the repo placement (phase 5)

Quiet case added: the n/a entry is committed in the feature root on fr (a3c8e59d7).

<!-- fr:journal kind=decision scope=plan id=p6-export-prefix-kept created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-export-prefix-kept · decision · EXPORT_PREFIX stays, only to recognise old open export PRs (phase 6)

Old open `chore/triage-state-*` PRs are ordinary PRs to close; the prefix lives in batch_drive_types so operator_entries and settle/managed still recognise them.

<!-- fr:journal kind=decision scope=plan id=p6-landed-import-removed created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-landed-import-removed · decision · The landed-import mixin and its test are deleted as dead (phase 6)

It only ran when `export.path` was set; with the key refused it has no caller.

<!-- fr:journal kind=decision scope=plan id=p6-archive-mixin created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-archive-mixin · decision · Archive-conflict methods moved to wave_driver_archive.ArchiveConflictMixin (phase 6)

They lived in the deleted wave_driver_export.py; WaveDriver still needs them.

<!-- fr:journal kind=decision scope=plan id=p6-export-field-none-only created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-export-field-none-only · decision · TriageConfig.export stays as a None-only field with a refusing validator (phase 6)

Old facts.json dumps `export: null` and must still load; a set value is refused naming fr-triage/<scope-id>.

<!-- fr:journal kind=decision scope=plan id=p6-pinned-link-head created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-pinned-link-head · decision · Section links pin the HEAD of the feature root's git toplevel (phase 6)

Under repo that is the PR head; under quiet it is the fr commit below features/<fid>/, which deliver pushes just before rendering.

<!-- fr:journal kind=decision scope=plan id=p6-quiet-discharge-from-root created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-quiet-discharge-from-root · decision · Under quiet the owed-discharged section lists issues the feature root's journals closed at resolve (phase 6)

Line form `Closed when resolved, not at merge: <owner/repo>#<n> (<entry id>)`, no closing keyword; still Not applicable when there are none.

<!-- fr:journal kind=discovery scope=plan id=p6-save-exports-dead created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-save-exports-dead · discovery · save_exports in triage/batch.py, the Export model and the export queue kind are now only event readers (phase 6)

Kept so old judgements still load; the manual `fr triage state export|import` commands remain. Removing them is cleanup plan work.

<!-- fr:journal kind=discovery scope=plan id=p6-docs-triage-removal-later created=2026-12-08T13:30:22+00:00 phase=6 -->
### p6-docs-triage-removal-later · discovery · docs/triage itself is removed by the cutover plan, not here (phase 6)

README now says it is a frozen copy; the export-drift stop row is no longer rendered.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-12-08T13:30:22+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

the task deleted code (export planning, execution, landed import) and moved the archive-conflict methods into their own mixin; nothing was left to clean

<!-- fr:journal kind=decision scope=plan id=p6-r1-rows-amended created=2026-12-08T13:50:10+00:00 phase=6 -->
### p6-r1-rows-amended · decision · p6-r1: 18 stale acceptance refs amended, three rows retired (phase 6)

Retired driver-imports-landed-state, drive-exports-finished-wave and export-drift-driver-need (R16 removes the capability); dropped the deleted levels from four rows, re-pointed the renamed tests; fr acceptance check --no-fetch exits 0. Fixes p6-r9 and p6-r7's row in the same pass.

<!-- fr:journal kind=decision scope=plan id=p6-r2-cut-keeps-required created=2026-12-08T13:50:12+00:00 phase=6 -->
### p6-r2-cut-keeps-required · decision · p6-r2: size cut touches only sections deliver never reads (phase 6)

_CUTTABLE = Test Plan, Plan, Shape, Review lenses, Tests; each cut line links its own file, else a plain pointer, never an empty link. Findings, Historical reviews, owed Closes lines and the rest are never cut, at any size.

<!-- fr:journal kind=decision scope=plan id=p6-r3-neutralise-pasted created=2026-12-08T13:50:15+00:00 phase=6 -->
### p6-r3-neutralise-pasted · decision · p6-r3: closing words in pasted spec text get backticked refs (phase 6)

Only the Requirements and Test Plan text is changed; fr's own Closes lines are untouched (tested both ways with closing_refs(as_github=True)).

<!-- fr:journal kind=decision scope=plan id=p6-r4-pushed-links-only created=2026-12-08T13:50:17+00:00 phase=6 -->
### p6-r4-pushed-links-only · decision · p6-r4: a link is printed only for a commit a remote branch holds, and never under stealth (phase 6)

git branch -r --contains HEAD must be non-empty and the artifact checkout's origin must equal the product's; otherwise no link.

<!-- fr:journal kind=decision scope=plan id=p6-r5-quiet-wording created=2026-12-08T13:50:20+00:00 phase=6 -->
### p6-r5-quiet-wording · decision · p6-r5: quiet line reworded to 'Settled by its journal resolution before merge' (phase 6)

No closing keyword; the quiet path emits no Closes line at all (discharge does not travel there, resolve closed the issue), so no open issue loses one; repo placement is unchanged.

<!-- fr:journal kind=decision scope=plan id=p6-r6-r8-verbatim-facts created=2026-12-08T13:50:22+00:00 phase=6 -->
### p6-r6-r8-verbatim-facts · decision · p6-r6, p6-r8: list-form requirements verbatim; old facts.json export key dropped on read (phase 6)

requirements_text uses the list walk's own first and last line; load_facts pops config.<repo>.export, the refusal stays for .fr/triage.yaml.

<!-- fr:journal kind=decision scope=plan id=p6-r10-r14-ladder created=2026-12-08T14:07:28+00:00 phase=6 -->
### p6-r10-r14-ladder · decision · p6-r10..r14: size ladder, spec decision, code spans, open fences, cut links (phase 6)

Cut ladder: cuttable sections, then Findings, then Requirements, then a PrBodyRefused naming forge.pr_body: minimal; Closes and historical lines never cut. Spec journal decision p6-r18-cut-rule records the rule (R18 wording amendment owed with d-quiet-one-way). Neutralising skips code spans and fenced lines; pasted blocks that leave a fence open become a pointer; Shape links <run>.shape.md, lenses and tests say the run's cursor.

<!-- fr:journal kind=finding scope=plan id=p6-r10 created=2026-12-08T14:17:06+00:00 phase=6 state=open review_scope=in -->
### p6-r10 · finding [open] (reviewer: in scope) · a cut body could still pass GitHub's 65,536 limit, with no re-measure or refusal (phase 6)

pr_body.py _cut_for_size; this run's body is 53,037 chars at phase 6.

<!-- fr:journal kind=finding scope=plan id=p6-r11 created=2026-12-08T14:17:06+00:00 phase=6 state=open review_scope=in -->
### p6-r11 · finding [open] (reviewer: in scope) · spec R18 still says every other section is cut; the p6-r2 rule was never recorded against the spec (phase 6)

spec line 141.

<!-- fr:journal kind=finding scope=plan id=p6-r12 created=2026-12-08T14:17:06+00:00 phase=6 state=open review_scope=in -->
### p6-r12 · finding [open] (reviewer: in scope) · _neutralise_closing wrapped refs already inside a code span, splitting it into a closing ref fr reads (phase 6)

pr_body.py _neutralise_closing: Fixes `x #5` became a closing #5.

<!-- fr:journal kind=finding scope=plan id=p6-r13 created=2026-12-08T14:17:06+00:00 phase=6 state=open review_scope=in -->
### p6-r13 · finding [open] (reviewer: in scope) · a pasted Test Plan with an unclosed fence turned Findings and the owed Closes lines into code (phase 6)

pr_body.py _test_plan had no leaves_fence_open guard as fr.shape has.

<!-- fr:journal kind=finding scope=plan id=p6-r14 created=2026-12-08T14:17:06+00:00 phase=6 state=open review_scope=in -->
### p6-r14 · finding [open] (reviewer: in scope) · cut Shape, Review lenses and Tests linked to the run cursor, not their own file as documented (phase 6)

pr_body.py _cut_link.

<!-- fr:journal kind=decision scope=plan id=p6-first-review created=2026-12-08T14:17:06+00:00 phase=6 -->
### p6-first-review · decision · the first phase 6 review (dispatched before the step opened) raised nine findings, all fixed (phase 6)

An independent reviewer over 8d0b8ad..bef8466ec raised: 1 acceptance rows citing deleted or renamed tests; 2 the size cut dropping lines deliver requires, the owed Closes lines among them; 3 closing keywords in pasted spec text; 4 pinned links to unpushed commits or the wrong origin under stealth; 5 the quiet discharged line read as closing; 6 requirements_text dropping continuations; 7 a source-regex acceptance test; 8 an old facts.json with export failing load_facts; 9 (pre-existing in this branch) the placement-merged-status ref. Fixed in 84aa8ba3a..0218c3e8b and 7c9ae6e72 (decisions e5d1dca91..3d8f0d00f). Its review could not be recorded because it predates the step; the second reviewer verified each fix and its own findings are p6-r10..r14.

<!-- fr:journal kind=review scope=plan id=review-p6 created=2026-12-08T14:17:06+00:00 phase=6 -->
### review-p6 · review · phase 6 review: 5 findings, all in scope, all fixed (after a first review of 9, all fixed) (phase 6)

Two independent reviewers. The first, over 8d0b8ad..bef8466ec after the merge of origin/main (fe8ea1c93), raised p6-r1..r9; it was dispatched before the review step opened, so its review is folded in here. The second, dispatched after the step opened, reviewed the phase as it stands, verified p6-r1..r9 fixed one by one, and raised p6-r10..r14. The operator stressed that the owed Closes lines are required: they are never cut at any size, and closing_refs of the cut body is tested equal to the original's. Fixes in 84aa8ba3a..0218c3e8b, 7c9ae6e72 and 19185d5f1; decisions e5d1dca91..3d8f0d00f, 391c20158 (spec p6-r18-cut-rule) and 62816f48f. fr acceptance check exits 0; bounded fast tier 1580 passed, 236 skipped; touched files in full 514 passed.

<!-- fr:journal kind=finding scope=plan id=p6-r10-resolved created=2026-12-08T14:17:06+00:00 phase=6 state=fixed resolves=p6-r10 -->
### p6-r10-resolved · finding [fixed] · resolves p6-r10: a cut body could still pass GitHub's 65,536 limit, with no re-measure or refusal (phase 6)

_cut_for_size re-measures after each rung: cuttable sections, then Findings to the plan journal link, then Requirements to the spec link, then PrBodyRefused naming the durable render and forge.pr_body: minimal; Closes and historical lines and headings never cut; each rung tested, including uncuttable sections alone over the limit (19185d5f1).

<!-- fr:journal kind=finding scope=plan id=p6-r11-resolved created=2026-12-08T14:17:06+00:00 phase=6 state=fixed resolves=p6-r11 -->
### p6-r11-resolved · finding [fixed] · resolves p6-r11: spec R18 still says every other section is cut; the p6-r2 rule was never recorded against the spec (phase 6)

Spec-journal decision p6-r18-cut-rule records the rule as implemented and owes the R18 wording amendment with d-quiet-one-way's; the spec is not edited (391c20158).

<!-- fr:journal kind=finding scope=plan id=p6-r12-resolved created=2026-12-08T14:17:06+00:00 phase=6 state=fixed resolves=p6-r12 -->
### p6-r12-resolved · finding [fixed] · resolves p6-r12: _neutralise_closing wrapped refs already inside a code span, splitting it into a closing ref fr reads (phase 6)

Matches inside code spans and fenced lines are skipped; tested (19185d5f1).

<!-- fr:journal kind=finding scope=plan id=p6-r13-resolved created=2026-12-08T14:17:06+00:00 phase=6 state=fixed resolves=p6-r13 -->
### p6-r13-resolved · finding [fixed] · resolves p6-r13: a pasted Test Plan with an unclosed fence turned Findings and the owed Closes lines into code (phase 6)

A pasted Test Plan or Requirements text that leaves a fence open is replaced by a one-line pointer; closing_refs still returns the appended Closes line; tested (19185d5f1).

<!-- fr:journal kind=finding scope=plan id=p6-r14-resolved created=2026-12-08T14:17:06+00:00 phase=6 state=fixed resolves=p6-r14 -->
### p6-r14-resolved · finding [fixed] · resolves p6-r14: cut Shape, Review lenses and Tests linked to the run cursor, not their own file as documented (phase 6)

Shape links runs/<run>.shape.md; lenses and tests name the run's cursor; docstring and explainer match (19185d5f1).

<!-- fr:journal kind=decision scope=plan id=p7-read-space-snapshot created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-read-space-snapshot · decision · read_space serves a detached CI checkout from a feature-less temporary copy of origin/fr (phase 7)

`paths.read_space` is `space_for` under repo, and under quiet/stealth the placement's own space when HEAD names a branch and its worktree exists. Otherwise it materialises the artifact branch at its fetched ref (`ArtifactView.materialise`, no worktree, no network) into one temporary directory per process and commit, as `ArtifactSpace(placement, tmp, None)`: a feature-less space, which every cross-feature reader already walks through `feature_roots`. `snapshot_source` lets the readers that ask git about a feature root (`merged.pushed_ref` and `_rel`, the ledger fold, the debt plan times) ask the repository the copy was read from. Readers converted: `require_migrated_layout`, `search_roots`, the registry's ledger roots, the fold (`_quiet_root`, `own_merged_fragments`, `_outside_fold`), `feature_roots_of`, the acceptance check's staleness guard, `fr acceptance report`'s default output (lands in the checkout when the space is a copy), validate's records-dir and migratable trial, the close-out plan sweep. Writers keep `space_for`.

<!-- fr:journal kind=decision scope=plan id=p7-archive-pr-no-op created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-archive-pr-no-op · decision · fr debt archive-pr is a no-op under quiet and stealth, not a refusal (phase 7)

The weekly job runs `fr debt archive-pr --yes` on every repo; under quiet it refused with "not available under placement quiet", which fails the job (R24 covers every command a CI job runs). An archive moves nothing under quiet (R8, R25), so it now prints `skipped: nothing to archive by pull request under placement <p>` and exits 0. The old test that used it as "another writer that refuses" became `test_the_archive_sweep_is_a_no_op_under_quiet`, and the matrix row gate-stages-quiet-stealth (a merged row) was amended: drop-level and add-level, by `fr acceptance amend`.

<!-- fr:journal kind=decision scope=plan id=p7-fr-spec-show-source created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-fr-spec-show-source · decision · fr spec show reads the placement's artifact branch at its fetched ref, the checkout under repo (phase 7)

Under repo it looks in the working tree's live and archived specs and links the file at HEAD when it is committed there; under quiet and stealth it lists `spec` and `spec-archived` for every feature through the view, so a spec not yet pushed to `origin/fr` is not found (the path it would have is printed only for a pushed one). `--path` prints the path alone, which the explainer's `fr plan create --spec "$(fr spec show <slug> --path)"` example uses. `render.spec_url` and `blob_url` now share `_hosts.blob_link`.

<!-- fr:journal kind=discovery scope=plan id=p7-missing-fr-config-not-refused created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-missing-fr-config-not-refused · discovery · an unfetched origin/fr-config is not refused before fr 9.2 (phase 7)

With `origin/fr-config` absent from a quiet CI checkout, the old switch copy on `origin/fr` still names quiet (the transition's fallback), so the commands answer from `origin/fr` and exit as usual. The unfetched-branch test therefore covers `origin/fr` only; a repo whose only switch is the missing fr-config reads as `repo` once 9.2's transition ends, which is the placement resolver's to refuse, not read_space's. Not built here.

<!-- fr:journal kind=discovery scope=plan id=p7-settings-location-not-validated-in-ci created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-settings-location-not-validated-in-ci · discovery · the old settings copy at the root of origin/fr is not validated on a checkout with no fr worktree (phase 7)

`fr validate artifacts` counts the legacy `settings.yaml` (the `settings-location` kind) only where a worktree holds it, so a detached CI checkout reports one artifact fewer than a workspace of the same repo. The registry's `_legacy_settings_dir` also serves the migration runners, which must never write into a temporary copy, so it was left alone. The test normalises the count and says why.

<!-- fr:journal kind=discovery scope=plan id=p7-t4-spec-show-written-before-its-test created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-t4-spec-show-written-before-its-test · discovery · fr spec show and its tests were written together, so its red run was not observed (phase 7)

T4.S1's prose and brief tests were red first against the 16 literal lines (the prose test) and the 12 spec citations (the page test); `fr spec show` and tests/unit/test_spec_show.py were written in one pass and passed on first run. The brief test passes today: `fr run advance` and `fr pickup` print only resolved absolute paths, and the batch dispatch brief names none. The R19 literal count was 16 lines in the four files and 12 in the pages, rules and AGENTS.md (the plan said about 14).

<!-- fr:journal kind=discovery scope=plan id=p7-pending-readers-remaining created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-pending-readers-remaining · discovery · PENDING_READERS after phase 7 (phase 7)

Unchanged at six modules, none converted here: fr/acceptance/fold.py (own-tip fragment listing), fr/archive.py, fr/commands/acceptance_cmd.py (the retired matrix at a ref), fr/commands/push_cmd.py, fr/isolation/local.py (held module) and fr/isolation/preserve.py. They belong to the later plans with dispatch reachability (R42) and the scripts of R25-R27; the plan journal's owed entries pending-readers-unplanned and pending-readers-unplanned-fold name them.

<!-- fr:journal kind=discovery scope=plan id=p7-ci-debt-issue-needs-a-forge created=2026-12-08T15:13:04+00:00 phase=7 -->
### p7-ci-debt-issue-needs-a-forge · discovery · fr debt issue answers only with a forge identity, so its unfetched-ref refusal is not in the test (phase 7)

`fr debt issue` (CI runs it with --yes) refuses on "the origin remote does not name an owner/repo" before it reads any artifact, in the local sandbox. It is in the answers-as-a-workspace test (same refusal in both) but not in the unfetched-ref list.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t1 created=2026-12-08T15:13:04+00:00 phase=7 -->
### no-refactor-p7-t1 · discovery · no-refactor-because P7.T1 (phase 7)

the fix is one glob over two kinds and one derivation of the feature from the path; nothing duplicated was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t2 created=2026-12-08T15:13:04+00:00 phase=7 -->
### no-refactor-p7-t2 · discovery · no-refactor-because P7.T2 (phase 7)

publish gained one read and two branches; the real tree's remote_head is three lines beside push, nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t3 created=2026-12-08T15:13:04+00:00 phase=7 -->
### no-refactor-p7-t3 · discovery · no-refactor-because P7.T3 (phase 7)

is_switch_branch was replaced outright by fr_branch_problem and its one caller updated; no dead code remains

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t4 created=2026-12-08T15:13:04+00:00 phase=7 -->
### no-refactor-p7-t4 · discovery · no-refactor-because P7.T4 (phase 7)

the prose edits are rewrites, and the blob URL is now built in one helper (blob_link) shared by blob_url and spec_url

<!-- fr:journal kind=finding scope=plan id=p7-r1 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r1 · finding [open] (reviewer: in scope) · R24 not met on a real runner: the CLI-entry migration gate resolved space_for and refused fr acceptance check|summary|report|pages-check on a quiet detached checkout (phase 7)

Tests passed only because tests/conftest.py sets FR_SKIP_MIGRATION=1; the fr-isolation.md CI paragraph claimed otherwise.

<!-- fr:journal kind=finding scope=plan id=p7-r2 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r2 · finding [open] (reviewer: in scope) · the staleness guard walked every feature root of the origin/fr snapshot, so one in-flight quiet feature with a Test Plan failed every other PR's CI (phase 7)

acceptance/check.py:425; reproduced by the reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r3 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r3 · finding [open] (reviewer: in scope) · an unfetched origin/fr-config was not refused: a post-9.2 quiet repo read as repo and found nothing (phase 7)

paths.py outside_repo returned None; plan P7.T5.S1 required the refusal (R3, R24).

<!-- fr:journal kind=finding scope=plan id=p7-r4 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r4 · finding [open] (reviewer: in scope) · fr spec show under quiet read only the fetched origin/fr, so an unpushed live spec was 'no spec' (phase 7)

Narrower than R20; broke the fr-brainstorming-and-plan.md example under quiet.

<!-- fr:journal kind=finding scope=plan id=p7-r5 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r5 · finding [open] (reviewer: in scope) · R14 lease recovery adopted any ancestor of HEAD as the remote lease, including a default-branch commit someone else pushed (phase 7)

ops/gate.py:710-711 bypassed the 'fr never pushed it; refusing' guard.

<!-- fr:journal kind=finding scope=plan id=p7-r6 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r6 · finding [open] (reviewer: in scope) · quiet.refuse_under_quiet had no caller left once archive-pr became a no-op (phase 7)

Dead code.

<!-- fr:journal kind=finding scope=plan id=p7-r7 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r7 · finding [open] (reviewer: in scope) · require_migrated_layout sent the normal case through read_space, copying origin/fr to a temp folder for nothing (phase 7)

commands/common.py:94; the create flag stopped meaning anything.

<!-- fr:journal kind=finding scope=plan id=p7-r8 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r8 · finding [open] (reviewer: in scope) · no test built the implement-phase dispatch brief the plan's R19 test list names (phase 7)

Coverage gap.

<!-- fr:journal kind=finding scope=plan id=p7-r9 created=2026-12-08T15:48:08+00:00 phase=7 state=open review_scope=in -->
### p7-r9 · finding [open] (reviewer: in scope) · the spec-path-to-slug rewrite left doubled 'the spec' wording in AGENTS.md and docs pages (phase 7)

AGENTS.md:836 and three guides.

<!-- fr:journal kind=review scope=plan id=review-p7 created=2026-12-08T15:48:08+00:00 phase=7 -->
### review-p7 · review · phase 7 review: 9 findings, all in scope, all fixed (phase 7)

Independent reviewer over b20e7b5c2..bd23b472b against spec R13-R15, R19, R20, R24 and plan phase 7. It confirmed R13, R15, R19 and the agents kind bump to 10, the R14 recovery's core, test isolation and third-party privacy, and judged the archive-pr no-op justified (plan P7.T5.S1, R8, R29, the weekly CI job), with the row amended through fr acceptance amend. Fixes in 6e2e2969c..119d9a1b7. Bounded fast tier 1496 passed, 642 skipped; ruff, mypy, fr docs check and fr acceptance check --no-fetch clean.

<!-- fr:journal kind=finding scope=plan id=p7-r1-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r1 -->
### p7-r1-resolved · finding [fixed] · resolves p7-r1: R24 not met on a real runner: the CLI-entry migration gate resolved space_for and refused fr acceptance check|summary|report|pages-check on a quiet detached checkout (phase 7)

registry.own_feature resolves read_space, so on a snapshot the gate neither refuses nor commits; READ_ONLY_COMMANDS unchanged. test_ci_quiet_reads.py's CI side and quiet-readers.sh now run with FR_SKIP_MIGRATION unset; 7 cases were red before (6e2e2969c).

<!-- fr:journal kind=finding scope=plan id=p7-r2-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r2 -->
### p7-r2-resolved · finding [fixed] · resolves p7-r2: the staleness guard walked every feature root of the origin/fr snapshot, so one in-flight quiet feature with a Test Plan failed every other PR's CI (phase 7)

On a feature-less snapshot the staleness guard walks merged features only, else the branch's own root; test_an_in_flight_feature_with_a_test_plan_does_not_fail_every_other_pr (df63f3276).

<!-- fr:journal kind=finding scope=plan id=p7-r3-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r3 -->
### p7-r3-resolved · finding [fixed] · resolves p7-r3: an unfetched origin/fr-config was not refused: a post-9.2 quiet repo read as repo and found nothing (phase 7)

quiet.unfetched_configuration, asked by read_space: origin/fr holds features or ledger, no root settings.yaml, no origin/fr-config -> refusal naming git fetch origin fr-config; read_switch untouched because a stopped move leaves the same state, and the message names both. Tested on 6 readers plus a positive control (bdc0c4406, 3b0e7e69d).

<!-- fr:journal kind=finding scope=plan id=p7-r4-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r4 -->
### p7-r4-resolved · finding [fixed] · resolves p7-r4: fr spec show under quiet read only the fetched origin/fr, so an unpushed live spec was 'no spec' (phase 7)

fr spec show reads the live checkout first, then the fetched ref; an unpushed spec is found with url none; tests for unsaved and committed-unpushed plus a pushed control (cb4435795).

<!-- fr:journal kind=finding scope=plan id=p7-r5-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r5 -->
### p7-r5-resolved · finding [fixed] · resolves p7-r5: R14 lease recovery adopted any ancestor of HEAD as the remote lease, including a default-branch commit someone else pushed (phase 7)

Gate.publish adopts a remote head only when it is an ancestor of HEAD and not in origin/<default>'s history (OpsTree.in_default); a default-branch remote head is refused; fake and real-git tests (4f3bd7783).

<!-- fr:journal kind=finding scope=plan id=p7-r6-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r6 -->
### p7-r6-resolved · finding [fixed] · resolves p7-r6: quiet.refuse_under_quiet had no caller left once archive-pr became a no-op (phase 7)

Removed quiet.refuse_under_quiet (d9b2af75e).

<!-- fr:journal kind=finding scope=plan id=p7-r7-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r7 -->
### p7-r7-resolved · finding [fixed] · resolves p7-r7: require_migrated_layout sent the normal case through read_space, copying origin/fr to a temp folder for nothing (phase 7)

common._layout_space keeps space_for for the normal case and uses read_space only for a detached quiet checkout; tested (63519f655).

<!-- fr:journal kind=finding scope=plan id=p7-r8-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r8 -->
### p7-r8-resolved · finding [fixed] · resolves p7-r8: no test built the implement-phase dispatch brief the plan's R19 test list names (phase 7)

test_the_phase_dispatch_brief_names_no_literal_path builds the implement-phase brief on a quiet repo (3cdafe91b); passed first run, a coverage gap.

<!-- fr:journal kind=finding scope=plan id=p7-r9-resolved created=2026-12-08T15:48:08+00:00 phase=7 state=fixed resolves=p7-r9 -->
### p7-r9-resolved · finding [fixed] · resolves p7-r9: the spec-path-to-slug rewrite left doubled 'the spec' wording in AGENTS.md and docs pages (phase 7)

Doubled wording removed at AGENTS.md:836, docs/cloud-setup.md, docs/merge-protection.md and docs/ops.md; a regex over every branch-changed file finds no more (70fae296a).

<!-- fr:journal kind=decision scope=plan id=p8-path-from-placements created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-path-from-placements · decision · The pass chooses the in-process close-out from the existing Snapshot.placements, and the snapshot reads it before the landed loop (phase 8)

`Snapshot.placements` (repo -> placement, read from the clone's settings by
`_placements`) already existed for the queue; the pass reuses it instead of a new field
(`placements.get(repo, "repo") != "repo"`), so batch_drive.py grows by one field
(`closeout_reasons`) and one branch with a lazy import. The snapshot now computes
`qrepos` and `placements` before the landed loop, so a quiet batch reads no hand
close-out PR, never joins `due` (no runner probe, no collected read, no migration wait)
and asks `_archived` for the close-out record. A repo whose settings cannot be read is
`repo`, as before.

<!-- fr:journal kind=decision scope=plan id=p8-closeout-fr-action created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-closeout-fr-action · decision · A new action kind closeout-fr; closed or already is recorded as the batch's archived closeout event (phase 8)

`batch_closeout.quiet_closeout` plans `closeout-fr` (key: the batch branch) for a
landed, ungated, due batch of a quiet or stealth repo: no wave or repo wait. The
executor (`ArchiveConflictMixin._close_out_fr`, one-line delegate in `_act`) calls the
port `close_out_here` (`fr.closeout.close_out` with `close_out_forge`). `closed` and
`already` append `CloseoutEvent(runner="hand", handle="fr closeout feature <id>",
archived=ARCHIVED_BY_UNKNOWN_PR)`, which `is_finished` and the queue's drain already
read as finished. A refusal writes nothing and is planned again next pass. The ports
are named `close_out_here` and `close_out_reasons` (not `close_out`): the ports
tripwire pins each field to the command module name it reads.

<!-- fr:journal kind=decision scope=plan id=p8-hold-reasons-probe created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-hold-reasons-probe · decision · A quiet hold is retried only when close_out_reasons, a read that writes nothing, finds different reasons (phase 8)

A held result appends one `CloseoutHoldEvent` (item = feature id, reason = sorted
reasons joined by `; `) only when it differs from the standing hold. For a due quiet
batch with a hold, the snapshot asks the port `close_out_reasons`
(`fr.closeout.close_out_reasons`: `_read_feature` through the view, no write) and stores
the joined reasons in `Snapshot.closeout_reasons` ("" for none). The pass plans the
close-out again only when they differ; reasons that were not read keep the hold, which
is one `closeout-held` Need. A hold the read cannot see (a filing failure inside the
lock) therefore reads as changed and is retried each pass, with no new event while the
reason is the same. Under `repo` the reader `closeout_hold` is unchanged.

<!-- fr:journal kind=decision scope=plan id=p8-walker-runs-the-verb created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-walker-runs-the-verb · decision · The last gate walker pushes its evidence, then runs fr closeout feature in its workspace (phase 8)

`ops.placement_writes.archive_record` (stage 8, and the tester walker's last publish)
commits the stage's evidence, pushes the placement branch (the close-out reads the
outcomes at the ref), then runs `fr closeout feature --feature <branch>` instead of
`fr archive --branch`. Exit 1 returns the printed reasons as `held:` lines: the tester
walk exits 1 with the instance unfinished, and stage 8 is left unrecorded
(`finish(done=False)`), so a rerun closes out once the hold clears. Exit 2 is the
stage's failure. Three phase-4-era tests in test_ops_gate_quiet_writes that asserted
`fr archive --branch` were rewritten to the new behaviour.

<!-- fr:journal kind=decision scope=plan id=p8-r8a-where-outcomes-land created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-r8a-where-outcomes-land · decision · R8a read as - Test Plan outcomes stay in the feature root's spec journal on fr; walks and gate passes are the ledger root's (phase 8)

`close_out` reads each run's Test Plan outcomes from the spec journal in the feature
root at the placement ref, so the walkers' `fr closeout outcome` writes stay there
(committed by `commit_evidence`, pushed by `push_placement`). Row walks already reach
`ledger/<feature-id>/` through `fr acceptance set-status --feature` (phase 4), and gate
passes through `gate-passes.yaml`. Nothing new is written to the ledger root here. The
reviewer should confirm this reading of "every outcome ... in the feature's ledger root".

<!-- fr:journal kind=decision scope=plan id=p8-no-product-branch created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-no-product-branch · decision · Under quiet the walkers still bring up a local workspace branch; it never reaches the product remote (phase 8)

The tester walker's `chore/archive-<slug>` and the DevOps stage's `chore/ops-<slug>` are
local fr worktrees acting for the feature: every `fr` command the walk runs needs a
checkout whose space is the feature's root. Under quiet and stealth neither is ever
committed or pushed (`publish` pushes the placement branch only, spec 2026-12-01 R14),
and no PR is opened, so no branch or PR reaches the product remote. The tests assert no
product commit or push and no pr_create. Removing the local worktree as well would need
a different workspace for the walk; not done here.

<!-- fr:journal kind=discovery scope=plan id=p8-unconverted-helpers created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-unconverted-helpers · discovery · archive_allowed, attributed and Worktree.archive_moves were not converted; under quiet they are never reached (phase 8)

Under quiet the snapshot reads no archive PR (`_archive_prs` returns []), no hand
close-out PR and no migration wait (`_closeout_waits` skips the repo), and plans no
collected close-out, so `archive_allowed`, `attributed` and `archive_moves` (only called
on those paths) see no quiet input. `is_archived` keeps its repo meaning; the quiet
answer is `fr.closeout.closed_out_at` through the view, called from `_archived`. None of
the touched modules was in PENDING_READERS, so that list did not change.

<!-- fr:journal kind=discovery scope=plan id=p8-held-files created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-held-files · discovery · Held modules grew within budget, wave_driver_execute stays under 1,000 lines (phase 8)

batch_drive.py 1836 -> 1844 (budget 1900): the `closeout_reasons` field and the quiet
branch with its lazy import. triage_batch_cmd.py 2964 -> 2968 (budget 2972): two
re-export imports and two `_late` ports. wave_driver_execute.py 980 -> 982 (layering
limit 1000). The new logic lives in batch_closeout.py, wave_driver_archive.py,
wave_driver_reads.py and fr/closeout.py.

<!-- fr:journal kind=discovery scope=plan id=p8-red-order created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-red-order · discovery · Which tests were seen red first (phase 8)

The pure-pass tests (test_triage_batch_drive quiet_*) and the four walker tests in
test_ops_gate_quiet were run and seen failing before the code. The closeout read-helper
tests (test_closeout_quiet) and the driver-level drive tests
(test_triage_collected_closeout_drive quiet_*) were written after the code they test and
only seen green. test_repo_placement_keeps_the_verbs_hold_until_it_is_named is a pin.

<!-- fr:journal kind=discovery scope=plan id=p8-scenario-substitution created=2026-12-08T16:17:17+00:00 phase=8 -->
### p8-scenario-substitution · discovery · The scenario drives the driver's ports and pure pass, not a full drive pass or a walker (phase 8)

A drive pass and both gate walkers need a forge (PR views, labels, gate passes), and a
scenario reaches none (as p2-r4 found). tests/scenarios/quiet-closeout.sh now merges a
feat/e with an unrecorded step and, with the installed candidate's
`command_ports()`, reads its hold reasons (no write), runs `drive_pass` on a quiet
snapshot (one `closeout-fr`, no collected close-out), gets a held in-process close-out,
then after the outcome is recorded closes e out in exactly one commit of origin's fr with
no other ref moved. The executor and the walkers are covered by unit tests with fakes.

<!-- fr:journal kind=finding scope=plan id=p8-ops-product-files-pr created=2026-12-08T16:17:17+00:00 phase=8 state=open review_scope=out -->
### p8-ops-product-files-pr · finding [open] (reviewer: out of scope) · R8a's chore/ops PR for ops that changed product files is not implemented under quiet (phase 8)

R8a: "When an op did change product files, chore/ops-<slug> holds only those and is a
code PR like any other." Under quiet and stealth the DevOps stage never pushes the ops
branch (spec 2026-12-01 R14), so an op's product change made in the ops workspace is not
carried to any PR. Plan phase 8's steps do not name this part; it belongs with the queue
plan's code-PR rule (gates-and-queue).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t1 created=2026-12-08T16:17:17+00:00 phase=8 -->
### no-refactor-p8-t1 · discovery · no-refactor-because P8.T1 (phase 8)

the in-process path was written as separate units from the start (fr.closeout's three read/run helpers, batch_closeout.quiet_closeout, the reads mixin's _quiet/_quiet_reasons, the archive mixin's _close_out_fr) with one-line delegates in the held files; the walker change replaced archive_record's body in place, so nothing duplicated was left to fold

<!-- fr:journal kind=decision scope=plan id=p8-r3-outcomes-in-the-ledger-root created=2026-12-08T17:01:10+00:00 phase=8 -->
### p8-r3-outcomes-in-the-ledger-root · decision · After the merge, every Test Plan outcome goes to the feature's ledger root, read after its frozen root (review p8-r3) (phase 8)

Supersedes p8-r8a-where-outcomes-land, which kept walker outcomes in the merged feature's own root. R8a says every outcome a walker records goes to the ledger root, and R6 freezes the feature root at the merge. Under quiet and stealth, `fr closeout outcome` for a merged feature (fr.placement.ledger.own_merged) writes the spec journal at ledger/<feature-id>/docs/superpowers/journals/specs/<slug>.md and commits and pushes it through the ledger commit (RecordTarget.ledger). journal_entries, journal_read_problem and close_out read the feature's journal first, then the ledger root's. ledger.target returns the caller's own merged feature too, so a walk recorded from its branch also lands there. An owed entry in the frozen root is not discharged after the merge; the later outcome supersedes it and the verb names the steps.

<!-- fr:journal kind=decision scope=plan id=p8-r5-hold-retried-on-changed-inputs created=2026-12-08T17:01:12+00:00 phase=8 -->
### p8-r5-hold-retried-on-changed-inputs · decision · A held quiet close-out is recorded from close_out's own result and retried only when the feature's files on the placement ref change (review p8-r5) (phase 8)

Supersedes p8-hold-reasons-probe, whose read-only reasons probe could not see a hold that only a write reveals (a filing or forge write that failed inside the lock), so such a hold was retried every pass with no Need. Every held attempt now appends one closeout_hold event with close_out's own sorted reasons. The pass shows it as a Need and plans the close-out again only when the newest commit touching features/<fid> or ledger/<fid> at the placement ref is later than the hold's at (fr.closeout.close_out_inputs_changed, ArtifactView.last_change), or after the operator runs fr closeout feature by hand, which the driver adopts. Keyed on the inputs rather than the reasons because recording the missing outcome or fixing the feature is exactly a change to those files, and nothing else close_out reads can clear a hold without the operator. Limit: commit times come from the committing host's clock, so a skewed clock can delay a retry until the next change or a hand-run close-out.

<!-- fr:journal kind=finding scope=plan id=p8-r1 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r1 · finding [open] (reviewer: in scope) · the walkers read hold reasons from the close-out verb's stdout, but it prints them to stderr, so every hold recorded the generic reason (phase 8)

placement_writes.archive_record vs closeout_cmd.py err_console and gitseam.run_this_fr; the tests' fake printed to stdout.

<!-- fr:journal kind=finding scope=plan id=p8-r2 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r2 · finding [open] (reviewer: in scope) · fr ops gate exited 0 when the close-out was held, against R9 (phase 8)

stage_8 finish(done=False), then run() returned GateResult(True); the tester walker exited 1.

<!-- fr:journal kind=finding scope=plan id=p8-r3 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r3 · finding [open] (reviewer: in scope) · the walkers' outcomes after merge stayed in the merged feature's frozen root instead of its ledger root (R8a, R6) (phase 8)

Decision p8-r8a-where-outcomes-land; plan step P8.T1.S1 ticked with the requirement unmet.

<!-- fr:journal kind=finding scope=plan id=p8-r4 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r4 · finding [open] (reviewer: in scope) · an unreadable placement read as repo, so the driver started a collected close-out session, branch and PR for a quiet repo (phase 8)

_placements in wave_driver_queue.py failed open, and _quiet read placement from another source.

<!-- fr:journal kind=finding scope=plan id=p8-r5 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r5 · finding [open] (reviewer: in scope) · a hold close_out_reasons could not see was retried every pass with no Need, against R9 (phase 8)

batch_closeout.py planned closeout-fr again with a held count of 0.

<!-- fr:journal kind=finding scope=plan id=p8-r6 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=in -->
### p8-r6 · finding [open] (reviewer: in scope) · fr-wave-driver.md said the driver runs fr closeout feature; it calls close_out in process (phase 8)

Docs accuracy.

<!-- fr:journal kind=finding scope=plan id=p8-r7 created=2026-12-08T18:07:36+00:00 phase=8 state=open review_scope=out -->
### p8-r7 · finding [open] (reviewer: out of scope) · under quiet, an op that changed product files gets no chore/ops code PR (R8a's last case) (phase 8)

Comes from spec 2026-12-01 R14's ops branch, before this plan; plan step P8.T1.S1 scopes only the no-product-change case. Same gap as finding p8-ops-product-files-pr.

<!-- fr:journal kind=review scope=plan id=review-p8 created=2026-12-08T18:07:36+00:00 phase=8 -->
### review-p8 · review · phase 8 review: 7 findings, 6 in scope and fixed, 1 out of scope (phase 8)

Independent reviewer over 6e6ffe4..a136192 against spec R8, R8a, R9 and plan phase 8. It confirmed repo placement unchanged, the driver records closed and already-closed features and adopts a crash after push, driver and walker are serialised by the placement lock, module budgets and driver layering hold, AGENTS.md is accurate, and no third-party names. Fixes in e69ccf6f0..226dfe259, decisions 21f821976 and 668a0eb8c supersede p8-r8a-where-outcomes-land and p8-hold-reasons-probe. Bounded fast tier 1475 passed, 816 skipped; triage, closeout, ops and placement files in full green; quiet-closeout scenario passes; ruff, mypy, fr docs check and fr acceptance check clean.

<!-- fr:journal kind=finding scope=plan id=p8-r1-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r1 -->
### p8-r1-resolved · finding [fixed] · resolves p8-r1: the walkers read hold reasons from the close-out verb's stdout, but it prints them to stderr, so every hold recorded the generic reason (phase 8)

The walkers call close_out in process through a Gate.close_out port (placement_writes.close_out_in_process -> close_out_here); hold reasons come from the CloseOut result. Red first (e69ccf6f0).

<!-- fr:journal kind=finding scope=plan id=p8-r2-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r2 -->
### p8-r2-resolved · finding [fixed] · resolves p8-r2: fr ops gate exited 0 when the close-out was held, against R9 (phase 8)

A held close-out raises StageFailed: exit 1, each held step and the command that records it, never 'closed out'; command-level test red first (e69ccf6f0).

<!-- fr:journal kind=finding scope=plan id=p8-r3-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r3 -->
### p8-r3-resolved · finding [fixed] · resolves p8-r3: the walkers' outcomes after merge stayed in the merged feature's frozen root instead of its ledger root (R8a, R6) (phase 8)

Under quiet and stealth fr closeout outcome for a merged feature writes ledger/<fid>/…/journals/specs/<slug>.md; journal readers and close_out fold it after the frozen root; the frozen root stays byte-identical. Tests red first (b2dc5fced, 226dfe259; decision p8-r3-outcomes-in-the-ledger-root).

<!-- fr:journal kind=finding scope=plan id=p8-r4-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r4 -->
### p8-r4-resolved · finding [fixed] · resolves p8-r4: an unreadable placement read as repo, so the driver started a collected close-out session, branch and PR for a quiet repo (phase 8)

One memoized reader, WaveDriver._placement_of, serves both decisions; unreadable settings become a closeout-held Need naming the failure and start nothing. Red first (0c365921f).

<!-- fr:journal kind=finding scope=plan id=p8-r5-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r5 -->
### p8-r5-resolved · finding [fixed] · resolves p8-r5: a hold close_out_reasons could not see was retried every pass with no Need, against R9 (phase 8)

Every held attempt appends a closeout_hold with close_out's own reasons and shows a Need; it is retried only when a commit under features/<fid> or ledger/<fid> is newer than the hold, or after a hand-run close-out the driver adopts (close_out_inputs_changed). Red first (0c365921f; decision p8-r5-hold-retried-on-changed-inputs).

<!-- fr:journal kind=finding scope=plan id=p8-r6-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=fixed resolves=p8-r6 -->
### p8-r6-resolved · finding [fixed] · resolves p8-r6: fr-wave-driver.md said the driver runs fr closeout feature; it calls close_out in process (phase 8)

fr-wave-driver.md says the driver calls the close-out in process, and explains the hold retry and the unreadable-placement Need (99639ac6a).

<!-- fr:journal kind=finding scope=plan id=p8-r7-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=open resolves=p8-r7 out_of_scope=true -->
### p8-r7-resolved · finding [out-of-scope] · resolves p8-r7: under quiet, an op that changed product files gets no chore/ops code PR (R8a's last case) (phase 8)

Not caused by this change: the chore/ops code PR for product-file ops comes from spec 2026-12-01 R14, and this plan's step P8.T1.S1 scopes only the case where no op changed a product file. Filed at deliver with the run's other out-of-scope findings.

<!-- fr:journal kind=finding scope=plan id=p8-ops-product-files-pr-resolved created=2026-12-08T18:07:36+00:00 phase=8 state=open resolves=p8-ops-product-files-pr out_of_scope=true -->
### p8-ops-product-files-pr-resolved · finding [out-of-scope] · resolves p8-ops-product-files-pr: R8a's chore/ops PR for ops that changed product files is not implemented under quiet (phase 8)

Same gap as p8-r7; not caused by this change. Filed at deliver.

<!-- fr:journal kind=decision scope=plan id=leftovers-phase created=2026-12-08T18:07:38+00:00 phase=9 -->
### leftovers-phase · decision · phase 9 carries the run's 1 leftover(s) (phase 9)

Phase 9 carries:

- plan/2026-12-07-readers-and-closeout/p8-ops-product-files-pr

phase file digest: sha256:0b2954a407ed7464906df0c60d73d06b7b166a2f5dba1f98f15c8d29578e4c97

<!-- fr:journal kind=finding scope=plan id=p8-ops-product-files-pr-reopen-1 created=2026-12-08T18:07:38+00:00 phase=9 state=open resolves=p8-ops-product-files-pr -->
### p8-ops-product-files-pr-reopen-1 · finding [open] · resolves p8-ops-product-files-pr: R8a's chore/ops PR for ops that changed product files is not implemented under quiet (phase 9)

Reopened: carried to the leftovers phase 9, which fixes it.

<!-- fr:journal kind=decision scope=plan id=p9-ops-code-pr-through-the-gate created=2026-12-08T18:32:03+00:00 phase=9 -->
### p9-ops-code-pr-through-the-gate · decision · The ops branch's code PR is pushed and opened by the walker through its own forge port and remote-write gate, not by running fr push and fr pr create (phase 9)

R8a: when an op changed product files, `chore/ops-<slug>` holds only those and is a code
PR like any other. Stage 8 (under quiet and stealth, before any close-out) calls
`fr.ops.product_pr.carry`: it pushes the ops branch with the workspace's own push (new
branch, or forward leased on the remote sha it extends; a remote the head does not hold
refuses) and opens the PR with `GateForge.pr_create`, the path the repo-placement
housekeeping PR already uses. Both writes ask through `Gate.approve_remote`, the
invocation's `git.push`/`git.pr` gate (push-settings-gate R7), which stealth always sets
to `ask`, so the operator is asked at the terminal before anything reaches the target.

Why not `fr push` / `fr pr create` in the ops workspace: both are bound to the checked-out
branch's run. `chore/ops-<slug>` has no run (`branch_runs` matches `state.branch`), so
under `ask` (always, under stealth) `approval_journal` has no journal to record the
approval in and `fr push` refuses; and `fr pr create` records the PR on a run cursor.
What those commands guarantee under stealth is kept by reusing their parts: the push is
scanned first with `fr.git_policy.product.refuse_stealth_content` (the one pusher's own
scan: no fr path, no commit message naming fr), and the PR's title and body are plain
words naming nothing of fr. A path only fr writes (`fr.placement.stealth.is_fr_owned`,
made public for this) on the ops branch refuses under quiet too, so the code PR carries
product files only.

<!-- fr:journal kind=decision scope=plan id=p9-closeout-does-not-wait-for-the-code-pr-merge created=2026-12-08T18:32:03+00:00 phase=9 -->
### p9-closeout-does-not-wait-for-the-code-pr-merge · decision · Stage 8 holds the close-out until the code PR exists, not until it merges (phase 9)

R8a calls the ops branch "a code PR like any other", and R8 says the walker that passes
the last held instance runs the close-out. The close-out records the merged feature's
evidence (Test Plan outcomes, findings filed, the merged.yaml record); the code PR is a
separate product change with its own review and its own way through the queue
(gates-and-queue, "an operator's PR is a code PR under the same rule, and so is the
DevOps stage's chore/ops-* PR"). Waiting for its merge would tie the feature's
close-out to an unrelated review and add a state no spec line names. So `carry` runs
first and any failure (unreadable branch, uncommitted change, fr path, foreign remote
branch, refused push or PR) stops stage 8 with no close-out and nothing recorded; once
the PR exists the close-out runs, and the stage-8 audit line names the PR. The PR is
also opened before a still-held tester instance defers the archive, so the tester
walker's later close-out never runs ahead of it.

<!-- fr:journal kind=decision scope=plan id=p9-fits-gates-and-queue created=2026-12-08T18:32:03+00:00 phase=9 -->
### p9-fits-gates-and-queue · decision · The code PR is only opened; how it enters the merge queue is the gates-and-queue plan's (phase 9)

gates-and-queue phase 5 makes a code PR the only queue entry (a batch's, or one the
operator adds with `fr triage queue add`), admitted when open, approved at a recorded
head, green and not conflicting. This phase builds the minimum R8a needs now: an
ordinary, ready PR from `chore/ops-<slug>` into the default branch, with no queue
label, marker comment, queue entry or entry kind of its own. It therefore needs no
queue rule changed and contradicts none that plan adds; the operator adds it to the
queue like any other code PR. Repo placement is unchanged: its ops-branch housekeeping
PR still carries evidence and product changes together.

<!-- fr:journal kind=decision scope=plan id=p9-uncommitted-op-changes-refuse created=2026-12-08T18:32:03+00:00 phase=9 -->
### p9-uncommitted-op-changes-refuse · decision · A product change an op left uncommitted stops stage 8; fr never commits it for the operator (phase 9)

What the ops changed is read as the ops branch's own commits since it forked from
`origin/<default>` that still differ from that tip (`OpsTree.product_changes`: a
merge-base diff intersected with a tip diff, so a change the default branch already
holds, e.g. after the code PR squash-merged, is not carried again on a rerun). Files
left uncommitted or untracked in the ops workspace refuse (exit 2), named, with the
fix (commit them on the ops branch to carry them, or remove them): committing whatever
an op wrote could put secrets or junk on a PR, and silently dropping them is the gap
this finding is about. Same principle as `placement_writes.require_clean`.

<!-- fr:journal kind=finding scope=plan id=p9-writing-standard-fails created=2026-12-08T18:32:03+00:00 phase=9 state=open review_scope=in -->
### p9-writing-standard-fails · finding [open] (reviewer: in scope) · Five sentences earlier phases added fail the writing-standard check that CI's site-build runs (phase 9)

`bash scripts/check-writing-standards.sh <pinned blog-craft>` FAILs on
docs/gate-backfill.md:19 (33 words, commit 1ba2a7641),
docs/tester-gate.md:63, :65, :67 (36, 28, 30 words, commit b2dc5fced, phase 8 p8-r3) and
docs/reference/acceptance-matrix.md:48 (38 words, commit 302a75c14, p4-r10); max 25 under
`ste`. All five lines are branch-only (not on origin/main). Phase 9's own doc edits pass
it. Fix: split each sentence; `fr docs check` does not catch this, only site-build does.

<!-- fr:journal kind=finding scope=plan id=p9-artifact-paths-tripwire-red created=2026-12-08T18:32:03+00:00 phase=9 state=open review_scope=in -->
### p9-artifact-paths-tripwire-red · finding [open] (reviewer: in scope) · test_tripwire_artifact_paths fails on journal/model.py:459, added by phase 8 (b2dc5fced) (phase 9)

`tests/unit/test_tripwire_artifact_paths.py::test_no_placement_bound_directory_is_joined_to_a_raw_root`
fails: `fr/journal/model.py:459 ledger_root(space, space.feature) / JOURNALS_REL` joins a
placement-bound directory to a root the tripwire does not recognise. The line came in
with b2dc5fced (p8-r3, the ledger-root journal fold); phase 9 did not touch the file.
Either route the join through the resolver the tripwire names, or teach the tripwire
that `ledger_root(...)` is an artifact root (as `artifact_root(root)` is). CI's full
suite will fail on it.

<!-- fr:journal kind=finding scope=plan id=p8-ops-product-files-pr-resolved-2 created=2026-12-08T18:32:03+00:00 phase=9 state=fixed resolves=p8-ops-product-files-pr -->
### p8-ops-product-files-pr-resolved-2 · finding [fixed] · resolves p8-ops-product-files-pr: R8a's chore/ops PR for ops that changed product files is not implemented under quiet (phase 9)

Under quiet and stealth stage 8 now runs `fr.ops.product_pr.carry` before any
close-out: when the ops branch's own commits changed product files the default branch
lacks (`OpsTree.product_changes`, implemented on `OpsWorkspace` in
commands/ops_gate_cmd.py), it pushes `chore/ops-<slug>` and opens it as a code PR
through the gate's forge, asking through the remote-write gate; under stealth the push
is scanned with `refuse_stealth_content` and the PR names nothing of fr. No change makes
no push and no PR; uncommitted changes, an fr path, a foreign remote branch, an
unreadable branch or a failed PR stop the stage with no close-out. Pinned by
tests/unit/test_ops_gate_product_pr.py (test_an_ops_product_change_under_quiet_is_pushed_and_opened_as_a_code_pr
and 16 more, three on real git); repo placement unchanged
(test_under_repo_stage_8_still_opens_only_the_housekeeping_pr).

<!-- fr:journal kind=decision scope=plan id=p9-r4-carried-head-host-side created=2026-12-08T18:42:55+00:00 phase=9 -->
### p9-r4-carried-head-host-side · decision · A code PR's carried head is recorded in the gate's host-side state, not read back from the forge (phase 9)

p9-r4: after the ops branch's code PR squash-merged, a rerun of stage 8 read own-and-differs from the fork point and re-carried any file main had changed since. Fix: HostGateState.carried() records the ops head once its code PR exists; a rerun at that head carries nothing, and later ops commits are read from it (OpsTree.product_changes since=). Chosen over asking the forge for a merged or closed PR at that head because the host state is already where the stage keeps every fact it trusts (stages, verified head, last push; never PR-controlled), it answers offline and for a deleted branch, and GateForge has no head-keyed PR history read. The limit: another host starting the stage with empty state would re-read from the fork point; that host has no stage history either and re-cuts from stage 1.

<!-- fr:journal kind=finding scope=plan id=p9-artifact-paths-tripwire-red-resolved created=2026-12-08T18:43:04+00:00 phase=9 state=fixed resolves=p9-artifact-paths-tripwire-red -->
### p9-artifact-paths-tripwire-red-resolved · finding [fixed] · resolves p9-artifact-paths-tripwire-red: test_tripwire_artifact_paths fails on journal/model.py:459, added by phase 8 (b2dc5fced) (phase 9)

04280dfed: ledger_journal_path builds the ledger root's journals directory with fr.artifacts.paths.below(ledger_root(...), 'journal'), the resolver the tripwire names for a root that is already an artifact root by construction; no exemption added. tests/unit/test_tripwire_artifact_paths.py::test_no_placement_bound_directory_is_joined_to_a_raw_root was red before and is green.

<!-- fr:journal kind=finding scope=plan id=p9-writing-standard-fails-resolved created=2026-12-08T18:43:07+00:00 phase=9 state=fixed resolves=p9-writing-standard-fails -->
### p9-writing-standard-fails-resolved · finding [fixed] · resolves p9-writing-standard-fails: Five sentences earlier phases added fail the writing-standard check that CI's site-build runs (phase 9)

5b2c050c0: the five sentences (gate-backfill.md:19, tester-gate.md:63/65/67, reference/acceptance-matrix.md:48) are split under 25 words, meaning kept; scripts/check-writing-standards.sh against the pinned blog-craft reports no FAIL (it failed on all five before).

<!-- fr:journal kind=finding scope=plan id=p9-r1 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r1 · finding [open] (reviewer: in scope) · under stealth the code PR was broken: the stealth guard refuses pr_create, and from elsewhere it opened a non-draft PR (phase 9)

product_pr.py _open called gate.forge.pr_create; forge_guard allows only create_pr; real_ghclient hard-codes draft=False for pr_create. The tests monkeypatched pr_create.

<!-- fr:journal kind=finding scope=plan id=p9-r2 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r2 · finding [open] (reviewer: in scope) · _push took any remote chore/ops branch that is an ancestor of HEAD as fr's own, including one at a default-branch commit (phase 9)

Lacked Gate.publish's in_default guard from p7-r5.

<!-- fr:journal kind=finding scope=plan id=p9-r3 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r3 · finding [open] (reviewer: in scope) · a forge failure opening the code PR exited 1 while docs/ops.md lists it under exit 2 (phase 9)

product_pr.py _open.

<!-- fr:journal kind=finding scope=plan id=p9-r4 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r4 · finding [open] (reviewer: in scope) · a stage-8 rerun after the code PR squash-merged re-carried files the default branch changed since, and could open a PR reverting them (phase 9)

ops_gate_cmd.py own ∩ differs.

<!-- fr:journal kind=finding scope=plan id=p9-r5 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r5 · finding [open] (reviewer: in scope) · the artifact-paths tripwire failed on fr/journal/model.py's ledger journal path join (phase 9)

Branch-only, from phase 8's b2dc5fced; same gap as p9-artifact-paths-tripwire-red.

<!-- fr:journal kind=finding scope=plan id=p9-r6 created=2026-12-08T18:49:24+00:00 phase=9 state=open review_scope=in -->
### p9-r6 · finding [open] (reviewer: in scope) · five sentences on this branch exceed the ste 25-word limit, failing CI's writing-standard check (phase 9)

docs/gate-backfill.md, docs/tester-gate.md (3), docs/reference/acceptance-matrix.md; same gap as p9-writing-standard-fails.

<!-- fr:journal kind=review scope=plan id=review-p9 created=2026-12-08T18:49:24+00:00 phase=9 -->
### review-p9 · review · phase 9 review: 6 findings, all in scope, all fixed (phase 9)

Independent reviewer over 412cf2f60..e5f11ba against spec R8a's last case and the leftovers phase. It confirmed the quiet path carries only product files, repo placement is unchanged, a squash or merge-commit rerun carries nothing, the push side's remote-write gate plus stealth content checks is a fair stand-in for fr push, the close-out not waiting for the code PR's merge fits R8-R9, and nothing pre-empts the gates-and-queue plan. Fixes in 04280dfed..ed5957a94 (decision p9-r4-carried-head-host-side). Every tripwire test passes; bounded fast tier 1556 passed, 757 skipped; ops gate files 363 passed; writing-standard check clean against the pinned blog-craft; ruff, mypy, fr docs check and fr acceptance check clean.

<!-- fr:journal kind=finding scope=plan id=p9-r1-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r1 -->
### p9-r1-resolved · finding [fixed] · resolves p9-r1: under stealth the code PR was broken: the stealth guard refuses pr_create, and from elsewhere it opened a non-draft PR (phase 9)

The code PR is a draft opened with create_pr(draft=True), the write the stealth guard allows; the guard is not widened; a test wraps the forge in the real StealthForgeGuard. Red first (10f750e28, 679dd739a).

<!-- fr:journal kind=finding scope=plan id=p9-r2-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r2 -->
### p9-r2-resolved · finding [fixed] · resolves p9-r2: _push took any remote chore/ops branch that is an ancestor of HEAD as fr's own, including one at a default-branch commit (phase 9)

Shared helper fr.ops.gate.own_remote, used by Gate.publish and product_pr._push; a foreign branch at a default-branch commit stops with exit 2. Red first (10f750e28).

<!-- fr:journal kind=finding scope=plan id=p9-r3-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r3 -->
### p9-r3-resolved · finding [fixed] · resolves p9-r3: a forge failure opening the code PR exited 1 while docs/ops.md lists it under exit 2 (phase 9)

A forge failure opening the code PR exits 2, matching docs/ops.md. Red first (10f750e28).

<!-- fr:journal kind=finding scope=plan id=p9-r4-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r4 -->
### p9-r4-resolved · finding [fixed] · resolves p9-r4: a stage-8 rerun after the code PR squash-merged re-carried files the default branch changed since, and could open a PR reverting them (phase 9)

HostGateState records the carried ops head once the PR exists; a rerun at it carries nothing, later ops commits are read from it; real-git test with main moved on after a squash. Red first (10f750e28; decision ec1cc54fc).

<!-- fr:journal kind=finding scope=plan id=p9-r5-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r5 -->
### p9-r5-resolved · finding [fixed] · resolves p9-r5: the artifact-paths tripwire failed on fr/journal/model.py's ledger journal path join (phase 9)

ledger_journal_path builds through paths.below(ledger_root(...)); the tripwire passes with no exemption (04280dfed).

<!-- fr:journal kind=finding scope=plan id=p9-r6-resolved created=2026-12-08T18:49:24+00:00 phase=9 state=fixed resolves=p9-r6 -->
### p9-r6-resolved · finding [fixed] · resolves p9-r6: five sentences on this branch exceed the ste 25-word limit, failing CI's writing-standard check (phase 9)

The five sentences split; scripts/check-writing-standards.sh against the pinned blog-craft reports no FAIL (5b2c050c0).

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · pasted spec text in the PR body tracked fences differently from GitHub, so a Fixes #N could stay live and close an arbitrary issue at merge

pr_body._neutralise_closing vs _prose_lines(as_github=True).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-acceptance.md described R7's owed-walks close-out under quiet, but quiet close_out never read gate-passes.yaml and held on every step

A code gap against R7 (plan phase 4), not a docs error.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md named only the feature's own files as the held close-out's retry trigger

The ledger root is also read.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · the reviewed history was copied twice on seven pages

Left by the earlier merge of main.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · the run shape file left out six new modules and put close_out's first read under the lock

Shape file.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a ledger write whose push was refused was restored in the worktree while its commit stayed, so a rerun duplicated it

record/apply.py with placement/ledger.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · close_out_here dropped why there was no forge

closeout.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · an unknown merge state read as unmerged in ledger.own_merged and target

placement/ledger.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · the PR body rendered an unreadable spec as no spec and a Test Plan heading error as no Test Plan

record/pr_body.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · an unreadable journal or owed identity made the Owed section say not applicable

record/pr_body.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · an unparseable merged record read as not closed out

closeout.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · the driver dropped close-out notices and a refusal's filed issues, and a refusal never became a Need

wave_driver_archive.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · _quiet_inputs_moved swallowed every exception as unchanged

wave_driver_reads.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · read_space swallowed every SettingsError from space_for and read the snapshot

artifacts/paths.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · read_ledgers skipped a ledger whose ref could not be read

acceptance/ledger_fold.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · unfetched_configuration read a failed ls-tree as no artifacts

placement/quiet.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r12 · finding [open] (reviewer: in scope) · the view turned git's own failure into ref not fetched

artifacts/view.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r13 · finding [open] (reviewer: in scope) · fr spec show hid that the artifact branch was not read

spec_locate.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r14 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r14 · finding [open] (reviewer: in scope) · the close-out hold Need dropped each step's exact command

wave_driver_archive.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r15 created=2026-12-08T19:48:47+00:00 state=open review_scope=in -->
### l-errors-r15 · finding [open] (reviewer: in scope) · the shape file put close_out's first read under the lock

Same as l-docs-accuracy-r4.

<!-- fr:journal kind=decision scope=plan id=sec-pr-body-redaction created=2026-12-08T19:48:47+00:00 -->
### sec-pr-body-redaction · decision · PR-body lines built from an error carry no credential, local path or stealth file name

An automated security review of the lens fixes flagged that owed_identity quoted the raw origin URL (a token could ride in its userinfo) and that OSError text with absolute paths reached the public PR body. Fixed in 2ae718722: fr._hosts.redact_url drops userinfo inside owed_identity; every PR-body line from an error goes through unknown_line/unread_line and public_text (redact, checkout path dropped); under stealth one generic line; the detail goes to stderr. Tests in test_debt_owed.py and test_pr_body_review.py, red first. Nothing had been pushed with the leak.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-08T19:48:47+00:00 -->
### review-lenses · review · lens review: docs-accuracy 4, errors 15, security 1; all in scope, all fixed

Three independent reviewers over the feature diff from merge-base 5fb0aafe7, one per lens, each reading the shape file. Fixes in 6a23beed7 and 278e8efd2..2ae718722, then origin/main merged (b28cad95f, clean). Touched files plus every tripwire 1255 passed; bounded fast tier green; ruff, mypy, fr acceptance check, fr docs check and the writing-standard check clean.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: pasted spec text in the PR body tracked fences differently from GitHub, so a Fixes #N could stay live and close an arbitrary issue at merge

Pasted text is read with GitHub's fence rules (_prose_lines(as_github=True)); both reproductions yield no closing ref; owed Closes lines still close. Red first. (278e8efd2)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-acceptance.md described R7's owed-walks close-out under quiet, but quiet close_out never read gate-passes.yaml and held on every step

close_out reads ledger/<fid>/gate-passes.yaml: a gate whose latest pass is owed leaves its steps open with a notice and links the tracker to its rows by one ledger amendment before the close-out commit; unreadable rows or a failed link hold. Under stealth fr gate pass --yes is refused, which the page now says. Red first; row gate-pass-walks-owed gained the test. (8d70ef895, b5dea1069)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md named only the feature's own files as the held close-out's retry trigger

Page names both roots and the refused close-out Need. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: the reviewed history was copied twice on seven pages

Each history appears once, newest first, checked against origin/main. (f977565af)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: the run shape file left out six new modules and put close_out's first read under the lock

Tree lists product_pr, gate_passes, runview, usage/features and gatebackfill/features; the diagram reads first and locks only the re-check, filing and write. (6a23beed7)

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a ledger write whose push was refused was restored in the worktree while its commit stayed, so a rerun duplicated it

The commit stays and is reported as push pending (LedgerPushPending). Red first. (63caaeb47)

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: close_out_here dropped why there was no forge

Holds and refusals name the reason. Red first. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: an unknown merge state read as unmerged in ledger.own_merged and target

Refuses naming why the merge cannot be told. Red first. (63caaeb47)

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: the PR body rendered an unreadable spec as no spec and a Test Plan heading error as no Test Plan

Both render as Unknown. Red first. (2673cbb4d)

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: an unreadable journal or owed identity made the Owed section say not applicable

Renders as Unknown. Red first. (2673cbb4d)

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: an unparseable merged record read as not closed out

Refuses; the driver shows a Need. Red first. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: the driver dropped close-out notices and a refusal's filed issues, and a refusal never became a Need

A refusal is recorded once as a hold, shown as a Need, notices and filed issues reach the operator. Red first. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: _quiet_inputs_moved swallowed every exception as unchanged

An unreadable input is reported once. Red first. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: read_space swallowed every SettingsError from space_for and read the snapshot

A refusal where the fr worktree exists is raised. Red first. (63caaeb47)

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: read_ledgers skipped a ledger whose ref could not be read

FoldError, as the module's contract says. Red first. (63caaeb47)

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: unfetched_configuration read a failed ls-tree as no artifacts

Refuses. Red first. (db6f1c0c2)

<!-- fr:journal kind=finding scope=plan id=l-errors-r12-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r12 -->
### l-errors-r12-resolved · finding [fixed] · resolves l-errors-r12: the view turned git's own failure into ref not fetched

Names git's failure. Red first. (db6f1c0c2)

<!-- fr:journal kind=finding scope=plan id=l-errors-r13-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r13 -->
### l-errors-r13-resolved · finding [fixed] · resolves l-errors-r13: fr spec show hid that the artifact branch was not read

Says the branch was not read. Red first. (b31e9bd3e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r14-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r14 -->
### l-errors-r14-resolved · finding [fixed] · resolves l-errors-r14: the close-out hold Need dropped each step's exact command

Commands and notices reach the operator. Red first. (aeb07240e)

<!-- fr:journal kind=finding scope=plan id=l-errors-r15-resolved created=2026-12-08T19:48:47+00:00 state=fixed resolves=l-errors-r15 -->
### l-errors-r15-resolved · finding [fixed] · resolves l-errors-r15: the shape file put close_out's first read under the lock

Fixed with l-docs-accuracy-r4. (6a23beed7)

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved-2 created=2026-12-09T10:59:18+00:00 state=fixed resolves=p1-r6 answered_by=operator -->
### p1-r6-resolved-2 · finding [fixed] · resolves p1-r6: merged.files_at still returns {} when its ref cannot be read

Fixed on this branch in phase 4 (discovery p4-files-at-refuses): fr.placement.merged.files_at raises ViewUnreachable on an unreadable ref, never {}. The operator chose fixed over filing, 2026-12-09.

<!-- fr:journal kind=finding scope=plan id=p8-r7-resolved-2 created=2026-12-09T10:59:20+00:00 state=fixed resolves=p8-r7 answered_by=operator -->
### p8-r7-resolved-2 · finding [fixed] · resolves p8-r7: under quiet, an op that changed product files gets no chore/ops code PR (R8a's last case)

Fixed on this branch by the Grow phase 9: fr.ops.product_pr.carry pushes chore/ops-<slug> with only the product files and opens it as a draft code PR (R8a's last case). The operator chose fixed over filing, 2026-12-09.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved-2 created=2026-12-09T10:59:28+00:00 phase=2 state=open resolves=p2-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1954 -->
### p2-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1954] · resolves p2-r3: the ledger reads the fr branch tip under quiet, not a commit anchored to the merged PR (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1954.

<!-- fr:journal kind=finding scope=plan id=pending-readers-unplanned-resolved created=2026-12-09T10:59:35+00:00 phase=1 state=open resolves=pending-readers-unplanned filed_as=derio-net/super-fr#1955 -->
### pending-readers-unplanned-resolved · finding [filed → derio-net/super-fr#1955] · resolves pending-readers-unplanned: five PENDING_READERS entries no phase of this plan converts (phase 1)

Filed at deliver as derio-net/super-fr#1955; still owed until discharged.

<!-- fr:journal kind=finding scope=plan id=pending-readers-unplanned-fold-resolved created=2026-12-09T10:59:43+00:00 phase=1 state=open resolves=pending-readers-unplanned-fold filed_as=derio-net/super-fr#1956 -->
### pending-readers-unplanned-fold-resolved · finding [filed → derio-net/super-fr#1956] · resolves pending-readers-unplanned-fold: acceptance/fold.py joins PENDING_READERS and no phase of this plan converts its tip listing (phase 1)

Filed at deliver as derio-net/super-fr#1956; still owed until discharged.
