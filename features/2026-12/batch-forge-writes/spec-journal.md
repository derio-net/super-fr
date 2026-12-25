<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-forge-writes

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T11:10:30+00:00 input=true -->
### operator-brief · discovery · Batch forge-writes: claims, locks and debt writes behave (6 issues, one PR)

Batch `forge-writes` of derio-net/super-fr: 6 issues, delivered as ONE pull request.
Batch title: Claims, locks and debt writes behave.

- super-fr#1862: the batch claim reads its forge policy through the forge while the driver
  reads the clone's. `claim_writes.quiet_block` always reads through `client_policy`;
  `WaveDriver.policy` reads the checkout's settings when it has one, so with an explicit
  `--checkout` the two can disagree on whether labels and comments may be written.
- super-fr#1863: a shared FR_TRIAGE_LOCK_DIR allows symlink planting, lock denial of service
  and forged holder text (default umask, no owner check, open follows symlinks).
- super-fr#1898: batch adopt's remote branch delete (and close/comment) on the product repo
  sits outside git.push/git.pr; only `--yes` guards them.
- super-fr#1851: other exact-login trust checks outside triage (debt issue, gate backfill);
  neither reads `pr_authors`, so a second host running as another forge user does not
  recognise the first one's debt issue or backfill comments.
- super-fr#1852: camelCase token parameters (refreshToken=, apiToken:) are not masked.
- super-fr#1853: BOT_LOGINS keeps a bare github-actions, so the account-type check never
  constrains the debt bot. Every reader must be checked before the bare entry goes.

Owns triage/claim_writes.py, batch_adopt.py, operation_lock.py, file_lock.py, debt/render.py
and debt_cmd.py. Confirm each defect on main first; one that is gone gets evidence, not code.
Fix small findings in this PR instead of filing them. Ask the operator only for a real
product decision, in one round. pytest -n 2 at most in the container, one run at a time; CI
is the suite evidence. New sessions on Opus only. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed created=2026-12-25T11:10:30+00:00 -->
### defects-confirmed · discovery · All six defects are in the code at v11.7.2; the adopt one is unreachable in a real run

#1862 claim_writes.py:54-65 against wave_driver_reach.py:249-267. #1863 file_lock.py:32-33
and operation_lock.py:117. #1851 debt_cmd.py:295-319 and gatebackfill/apply.py:168-169 (and
trackers.adopt_states, adopt_discharged, archive_followups.is_owned_issue). #1852
debt/render.py:57-60. #1853 debt/render.py:22, read by debt_cmd, acceptance_cmd,
triage/debt.py and triage/intake.py. #1898 batch_adopt.py:348-365 against :398-420; but
`_rename_gate` refuses every rename under quiet and stealth and `_placement_gate` refuses
`repo`, so the close and the delete run only once that rename is built.

<!-- fr:journal kind=decision scope=spec id=trust-reach created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### trust-reach · decision · pr_authors reach the debt issue and the gate backfill, its trackers and closes included

Round 1, question 1 (#1851). Not fr archive or fr journal resolve, which share the owed-issue
check; and not recognition alone. If pr_authors cannot be read, fr says so and trusts only
today's accounts. decider: operator.

<!-- fr:journal kind=decision scope=spec id=lock-directory created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### lock-directory · decision · A lock directory the user owns is tightened; one another user owns is refused

Round 1, question 2 (#1863). Hosts with umask 002 keep working. Not refusing both, and not a
warning. In every option the file is opened without links, is the user's own regular file and
is private. decider: operator.

<!-- fr:journal kind=decision scope=spec id=adopt-gate created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### adopt-gate · decision · Adopt's branch delete asks under git.push and its PR close under git.pr

Round 1, question 3 (#1898). In the one existing question. The unreachable supersede path is
kept, not removed. decider: operator.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### verification · decision · Unit tests for each requirement in CI verify this run; no walk, no post-merge row

Round 1, question 4. Every row is `none` with that reason; no Test Plan. decider: operator.

<!-- fr:journal kind=decision scope=spec id=light-shape created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### light-shape · decision · The run uses fr-goal-light: the six fixes are one agentic phase

Told to the operator with the question round. Six small fixes in one area, one PR.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-25T11:10:30+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Four of the six fixes decide whom fr trusts or which file it opens before it writes
