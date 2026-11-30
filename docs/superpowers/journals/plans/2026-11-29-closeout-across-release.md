<!-- fr:journal-schema=4 -->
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
