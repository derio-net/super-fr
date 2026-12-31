<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-handback-test-policy

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-31T16:41:38+00:00 input=true -->
### operator-brief · discovery · Batch handback-test-policy: super-fr#2391

Queue handbacks must honor tests: ci and the bounded fast tier instead of requesting the full local suite.
The queue conflict and carry briefs request the suite regardless of tests: ci. After the two-line conflict on
#2384 the worker began a full local run beside a broad triage run, then stopped both under high host load.
Apply the established verification policy to recovery briefs, including the bounded fast tier where configured.
Keep CI as the full-suite evidence here and retain local-suite behavior where required. Align conflict, carry,
reissue and any related recovery guidance with the effective per-repo test policy. Respect CI-only suite evidence
and bounded fast tier; do not broaden local work or weaken gates. Use disposable fixtures, targeted tests and the
configured fast tier, not a local full suite or live wave. Independent of #2354 and #2366. Leave the PR draft,
do not approve or merge.

Issue, expected behavior: use the target repository's effective verification policy in every recovery brief,
including early conflicts, queue ejections, reissues, carry recovery and any red-check handback that asks for
tests; no second resolver, no hard-coded pytest flags. Under tests: ci, targeted local checks and the configured
bounded fast tier when present, with the correct base resolved; without a tier, invent none and do not fall back
to an unbounded suite. Leave full-suite evidence to CI on the revised head; a local advisory pass is never delivery
or landing evidence. Keep local-suite behavior where required. Preserve refusal semantics for unreadable policy or
an unresolved base, per-repo isolation, merge targets, safe push instructions, review renewal, approval and queue
gates. Exercise the rendered instructions in disposable tests: CI plus a tier, CI without one, local policy,
distinct repos, conflict and carry paths; check operator-facing guidance for conflicting instructions.

<!-- fr:journal kind=decision scope=spec id=q1-briefs created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q1-briefs · decision · Conflict, carry and red-CI briefs carry the policy

Round 1, question 1: conflict (reissue and early conflict included), carry and red CI. The archive-conflict brief stays as it is.

<!-- fr:journal kind=decision scope=spec id=q2-unread created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q2-unread · decision · An unread policy holds the hand-back

Round 1, question 2: send nothing, record nothing, say why once, retry on the next pass.

<!-- fr:journal kind=decision scope=spec id=q3-shared-line created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q3-shared-line · decision · Under tests: ci the shared line names the newer PR run first

Round 1, question 3: a local full-suite log only if the forge keeps reporting the old base. deliver's rules do not change.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q4-verification · decision · Verified by a candidate scenario, gate reviewer

Round 1, question 4: a disposable scenario runs the installed fr's driver against a fake forge and session and reads the text it sends. Nothing to walk after the merge.

<!-- fr:journal kind=finding scope=spec id=first-review-s1 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s1 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s1: R4's "do not run the full suite locally" and "a green local run proves nothing" contradict R7's fallback and R8

check: consistency
target: spec
evidence: spec §Requirements R4, R7, R8; packages/fr/src/fr/run/ci_evidence.py:285-300 (declared_tests_mode: "a local full-suite log stays accepted"); packages/fr/src/fr/settle/managed.py:19-27
scope: the wording that R4 asks for is new in this change, and so is the clash with the sentence that R7 adds to the same brief
R4 tells a `tests: ci` worker not to run the full suite locally, and says that any green local run "proves neither delivery nor landing". In the same brief, R7's shared sentence names a local full-suite log as the proof when the forge keeps reporting the old base. R8 keeps `deliver` accepting such a log, so it does prove delivery. A worker reading the brief gets two opposite instructions. Fix: make R4 say that the covering tests and the fast tier are advisory, and that the full suite is not run locally except in the one case R7 names. Pin that exception in T2.S1's CI-brief assertions.

<!-- fr:journal kind=finding scope=spec id=first-review-s2 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s2 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s2: The dispatch brief keeps the log-first shared sentence under tests: ci, so one worker gets both versions

check: decisions
target: spec
evidence: decision q3-shared-line; spec §Not in this change (the dispatch brief); packages/fr/src/fr/triage/batch_dispatch.py:291 (render_brief carries `MERGE_TARGET_SENTENCE`)
scope: unsure. q3 names "the shared line" without limiting it to the hand-back briefs, and the reason the spec gives for leaving the dispatch brief out does not cover this sentence. Tagged in scope.
`MERGE_TARGET_SENTENCE` also closes the dispatch brief. The spec excludes that brief because "the run's own phase and deliver briefs carry the policy", but neither of those briefs carries the base-moved recovery sentence (brief.py:801-848 gives only `mode` and `fast_tier`). So under `tests: ci` the dispatch brief still says "give it a full-suite log" first, while a later hand-back to the same session says the newer pull-request run comes first. That is the behaviour #2391 reports. Fix one of two ways: extend R7 to the dispatch brief (`render_brief` has the repo), or record in the spec, with the operator's decision, why the dispatch brief keeps the old sentence.

<!-- fr:journal kind=finding scope=spec id=first-review-s3 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s3 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s3: A held reissue or carry is printed every pass as a queue line and counts the pass as having acted

check: codebase
target: spec|plan
evidence: packages/fr/src/fr/triage/queue_exec.py:2343-2345 (`queue-reissue`/`queue-carry`: `lines.append(f"{line}: {said}")`, never added to `self.quiet`); packages/fr/src/fr/triage/wave_driver_execute.py:368 (`acted = acted or line not in executor.quiet`); packages/fr/src/fr/commands/triage_batch_cmd.py:1881,2367 (acted decides exit 0 vs 3 and the one-hour merge stall); packages/fr/src/fr/triage/queue_handback.py:278-280,295 (carry and reissue are planned again while no conflict event exists); packages/fr/src/fr/triage/wave_driver_queue.py:366 (an empty line becomes "handed to the red recovery"); packages/fr/src/fr/triage/wave_driver_queue.py:381 (a carry always returns acted=True)
scope: the hold is new in this change, and R6 ("reason once") is new too. Without handling this, the new hold looks like progress on two of the six paths.
The probe, red and owed-eject paths return `(line, did)` and dedupe through `_once`. Reissue and carry do not: they go through the queue executor's `hand_back` port, which returns a bare string. The executor prints `<action detail>: <said>` on every pass and counts that line as acting. A held reissue or carry is planned again on every pass (that is the retry), so for as long as a policy stays unreadable each pass prints the action line and reads as acted: `--once` exits 0, never 3, and the merge stall never trips. Separately, a hold whose reason was already said returns "", and `_queue_hand_back` turns that into "handed to the red recovery", which is false for a conflict. Fix: the Design should say how a held hand-back reaches the executor as quiet and not acted (for example, `hand_back` also returns whether it acted), and never as the red-recovery fallback. T3.S1 should assert both for reissue and carry. The Design shape should name the files this touches (queue_exec.py, wave_driver_queue.py, and wave_driver_ports.py for the `DriverState` declaration in T3.S2).

<!-- fr:journal kind=finding scope=spec id=first-review-s4 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s4 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s4: Existing driver tests' fixture clone has an unborn HEAD, so the new policy read holds every hand-back they assert

check: plan
target: plan
evidence: tests/unit/test_triage_batch_drive_cmd.py:695-703 (checkout fixture: `git init` only, no commit, no origin); packages/fr/src/fr/config/space.py:587-598 (no switch: `repo` space); packages/fr/src/fr/run/ci_evidence.py:254-269 (`git show HEAD:.fr/ci.yaml` failing for any reason except an absent path is refused); asserting tests at tests/unit/test_triage_batch_drive_cmd.py:3675,4838
scope: these tests break only because this change reads the policy inside `_hand_back`, `_probe_conflict` and `_red_hand_back`
`suite_policy(self.checkout(repo).path)` on the shared `DriveCheckout` fixture reads `HEAD:.fr/ci.yaml` in a repo with no commit. git answers "invalid object name 'HEAD'", which `_ci_yaml_at_head` refuses. Every existing drive test that expects "handed back to its session" (eject, red, probe, carry, fresh session) would then see a hold. The same goes for modules that import these fixtures (test_triage_batch_drive_disruption.py, per :556-558). T2.S2 lists only the direct brief call sites, and nothing in the plan handles this. Fix: add a step that gives the fixture clone a commit, or stubs `_suite_policy` in the shared fixture, and names the affected test modules. Re-check estimate_lines with that work included.

<!-- fr:journal kind=finding scope=spec id=first-review-s5 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s5 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s5: T2.S2's call-site list misses tests/unit/test_merge_train_red_decision.py

check: plan
target: plan
evidence: tests/unit/test_merge_train_red_decision.py:97 (`red_brief(` without `tests`); plan step P1.T2.S2
scope: the required `tests` keyword that this change adds breaks this call
`red_brief` gets a required keyword `tests`. T2.S2 lists the call sites to update, and this file is not among them. It would fail with a TypeError. Add it to the list.

<!-- fr:journal kind=finding scope=spec id=first-review-s6 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s6 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s6: The scenario cannot make fr-config protected, produce a conflict, or toggle readability with merge-train-red-recovery's fakes

check: plan
target: plan
evidence: tests/scenarios/fixtures/merge-train-label-gate/bin/gh:84-92 (one PR, always `mergeable: True, clean`), :290-311 (rules served only for `main`), :351 (anything else raises LookupError); packages/fr/src/fr/config/protection.py:352-367 (a failed rules read that is not a 404 is `ProtectionReadError`, so `CiEvidenceRefused`); tests/scenarios/fixtures/queue-delivery-evidence/bin/gh:111-112 (an existing wrapper that serves `rules/branches/fr-config` as protected)
scope: the scenario is the candidate evidence for both acceptance rows that this change creates
T4.S1 builds the scenario "on the pattern and fakes of merge-train-red-recovery.sh". That forge serves no `rules/branches/fr-config`, so a `tests: ci` key on fr-config would read as a failed protection read (refused), never as protected. It serves no conflicting PR, so neither the probe nor a queue conflict can arise. It has no switch that makes the policy unreadable and then readable again. Fix: name the fake work in the step: reuse or extend the queue-delivery-evidence wrapper for the fr-config rules, add a dirty-mergeable knob (with a real conflicting branch in the bare remote) or a queue build that conflicts, and choose the unread mechanism. An invalid `tests:` value pushed to fr-config and then fixed is a good choice, because a rules outage may also hold other guarded reads in the same pass.

<!-- fr:journal kind=finding scope=spec id=first-review-s7 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### first-review-s7 · finding [open] (reviewer: in scope) · First reviewer (abandoned attempt), s7: Task 4 is not red, green, refactor and gives no reason

check: plan
target: plan
evidence: plan 01.yaml task 4 (P1.T4.S1-S3)
scope: the light shape requires every task of the phase to be TDD-shaped or to say why not
Tasks 1 to 3 are red, green, refactor. Task 4 writes the scenario after the implementation, then edits the page and the change file, and states no reason for leaving that shape. Fix: either write the scenario red first (it fails against the installed fr until tasks 1 to 3 land), or give the reason in the task.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-r1 created=2026-12-31T18:00:20+00:00 -->
### spec-plan-review-r1 · review · independent spec review: 7 findings

Raised s1-s7: one on the spec's internal consistency (s1), one on a decision (s2), one on the queue path (s3, spec and plan), and four on the plan (s4-s7).
verified:
- packages/fr/src/fr/triage/queue_handback.py:74 — conflict_brief; :132 its "5. Run the test suite" step; :411 carry_brief; :444 "run the test suite"
- packages/fr/src/fr/triage/batch_dispatch.py:315 — red_brief asks for no tests; :337 archive_conflict_brief; file is 995 lines (cap 1,000, tests/unit/test_triage_driver_layering.py:28,113-119)
- packages/fr/src/fr/settle/managed.py:19-27 — MERGE_TARGET_SENTENCE, full-suite log first
- packages/fr/src/fr/run/brief.py:801-848 — tests_brief reads declared_tests_mode/declared_fast_tier, fills {base} from remote_default_ref, joins the command to one line, two refusals
- packages/fr/src/fr/run/ci_evidence.py:79 CiEvidenceRefused; :132 GUARDED_CI_KEYS; :141-197 _at_tip (unprotected: ignored, reason said once; failed read: refused); :285 declared_tests_mode; :461 declared_fast_tier
- packages/fr/src/fr/git.py:162 GitRefusal; :341 remote_default_ref
- packages/fr/src/fr/triage/wave_driver_recovery.py:63 RecoveryMixin; :106 _probe_conflict (brief at :168); :279 _red_hand_back (brief at :291); :352 _hand_back (`brief or conflict_brief` at :372); :402 _fresh_conflict reuses the brief
- packages/fr/src/fr/triage/operator_entries.py:191 carry_hand_back, which calls _hand_back(brief=) at :241
- packages/fr/src/fr/triage/wave_driver_queue.py:346 _owe; :362 _queue_hand_back; :380 carry; :398 eject and reissue reach _conflict
- packages/fr/src/fr/triage/wave_driver_execute.py:710-732 _eject_handback (the owed retry, deduped by _once); :936 _once
- packages/fr/src/fr/triage/handback_rules.py:48 spends_handback (held or unrecorded spends nothing); :149 owed_handback
- packages/fr/src/fr/triage/wave_driver_reach.py:308 checkout(); Checkout.path used at :303
- packages/fr/src/fr/triage/placement_gate.py:33,47 — the batch engine serves only quiet and stealth
- tests/unit/test_tests_mode.py:229 — test_a_fast_tier_with_no_base_refuses_the_brief with break_it cases
- tests/unit/test_config_protection_executors.py:518-553 — unprotected-branch cases of tests_brief
- tests/unit/test_run_verdict_brief.py:139-165 — patch targets fr.run.ci_evidence.declared_fast_tier, fr.git.remote_default_ref
- tests/unit/test_settle_managed.py:96-157 — driver-brief sentence tests
- tests/scenarios/merge-train-red-recovery.sh, tests/scenarios/_common.sh:143 quiet_clone, fixtures/merge-train-red-recovery/bin/herdr (records prompts)
- tests/integration/test_scenarios.py, docs/explainers/fr-wave-driver.md (:957 base-moved wording), docs/reference/workflow-shapes.md, docs/explainers/01-fr-goal.md exist
- decisions q1 (honoured by R1 and the archive exclusion), q2 (R6), q4 (Verification: candidate, gate reviewer); `## Test Plan` heading exact; both acceptance rows are in the phase's acceptance list

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The scenario is the phase's first red test but sits in the last task

check: plan
target: plan
evidence: 01.yaml P1.T4.S1 ("write this scenario before tasks 1 to 3 are implemented and see it fail"); the step ids run P1.T1.S1 … P1.T4.S1
scope: the order of the steps is part of the plan this change writes
The plan's own text says the scenario must exist and fail before tasks 1 to 3 are built. But it is task 4, so an executor working through the steps in order reaches it after tasks 1 to 3 are done. It can no longer see the scenario fail, and the plan's state will record a red step that never was red. Move the scenario step into task 1, or a task before it, so the order of the steps matches the order of the work.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The chosen fake gh reports every commit as green, so the scenario cannot make a PR red

check: plan
target: plan
evidence: tests/scenarios/fixtures/queue-delivery-evidence/bin/gh own(): any GET under `commits/<sha>/check-runs` and `/status` gets the green-head capture, for every sha; merge-train-label-gate/bin/gh:158 (the `red` knob, which is never reached); ci_evidence.py:304-310 (`tests: ci` is refused without valid gate_checks)
scope: this is the fake that P1.T4.S1 picks for this scenario
The wrapper answers every commit's check runs and status itself, before the base forge is asked. So merge-train-label-gate's `red` key never takes effect, and the step "the installed driver hands back … a red PR" cannot happen. That leaves the red-CI half of the handback-test-policy-brief row unexercised. Also, `tests: ci` is refused unless fr-config's ci.yaml has valid `gate_checks`, and the check the red knob fails must be one of them. The plan names neither. Fix: let the wrapper serve only the fr-config rules and pass commit checks to the base forge, or add a red knob to the wrapper. Then name the gate_checks the scenario writes beside `tests` and `fast_tier`.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The scenario's phases use up one batch's hand-back budget

check: plan
target: plan
evidence: handback_rules.py:30 HANDBACKS_PER_DISPATCH = 2, :101 RED_HANDBACKS_PER_DISPATCH = 2; wave_driver_recovery.py:153-155 (`held`: an event, "its hand-backs since its dispatch are spent")
scope: the scenario's design is new in this change
P1.T4.S1 hands back a conflicting PR and a red PR in four phases: CI with a tier, CI without one, no `tests: ci`, and readable again after the unread phase. Each kind allows only two hand-backs per dispatch. From the third one on, the driver writes a held conflict or red event instead of sending a prompt. So the later phases fail, and the unread phase's "no event" check would meet a budget hold rather than the policy hold. The plan should give each phase its own budget, either a fresh batch or a new dispatch event per phase, and new heads, since hand-backs go out once per head.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · An ejection whose policy cannot be read gives its reason twice, against R6

check: consistency
target: spec
evidence: spec Design table rows "the ejection itself" (QueueExecutor._eject, `ejected; held: <reason>`) and "owed hand-back of an ejection" (`_eject_handback`, `_once`); queue_exec.py:2647-2664; wave_driver_execute.py:709-731 (key `owed\0<batch>\0<head>\0<line>`); R6; plan P1.T3.S1 "the reason printed once over two passes"
scope: both catch points are new in this change
On the first pass the executor's _eject prints the reason with the ejection. The executor has no access to the driver's once-only memory, so nothing records that the reason was said. The owed hand-back is planned from judgements written before the ejection, so it is only retried on the next pass. There _eject_handback prints the same reason again under a key nothing has used yet. R6 says once per head and reason, and the plan's test for each path of the table expects one print over two passes, so the design breaks its own rule. Fix: catch the error in the driver's hand-back port (`_queue_hand_back`, wave_driver_queue.py:362), use the same `_once` key as `_eject_handback`, and have _eject add only "held". Or change R6 and the test to say the reason appears with the ejection and once on the retry.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-31T18:00:20+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The plan gives no way to keep batch_dispatch.py within its 1,000-line cap

check: plan
target: plan
evidence: batch_dispatch.py is 995 lines; tests/unit/test_triage_driver_layering.py:28 MAX_LINES = 1000, :118 (`> MAX_LINES` fails); batch_dispatch.py:315 (the red_brief signature, 98 columns); pyproject.toml:43 line-length = 100; batch_dispatch.py:93 (how conflict_brief was moved out and re-exported)
scope: these lines are added by this change. I am unsure the cap is actually crossed, so I tag it in scope
Adding the required `tests` keyword takes red_brief's signature past 100 columns, so ruff splits it (+2 lines). The TYPE_CHECKING import of SuitePolicy, the import of the wording helpers and the red check line add about 3 more. That lands at or just over the cap. P1.T2.S2 only says the file "stays under its 1,000 lines". Name the way to do it: move red_brief to queue_handback.py with a re-export, as was done for conflict_brief, so the executor does not squeeze code to fit.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-r2 created=2026-12-31T18:00:20+00:00 -->
### spec-plan-review-r2 · review · independent spec and plan review: 5 findings (s8-s12); s1-s7 fixed

New findings: s8, s9, s10, s11 and s12, all in scope. s8, s9, s10 and s12 concern the plan; s11 concerns the spec and the plan's matching test. All seven earlier findings are fixed.
verified:
- packages/fr/src/fr/triage/queue_handback.py:74 — conflict_brief; :131 "5. Run the test suite"
- packages/fr/src/fr/triage/queue_handback.py:411 — carry_brief; :449 "run the test suite"
- packages/fr/src/fr/triage/queue_handback.py:278 — a carry is planned again while no conflict event is at the head
- packages/fr/src/fr/triage/queue_handback.py:286-313 — a reissue is planned again while the latest conflict names an onto that no longer leads
- packages/fr/src/fr/triage/batch_dispatch.py:315 — red_brief asks for no tests
- packages/fr/src/fr/triage/batch_dispatch.py:337 — archive_conflict_brief asks for no tests
- packages/fr/src/fr/triage/batch_dispatch.py:291 — the dispatch brief carries MERGE_TARGET_SENTENCE
- packages/fr/src/fr/settle/managed.py:19-27 — MERGE_TARGET_SENTENCE names the full-suite log first
- packages/fr/src/fr/run/brief.py:801-848 — tests_brief reads the mode and the tier, fills {base} from remote_default_ref, joins the command to one line, and refuses both failures
- packages/fr/src/fr/run/ci_evidence.py:79 — CiEvidenceRefused
- packages/fr/src/fr/run/ci_evidence.py:141 — _at_tip ignores the guarded keys when the branch is unprotected, and refuses a failed protection read
- packages/fr/src/fr/run/ci_evidence.py:246 — _ci_yaml_at_head; an unborn HEAD is refused
- packages/fr/src/fr/run/ci_evidence.py:285 — declared_tests_mode
- packages/fr/src/fr/run/ci_evidence.py:461 — declared_fast_tier
- packages/fr/src/fr/git.py:341 — remote_default_ref returns a str, None or GitRefusal
- packages/fr/src/fr/config/protection.py:139,143,512 — the protection errors are SettingsErrors, which _at_tip turns into CiEvidenceRefused
- packages/fr/src/fr/triage/wave_driver_recovery.py:106 — _probe_conflict builds the brief at :168, after the carries check
- packages/fr/src/fr/triage/wave_driver_recovery.py:263 — _probe_said
- packages/fr/src/fr/triage/wave_driver_recovery.py:267 — _said_once
- packages/fr/src/fr/triage/wave_driver_recovery.py:279 — _red_hand_back builds the brief at :291, before the message and the event
- packages/fr/src/fr/triage/wave_driver_recovery.py:352 — _hand_back builds the brief at :372 only when it is given none
- packages/fr/src/fr/triage/wave_driver_recovery.py:402 — _fresh_conflict uses the brief built in _hand_back
- packages/fr/src/fr/triage/wave_driver_execute.py:709-731 — _eject_handback and its _once
- packages/fr/src/fr/triage/wave_driver_execute.py:366-368 — a pass counts as acted unless the line is in executor.quiet
- packages/fr/src/fr/triage/wave_driver_queue.py:122,128 — the hand_back port and the warned port
- packages/fr/src/fr/triage/wave_driver_queue.py:362-401 — _queue_hand_back and _queue_hand_back_did
- packages/fr/src/fr/triage/queue_exec.py:1905 — QueuePorts.hand_back
- packages/fr/src/fr/triage/queue_exec.py:1931 — QueuePorts.warned
- packages/fr/src/fr/triage/queue_exec.py:1958 — quiet
- packages/fr/src/fr/triage/queue_exec.py:2214 — execute; reissue and carry at :2343-2345
- packages/fr/src/fr/triage/queue_exec.py:2647-2664 — _eject records the owed hand-back first, then the ejection
- packages/fr/src/fr/triage/operator_entries.py:191 — carry_hand_back; its brief at :238, handed to _hand_back at :241
- packages/fr/src/fr/triage/wave_driver_reach.py:308 — checkout(repo)
- packages/fr/src/fr/triage/gitseam.py:869 — Checkout.path
- packages/fr/src/fr/triage/batch_preflight.py:178-196 — the batch engine refuses the `repo` placement
- packages/fr/src/fr/triage/handback_rules.py:30,101 — the hand-back budgets
- tests/unit/test_triage_batch_drive_cmd.py:700 — the fixture clone is `git init` with no commit
- tests/unit/test_tests_mode.py:228-229 — test_a_fast_tier_with_no_base_refuses_the_brief and its break_it cases
- tests/unit/test_run_verdict_brief.py:139-165 — patches declared_fast_tier and remote_default_ref by module path
- tests/unit/test_settle_managed.py:132-153 — what every brief's shared sentence must say
- tests/unit/test_triage_driver_layering.py:28 — MAX_LINES = 1000
- tests/scenarios/fixtures/queue-delivery-evidence/bin/gh — serves rules/branches/fr-config as protected
- tests/scenarios/merge-train-red-recovery.sh — the pattern the new scenario follows (quiet clone, fake herdr, bare remote)
- docs/explainers/fr-wave-driver.md:957, docs/explainers/01-fr-goal.md:1371, docs/reference/workflow-shapes.md:184 — the pages P1.T4.S2 names

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-31T18:00:20+00:00 lens=errors step=spec-plan-review -->
### lens-errors-1 · lens · A new error raised in the driver is caught on five paths that report and count a pass differently

<!-- fr:journal kind=finding scope=spec id=first-review-s1-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s1 -->
### first-review-s1-resolved · finding [fixed] · resolves first-review-s1: First reviewer (abandoned attempt), s1: R4's "do not run the full suite locally" and "a green local run proves nothing" contradict R7's fallback and R8

R4 now excepts the one case that R7's sentence names; the plan's test asserts the exception.

<!-- fr:journal kind=finding scope=spec id=first-review-s2-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s2 -->
### first-review-s2-resolved · finding [fixed] · resolves first-review-s2: First reviewer (abandoned attempt), s2: The dispatch brief keeps the log-first shared sentence under tests: ci, so one worker gets both versions

The spec records why the dispatch brief keeps the sentence: q3 asked about a recovery brief, and both versions name the same two proofs that deliver accepts.

<!-- fr:journal kind=finding scope=spec id=first-review-s3-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s3 -->
### first-review-s3-resolved · finding [fixed] · resolves first-review-s3: First reviewer (abandoned attempt), s3: A held reissue or carry is printed every pass as a queue line and counts the pass as having acted

The Design has a table of where each path catches the unread policy; reissue and carry are said once and put in `quiet`.

<!-- fr:journal kind=finding scope=spec id=first-review-s4-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s4 -->
### first-review-s4-resolved · finding [fixed] · resolves first-review-s4: First reviewer (abandoned attempt), s4: Existing driver tests' fixture clone has an unborn HEAD, so the new policy read holds every hand-back they assert

The plan's T3.S1 gives the shared fixture clone one empty commit.

<!-- fr:journal kind=finding scope=spec id=first-review-s5-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s5 -->
### first-review-s5-resolved · finding [fixed] · resolves first-review-s5: First reviewer (abandoned attempt), s5: T2.S2's call-site list misses tests/unit/test_merge_train_red_decision.py

The plan's T2.S2 lists test_merge_train_red_decision.

<!-- fr:journal kind=finding scope=spec id=first-review-s6-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s6 -->
### first-review-s6-resolved · finding [fixed] · resolves first-review-s6: First reviewer (abandoned attempt), s6: The scenario cannot make fr-config protected, produce a conflict, or toggle readability with merge-train-red-recovery's fakes

The plan's T4.S1 names the fake work and the way to make the policy unreadable.

<!-- fr:journal kind=finding scope=spec id=first-review-s7-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=first-review-s7 -->
### first-review-s7-resolved · finding [fixed] · resolves first-review-s7: First reviewer (abandoned attempt), s7: Task 4 is not red, green, refactor and gives no reason

The plan's T4.S1 is red first and says why its other steps have no red step.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The scenario is the phase's first red test but sits in the last task

Fixed in the spec's Verification section: the scenario is written first, before any code of this change. The plan's step says the same; its file is unchanged.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The chosen fake gh reports every commit as green, so the scenario cannot make a PR red

Fixed in the spec's Verification section: only the fr-config rules of that fake are reused, commit checks go to the base fake with its `red` list, and ci.yaml names gate_checks.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The scenario's phases use up one batch's hand-back budget

Fixed in the spec's Verification section: each phase has its own dispatch event or batch and a new head.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: An ejection whose policy cannot be read gives its reason twice, against R6

Fixed in the Design's table: the ejection line names no reason, the owed hand-back's retry gives it once.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-31T18:00:20+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The plan gives no way to keep batch_dispatch.py within its 1,000-line cap

Fixed in the Design: red_brief moves to queue_handback.py and is re-exported.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T21:07:14+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenario reads the briefs that the installed driver sends, and no part of the change needs a deployed service.

Reason: the step declares nothing to walk (recorded at deliver, R10)
