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

<!-- fr:journal kind=finding scope=spec id=first-review-1 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-1 · finding [open] (reviewer: in scope) · Showing a worker turns hc `keep` on, which changes how kill, rm, crash and recovery behave, and the spec only documents it

check: codebase
target: spec
evidence: spec Background row "A shown terminal | Herdr turns `keep` on"; R5, R12 ("start, are messaged, restart and close as before"), R15; tests/fixtures/hc/shell.json and finished.json (`"keep":false` today); hc_runner.py:127-142 (`status_of`: a live terminal with no harness status is `unknown`); wave_driver_recovery.py:181-187 and 249-254 (`absent` becomes "needs you", any other status means "wait, retried later"); hc_replacement.py:651-654 and 617-624 (recovery refuses a live source or a live labelled terminal); hc_runner.py:153-175 (`_remove`) and 579-605 (`close`) rely on `hc kill` and `hc rm`.
scope: this change is what turns `keep` on for every batch worker, so the new behaviour comes from this change.
Before this change, a crashed worker's terminal went `finished` or `absent`, and the driver escalated it as "needs you". With `keep` on, hc revives it as a live shell that still carries `fr_item`. That shell reads as `unknown`, so red recovery waits forever and `--recover` refuses: the same silent stall as the 17-hour incident, now with no alert. Dispatch now labels the terminal at `hc run`, before the brief is taken. Nothing measured what `hc kill` and `hc rm` do to a kept terminal, yet `_remove` and `close` depend on them; if kill brings the shell back, the labelled terminal left behind reads as a live dispatch.
Fix: measure kill, rm and a crash of a kept terminal, both in the live walk and in the fixtures. Then either clear `keep` after showing, if hc allows it, or detect the revived shell (a live `fr_item` terminal whose descriptor is active but whose foreground is the login shell; `hc_session.harness_in_foreground`, hc_session.py:192). The driver and the "Needs you" row should report it with the `hc kill`/`hc rm` and `--recover` commands, and unit and scenario tests should cover it.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-2 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-2 · finding [open] (reviewer: in scope) · Dispatch and adopt check the tab before their event is recorded, which widens the window where an interrupt leaves an unrecorded worker

check: consistency
target: spec
evidence: spec Design "Where it is called" (Dispatch: "After the worker took the brief, it verifies and names the tab"; Adopt "calls the same function"); hc_runner.py:383-479 (dispatch returns only after the whole try); hc_runner.py:280-292 (an active but unrecorded dispatch needs `fr triage batch dispatch <id> --repair --handle`); triage_batch_cmd.py:2335-2340 (`run_pass` holds `pass_state_lock`); R3 (a 10 s poll), R12 (5 s per `herdr-app` call); R7 ("once per worker").
scope: the design adds this window and this wait to every dispatch, so it is in scope.
Dispatch makes one `herdr-app ls` call (up to 5 s) before `hc run`, then polls for up to 10 s after uptake, all before it returns the handle. Until it returns, the dispatch event is not saved, so an interrupt or crash in those 15 s leaves a live, active worker with no event. In the driver, every dispatch in a pass also holds the state-write lock for that time. The end-of-pass `show_sessions` then checks the same worker again and prints a second warning, which breaks R7's "once".
Fix: dispatch only adds `herdr.space` to `hc run` and returns. Checking and naming the tab happen through `show_sessions` after the dispatch or adopt event is saved, as the spec already does for replace. That means the `batch dispatch` and `batch adopt` commands (triage/batch_dispatch.py, triage/batch_adopt.py) call it, and the driver's pass step covers what the driver dispatched. Add both files to the plan's file list.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-3 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-3 · finding [open] (reviewer: in scope) · Each worker gets its own 10-second poll, one after another, on every driver pass

check: consistency
target: spec
evidence: spec Design "Showing one worker" (`show(item)` polls per item; "One that has the label but no pane: fr polls, and then reports"); R3 (up to 10 s); triage_batch_cmd.py:2335-2340 (the pass runs under `pass_state_lock`); wave_driver_execute.py:363-366 (the soft end-of-pass steps).
scope: a slower design than needed: the worst case grows as N×10 s per pass when it could be about 10 s in total.
Park removes the label, and with the app closed the call fails at once. So a label with no pane mostly means the window that answers is not the one showing this core, and that state lasts. Every pass would then spend 10 s on each such worker, one after another, while holding the state lock that `batch` commands wait for. With ten workers that is 100 s per pass, forever.
Fix: label every worker that needs it first. Then poll once for all of them against a single 10 s deadline, with one `herdr-app ls` per tick. A worker already reported as "label but no pane" gets one listing per pass, not a new poll.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-4 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-4 · finding [open] (reviewer: in scope) · The rule for finding the driver's space differs from decision q1, and "on this computer" has no defined check

check: decisions
target: spec
evidence: journal q1-space ("the driver's own space, or its nearest parent's with a pane"); spec R1 ("nearest ancestor ... that has one [a herdr.space label] ... only when herdr-app ls lists it exactly once, on this computer"); Design `driver_space` ("walks ... to the first terminal with a herdr.space label and checks the id against the window"); plan P1.T1.S1 ("an id on another machine"); tests/fixtures/hc/finished.json (`parent` field present).
scope: the spec departs from a recorded operator decision.
The operator chose the nearest ancestor that has a pane. The spec instead stops at the first ancestor that has a label and checks only that the space id appears in the listing. If that ancestor is not in a pane, for example because the listing comes from another window or core, the spec gives no space instead of moving on to the next ancestor. It could also accept an id that happens to match in a window showing another core. The spec gives no way to check "on this computer", yet the plan tests it.
Fix: walk to the nearest ancestor whose hc address and name the window lists in a pane, and take the space of that pane. This follows q1 and also proves the listing belongs to this core and this computer. Use that as the definition of "on this computer", and have P1.T1.S1 test it.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-5 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-5 · finding [open] (reviewer: in scope) · The spec does not say which sessions the driver shows, or what their tabs are called

check: consistency
target: spec
evidence: spec R8 ("every live worker of its batches"), R4 (the name is the batch id and its issue numbers); wave_driver_reads.py:617-640 (the driver's sessions are the batch item, the close-out item via `event_item_id`, and `fresh_sessions`); handback_rules.py:276-301 (fresh conflict and archive-conflict items); batch_drive.py:655-659 (a collected close-out item is shared by several batches); views.py:739-747 and triage_kanban_cmd.py:256-270 (the board probes close-out sessions too); plan P1.T3.S1 (only the batch and "a batch's fresh conflict session").
scope: the requirement is incomplete for the sessions fr actually starts.
Close-out sessions run in interactive terminals and can block on a form, and the board already shows them under "Needs you". Neither the spec nor the plan says they are shown. Archive-conflict sessions are not named either. R4 defines a tab name only for a batch. A conflict session would get its batch's name, leaving two identical tabs, and a collected close-out spans several batches, so no single batch name fits.
Fix: list the items the driver shows: the batch, a non-`hand` close-out (collected close-outs included), and fresh conflict and archive-conflict sessions. Give each kind its own tab name, for example `<batch> #<issues> conflict 2` or `closeout-<date>-<n>`. Test each kind in P1.T3.S1 and in the stub scenario.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-6 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-6 · finding [open] (reviewer: in scope) · Skipped passes and essential-only passes never run the show step, though R8 covers every --yes pass

check: consistency
target: spec
evidence: spec R8 and Design "Driver" ("At the end of each --yes pass, a quiet one included"); wave_driver_execute.py:154-155 and 389-395 (a quiet pass returns early); wave_driver_execute.py:159-193 (recollect and publish can raise `ForgeReadError` before the `try/finally` at 297-366); triage_drive_loop.py:197 and 313 (the loop catches it and goes on); wave_driver_execute.py:368-371 (essential-only passes); plan P1.T3.S1 (tests only quiet passes and the first pass of a new process).
scope: R8 is only partly designed: the passes most likely to run unwatched would never show a worker.
"The end of the pass" exists only in the full path. A pass that fails on a forge read is skipped and retried, so during a forge outage or rate limit, workers stay hidden however many passes run. The show step reads only state on disk and hc, so it needs neither the forge nor the plan.
Fix: run the show step in the quiet-pass return and in a `finally` that wraps the whole pass, including the forge-read and refusal exits. Say so in the Design, and test skipped and essential-only passes in P1.T3.S1.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-7 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-7 · finding [open] (reviewer: in scope) · The plan's file list and the design shape do not fit the module caps

check: plan
target: plan
evidence: spec Design shape (`_show_sessions` in wave_driver_execute.py; only `PresenterLike` in wave_driver_ports.py); wave_driver_execute.py is 895 lines against MAX_LINES 1000 (test_triage_driver_layering.py:21, 104); `session_supports` and its overloads are in triage_batch_cmd.py:2190-2207, which is 2459 lines against a budget of 2487 (test_tripwire_module_budget.py:69); test_triage_driver_layering.py:149 pins `WaveDriver.__bases__` exactly; plan 01.yaml `files` allows only `packages/fr/src/fr/triage/wave_driver*.py`, while P1.T3.S2 says "a new module under packages/fr/src/fr/triage/".
scope: as written, the plan either breaks a cap or edits files its own list does not allow.
The driver step must build items for four kinds of session (s5), remember reasons per worker, and run on the quiet and skipped paths (s6). That is unlikely to fit in 105 lines. The `presenter` overload goes into triage_batch_cmd.py, not wave_driver_ports.py, and together with the replace call it has only 28 lines of room. A new mixin would also break the pinned `__bases__`.
Fix: name the new module in the design shape and the plan's file list, for example `triage/wave_driver_show.py` as a plain function the execute mixin calls. List the `session_supports` change under triage_batch_cmd.py, and add batch_dispatch.py and batch_adopt.py if s2 is taken.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=first-review-8 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### first-review-8 · finding [open] (reviewer: in scope) · Nothing measures or tests R5's "does not resize"

check: consistency
target: spec
evidence: spec R5 ("does not restart, resize, stop or start it"); Verification live checks 1-6 (drafts, forms and focus only); Background table (no row on size); tests/fixtures/hc/shell.json (hc reports `cols`/`rows`, 200 columns for a hidden terminal).
scope: unsure whether hc keeps a shown terminal's size; tagged in because the requirement has no evidence behind it.
Putting a hidden terminal into a pane may resize it to the pane, and a TUI harness redraws when that happens. The measured table does not cover size, and no check in the walk or the stub scenario reads it.
Fix: measure `cols`/`rows` before and after a show, and add that check to the live walk. If showing does resize, restate R5 as "keeps the draft and the unanswered form", which the walk already checks.


Returned by the first reviewer (agent SpecPlanReviewer) in the abandoned first attempt of this step.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R4 gives no tab name for an archive-conflict session, which R8 shows (same as s5)

check: consistency
target: spec
evidence: spec R4 vs R8; packages/fr/src/fr/triage/handback_rules.py:271-275 (archive_conflict_item_id), :276-303 (fresh_sessions numbers conflict and archive-conflict sessions separately)
scope: the spec now defines which sessions it shows but names only some of them, so the fix for s5 is incomplete
R8 includes "archive-conflict sessions" and R4 names the batch tab, `conflict <n>` and `close-out`, but says nothing about an archive-conflict session. That session would fall back to the run part of its id (`archive-conflict-<batch>-<n>`). Its `<n>` is counted separately from the conflict `<n>`, so a shared "conflict <n>" would also collide. Add `archive conflict <n>` to R4, and add the case to P1.T3.S1's list of names and to the scenario.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R1 needs the label's space to equal the listed space, but nobody measured whether a move between spaces updates `herdr.space`

check: consistency
target: spec
evidence: spec R1 ("in the space its own `herdr.space` label names"); Background table has no row for moving a tab to another space; Verification step 4 only checks a tab the operator moved keeps its name and place
scope: the driver-space rule this spec adds depends on window behaviour the spec did not measure; unsure, tagged in
The brief asks that identity survive later moves. If Herdr leaves `herdr.space` unchanged when the operator moves the driver's tab (or its ancestor's) to another space, R1 rejects every ancestor. The driver then gets no space and every new worker runs hidden. Either measure a move between spaces and add the row, or make R1 trust the space the listing gives once the address and hc name match exactly once. Then add a live-walk step that moves the driver's tab to another space and dispatches.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-29T08:39:07+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The design-shape sequence leaves out the `hc label fr_tab=<name>` write that Design requires after a rename

check: consistency
target: spec
evidence: spec "Showing one worker" ("After a rename fr sets the label `fr_tab=<name>`") vs the mermaid sequence in "Design shape", which ends at `tab.rename`
scope: the picture this spec draws disagrees with its own Design text
The `fr_tab` label is what later decides that fr must never rename the tab again (R4), so it is a real step. Add `R->>H: label fr_tab (after a confirmed rename)` after the rename in the sequence.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-2 created=2026-12-29T08:39:07+00:00 -->
### spec-plan-review-2 · review · independent spec review: 3 findings

verified:
- packages/fr-herdr/src/fr_herdr/hc_runner.py:90-94 — run_args writes only fr_item and where (Background)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:67-87 — where_for reads the caller's space from its `where` label (the behaviour R1 replaces)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:97-126 — find_terminal: by name confirmed by fr_item, else hc ls --label (R10, R13)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:154-174,180 — _remove kill+rm and _open, the only hc run in dispatch (label added there)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:409-511 — dispatch returns the address after the turn started; no window call needed after it
- packages/fr-herdr/src/fr_herdr/hc_runner.py:552-563 — session_notes, blocked only (R11 hook)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:678-696 — conformance assignments to extend with SessionPresenter
- packages/fr-herdr/src/fr_herdr/_hc.py:46-77 — the one hc seam `_run_hc` tests fake; `_app` mirrors it
- packages/fr-herdr/src/fr_herdr/hc_replacement.py:730-734 — recovery opens a new terminal through run_args/where_for (shown later by the command, R9)
- tests/fixtures/hc/shell.json:1 — hc get carries `keep` and `parent`
- packages/fr-dispatch/src/fr_dispatch/protocols.py:29,168-175 — runtime_checkable optional protocols beside Runner (SessionPresenter pattern)
- packages/fr/src/fr/triage/wave_driver_ports.py:71,91-127 — SessionKind and the *Like protocols (PresenterLike, presenter kind)
- packages/fr/src/fr/commands/triage_batch_cmd.py:2190-2207 — session_supports isinstance map
- packages/fr/src/fr/commands/triage_batch_cmd.py:1469,1485-1511,1516-1538,1355 — dispatch, adopt, replace verbs
- packages/fr/src/fr/commands/triage_batch_cmd.py:2328-2340 — one_pass wraps run_pass (the --yes pass)
- packages/fr/src/fr/triage/wave_driver_execute.py:143-155,363-365,397-445 — the quiet pass returns early; the existing finally covers only the soft restart
- packages/fr/src/fr/triage/batch_dispatch.py:924-961 — the dispatch event is saved after runner.dispatch
- packages/fr/src/fr/triage/wave_driver_reads.py:625-660 — batch, close-out and fresh session items by runner (session_tabs source)
- packages/fr/src/fr/triage/handback_rules.py:276-303 — fresh_sessions covers conflict and archive-conflict
- packages/fr/src/fr/commands/triage_kanban_cmd.py:324-355 — board reads SessionNotes
- tests/unit/test_tripwire_module_budget.py:64 — triage_batch_cmd budget 2487 (2459 lines, 28 left)
- tests/unit/test_triage_driver_layering.py:20-22,55-58 — 1000-line cap and no fr_dispatch import in wave_driver*/batch_dispatch/batch_adopt
- tests/integration/test_scenarios.py:154-180,244 — the pattern for live-walk instructions tests and registering every script
- docs/herdr-control-sessions.md, packages/fr-herdr/README.md, tests/unit/test_hc_runner.py — exist
- plan 01.yaml — one agentic phase, red/green/refactor per task, all seven acceptance rows linked; spec Test Plan heading exact

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T08:39:07+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · The stub herdr-app must model keep and park as measured, or the scenario proves nothing

<!-- fr:journal kind=finding scope=spec id=first-review-1-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-1 -->
### first-review-1-resolved · finding [fixed] · resolves first-review-1: Showing a worker turns hc `keep` on, which changes how kill, rm, crash and recovery behave, and the spec only documents it

R6a: fr turns keep off for every worker in a pane. Measured: keep --off sticks, a crash then finishes the terminal, kill and rm work on a kept one.

<!-- fr:journal kind=finding scope=spec id=first-review-2-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-2 -->
### first-review-2-resolved · finding [fixed] · resolves first-review-2: Dispatch and adopt check the tab before their event is recorded, which widens the window where an interrupt leaves an unrecorded worker

Dispatch only adds the label; the commands and the driver step check after the event is saved.

<!-- fr:journal kind=finding scope=spec id=first-review-3-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-3 -->
### first-review-3-resolved · finding [fixed] · resolves first-review-3: Each worker gets its own 10-second poll, one after another, on every driver pass

R3: one 10 second deadline for all workers, only for fresh ones.

<!-- fr:journal kind=finding scope=spec id=first-review-4-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-4 -->
### first-review-4-resolved · finding [fixed] · resolves first-review-4: The rule for finding the driver's space differs from decision q1, and "on this computer" has no defined check

R1: nearest ancestor in a pane, by address, name and a listed space.

<!-- fr:journal kind=finding scope=spec id=first-review-5-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-5 -->
### first-review-5-resolved · finding [fixed] · resolves first-review-5: The spec does not say which sessions the driver shows, or what their tabs are called

R8 names the sessions, R4 their tab names.

<!-- fr:journal kind=finding scope=spec id=first-review-6-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-6 -->
### first-review-6-resolved · finding [fixed] · resolves first-review-6: Skipped passes and essential-only passes never run the show step, though R8 covers every --yes pass

The step runs in a finally around the whole --yes pass.

<!-- fr:journal kind=finding scope=spec id=first-review-7-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-7 -->
### first-review-7-resolved · finding [fixed] · resolves first-review-7: The plan's file list and the design shape do not fit the module caps

session_tabs.py is named, the caps are in P1.T3.S2 and the file list is complete.

<!-- fr:journal kind=finding scope=spec id=first-review-8-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=first-review-8 -->
### first-review-8-resolved · finding [fixed] · resolves first-review-8: Nothing measures or tests R5's "does not resize"

Measured: a new tab keeps the size; R5 makes no size claim.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R4 gives no tab name for an archive-conflict session, which R8 shows (same as s5)

R4 names the archive-conflict tab.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R1 needs the label's space to equal the listed space, but nobody measured whether a move between spaces updates `herdr.space`

R1 takes the space that lists the pane and needs the label only to name a listed space, so it holds after a move either way.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-29T08:39:07+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The design-shape sequence leaves out the `hc label fr_tab=<name>` write that Design requires after a rename

The sequence has the fr_tab write.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-29T08:39:45+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  hidden-worker-docs: none
  visible-worker-board: none
  visible-worker-crash: none
  visible-worker-live: none
  visible-worker-reconcile: none
  visible-worker-tab: none
  visible-worker-unverified: none
row_kinds:
  hidden-worker-docs: none
  visible-worker-board: candidate
  visible-worker-crash: candidate
  visible-worker-live: candidate
  visible-worker-reconcile: candidate
  visible-worker-tab: candidate
  visible-worker-unverified: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-29T11:57:24+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the live walk runs before the merge, against the candidate build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
