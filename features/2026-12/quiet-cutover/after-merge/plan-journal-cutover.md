<!-- fr:journal-schema=5 -->
# Journal: 2026-12-07-cutover

<!-- fr:journal kind=decision scope=plan id=op-trust-1 created=2026-12-10T18:54:08+00:00 decided_by=operator -->
### op-trust-1 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 653ad0f32f69ab5d6a688dcd1ceba8216351c5fa2382dc32e4b1c363d9c9dfb7

<!-- fr:journal kind=decision scope=plan id=gate-stage-1 created=2026-12-10T18:54:19+00:00 -->
### gate-stage-1 · decision · DevOps stage 1 done: pre-merge ops

head: 6297135effc4ba8b39b5f90ad3992b98b5e0219a
pre-merge ops closed on chore/ops-2026-12-07-cutover

<!-- fr:journal kind=decision scope=plan id=op-trust-2 created=2026-12-10T19:00:10+00:00 decided_by=operator -->
### op-trust-2 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: d03feb8e81e6ddf0aa9c68aeedc606058ea56f4775def860d5bae27c9563f11e

<!-- fr:journal kind=decision scope=plan id=op-trust-3 created=2026-12-10T19:05:34+00:00 decided_by=operator -->
### op-trust-3 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 5a5be5a656aa8d97f475b3b72eab41f1ab97bbca99bd6515522fbc83a140df38

<!-- fr:journal kind=decision scope=plan id=op-trust-4 created=2026-12-10T19:08:34+00:00 decided_by=operator -->
### op-trust-4 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 5aab313ae56f36d36128527a4cc6a8068cf4e4eef91b2ad6e660389a084ae756

<!-- fr:journal kind=decision scope=plan id=gate-stage-3 created=2026-12-10T19:08:41+00:00 -->
### gate-stage-3 · decision · DevOps stage 3 done: verify-merge, rebase, ready

merge verified; chore/ops-2026-12-07-cutover rebased onto main; ready

<!-- fr:journal kind=decision scope=plan id=op-trust-5 created=2026-12-10T19:10:08+00:00 decided_by=operator -->
### op-trust-5 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: e61ece0c7176da1963fcb54f7597536c0d8c576068aed3f35bd12242c8e9ee14

<!-- fr:journal kind=decision scope=plan id=op-trust-6 created=2026-12-11T05:41:42+00:00 decided_by=operator -->
### op-trust-6 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 4c915f6e610a79eabd4ecfb6b8aee45364dc1f8aceb51ee8bd8907d16e8f896b

<!-- fr:journal kind=op scope=plan id=op-rehearse-cutover-1 created=2026-12-11T12:24:07+00:00 -->
### op-rehearse-cutover-1 · op · op rehearse-cutover: proof

op: rehearse-cutover
result: proof
reason: mirror move verified; acceptance identical, debt same 105 items; fr validate artifacts passes
phase: post-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-release-final-1 created=2026-12-11T12:56:42+00:00 -->
### op-release-final-1 · op · op release-final: done

op: release-final
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=decision scope=plan id=op-trust-7 created=2026-12-11T13:49:22+00:00 decided_by=operator -->
### op-trust-7 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: f7dc2e3d8686c308ea6f3414e40e4716e6370e4dd7ad136baae2f5a36e19f2f3

<!-- fr:journal kind=op scope=plan id=op-copy-triage-state-1 created=2026-12-11T14:01:32+00:00 -->
### op-copy-triage-state-1 · op · op copy-triage-state: done

op: copy-triage-state
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-move-to-quiet-1 created=2026-12-11T14:02:09+00:00 -->
### op-move-to-quiet-1 · op · op move-to-quiet: failed

op: move-to-quiet
result: failed
reason: exit 2
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-move-to-quiet-2 created=2026-12-11T14:08:56+00:00 -->
### op-move-to-quiet-2 · op · op move-to-quiet: failed

op: move-to-quiet
result: failed
reason: exit 2
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-move-to-quiet-3 created=2026-12-11T14:26:46+00:00 -->
### op-move-to-quiet-3 · op · op move-to-quiet: failed

op: move-to-quiet
result: failed
reason: exit 2
phase: post-merge

<!-- fr:journal kind=decision scope=plan id=op-trust-8 created=2026-12-11T19:51:24+00:00 decided_by=operator -->
### op-trust-8 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 616aa659cd6e907c0708c9a830ce4af2b6fc9f8ee3abb91f1bd32458faa2d2ec

<!-- fr:journal kind=op scope=plan id=op-move-to-quiet-4 created=2026-12-11T19:58:39+00:00 -->
### op-move-to-quiet-4 · op · op move-to-quiet: failed

op: move-to-quiet
result: failed
reason: exit 1
phase: post-merge

<!-- fr:journal kind=decision scope=plan id=op-trust-9 created=2026-12-11T20:38:00+00:00 decided_by=operator -->
### op-trust-9 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 00d467c5ce3beee8b403308298c785711d2ed7355f54885779e78b5900c956b3

<!-- fr:journal kind=op scope=plan id=op-move-to-quiet-5 created=2026-12-11T20:40:05+00:00 -->
### op-move-to-quiet-5 · op · op move-to-quiet: done

op: move-to-quiet
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-protect-fr-config-1 created=2026-12-11T20:40:31+00:00 -->
### op-protect-fr-config-1 · op · op protect-fr-config: done

op: protect-fr-config
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-carry-branches-1 created=2026-12-11T21:04:42+00:00 -->
### op-carry-branches-1 · op · op carry-branches: proof

op: carry-branches
result: proof
reason: 12 branches listed: 6 closed PRs, 2 stray refs (no PR), 4 stale drafts (#476 #1079 #1080 #1107) closed unmerged; none carried
phase: post-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-land-removal-1 created=2026-12-11T22:47:06+00:00 -->
### op-land-removal-1 · op · op land-removal: done

op: land-removal
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-config-change-live-1 created=2026-12-12T16:06:45+00:00 -->
### op-config-change-live-1 · op · op config-change-live: proof

op: config-change-live
result: proof
reason: PR 1999: proposed with fr, opened by the app, approved and merged by the operator (0963b34e8917). Then fr verification walk passed with that candidate-install, log 20261212T152041Z.
phase: post-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-rehearse-cutover-2 created=2026-12-12T16:27:46+00:00 -->
### op-rehearse-cutover-2 · op · op rehearse-cutover: proof

op: rehearse-cutover
result: proof
reason: Rehearsal of 2026-12-11 still stands, op unchanged: mirror move verified; acceptance identical, debt same 105 items; fr validate artifacts passes. Re-recorded after the gate reopened the ops.
phase: post-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-carry-branches-2 created=2026-12-12T16:28:03+00:00 -->
### op-carry-branches-2 · op · op carry-branches: proof

op: carry-branches
result: proof
reason: Still true, op unchanged: 12 branches listed; 6 closed PRs, 2 stray refs (no PR), 4 stale drafts (#476 #1079 #1080 #1107) closed unmerged; none carried. Re-recorded after the gate reopened the ops.
phase: post-merge
attested_by: operator

<!-- fr:journal kind=decision scope=plan id=gate-stage-4 created=2026-12-12T16:33:32+00:00 -->
### gate-stage-4 · decision · DevOps stage 4 done: post-merge ops

post-merge ops of devops closed

<!-- fr:journal kind=decision scope=plan id=gate-stage-5 created=2026-12-12T18:34:33+00:00 -->
### gate-stage-5 · decision · DevOps stage 5 done: devops steps

devops Test Plan steps recorded

<!-- fr:journal kind=decision scope=plan id=gate-stage-6 created=2026-12-12T18:39:40+00:00 -->
### gate-stage-6 · decision · DevOps stage 6 done: gate pass

gate:devops passed

<!-- fr:journal kind=decision scope=plan id=gate-stage-7 created=2026-12-12T18:43:02+00:00 -->
### gate-stage-7 · decision · DevOps stage 7 done: tester hand-off

no tester step remains

<!-- fr:journal kind=decision scope=plan id=gate-stage-8 created=2026-12-12T18:48:40+00:00 -->
### gate-stage-8 · decision · DevOps stage 8 done: archive and housekeeping PR

the feature's close-out recorded on the artifact branch
