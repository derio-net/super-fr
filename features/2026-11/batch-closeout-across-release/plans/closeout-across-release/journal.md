<!-- fr:journal-schema=5 -->
# Journal: 2026-11-29-closeout-across-release

<!-- fr:journal kind=decision scope=plan id=p1-fixtures-reach-the-start-branch created=2026-11-30T00:01:10+00:00 phase=1 -->
### p1-fixtures-reach-the-start-branch · decision · The phase-1 fixtures are built so each reaches `_fork_point`'s `start` branch and each base test decides its own case (phase 1)

Three deviations from the plan's step text, each needed for the RED step to
reproduce the bug or for the test to exercise the rule it names:

- The #1711 fixture puts the version line and a branch-edited setting in one
  file (`project.txt`). With the version in a file the branch never edits, the
  branch's merged blob was once on the base, `_branch_blob_was_on_base` reads it
  landed, and the RED step passed. #1711's `pyproject.toml` was edited by the
  branch too, so its merged blob was never on the base.
- The side topic X forks from S, not from A, so `merge-base(X, M^1)` IS the
  fork and only the first-parent test keeps X from moving it. Mutation-checked:
  dropping that test turns this case green-to-red.
- The earlier-landing case lands the second time through a PR head that merged
  the base again (as in #1711), not by fast-forward: a fast-forward leaves B off
  the base's first-parent line, so the merge-base test would never be reached.
  Mutation-checked: dropping the merge-base test changes this case's outcome.
- Reverts write the file back to a held blob (S holds `a.txt`/`x.txt` = orig),
  since a revert of a file the branch only added is indistinguishable by
  content (`_branch_blob_was_on_base`'s documented absence rule).

<!-- fr:journal kind=discovery scope=plan id=p1-ancestry-path-skips-an-indirect-second-parent created=2026-11-30T00:01:10+00:00 phase=1 -->
### p1-ancestry-path-skips-an-indirect-second-parent · discovery · `rev-list --first-parent --ancestry-path T..base` lists a landing merge only when T is its direct second parent (phase 1)

Observed on git 2.53 in the fixtures: a --no-ff landing L whose second parent IS
the tip is listed (so `_landing_fork` finds it); one that reaches the tip through
an intermediate PR-head merge H (L^2 = H, H^1 = T) is not, so the walk ends at the
tip. That is why #1711's live path fell back to `start`.

<!-- fr:journal kind=discovery scope=plan id=p1-replay-1711-real-commits created=2026-11-30T00:01:10+00:00 phase=1 -->
### p1-replay-1711-real-commits · discovery · Replay on this repo's real (phase 1)

Local branch at 59ee50bf5, base origin/main, `branch_changes_present`:
start=None: fork 59ee50bf5d, 0 changed, missing []. start=ec7d19829 (parent of
d4cfa9b15): fork 555f38f71c (the newest base commit merged in), 320 changed paths
(was 453 from `start`), missing [] (was ['pyproject.toml']). The probe branch was
deleted afterwards.

<!-- fr:journal kind=finding scope=plan id=p1-direct-noff-relanding-misses-an-earlier-ff-landing created=2026-11-30T00:01:10+00:00 phase=1 state=open review_scope=out -->
### p1-direct-noff-relanding-misses-an-earlier-ff-landing · finding [open] (reviewer: out of scope) · A branch that landed by fast-forward, merged its base, then landed again by a direct --no-ff merge, does not judge the first landing's revert (phase 1)

Pre-existing, outside R1-R3 (which change only the `start` fallback). Shape: S; A
on the branch; fast-forward landing; base commit B; branch merges B (M1), adds C;
base lands C with `merge --no-ff` (L2, second parent C); base reverts A's change.
`_landing_fork` from C finds L2, moves the fork to merge-base(L2^1, C) = B, finds
no earlier landing merge (the first was a fast-forward) and returns B, so `start`
is never consulted and `B..C` does not hold A's change: the revert reads present.
A fix would apply `start` (or this phase's walk) after `_landing_fork` ends on a
fork that a fast-forward landing preceded.

<!-- fr:journal kind=discovery scope=plan id=p1-acceptance-moved-by-set-status created=2026-11-30T00:01:10+00:00 phase=1 -->
### p1-acceptance-moved-by-set-status · discovery · Row closeout-fork-ignores-base-merges moved to ci with fr acceptance set-status (commit 6ddaac0d2) (phase 1)

The implement-phase step emits only `journal:plan` and `plan:ticks`, so its
record holds no `acceptance:` section; the row (still pending on this branch)
was rewritten in place by `fr acceptance set-status --status ci` with the level
ref `unit=super-fr:tests/unit/test_landing_base_merges.py#test_a_merge_of_the_base_is_not_the_branchs_own_change`
(the `<repo>` part is the repo name, not `owner/repo`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T00:01:10+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a smoke test and a change fragment: no production code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T00:10:36+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · _past_base_merges trusts a single `git merge-base`; on a criss-cross git may print the base-side ancestor and a reverted change of the branch's own reads present (phase 1)

landing.py:492-500. When `merge-base --all p M^1` has several bases (the branch merged base F, then the base landed the branch's A on its own with --no-ff), plain merge-base prints one chosen by commit date; printing F moved the fork past A, so a later revert of a.txt read present (old code: missing). Reproduced with fixed dates. Fix: `merge-base --all`, every base must be the fork or older.

<!-- fr:journal kind=review scope=plan id=review-p1-1 created=2026-11-30T00:10:36+00:00 phase=1 -->
### review-p1-1 · review · phase 1 review: 1 in-scope finding (p1-r1), fixed with a date-pinned criss-cross test (phase 1)

Independent reviewer read the phase-1 diff (66442d670..9e73b76f4) against spec R1-R3. Raised p1-r1 (criss-cross merge base), fixed in 'judge every merge base of a criss-cross' with test_a_criss_cross_landing_reverted_still_reads_missing in both commit orders (the base-first order fails on the old code). Checked sound: side-topic and earlier-landing halves each exercised alone, the #1711 fixture reaches the start branch, #757/#741/#753 behaviour and messages kept, octopus merges, every git failure raises, cost bounded by the base's movement since start.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T00:10:36+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: _past_base_merges trusts a single `git merge-base`; on a criss-cross git may print the base-side ancestor and a reverted change of the branch's own reads present (phase 1)

_past_base_merges reads `git merge-base --all` and moves the fork only when every base is the fork or an ancestor of it (_at_or_below); spec R1/Design amended; test_a_criss_cross_landing_reverted_still_reads_missing pins both commit orders with fixed dates.

<!-- fr:journal kind=finding scope=plan id=p1-direct-noff-relanding-misses-an-earlier-ff-landing-resolved created=2026-11-30T00:10:36+00:00 phase=1 state=open resolves=p1-direct-noff-relanding-misses-an-earlier-ff-landing out_of_scope=true -->
### p1-direct-noff-relanding-misses-an-earlier-ff-landing-resolved · finding [out-of-scope] · resolves p1-direct-noff-relanding-misses-an-earlier-ff-landing: A branch that landed by fast-forward, merged its base, then landed again by a direct --no-ff merge, does not judge the first landing's revert (phase 1)

The gap is in _landing_fork's walk for a branch that re-lands by a direct --no-ff merge after an earlier fast-forward landing; this change does not touch that walk's result (the start branch it changes is not reached in that shape), so the gap predates it.

<!-- fr:journal kind=discovery scope=plan id=p2-existing-outcome-tests-on-no-remote-repos created=2026-11-30T00:42:25+00:00 phase=2 -->
### p2-existing-outcome-tests-on-no-remote-repos · discovery · R6 refuses where fr cannot tell, so no-remote fixtures need default_branch_answer pinned (phase 2)

Fixtures that run `fr closeout outcome` in a repo with no remote now hit the R6 refusal
(default_branch_answer is None there). test_closeout_outcome.py gets an autouse fixture
patching fr.git.default_branch_answer to False; test_printed_commands_run.py's World does
the same, since the printed closeout lines run in the housekeeping workspace.

<!-- fr:journal kind=discovery scope=plan id=p2-walk-hints-are-non-strict created=2026-11-30T00:42:25+00:00 phase=2 -->
### p2-walk-hints-are-non-strict · discovery · The R9 walk hints never refuse (phase 2)

They print after the outcome is committed, so `_spec_rows(strict=False)` returns no hints
for an unreadable matrix or Verification section instead of exiting 2 over a recorded
outcome. `_row_walks` keeps the strict refusal.

<!-- fr:journal kind=discovery scope=plan id=p2-acceptance-moved-by-set-status created=2026-11-30T00:42:25+00:00 phase=2 -->
### p2-acceptance-moved-by-set-status · discovery · The five phase rows moved to ci with fr acceptance set-status (phase 2)

The implement-phase step has no acceptance section; each row was rewritten in place
(commits 8a25793 to 70ff215), level refs named by test NAME.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T00:42:25+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the follower's plan and planless branches share no 'already exists' check: the planless branch falls through to the one archive_run_cursor call and the one existing check below it

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · DevOps stage `--na --supersede` over an owed step passes no --pr-head, so outcome now discharges it (phase 2)

ops/gate.py:1226-1235 adds --pr-head only for ran; an n/a over an owed step reached outcome with pr_head=None and was discharged inside captured output (Closes lost; under quiet/stealth a forge close). docs/ops.md:379 claimed the stage never resolves.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · record/apply.py discharges_owed docstrings still say only `fr journal resolve` discharges (phase 2)

apply.py:96-98 and 190-192.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · R9 walk line prints --status walked for a row still owed on another harness (phase 2)

closeout_cmd.py _walk_hints: set-status does not check walk_verified, so pasting it marks a multi-harness row walked early; _row_walks keeps the status.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · R6 refusal text differs from the spec (phase 2)

closeout_cmd.py:285-292 prints 'on the default branch'; the spec showed '<default>'. The code's form is right when the answer is None.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · planless hold messages can read 'belongs to branch None' / 'plan None is archived' (phase 2)

archive_cmd.py:597, 609.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · no test pins the R6 refusal name to the brief's chore/archive-<plan> for a run with a plan (phase 2)

run/closeout.py run_housekeeping_branch vs closeout_brief read the plan through two readers.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · .claude/rules/artifact-versioning.md still promises 'the next fr command migrates and commits it' (phase 2)

Line 198; R10 retracted that promise in CARRY_LINE.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · R8 --spec selector in the owed how-line is not shell-quoted (phase 2)

closeout_cmd.py:167; gatebackfill quotes the same argument.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-11-30T00:51:34+00:00 phase=2 state=open review_scope=out -->
### p2-r9 · finding [open] (reviewer: out of scope) · earlier superseded owed entries of the same step stay open in open_owed_ids (phase 2)

journal/model.py:766-779. Superseding never closed older owed entries; only the effective one is discharged now, which is what R7 asks.

<!-- fr:journal kind=review scope=plan id=review-p2-1 created=2026-11-30T00:51:34+00:00 phase=2 -->
### review-p2-1 · review · phase 2 review: 8 in-scope findings fixed, 1 out of scope (phase 2)

Independent reviewer read 6e6e5ca..114452a89 against R4-R10. R4, R5, R6 (before any write, True and None), R7 single-commit apply and discharge_filed parity, R8 against the fold, other callers (collected close-out, ops workspace), mirrors and docs check all sound. Raised p2-r1..p2-r8 (fixed in 'the DevOps stage never discharges, walk lines keep a row owed elsewhere, quoted spec selector') and p2-r9 (out of scope).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: DevOps stage `--na --supersede` over an owed step passes no --pr-head, so outcome now discharges it (phase 2)

ops/gate.py passes a hidden --no-discharge on every outcome call, and outcome skips the discharge for it as for --pr-head; test_no_discharge_supersedes_the_owed_entry_without_resolving_it covers n/a. docs/ops.md:379 is now true.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: record/apply.py discharges_owed docstrings still say only `fr journal resolve` discharges (phase 2)

Both docstrings name fr journal resolve and fr closeout outcome (R7).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: R9 walk line prints --status walked for a row still owed on another harness (phase 2)

_walk_hints keeps the row's status and prints 'still owed on <harnesses>' when owed_harnesses(row) names another harness; test_a_walk_line_keeps_the_status_of_a_row_still_owed_on_another_harness.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: R6 refusal text differs from the spec (phase 2)

Spec's refusal text now reads 'refusing to record on the default branch', matching the code (which also covers the None answer).

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: planless hold messages can read 'belongs to branch None' / 'plan None is archived' (phase 2)

An unreadable branch reads 'names no plan and fr cannot read its branch'; a planless existing destination reads 'names no plan, and <dst> already exists'.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: no test pins the R6 refusal name to the brief's chore/archive-<plan> for a run with a plan (phase 2)

test_the_outcome_refusal_names_the_briefs_housekeeping_branch_for_a_run_with_a_plan writes the cursor and asserts run_housekeeping_branch is the brief's isolation up name.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: .claude/rules/artifact-versioning.md still promises 'the next fr command migrates and commits it' (phase 2)

artifact-versioning.md now says the refusal names isolation up then fr migrate artifacts --yes, and that a read-only command migrates nothing.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: R8 --spec selector in the owed how-line is not shell-quoted (phase 2)

The --spec selector is shlex.quote'd.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-11-30T00:51:34+00:00 phase=2 state=open resolves=p2-r9 out_of_scope=true -->
### p2-r9-resolved · finding [out-of-scope] · resolves p2-r9: earlier superseded owed entries of the same step stay open in open_owed_ids (phase 2)

Older owed entries left open after a supersede predate this change; R7 discharges the effective entry the operator's new outcome replaces.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · the cannot-tell (None) refusal says 'on the default branch' and names a remedy that cannot cure an unreadable default ref

Lens errors: the cannot-tell (None) refusal says 'on the default branch' and names a remedy that cannot cure an unreadable default ref.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · R7's printed Closes line reaches no PR body: the brief opens the housekeeping PR with --fill

Lens errors: R7's printed Closes line reaches no PR body: the brief opens the housekeeping PR with --fill.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · _walk_hints swallows an unreadable matrix or Verification section silently

Lens errors: _walk_hints swallows an unreadable matrix or Verification section silently.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · _journal_entries returns [] on a parse error, silently skipping the discharge; discharge_filed got post-commit entries

Lens errors: _journal_entries returns [] on a parse error, silently skipping the discharge; discharge_filed got post-commit entries.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · _git_out reports an empty answer as 'failed (exit 0): '

Lens errors: _git_out reports an empty answer as 'failed (exit 0): '.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · 01-fr-goal.md close-out order put archive before fr status and the workspace at archive

Lens docs-accuracy: 01-fr-goal.md close-out order put archive before fr status and the workspace at archive.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/ops.md recovery command discharges the owed entry and the page does not say so

Lens docs-accuracy: docs/ops.md recovery command discharges the owed entry and the page does not say so.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · the DevOps stage's --no-discharge is untested at the gate

Lens tests: the DevOps stage's --no-discharge is untested at the gate.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · R7's forge-close path, unfiled entry, resolution note and no re-resolve were untested

Lens tests: R7's forge-close path, unfiled entry, resolution note and no re-resolve were untested.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · R6 only exercised through a stubbed default_branch_answer; an older test pinned a state R6 refuses

Lens tests: R6 only exercised through a stubbed default_branch_answer; an older test pinned a state R6 refuses.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · R3 proven for verify-merge only; down, archive and the ff-after-base-merge topology untested

Lens tests: R3 proven for verify-merge only; down, archive and the ff-after-base-merge topology untested.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · _past_base_merges raise paths untested beyond --merges

Lens tests: _past_base_merges raise paths untested beyond --merges.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · R4 tests skipped the PR body and shape files and two hold reasons

Lens tests: R4 tests skipped the PR body and shape files and two hold reasons.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-11-30T01:22:12+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · refusal-name agreement tested only for a run with a plan, live cursor

Lens tests: refusal-name agreement tested only for a run with a plan, live cursor.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-30T01:22:12+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy, errors and tests, 14 in-scope findings, all fixed

One reviewer per lens over 20bb7a369..HEAD with the shape file. docs-accuracy raised 2, errors 5, tests 7, all in scope; each fixed with a test (docs-accuracy r1 is a page reorder). Shape file matched the diff in all three reviews.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: the cannot-tell (None) refusal says 'on the default branch' and names a remedy that cannot cure an unreadable default ref

0b3bec978: for None the refusal says fr cannot tell, names git remote set-head origin -a / checkout.defaultRemote, then isolation up; test_outcome_refuses_on_the_default_branch_before_writing[None].

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: R7's printed Closes line reaches no PR body: the brief opens the housekeeping PR with --fill

0892e53f2: the brief's PR line says its body carries every Closes line the outcome commands printed; test_l_errors_r2_the_housekeeping_pr_carries_the_printed_closes_lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: _walk_hints swallows an unreadable matrix or Verification section silently

5039d7bda: a warning line names the error and fr acceptance status; test_l_errors_r3_an_unreadable_matrix_warns_after_the_outcome_is_recorded.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: _journal_entries returns [] on a parse error, silently skipping the discharge; discharge_filed got post-commit entries

e10d300ef: an unreadable spec journal refuses before writing, discharge_filed gets the pre-write entries; test_l_errors_r4_an_unreadable_spec_journal_refuses_before_writing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: _git_out reports an empty answer as 'failed (exit 0): '

7b88957c0: says '<what> printed no commit'; test_a_failing_git_call_in_the_walk_raises[merge-base-all-empty].

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: 01-fr-goal.md close-out order put archive before fr status and the workspace at archive

27f938c0e: the page follows the brief's order (workspace, Test Plan, fr status, findings and archive, commit, PR, down).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/ops.md recovery command discharges the owed entry and the page does not say so

9762bb5ba: the stage's recovery command carries --no-discharge, gate.py's comment and docs/ops.md corrected; test_stage_6_names_the_recovery_command_and_a_rerun_completes.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: the DevOps stage's --no-discharge is untested at the gate

9762bb5ba: test_l_tests_r1_a_stage_outcome_over_an_owed_step_never_discharges[ran|na].

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: R7's forge-close path, unfiled entry, resolution note and no re-resolve were untested

9d6d722d4: four R7 tests (forge close where the discharge does not travel, unfiled entry, body = text, second ran resolves nothing).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: R6 only exercised through a stubbed default_branch_answer; an older test pinned a state R6 refuses

c698f8c38: test_r6_on_the_default_branch_in_real_git_the_outcome_is_refused (no stub); the old tests retargeted to a detached HEAD.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: R3 proven for verify-merge only; down, archive and the ff-after-base-merge topology untested

b47a4fb13: reap hazard and archive's landed guard on the #1711 shape, ff after a base merge (present) and then reverted (missing).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: _past_base_merges raise paths untested beyond --merges

7b88957c0: the failing-runner test parametrized over base-line, merge-base --all (fail and empty) and is-ancestor exit 128.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: R4 tests skipped the PR body and shape files and two hold reasons

a64d9d718: PR body and shape move; unreadable-branch and existing-destination holds tested.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-11-30T01:22:12+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: refusal-name agreement tested only for a run with a plan, live cursor

08213a3b9: parametrized over plan/no-plan and live/archived cursors.

<!-- fr:journal kind=finding scope=plan id=p1-direct-noff-relanding-misses-an-earlier-ff-landing-resolved-2 created=2026-11-30T01:23:13+00:00 phase=1 state=open resolves=p1-direct-noff-relanding-misses-an-earlier-ff-landing tracked_by=https://github.com/derio-net/super-fr/issues/1818 -->
### p1-direct-noff-relanding-misses-an-earlier-ff-landing-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1818] · resolves p1-direct-noff-relanding-misses-an-earlier-ff-landing: A branch that landed by fast-forward, merged its base, then landed again by a direct --no-ff merge, does not judge the first landing's revert (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1818.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved-2 created=2026-11-30T01:23:21+00:00 phase=2 state=open resolves=p2-r9 tracked_by=https://github.com/derio-net/super-fr/issues/1819 -->
### p2-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1819] · resolves p2-r9: earlier superseded owed entries of the same step stay open in open_owed_ids (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1819.
