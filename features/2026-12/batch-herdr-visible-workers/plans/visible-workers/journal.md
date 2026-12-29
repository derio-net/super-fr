<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-herdr-visible-workers--visible-workers

<!-- fr:journal kind=decision scope=plan id=draft-pr-timing created=2026-12-29T08:18:07+00:00 -->
### draft-pr-timing · decision · The draft PR opens at deliver, not after the spec

The dispatch brief asks for a draft PR once the spec is committed. fr pr create refuses before deliver (open the draft during delivery after publication), and fr is the only allowed way to open it. The branch is pushed.

<!-- fr:journal kind=decision scope=plan id=visible-dispatch-through-runner-class created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-dispatch-through-runner-class · decision · Both scenarios dispatch through the installed runner class; every driver pass is the real `fr triage batch drive` (phase 1)

`fr triage batch dispatch` needs forge reads and writes (claims, approval label, member
comments) that no scenario fixture serves for more than one issue, so herdr-core-visible.sh and
herdr-visible-live.sh dispatch through the installed `load_runner("herdr-core")`: its
`dispatch`, then `show_sessions`, which is what the command calls once its event is saved.
Every driver pass in both is the installed `fr triage batch drive --once --yes --keep-sessions`
against the fake REST forge of merge-train-label-gate (shared setup in
tests/scenarios/_visible_forge.sh). The command paths (dispatch, adopt, replace, recover,
repair) are covered by tests/unit/test_session_tabs.py and test_triage_batch_replace.py.

<!-- fr:journal kind=decision scope=plan id=visible-tests-never-reach-a-window created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-tests-never-reach-a-window · decision · No test or stub scenario can reach the operator's Herdr window (phase 1)

`tests/conftest.py` gains an autouse fixture that points `fr_herdr._app.PROGRAM` at a name on
no PATH, so every unit test reads "herdr-app is not on PATH" unless it fakes the seam. The
four existing herdr-core scenarios put a stub `herdr-app` (no window) first on PATH: dispatch
and replace now read the window, and without the stub a local run would have run the
operator's real `herdr-app ls`.

<!-- fr:journal kind=decision scope=plan id=visible-view-warnings created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-view-warnings · decision · SessionView carries `warnings` beside the spec's fields, and the `hc attach` hint is in the herdr-core reason (phase 1)

A worker that is visible can still need a word: its tab could not be named or confirmed, or
hc's keep could not be turned off (R6a). Those go in `SessionView.warnings`; the reason stays
the reason it is not visible. `hc attach <address>` is hc's command, so `hc_visible` appends it
to the reason; `fr.triage.session_tabs` stays runner-neutral and says each reason and warning
once per worker until the worker is seen visible.

<!-- fr:journal kind=decision scope=plan id=visible-live-walk-safety created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-live-walk-safety · decision · The live walk proves its core new and empty instead of reading the operator's (phase 1)

herdr-visible-live.sh never calls hc in the inherited environment. It switches to its own
HC_SESSION, scratch XDG_* folders and HERDR_APP_HOME under /tmp, then refuses unless the core
it reaches has been up under 60 seconds with no live or finished terminal, and, when
FRHV_OPERATOR_CORE is given, has another id. Only a core so proven is stopped at exit; its
terminals are killed first, its app is stopped by pid, the scratch folders are removed. It
owes the walk (exit 3) with no herdr-app, hc or omp on PATH or no display.

<!-- fr:journal kind=discovery scope=plan id=herdr-window-reopen created=2026-12-29T09:45:07+00:00 phase=1 -->
### herdr-window-reopen · discovery · After `window.close` a second `herdr-app` does not bring the window back within 20 seconds (phase 1)

Measured on herdr-app 0.1.21 with the walk's own HERDR_APP_HOME: `herdr-app do window.close`
leaves the app running (`herdr-app ls` answers "the window did not answer"), and starting
`herdr-app` again did not make `ls` answer within 20 seconds. The live walk reopens the window
as a person restarting Herdr does: its own app is stopped by pid and started anew; the hc
terminals live on and the next driver pass shows the worker dispatched while it was closed.

<!-- fr:journal kind=discovery scope=plan id=herdr-labels-measured created=2026-12-29T09:45:07+00:00 phase=1 -->
### herdr-labels-measured · discovery · Herdr's own terminals carry herdr.space and herdr.tab, and hc rewrites `where` with the tab name (phase 1)

Captured 2026-12-29 (tests/fixtures/herdr-app/): a terminal Herdr opened has labels
`herdr.space`, `herdr.tab` and `herdr.seen`, so a driver started from a Herdr tab passes R1's
label test. A labelled worker's `where` follows its tab (`ctl / 6`, then `ctl / batch-a #1`
after the rename); fr never reads it to find a worker. A hidden helper is listed only in its
parent's `sub_agents`, never as a pane.

<!-- fr:journal kind=discovery scope=plan id=visible-step-after-failed-collect created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-step-after-failed-collect · discovery · A pass that fails before its first collect makes the show step warn once that facts.json is missing (phase 1)

The show step reads facts.json and judgements.yaml from the state directory. When a pass
ends before any collect wrote facts.json (seen once in the stub scenario while its fake gh
ran on a system Python 3.9), the step says once "no worker was shown in a tab this pass" with
the missing file; the pass's own error is unchanged.
