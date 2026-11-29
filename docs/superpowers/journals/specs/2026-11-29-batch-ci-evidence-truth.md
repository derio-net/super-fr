<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-ci-evidence-truth

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T19:08:25+00:00 input=true -->
### operator-brief · discovery · Batch ci-evidence-truth brief (5 issues, one PR)

/fr-goal batch ci-evidence-truth — derio-net/super-fr, 5 issues delivered as ONE pull request.
Batch title: Run and acceptance evidence read the right commit: deliver waits on HEAD's CI,
acceptance check on a behind branch, review blocks off-phase.
- #1752 deliver's tests: ci judges a superseded run on an older commit as failing while HEAD's
  run is still going (run/ci_evidence.py _ci_sha). Seen live on #1749.
- #1773 acceptance check: on a branch behind main, rows folded from main are resolved against
  the branch's tree and fail; the PR run passes, so it blocks only the push check.
- #1692 a reviewer's fenced review-findings block is validated only for phase targets, so the
  skill's d-r<k> block is unchecked (run_cmd.py ~2689-2717).
- #1637 no cap on repeated exit-75 re-runs (fr pr / settle wait); spec section E chose unbounded.
- #1599 fr-goal has no honest round-2 trigger when a round-1 answer reopens the scope
  (record/model.py:353, run_cmd.py:6887); add an answer-reopened-scope trigger checked against
  the transcript; touches the record kind.
Delivery rules: branch feat/batch-ci-evidence-truth; draft PR as soon as the spec is committed,
with one `Closes derio-net/super-fr#<n>` line per member; no member issue as a phase
tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add
approved-fr. Batches closeout-across-release and test-flakes may conflict; the one landing
second resolves the queue's hand-back.

<!-- fr:journal kind=decision scope=spec id=q1-superseded-run-fix created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q1-superseded-run-fix · decision · #1752: fix on the fr side only

Operator chose: in fr.run.ci_evidence, never walk past a same-tree commit whose CI is still running, and read a gate whose workflow run concluded cancelled as superseded. ci.yml unchanged. (R1-R4)

<!-- fr:journal kind=decision scope=spec id=q2-behind-branch-rows created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q2-behind-branch-rows · decision · #1773: skip merged-elsewhere rows with one warning

Operator chose: rows no working-tree fragment defines are left out of ref resolution on a branch behind the default ref, with one warning naming the count and the merge fix. (R5-R7)

<!-- fr:journal kind=decision scope=spec id=q3-review-block-scope created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q3-review-block-scope · decision · #1692: debug and spec reviews owe a checked review-findings block

Operator chose debug + spec-review (not the recommended debug only): fr-spec-reviewer also ends its return with a fenced block of s<k> ids, an agents kind change. (R8-R10)

<!-- fr:journal kind=decision scope=spec id=q4-settle-pending-cap created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q4-settle-pending-cap · decision · #1637: an enforced cap on fr pr settle exit-75 re-runs

Operator chose an enforced cap in fr (not the recommended prose cap): settle records the first exit-75 time per repo, PR and head in the host cache and exits 2 past the cap. The 45-minute bound is the spec author's call. (R11-R13)

<!-- fr:journal kind=decision scope=spec id=q5-reopened-scope-proof created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q5-reopened-scope-proof · decision · #1599: answer-reopened-scope needs a free-text round-1 answer

Operator chose: accepted only when a round-1 answer is not one of its question's offered labels, read from the transcript; the reason names that question; unreadable transcript -> claimed. (R14-R17)

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI tests, no walk, no post-merge gate

Operator chose: CI unit and integration tests prove every row (each row `none`), strategy none, no gate, no post-merge Test Plan rows.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-29T19:08:25+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · evidence verdicts hinge on edge cases (cancelled runs, behind branches, free-text answers): pin each with a test
