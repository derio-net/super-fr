<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-driver-fixes

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-25T06:28:46+00:00 input=true -->
### brief · discovery · The batch brief: driver-fixes, 8 issues, one pull request

Batch `driver-fixes` of derio-net/super-fr: 8 issues, delivered as ONE pull request, on branch `feat/batch-driver-fixes`. Title: Small wave driver fixes.

- super-fr#1826: a finished batch's conflict and archive-conflict hand-back sessions are never closed.
- super-fr#1827: version-drift re-home reads done as mid-turn.
- super-fr#2070: cited_paths reads an owner/repo issue reference as a file, so the dispatch brief reports a false overlap. Omit unambiguous citations without dropping real two-component paths.
- super-fr#1864: triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice.
- super-fr#1801: _post_merge's also-branch reads datetime.now(UTC) directly instead of the clock port. Siblings bypass it too.
- super-fr#1802: operator_entries' driver functions are outside the drive-pass boundary tripwire, whose ports.fail check would not match driver.ports.fail.
- super-fr#2179: fr placement move is blocked by an unrelated triage scope whose state repo was deleted. Keep failing closed on a 404 for a scope that does cover the product.
- super-fr#2194: after `fr triage queue release --retry`, a drive restarted within 15 minutes of its last full pass exits 0 without retrying the release. A member's comment adds: while a train is waiting for CI, its commit's checks are among the probes; a quiet pass must stay as cheap as today when no train is open.

Rules: confirm each defect on main first; fix small findings in this PR instead of filing them; stay in the driver's files; ask the operator only for a real product decision, in one round; pytest -n 2 at most in the container, one run at a time, CI is the suite evidence; Opus only; leave the PR draft, never approve or merge.

<!-- fr:journal kind=decision scope=spec id=d1-verification created=2026-12-25T06:28:46+00:00 decided_by=operator -->
### d1-verification · decision · CI tests verify every row (strategy none), gate developer

Operator, round 1 question 1. All of it is driver-internal logic the fake drive reproduces; a candidate walk cannot exercise a live queue. Nothing holds the close-out.

<!-- fr:journal kind=decision scope=spec id=d2-cited-tokens created=2026-12-25T06:28:46+00:00 decided_by=operator -->
### d2-cited-tokens · decision · Not a path: owner/repo#n, a bare owner/repo the text cites with #n or the scope collects, and origin/<branch> without a file extension

Operator, round 1 question 2. The dispatch brief of this very batch reported `origin/main` as a file another batch changes.

<!-- fr:journal kind=decision scope=spec id=d3-queue-wake created=2026-12-25T06:28:46+00:00 decided_by=operator -->
### d3-queue-wake · decision · Any change to a repo's queue record or queue requests wakes the driver for that repo

Operator, round 1 question 3, over waking for an unanswered release retry alone. It costs one collect of that repo per queue event, and fixes `queue retry`, `add` and `remove` with the release verbs.

<!-- fr:journal kind=discovery scope=spec id=confirmed-on-main created=2026-12-25T06:28:46+00:00 -->
### confirmed-on-main · discovery · All eight defects are present on main at 3727db8cc3 (v11.5.4)

Read in the code: step 5 of drive_pass (batch_drive.py:1354) names two ids and the carrier; plan_drift (drift.py) compares with idle; cited_paths (batch.py:967) strips URLs only; triage_batch_cmd.py:2465 and :2327 both resolve the toplevel; datetime.now in wave_driver_recovery.py:532, wave_driver_archive.py:116 and wave_driver_execute.py:984 (wave_driver_export.py is gone); the tripwire's SOURCES omits operator_entries.py; cache_dirs ignores its argument; releasing_repos selects neither a plain retry nor any other operator event, and probe_set holds no slot commit.
