<!-- fr:journal-schema=5 -->
# Journal: 2026-11-29-closeout-across-release

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T23:12:57+00:00 input=true -->
### operator-brief · discovery · Batch closeout-across-release: the dispatch brief as given

/fr-goal batch closeout-across-release

Batch `closeout-across-release` of derio-net/super-fr: 3 issues, delivered as ONE pull request.

Batch title: Close-out works across a release, from the base clone, and for a debug run

super-fr#1711 — verify-merge / isolation down: a close-out across a release reads the release's version bump as work missing from the branch. A close-out across a release: verify-merge/isolation down read the release's version bump on a version-bearing surface as branch work missing from main, and refuse. Version surfaces (scripts/version_surfaces.py) should be excluded from the comparison.

super-fr#1761 — closeout: base-clone closeout leaves uncommitted journal, owed-issue discharge fails, acceptance row not moved. Following fr pickup's close-out sequence from the base clone: closeout outcome writes there then refuses to commit on main, the owed-issue discharge fails, and the acceptance row is not moved. The four printed steps disagree about where they run (seen in a consumer repo).

super-fr#1753 — fr archive --branch never archives a debug run's cursor and usage file (no plan to follow). fr archive --branch archives a run cursor only as a plan follower, so an fr-debugging run (no plan) keeps its cursor and usage file live; only --all moves them. Seen live on #1751.

Why these belong together: Tier 3: three ways a close-out is refused or half-done (version bump read as missing work, base-clone steps disagree, debug cursor never archived).

Delivery rules: branch feat/batch-closeout-across-release; draft PR as soon as the spec is committed, body with one "Closes derio-net/super-fr#<n>" line per member (1711, 1761, 1753); no member issue as a phase tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=d-1711-fix created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1711-fix · decision · #1711: merge-aware fork, no version-surface exclusion

Operator chose the merge-aware fork (recommended): when start is the fork, move it to the newest base commit the branch merged in after it. Version surfaces are not excluded: fr cannot know a consumer repo's version files.

<!-- fr:journal kind=decision scope=spec id=d-1761-outcome-site created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-outcome-site · decision · #1761.1: outcomes are recorded inside the archive workspace

Operator chose (recommended): under placement repo the brief brings up the housekeeping workspace right after verify-merge, the Test Plan outcomes run inside it, and closeout outcome refuses before writing on the default branch, naming the isolation up line. Quiet/stealth unchanged.

<!-- fr:journal kind=decision scope=spec id=d-1761-owed-discharge created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-owed-discharge · decision · #1761.2: --ran/--na --supersede discharges the owed entry

Operator chose (recommended): --ran or --na with --supersede over an owed step also resolves the owed entry fixed in the same commit and closes or prints its Closes line as fr journal resolve does; the owed issue's text names that command.

<!-- fr:journal kind=decision scope=spec id=d-1761-row-walk created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-row-walk · decision · #1761.3: print set-status walk lines for walk-owed rows when the step names none

Operator chose (recommended): move nothing; after --ran on steps naming no rows, print one fr acceptance set-status --walk ... --status walked line per walk-owed row citing the spec.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-verification · decision · Verification: shape default, gate developer; #1761.4 by rewording the carry line

Operator chose (recommended): rows verified by unit tests and CI (row lines none with reasons), run gate developer so nothing holds the close-out. #1761 point 4 is fixed by rewording CARRY_LINE to name fr migrate artifacts --yes.

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · _past_base_merges' 'on the base' test is always true under R1's precondition, so a branch's own work can read present

Under R1 the tip is an ancestor of base_ref, so every parent is too; --is-ancestor cannot tell a base merge from a merged side topic or a base commit holding an earlier landing. Fix: oldest-first walk, accept p only when on the base's first-parent line and merge-base(p, M^1) is the current fork or older; real-git tests for a reverted side topic and a reverted earlier landing. (landing.py:415-465)

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · Design-shape diagram draws a merge-commit landing, where the fork is already B1 today

For a merge-commit landing of T itself _landing_fork returns merge-base(L^1, T) = B1 and never reads start (landing.py:418-420, 456-465). Redraw the case R1 changes.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · The brief's order lives in branch_closeout_brief, not closeout_brief

closeout.py:261 branch_closeout_brief holds placement and the lines; closeout_brief (540-597) only delegates.

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · housekeeping_branch(run_root, run_id) is not the existing helper's signature; --run needs the cursor's plan

_housekeeping_branch(branch, run_extras) at closeout.py:239-249 depends on run_extras.plan_path; a run-id form must read the cursor. The --spec name is new.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · R7 under the DevOps stage: the discharge's Closes line goes into captured output no PR body carries

ops/gate.py:1228-1236 records --ran/--na --supersede from the ops workspace and captures output; _close_at_merge only prints (journal_cmd.py:707-725). State the behaviour for this caller; docs/ops.md:373-376.

<!-- fr:journal kind=finding scope=spec id=s-r6 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r6 · finding [open] (reviewer: in scope) · R9's --feature <spec-slug> should use the slug helper fr already uses for the same command

The brief's walk lines use feature_flag(repo_root, spec=spec_rel) (closeout.py:527-536); name it so the lines agree.

<!-- fr:journal kind=finding scope=spec id=s-r7 created=2026-11-29T23:21:28+00:00 state=open review_scope=in -->
### s-r7 · finding [open] (reviewer: in scope) · R6's refusal predicates: head_on_default_branch reads 'cannot tell' as off-default; name the repo-placement test

git.py:466-479 folds None into False, leaving the #1761 symptom when origin/HEAD is unreadable; use default_branch_answer. Name outside_repo(root) is None (closeout.py:285); --spec never calls run_checkout.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-29T23:21:28+00:00 -->
### spec-review-1 · review · independent spec review: 7 findings, all in scope, all fixed in the spec

fr-spec-reviewer raised s-r1..s-r7. Every recorded decision honoured; R4, R7 single-record apply, R10 carry-line substring and the six rows checked sound. All seven fixed in the spec.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-29T23:21:28+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · R1 must be proven against real git topologies (fast-forward landing, side-topic merge, landed twice, reverts), not only the #1711 shape

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T23:21:28+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · R2 and R6 add git-call failure paths and a refusal whose 'cannot tell' case is easy to get wrong

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: _past_base_merges' 'on the base' test is always true under R1's precondition, so a branch's own work can read present

R1/R2/Design now use an oldest-first walk that accepts p only when it is on the base's first-parent line and merge-base(p, M^1) is the current fork or older; R3 names the reverted side-topic and earlier-landing cases the tests must keep missing.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: Design-shape diagram draws a merge-commit landing, where the fork is already B1 today

Design shape redrawn as the real #1711 topology: local tip T behind PR head H, landed by L through its second parent, so the first-parent walk ends at T and today's fork is start; plus the side-topic case.

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: The brief's order lives in branch_closeout_brief, not closeout_brief

Design and Design shape name branch_closeout_brief (closeout.py:261).

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: housekeeping_branch(run_root, run_id) is not the existing helper's signature; --run needs the cursor's plan

Design defines run_housekeeping_branch(root, run_id), reading the cursor and calling _housekeeping_branch with its emitted plan; the --spec name is stated as new.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: R7 under the DevOps stage: the discharge's Closes line goes into captured output no PR body carries

R7 excludes a --pr-head call (the DevOps stage): it supersedes without resolving, unchanged, so docs/ops.md stays true.

<!-- fr:journal kind=finding scope=spec id=s-r6-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r6 -->
### s-r6-resolved · finding [fixed] · resolves s-r6: R9's --feature <spec-slug> should use the slug helper fr already uses for the same command

R9's design uses fr.acceptance.amend.feature_flag(root, spec=...), the brief's own flag, and adds --walk-outcome pass to match.

<!-- fr:journal kind=finding scope=spec id=s-r7-resolved created=2026-11-29T23:21:28+00:00 state=fixed resolves=s-r7 -->
### s-r7-resolved · finding [fixed] · resolves s-r7: R6's refusal predicates: head_on_default_branch reads 'cannot tell' as off-default; name the repo-placement test

R6 refuses when default_branch_answer is True or None (None counts as the default branch, as for fr archive, #1486) and names outside_repo(root) is None as the placement test for --run and --spec.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T23:21:30+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  archive-branch-planless-run: none
  closeout-fork-ignores-base-merges: none
  closeout-outcome-in-workspace: none
  closeout-ran-discharges-owed: none
  closeout-ran-prints-row-walks: none
  migration-carry-line: none
row_kinds:
  archive-branch-planless-run: none
  closeout-fork-ignores-base-merges: none
  closeout-outcome-in-workspace: none
  closeout-ran-discharges-owed: none
  closeout-ran-prints-row-walks: none
  migration-carry-line: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-closeout-across-release-p1 created=2026-11-29T23:24:11+00:00 -->
### tier-2026-11-29-closeout-across-release-p1 · decision · hard: P1 changes the landing gate (_fork_point) that verify-merge, isolation down, gc and archive all rely on; a wrong fork is a false verify

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-closeout-across-release-p2 created=2026-11-29T23:24:15+00:00 -->
### phase-split-2026-11-29-closeout-across-release-p2 · decision · ask: P2 serves #1761 and #1753 (the close-out flow and the archive of a debug run), separate from P1's #1711 fork
