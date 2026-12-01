<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-restart-fresh-sessions

<!-- fr:journal kind=decision scope=plan id=p1-revive-called-before-the-start-step created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-revive-called-before-the-start-step · decision · revived_actions is called once before the close-out start loop, its actions appended in the archive step (phase 1)

The plan says the archive step calls `revived_actions` and suppresses the repo's start, but in `drive_pass` the start loop (step 2) runs before the archive step (step 3). The call is made once just before the start loop, so its repo set can skip the start, and its actions are appended at the top of step 3; the outcome is the spec's (R8, R9).

<!-- fr:journal kind=decision scope=plan id=p1-adopt-one-per-batch-set-per-pass created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-adopt-one-per-batch-set-per-pass · decision · two revived markers of the same batches in one pass adopt only the first (phase 1)

`revived_actions` treats a marker it adopts as covering its batches for the markers after it, so a second revived marker of the same batches is a `closeout-duplicate` Need naming the first, never a second reopened close-out.

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-needs-a-fake-ps created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-scenario-needs-a-fake-ps · discovery · the herdr-restart-idle scenario replays a process-info capture whose pids belong to the capturing host (phase 1)

With the age check on by default, `fr-herdr restart-idle` would read `ps` for pid 24531 on whatever host runs the scenario. `tests/scenarios/fixtures/herdr-restart/ps` is a fake `ps` on the scenario's PATH (every process an hour old, `HERDR_FAKE_YOUNG_PID` 30 s), and the scenario now also proves `skip fresh` and `--grace 0`. Ran it locally: `test_herdr_restart_idle` passed.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-check-wider-than-planned created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-docs-check-wider-than-planned · discovery · fr docs check also needed fr-wave-driver, fr-triage, fr-dispatch, index and dispatch-lifecycle (phase 1)

The plan named only docs/herdr-control-sessions.md. The touched modules are also covered by docs/explainers/fr-wave-driver.md (gained a paragraph on the late close-out PR and the fresh-session restart) and fr-triage.md, fr-dispatch.md, index.md and reference/dispatch-lifecycle.md (reviewed stamps). The writing-standard check (scripts/check-writing-standards.sh at the pinned blog-craft) passes.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

session_age.py holds one constant and its docstring; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

fresh_handles is one generator plus a filter, and the driver change is one load and one exclude argument; restart_exclude already keeps the load out of wave_driver_execute.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the age check is two lines in classify and one read in _inputs; _process_age is a single parse with its ps call injected for tests

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the agent-list read in _restore_name was extracted into _listed while going green (it is read twice now); the driver's lines come from one builder in fresh_sessions.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

closeout_revive.py is one pure function; the executor branch shares the closeout-reopened Need path rather than adding a second one

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

docs and acceptance rows only; no code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T19:23:00+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · restart-idle --grace accepts negative values, which silently disable the age check like 0 (phase 1)

packages/fr-herdr/src/fr_herdr/cli.py:35 used type=float; spec R3 says only 0 turns the check off.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-01T19:23:00+00:00 phase=1 -->
### review-phase-1 · review · phase 1 review: 1 finding (p1-r1), fixed (phase 1)

Independent reviewer (feature-dev:code-reviewer) checked R1-R9 against fresh_sessions.py, wave_driver_execute.py, restart.py, runner.py, cli.py, wave_driver_snapshot.py, closeout_revive.py, batch_drive.py, views.py, kanban.py and the layering/import rules; all requirements pass. One in-scope finding p1-r1, fixed with a test (negative, nan, inf refused, exit 2, engine never asked).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T19:23:00+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: restart-idle --grace accepts negative values, which silently disable the age check like 0 (phase 1)

cli.py `_grace` refuses a negative or non-finite value; tests/unit/test_fr_herdr_cli.py::test_a_grace_that_is_not_a_finite_non_negative_number_is_refused.

<!-- fr:journal kind=discovery scope=plan id=p2-allowlist-wider-than-spec created=2026-12-01T19:55:50+00:00 phase=2 -->
### p2-allowlist-wider-than-spec · discovery · the tripwire also allowlists lanes.unlisted_gated_prs and pr_gates.loose_prs, and check.stale_dispatches (phase 2)

Design E's allowlist omitted two readers of facts.gated_prs (lanes.py, pr_gates.py), which mean the gate-labelled merged set and not every collected PR, and check.stale_dispatches' per-issue i.prs read. Each is allowlisted with its reason. Facts.collected_prs itself reads self.<list>, a name the scanner never judges, so it needs no entry.

<!-- fr:journal kind=discovery scope=plan id=p2-truncation-test-location created=2026-12-01T19:55:50+00:00 phase=2 -->
### p2-truncation-test-location · discovery · the prs Truncation test lives in test_triage_collected_prs.py (phase 2)

No existing test file held Truncation.describe assertions for sources, so the R13 test sits beside the accessor tests.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

two small methods added; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the switch itself removed the duplicated list chains (snapshot._all_prs, check, components); nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

one new describe branch; nothing to clean
