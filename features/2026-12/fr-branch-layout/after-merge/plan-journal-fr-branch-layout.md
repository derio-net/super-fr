<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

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

<!-- fr:journal kind=op scope=plan id=op-convert-fr-branch-1 created=2026-12-15T16:19:16+00:00 -->
### op-convert-fr-branch-1 · op · op convert-fr-branch: done

op: convert-fr-branch
result: done
reason: applied by fr ops apply; check passed after
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-convert-fr-branch-2 created=2026-12-15T16:20:11+00:00 -->
### op-convert-fr-branch-2 · op · op convert-fr-branch: done

op: convert-fr-branch
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=op scope=plan id=op-epic-s6-1 created=2026-12-15T16:30:49+00:00 -->
### op-epic-s6-1 · op · op epic-s6: done

op: epic-s6
result: done
reason: found done by its check; apply not run
phase: post-merge

<!-- fr:journal kind=decision scope=plan id=gate-stage-4 created=2026-12-15T16:32:32+00:00 -->
### gate-stage-4 · decision · DevOps stage 4 done: post-merge ops

post-merge ops of devops closed

<!-- fr:journal kind=decision scope=plan id=gate-stage-5 created=2026-12-15T18:35:14+00:00 -->
### gate-stage-5 · decision · DevOps stage 5 done: devops steps

devops Test Plan steps recorded

<!-- fr:journal kind=decision scope=plan id=gate-stage-6 created=2026-12-15T18:36:18+00:00 -->
### gate-stage-6 · decision · DevOps stage 6 done: gate pass

gate:devops passed

<!-- fr:journal kind=decision scope=plan id=gate-stage-7 created=2026-12-15T18:36:50+00:00 -->
### gate-stage-7 · decision · DevOps stage 7 done: tester hand-off

no tester step remains

<!-- fr:journal kind=decision scope=plan id=gate-stage-8 created=2026-12-15T18:37:45+00:00 -->
### gate-stage-8 · decision · DevOps stage 8 pushed, not done: archive and housekeeping PR

close-out held (held: run cursor 2026-12-fr-branch-layout.yaml of 2026-12-fr-branch-layout names run '2026-12-12-feat-fr-branch-layout', not '2026-12-fr-branch-layout': it is read as no run)

<!-- fr:journal kind=decision scope=plan id=gate-stage-8-2 created=2026-12-15T21:26:28+00:00 -->
### gate-stage-8-2 · decision · DevOps stage 8 pushed, not done: archive and housekeeping PR

close-out held (held: 2026-12-12-fr-branch-layout-design.md: Test Plan step 1 has no recorded outcome: After the conversion op: the top level of `fr` holds only `README.md`, `epics`, `features` and `repo`; no name on the branch starts with `moved__`; `fr acceptance status` and `fr debt` report the same as before it; `spec:2026-12-09-quiet-cutover#R43` still resolves; and the operator finds the quiet cut-over's spec on the forge by its month and name, without help.
      fr closeout outcome --run 2026-12-12-feat-fr-branch-layout --step 1 --ran --evidence '<what it showed>'
      fr closeout outcome --run 2026-12-12-feat-fr-branch-layout --step 1 --owed --why '<why not now>'
      fr closeout outcome --run 2026-12-12-feat-fr-branch-layout --step 1 --na --reason '<why it does not apply>')

<!-- fr:journal kind=decision scope=plan id=gate-stage-8-3 created=2026-12-16T06:08:44+00:00 -->
### gate-stage-8-3 · decision · DevOps stage 8 done: archive and housekeeping PR

the feature's close-out recorded on the artifact branch
