<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-base-session-commit--omp-base-session-commit

<!-- fr:journal kind=repro scope=debug id=base-session created=2026-12-23T23:21:06+00:00 -->
### base-session · repro · Selective commit refused after creating a chart from the base checkout (#2208)

Operator-supplied walk, omp 19.8.12 with fr 11.1.3, disposable local origin: start omp at base, load fr-brainstorming, enter fr-wayfinding and create a worktree. The chart passes offline checks there but eval with commit.draft(repo=<absolute worktree>) is refused. Same-id --resume with --cwd still uses base. A new omp session in the existing worktree selectively committed the reviewed, previously untracked chart; D1 was already journaled.

<!-- fr:journal kind=hypothesis scope=debug id=cwd-not-target created=2026-12-23T23:21:23+00:00 -->
### cwd-not-target · hypothesis · Workspace binding and commit target do not move the session

The tool_call handler uses ctx.cwd before eval runs. Compare its code refusal with the selective commit target and the two skills: the missing recovery may be specific to the session directory rather than the worktree or chart.

<!-- fr:journal kind=root-cause scope=debug id=missing-handoff created=2026-12-23T23:21:41+00:00 -->
### missing-handoff · root-cause · The base-session refusal gives shell advice, not an omp handoff

The extension passes the session directory and the literal tool name to the shell guard, not the eval code or commit target. That is intentional. The generic refusal and isolation and wayfinding skills omit the switch to a new session in the existing valid worktree. A shell cd or repo argument cannot relocate eval, and the reported same-id resume retained base. A new session must review prior edits explicitly and cannot inherit an open operator answer.

<!-- fr:journal kind=finding scope=debug id=handoff created=2026-12-24T07:53:16+00:00 state=fixed -->
### handoff · finding [fixed] · Explain how to commit from a fresh omp session in the existing workspace

The reported failing walk retained the base directory on resume. The extension now gives eval-specific recovery instead of shell commands, without changing the guard. Both skills and the operator guides cover pending files, verified decisions and open gates. The shell regression test arms a bound base session and checks refusal even with an explicit worktree target, then checks a fresh worktree session. With the candidate bundle on omp 19.8.12 and fr 11.1.3, a new disposable local fixture reproduced the refusal from base. A fresh session in the same workspace reviewed imported D1 and selected the untracked chart unit 1a. Only the chart was committed; the journal was unchanged and both other files stayed untracked. Offline epic checks passed before and after. No operator answer was simulated. Targeted results: 75 Bun tests, 158 pytest passes (128 skipped), bundle and docs checks passed.

<!-- fr:journal kind=review scope=debug id=final-handoff-review created=2026-12-24T08:00:32+00:00 -->
### final-handoff-review · review · Independent review of the corrected head and no-operations declaration

The original review found that adding a second closing link broke the landing-page guarantee parser (d-r1). Fixed in 5e75fbb7c4 by moving the omp link into the explanation. The real landing page and links test passed, with 159 targeted pytest passes, 128 skipped, 75 Bun passes and clean docs and bundle checks. Renewed independent review found no issues. It confirmed the strict base-session refusal, consistent recovery instructions, preservation of pending chart edits, verified decisions and operator gates, and the operator's declaration that no additional steps are required.

<!-- fr:journal kind=review scope=debug id=reviewed-ci-correction created=2026-12-24T08:16:52+00:00 -->
### reviewed-ci-correction · review · Independent review of the final wording and operator declaration

No findings on 05ed94fb06. The reviewer confirmed strict base-session refusal, consistent guidance for the same workspace, preserved edits and verified decisions, session-bound operator gates and no extra follow-up. CI had flagged multiple instructions in one step. The revised guide gives each handoff step one instruction. The site-build job passed on the new head, along with local docs checks and 13 targeted documentation tests (one skipped).
