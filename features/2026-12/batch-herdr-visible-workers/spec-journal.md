<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-herdr-visible-workers

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-29T08:12:51+00:00 input=true -->
### brief · discovery · Operator's brief: batch herdr-visible-workers, super-fr#2290

Herdr: give each interactive batch a visible named tab and verify attachment

P1 — Wave 39 incident, fr 11.10.1. Three omp workers waited on design forms for roughly 17 hours. The terminals existed in hc, but did not appear as tabs in the operator’s window. Their labels contained `fr_item` and `where`, not `herdr.space`. Adding the actual space ID to the existing terminals made them appear without relaunching them. `docs/herdr-control-sessions.md` describes `where` as placement; that was not sufficient here.

Expected:
- Default interactive herdr-core batch launches to a separately named visible tab in the selected space, without stealing focus. Use actual space IDs. Keep terminal/item identity independent of tab names and later moves. Do not expose ordinary internal helpers or make headless execution require a GUI.
- Verify the live window actually lists the expected terminal in a pane. When it cannot be verified, report that explicitly with an actionable way to reach the worker. Never report a visible tab based only on launch success or a label. Do not duplicate or kill a worker that took the brief.
- On driver restart, adoption or recovery, reconcile missing visibility for managed sessions without disrupting moved tabs, drafts or unanswered forms. Handle absent, stale or ambiguous spaces safely. Document supported versions and headless behavior.
- Cover with automated checks and a real disposable Herdr walk: multiple simultaneous batches, restart the driver, verify named tabs and stable identities, original focus and drafts, no duplicate tabs, plus an unavailable window. Keep evidence redacted.

This should ship without waiting for a new dashboard or the fr Operations epic.

Dispatch brief (why these belong together): P1 after the 17-hour wave 39 stall. Implement #2290 in the runner, independently of the Operations dashboard. Verify tabs in the actual window, preserve drafts and operator focus, and avoid duplicate launches. Require a live disposable multi-worker Herdr acceptance walk including restart. Do not disturb live workers. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=decision scope=spec id=q1-space created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### q1-space · decision · A worker's tab opens in the space that shows the driver

Answer to question 1 (`driver-space`): the driver's own space, or its nearest parent's with a pane. None found: hidden, and fr says so.

<!-- fr:journal kind=decision scope=spec id=q2-tab-name created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### q2-tab-name · decision · The tab name is the batch id and issue numbers

Answer to question 2 (`id-and-issues`): `herdr-visible-workers #2290`; fr names a tab once and never renames it after the operator does.

<!-- fr:journal kind=decision scope=spec id=q3-parked created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### q3-parked · decision · A parked worker is shown again

Answer to question 3 (`reshow`): the driver shows a hidden worker in a new tab on every pass that finds it hidden, also one the operator parked. This was not the recommended option.

<!-- fr:journal kind=decision scope=spec id=q4-report created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### q4-report · decision · A hidden worker is reported in the output and, when it waits, on the board

Answer to question 4 (`driver-and-board`): dispatch and driver output always; the "Needs you" row when the worker waits for an answer.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### q5-verification · decision · Strategy candidate, no post-merge gate, live walk in a separate core and window

Answer to question 5 (`agent-sandbox`): scripted checks plus a live walk with real omp workers in a separate hc core and Herdr window. The operator accepted that a second window opens and may take focus.

<!-- fr:journal kind=decision scope=spec id=shape-light created=2026-12-29T08:12:51+00:00 decided_by=operator -->
### shape-light · decision · The run uses fr-goal-light

#2290 is one ask in one runner and plans to one agentic phase.

<!-- fr:journal kind=discovery scope=spec id=measured-window created=2026-12-29T08:12:51+00:00 -->
### measured-window · discovery · Measured: how Herdr shows a labelled terminal

In a disposable core and window (hc 0.1.23, herdr-app 0.1.21): the label alone adds a background tab; an unknown space id creates a space; park removes the label and the tab name; a label set while the app is closed takes effect when it opens. The spec's Background holds the table.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-29T08:12:51+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every window failure must leave the worker running and be reported, never swallowed or fatal

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T08:12:51+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The operator page is how a hidden worker is reached
