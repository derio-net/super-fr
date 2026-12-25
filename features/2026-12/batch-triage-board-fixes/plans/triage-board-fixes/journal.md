<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-triage-board-fixes--triage-board-fixes

<!-- fr:journal kind=decision scope=plan id=p1-board-reads-conftest-stub created=2026-12-25T08:08:38+00:00 phase=1 -->
### p1-board-reads-conftest-stub · decision · tests/conftest.py stubs the board's live reads (read_board) with the facts' own answers (phase 1)

write_board, write_backlog and queue list now build BoardReads through
triage_kanban_cmd.read_board, which would call the real forge client and read the
settings of the clone the test runs in (super-fr itself). An autouse fixture replaces
it with a facts-only BoardReads (every first label counts); tests that exercise the
reads re-install the real read_board.

<!-- fr:journal kind=decision scope=plan id=p1-held-card-needs-you created=2026-12-25T08:08:38+00:00 phase=1 -->
### p1-held-card-needs-you · decision · a card of a held repo (QueueConfig.hold) is needs_you, its hint "needs you: queue held: <reason>" (phase 1)

wait_of's last row is Wait("queue"); R3 forbids "waiting for the queue", so a held
repo's open-PR card is needs_you (Wait you). Admission is refused in readiness._admission
(2 lines, outside the design shape) and plan_queue returns one queue-held action.

<!-- fr:journal kind=decision scope=plan id=p1-history-report-width created=2026-12-25T08:08:38+00:00 phase=1 -->
### p1-history-report-width · decision · History CSS gives the wave report's .wave-scroll width 0 and min-width min(100%, 100vw - 32px) (phase 1)

In the waves table cell an overflow box still widened the table (560px to 690px at
390px viewport); the rule keeps the report out of the table's sizing so it scrolls in
its own box. Measured in Chromium at 390px.

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-settings-on-origin created=2026-12-25T08:08:38+00:00 phase=1 -->
### p1-scenario-settings-on-origin · discovery · the hold reads settings from the clone's origin default branch, not its working tree (phase 1)

refuse_unattended_under_ask reads the settings fr resolves for the clone, which come from
the fetched default branch; triage-board-truth.sh lands .fr/settings.yaml (and a CI
workflow, so the repo is not `ci none`) on a bare remote and fetches it.

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-25T08:08:38+00:00 phase=1 lens=tests step=implement-phase -->
### lens-tests-1 · lens · conftest stubs read_board for every test; check no surface test depends on live reads by accident (phase 1)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-25T08:08:38+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the registration move is itself the clean-up; ci_none_at/ci_is_none/SERVICE_PATHS moved to fr.triage.ci_none and triage_queue_cmd's function-level kanban imports went to the top

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-25T08:08:38+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the change deletes _KEY_RE, _URL_RE, _REPO_RE, _checked and both _fail helpers; nothing left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-25T08:08:38+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

suffix lookup replaces the pairwise comprehension in place; batch.same_file is no longer imported by path_match

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-25T08:08:38+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

scenarios, docs and the gate add no product code; the scenario fakes serve captures only and share nothing worth folding

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-25T08:08:38+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the three copies of the driver-holds-the-lock check in _watch became one helper (driver_holds/yield_to_driver)
