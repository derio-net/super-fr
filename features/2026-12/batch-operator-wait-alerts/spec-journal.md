<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-operator-wait-alerts

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-29T09:00:07+00:00 input=true -->
### operator-brief · discovery · The operator's brief: batch operator-wait-alerts (#2291, #2292)

Batch `operator-wait-alerts` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: Distinguish blocked workers from progress and escalate unanswered questions

#### super-fr#2291
Wave driver: distinguish operator waits from active work and show time in state
P1. The driver said four in flight while three workers waited on questions for about 17 hours. Preserve capacity counts but expose activity, evidence and age separately.
Note: One signal for the driver, board and #2292, including quiet passes, stale reads and restarts.

#### super-fr#2292
Wave driver: alert the orchestrator immediately on operator questions and escalate unanswered waits
P1. Two simultaneous operator waits were missed and another was relayed manually. None was resolved by the driver reporting four in flight.
Note: Immediate alert, five-minute reminder and fifteen-minute escalation. Test restart, multiple unanswered forms, resolution, notification failure and a real disposable Herdr walk.

#### Why these belong together
P1 after the 17-hour wave 39 stall. One evidence-based signal for existing board, driver, and durable notifications. Implement all #2291 and #2292 requirements, including immediate, 5-minute and 15-minute notices, quiet passes and restarts. No auto-answer or draft interaction. Independently of #2290, verify live with disposable simultaneous forms and driver restart. Do not touch real worker forms. Leave PR draft; do not approve or merge.

#### Issue super-fr#2291, body
P1 — Wave 39 incident, fr 11.10.1. The driver reported four batches in flight. One agent was working and three had `status.state=blocked`, `kind=question` in hc for about 17 hours. Quiet probes did not tell the operator which ones needed decisions. Capacity accounting is not progress reporting.

Expected:
- Give each live batch an evidence-based current activity and elapsed time on the existing driver summary and board. Distinguish active implementation, review, awaiting operator, CI running on the current PR head, queue wait, stalled, completed and unknown/unreachable. Keep simultaneous facts visible, especially an operator wait while CI or queue work also exists. Do not infer activity from a live process, or human questions from every generic block.
- Surface each human wait under Needs you with batch, issue, actionable session locator and first-observed age. Keep aggregate in-flight counts for scheduling, with a working vs waiting breakdown. Do not free a slot, redispatch, or change approval or gate rules merely because a worker is blocked.
- Observe session changes even with quiet forge inputs. Retain the original wait age over driver restarts and transient unavailable reads; distinguish unknown times from zero. Clear on positive resolution, and track a subsequent question separately. Avoid saving private prompts, drafts or transcripts to shared state. Expose one consistent signal for notifications.
- Exercise mixed-state sessions, quiet probes, restart and reconnect, conflicting signals, a replacement, CI and queue transitions. Demonstrate against real disposable workers, including simultaneous forms and an active peer. This is a fix to existing surfaces, not a dependency on a future dashboard.

#### Issue super-fr#2292, body
P1 — Wave 39 incident, fr 11.10.1. Three omp workers waited on forms for roughly 17 hours. A question was relayed manually, two were missed. The operator should not have to inspect every worker or keep a particular orchestrator turn running.

Expected:
- On detecting an operator question, alert the responsible orchestrator immediately and keep an actionable operator-visible notice until resolved. Identify the batch, issue, human-readable tab or recovery route and wait age. Do not send raw private questions or answers to public state. Never type into drafts, approve, submit, dismiss or answer a worker’s form.
- Remind after 5 minutes unanswered and escalate visibly at 15 minutes. Keep deadlines independent of forge changes, quiet probes and long passes. Give each outstanding question its own identity and timer. Coalesce simultaneous alerts without losing any worker. Avoid repeating each notice on every pass; a new question in the same session must still alert.
- Survive driver/orchestrator restart, replacement or disconnection. Reconcile outstanding waits and missed deadlines without an alert storm or treating an unavailable read as an answer. Make unavailable delivery explicit with an operator fallback. End reminders promptly on resolution.
- Test deadlines with a controlled clock, restarts before/after thresholds, duplicate events, multiple forms, a lost notification sink, resolution and a second question. Require a live disposable Herdr acceptance walk with simultaneous questions, driver restart and verified visible, actionable alerts without duplicates or lost drafts. Do not depend on the fr Operations dashboard.

<!-- fr:journal kind=discovery scope=spec id=measured-hc-question created=2026-12-29T09:00:07+00:00 -->
### measured-hc-question · discovery · hc reports a question with a stable start time

hc 0.1.23, omp, this session's own terminal during the question round: `blocked` with
`kind: question`; `status_ms` unchanged for the 10 minutes the form was open; `msg` holds
text of the question; `working` with a new `status_ms` after the answer. The driver
terminal's `parent` in `hc get` is the orchestrator's terminal.

<!-- fr:journal kind=decision scope=spec id=q1-delivery created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q1-delivery · decision · Alerts reach the orchestrator by a guarded hc send

Operator's answer to question 1: a message with `hc send`, only when the session is not
itself blocked and its input box is seen to be empty; otherwise nothing is typed, the
notice is shown as undelivered on the driver output and board, and fr tries again.

<!-- fr:journal kind=decision scope=spec id=q2-target created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q2-target · decision · The orchestrator is the labelled terminal, else the driver's parent

Operator's answer to question 2: the terminal labelled `fr_orchestrator=<scope>` when there
is exactly one, else the driver terminal's parent, looked up at each alert.

<!-- fr:journal kind=decision scope=spec id=q3-operator-fallback created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q3-operator-fallback · decision · An optional host command for escalations and undelivered notices

Operator's answer to question 3: an optional command in the scope's host settings, like
`publish`, for the 15-minute escalation and any notice the orchestrator did not get. Off
until set.

<!-- fr:journal kind=decision scope=spec id=q4-kinds created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q4-kinds · decision · Questions and permission prompts both start notices

Operator's answer to question 4: both need a person.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q5-verification · decision · Strategy candidate, with a live walk on disposable terminals

Operator's answer to question 5: scripted scenarios with a controlled clock, plus one live
scenario the agent runs on disposable hc terminals with real omp forms, before the merge.
No gate after the merge.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-29T09:00:07+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · a watcher that fails silently repeats the 17-hour stall

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T09:00:07+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · deadlines, restarts and a thread need tests that catch a lost or doubled notice

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-29T09:00:07+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · fr types into another agent's terminal and handles private question state

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T09:00:07+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · the driver pages describe what the operator sees and sets up

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Two orchestrator labels: the spec sends nothing, but decision q2 falls back to the driver's parent

check: decisions
target: spec
evidence: q2-target ("the terminal labelled fr_orchestrator=<scope> when there is exactly one, else the driver terminal's parent"); spec R11 ("Two labelled terminals are ambiguous, and fr sends to neither")
scope: the spec makes a different choice from the operator's recorded answer
Under q2, every case other than exactly one label (zero, or two or more) goes to the driver's parent. R11 instead sends nothing when two terminals carry the label. That may be the safer choice, but the operator did not make it. Either follow q2 (with two labels, send to the parent and report the ambiguity) or get the operator to agree to the change and record it as a decision.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A wait in a repo the pass could not read ends as 'no longer in flight', then comes back as a new wait

check: consistency
target: spec
evidence: wave_driver_execute.py:203-210 (batches of an unread repo "are left out until it is"), :351-353 (pending += len(_left_out)), :339 (in_flight = len(plan.occupants)); spec R6, "Ended waits are kept, up to 20 per batch, while the batch is in flight"; R4 "whatever the forge does"
scope: the spec's wait-ending rules cause this
When a forge read fails for a repo, its batches drop out of the pass's in-flight set. The published tuple would then end their open waits as "the batch is no longer in flight", which R6 counts as a positive read. Ended waits are kept only while the batch is in flight, so they are dropped too. When the repo is read again the same question returns with the same status_ms as a new wait, and its notice is sent a second time (against R9). The wait also vanishes from the breakdown and from alerts during a forge outage (against R4). Treat a batch left out because its repo was unread as a failed read, not as leaving flight. Also state that the published set is the same set Summary.in_flight counts after settling (settle() adds merges that did not land and removes dispatches that were held, batch_drive.py:441-453), or the R3 breakdown will not add up. The same section should say that an unreadable record ("starts over") is a stated exception to "No notice is given twice".

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Sending to a done or working orchestrator: no `--if done` guard, and no rule for what counts as delivered

check: codebase
target: spec
evidence: hc_session.py:510-530 (submit: --if takes only idle|working; anything but started:true raises SessionError); hc_runner.py:540-546 and tests/unit/test_hc_runner.py:1331 ("hc has no `--if done`"); hc_session.py:496-507 (done_still re-read); tests/fixtures/hc/README.md ("send-while-working.json ... was dropped: fr never sends to a working session"); docs/herdr-control-sessions.md:125-128
scope: R12 newly allows sending to done and working sessions; nothing today does that
The spec passes `--if` only for a working or idle target. It says nothing about a done target, which needs the done_still re-read (harness still in front). It never says how hc's reply becomes delivered, undelivered or uncertain. That matters most for a working target: no capture of hc's reply exists, and submit() treats any reply but started:true as an error. Name the guard for each status and how the reply maps to each outcome, and add a live capture of a send to a working session.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · `input_empty` for Claude and for working screens has no captures, and hc's typing hold is unproven

check: codebase
target: spec
evidence: tests/fixtures/hc/ (claude-draft.txt and claude-blocked-trust.txt only, no empty Claude box; omp-ready/omp-draft and opencode-ready/opencode-draft at idle only; no working-screen capture); hc_session.py:237-238 (hc read gives plain text); restart.py:178-186 (Claude's faint prompt suggestion cannot be told from typed input in plain text); hc_session.py:241 (opencode_input_empty exists); docs/herdr-control-sessions.md:130 ("hc cannot show if an input box holds a draft")
scope: the design rests on these readings
The design says input_empty answers for omp, Claude and OpenCode "from the captures in tests/fixtures/hc/". No capture shows an empty Claude box. Claude's suggestion text after a turn looks like a draft in hc's plain text, so a Claude orchestrator would almost always read as "no" or "unknown", and the operator would see only undelivered notices. There is no capture of any harness's box while it is working. Nothing in the repo supports "hc itself holds a send while a person types". Add the captures and say what Claude answers (probably unknown), or measure and cite the typing hold, or drop that claim. The docs line saying hc cannot show a draft also has to change.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Writing the pages on a quiet pass makes forge reads, and an essential-only pass writes no pages

check: codebase
target: spec
evidence: wave_driver_execute.py:389-395 (quiet pass: "nothing is collected, read, planned or rendered"), :365-369 (an essential-only pass keeps the last board); triage_kanban_cmd.py:423-450 (board_gated: make_client, typed_waits, final_since fetch), :452-486 (board_reads: forge clients), :667-686 (publish)
scope: "a quiet pass writes the pages too" is new in this spec
`_write_board` calls write_board, which reads the forge (vouch and typed-wait reads, a final-tag fetch) and runs `publish`. A quiet pass that writes pages therefore spends the budget quota pacing protects. R8 also promises that pages follow by "the next pass", but an essential-only pass writes none. Say which page writes a quiet pass may do and with which reads (for example only the session and activity parts, from data already on disk), and how essential-only passes fit R8.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The activity set duplicates `waits.Party`, the dwell ledger and `idle_session`, and reuses Summary's idle/stalled names

check: codebase
target: spec
evidence: waits.py:18-80 (closed set you|agent|background|ci|queue|dependency, first match wins, "a blocked session is always needs_you"); kanban.py:358 (Card.wait); dwell.py:1-12 (time in state per card); batch_drive.py:491-536 (idle_session, "the one definition of an idle session ... the driver and the board read the same rule"); batch_drive.py:420-438 (Summary.idle/stalled)
scope: the spec adds a second model beside existing ones without relating them
R1 and the design add a second closed set with its own order and its own ages to the same card, beside Card.wait and the dwell line. The card can then show two different times in state, which goes against #2291's "one signal". `stalled` and `idle` get a new definition (based on delivery and time idle) that differs from `idle_session` (based on owed work and time since dispatch). They also share names with Summary.idle and Summary.stalled, which mean something else. Say whether activities replace, feed or sit beside wait_of and dwell. Reuse idle_session, or give the new facts names that do not clash.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Before a PR exists, implementation and review cannot be told apart

check: decisions
target: spec
evidence: operator-brief, #2291 "Distinguish active implementation, review, ..."; spec R1 "with the run's step when it is known" and the design's PR side ("the run's step" as the last pass saw it); model.py:385-395 (CursorPosition is read at the PR's head); batch_drive.py:503-506 (a dispatched batch is owed a PR, so it has none until it delivers)
scope: the issue expects this, and the spec's chosen source cannot provide it
The step comes only from the run cursor at the PR's head. A batch opens its PR at deliver, so the step is unknown for all of implementation and review. That is exactly the distinction #2291 asks for. Name a source for the step before a PR exists (for example the run state in the batch's checkout or on the quiet `fr` branch), or record with the operator that this part of #2291 is deferred.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R17 promises no question text on the pages, but claude-cloud's note text stays on them

check: consistency
target: spec
evidence: fr_claude_cloud/runner.py:119-121 (session_notes returns a blocked session's needs_action text); views.py:736-747 (the session-blocked row prints the note); spec "Not in this change" (claude-cloud keeps "the row Needs you has today") vs R17
scope: R17 is this spec's own requirement and the carve-out breaks it
R17 says the text of a question or permission prompt never reaches the pages, but the claude-cloud carve-out keeps a row that prints needs_action, which can carry the question. Classic herdr has no session_notes at all, so "the row it has today" does not exist for herdr. Either limit R17 to the runners this change covers or strip the cloud note text too. Correct the herdr wording.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Headline order contradicts the rule for `unknown`, and some facts have no definition

check: consistency
target: spec
evidence: spec Design "One record": the order lists unknown third, but "unknown counts for the breakdown only when no other fact of the batch is known"; R1 lists completed, session gone and working-with-step, but the design defines only stalled, idle and unknown; R3 ("printed once, on its own line") vs R15 ("Every notice is also a line")
scope: these are internal contradictions in this spec
As written, unknown can only ever be the last fact, which contradicts its place in the order. Put it last, or explain what its position means. Define `completed`, `session gone` and `working` from the observation and PR fields the record holds. Say whether the R3 line for a wait that starts is the same as the R15 notice line, or the driver will print two lines for one event.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R19's 'a page rendered by hand writes nothing' is not true today, and pages and status read outside hc are not covered

check: consistency
target: spec
evidence: triage_kanban_cmd.py:640-650 (a hand render stores dwell.json when no driver runs anywhere) and :668 (it writes the page); hc_runner.py:362-369 (preflight refuses without HC_TERMINAL_ID, so a hand render outside hc reads no session); triage_drive_cmd.py:976-1008 (drive status returns early, exit 3, when no driver runs or the lease is held elsewhere)
scope: R19 and the `drive status` design are this spec's
A hand render writes the page and may write dwell.json. R19 should say "writes no activity record and sends nothing". Outside an hc terminal a hand render cannot read the current state, so say that it then shows the record with its age. For `drive status`, say whether waits are listed in the "no driver running" and "held elsewhere" branches, which today return before anything else is printed.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Falling back to the driver's parent picks the wrong terminal when the driver runs inside the orchestrator's own terminal

check: codebase
target: spec
evidence: hc_runner.py:362-369 (preflight checks only that HC_TERMINAL_ID is set); spec R11 and the measured row ("the driver's own terminal: hc get gives the orchestrator's terminal as parent", measured with the driver in its own terminal)
scope: unsure — this depends on how operators start the driver; tagged in so it is not dropped
A driver started from the orchestrator's own shell tool or with `&` inherits the orchestrator's HC_TERMINAL_ID. Its "parent" is then whatever started the orchestrator, not the orchestrator. Say how the target is found when the driver's own terminal has a coding agent in front, or require the label in that case. The measurement covered only the separate-terminal case.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The scenario's controlled clock has no seam, and the watcher sits outside the driver's tripwires

check: consistency
target: spec
evidence: spec Verification ("against a stub hc with a clock the scenario sets"); no FR_*NOW/CLOCK hook exists under packages/ or tests/scenarios/; tests/unit/test_tripwire_drive_pass_boundary.py:22-29 (SOURCES/CLOCKED cover only triage_batch_cmd, triage_drive_loop, wave_driver*, operator_entries); triage_drive_loop.py:158-170 (waits go through batch._sleep)
scope: the scenario and the new thread are this change's
The installed candidate cannot be patched by monkeypatch. Without a named clock and sleep seam, the 5- and 15-minute deadlines and the 15-second ticks would take real time in CI. Name the seam (how session_watch gets `now` and its sleep), and keep it out of production use. session_watch.py runs inside the looping driver, so either add it to the tripwire's SOURCES/CLOCKED or say why it is exempt.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The scenarios skip the CI/queue transitions and conflicting signals the issues ask for

check: decisions
target: spec
evidence: operator-brief #2291 ("mixed-state sessions ... conflicting signals, a replacement, CI and queue transitions"), #2292 ("duplicate events"); spec Verification operator-waits.sh list; R1 ("A wait for an answer is never hidden by CI or queue work")
scope: the brief requires these tests
The operator-waits.sh list has no wait during CI on the current head or during a queue wait, and no wait that comes back while hc still reports it unchanged. The walk does not check that status_ms stays the same across an hc reconnect, and R6/R7's identity rests on that. Add them to the scenario and live-walk lists.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · Design shape leaves out files the design changes

check: consistency
target: spec
evidence: spec Design ("write_board and the Backlog page load the record", "the cloud's drive pass call tick()", the input_empty captures); triage_kanban_cmd.py:564 (write_board), :297 (read_sessions); triage_drive_cmd.py:452 (drive pass); docs/herdr-control-sessions.md:6-10 (covers fr-herdr/** and wave_driver*.py), :125-130 (these statements become false); test_tripwire_drive_pass_boundary.py:22
scope: the picture of the change is incomplete
The shape leaves out triage_kanban_cmd.py, where write_board runs and the in-memory observe would live. It also leaves out the Backlog page module, the cloud `drive pass` call, new tests/fixtures/hc captures (a blocked omp question, working screens, a send to a working session), the tripwire update, and the doc pages R20 changes. herdr-control-sessions.md already owes an edit, since it says fr never sends to a running harness and that hc cannot show a draft.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The `alert` command's interface is not specified

check: consistency
target: spec
evidence: spec R15 and "Where it shows"; scope_config.py:88-100 (ScopeConfig, extra=forbid, publish: list[str]), :190-214 (publish_board: placeholders {board} {name} {scope_id}, no shell, PUBLISH_TIMEOUT, cwd)
scope: the spec introduces this command
R15 says "an argument list, no shell" but not what the command receives: placeholders, the message on stdin, or an environment variable. Its timeout and working directory are not given either. It is also unclear whether an `uncertain` delivery counts as a notice "the orchestrator did not get". Specify the interface, following publish_board's pattern, and how each delivery outcome triggers the command.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The cloud `drive pass` runs tick() against a host-only record that every wake starts without

check: consistency
target: spec
evidence: triage_drive_cmd.py:478-490 (drive pass restores state from the ref; the workspace may be fresh); state_ref.py:55 (REF_FILES is an explicit list without activity.json); spec R5, R17
scope: low impact, since cloud has no reasons and so no notices, but the spec says nothing about it
A cloud wake may start from a fresh workspace with no activity.json, so every age counted from fr's first look starts over each wake, against R5. Say that cloud ages restart each wake (and show them as such), or do not run tick() in the cloud pass.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · Overlap with batch-herdr-visible-workers on the 'Needs you' row of a waiting worker

check: consistency
target: spec
evidence: fr/features/2026-12/batch-herdr-visible-workers/spec.md R11 (a waiting worker with no pane gets a note in its "Needs you" row with `hc attach <address>`); this spec ("replaces the session-blocked row of the same session"; "This change neither needs nor repeats it"); no `hc attach` use or capture exists in this workspace
scope: unsure — this is a conflict between two batches in flight; tagged in so the merge order is decided on purpose
Both batches change the same row. Depending on which merges first, #2290's pane note disappears or the operator-wait row lacks it. Say that the operator-wait row carries #2290's visibility note when that lands. `hc attach` is a command no code or capture here verifies, so cite where it is measured.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-29T09:17:12+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · The watcher thread's stop, and who writes the record, are underspecified

check: consistency
target: spec
evidence: triage_drive_loop.py:640-660 (on KeyboardInterrupt/SIGTERM: release_lease, then raise), :604-614 (a restart runs _exec after drive.lock is released), :526-556 (_stop renders the board); _hc.py:45 (_run_hc has a 60 s timeout); spec "The watcher"
scope: the thread is new in this change
Say that the thread stops on every exit path (interrupt, refusal, a supervisor that is gone, restart), and before drive.lock is released, so no second driver ever shares the record. The stop needs a time limit, because a tick may sit in an `hc` call for up to 60 s. Say that the pass hands its tuple to the watcher in memory, and that the watcher is the only one who writes activity.json, saved atomically at 0600.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-29T09:17:12+00:00 -->
### spec-review-1 · review · independent spec review: 18 findings

findings: s1 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 s12 s13 s14 s15 s16 s17 s18
verified:
- packages/fr/src/fr/triage/batch_drive.py:403 — Summary (in_flight, idle, stalled, waiting_on_operator)
- packages/fr/src/fr/triage/batch_drive.py:1413 — summary_line(summary); its one driver caller is wave_driver_execute.py:362
- packages/fr/src/fr/triage/batch_drive.py:491 — idle_session
- packages/fr/src/fr/triage/wave_driver_execute.py:389 — _quiet_pass emits "quiet: N probes unchanged" and reuses pacer.state.summary
- packages/fr/src/fr/triage/wave_driver_execute.py:447 — _write_board, then ports.publish
- packages/fr/src/fr/triage/wave_driver_reads.py:661 — _idle (reads only candidates)
- packages/fr/src/fr/triage/wave_driver_reads.py:728 — _batch_sessions (red CI / owed hand-back only)
- packages/fr/src/fr/triage/views.py:483 — needs_you; :745 the session-blocked row; :416 Need(kind, ref, text, href); :433 NEED_LABELS
- packages/fr/src/fr/triage/kanban.py:326 — Card (status, closeout_status, wait, front)
- packages/fr/src/fr/triage/drive_log.py:28 — KINDS (pass, action, transient, refusal, restart, stop); appends under flock
- packages/fr/src/fr/triage/scope_config.py:88 — ScopeConfig.publish (argument list); :190 publish_board; :81 scope_id is s-<8 hex>
- packages/fr/src/fr/triage/state_ref.py:55 — REF_FILES is an explicit list (dwell.json in it, activity.json not)
- packages/fr/src/fr/triage/handback_rules.py:222,270 — conflict_item_id, archive_conflict_item_id
- packages/fr/src/fr/triage/batch_drive.py:632,655 — closeout_item_id, event_item_id; batch.py:114 batch_item_id
- packages/fr/src/fr/artifacts/atomic.py:41 — write_text_atomic(path, text, mode=)
- packages/fr/src/fr/commands/triage_drive_cmd.py:452 — drive pass; :953 drive status
- packages/fr/src/fr/commands/triage_drive_loop.py:286 — _loop; :230 _sigterm_interrupts (main thread only)
- packages/fr/src/fr/commands/triage_kanban_cmd.py:564 — write_board (dwell observed in memory unless it is the writer); :297 read_sessions
- packages/fr-dispatch/src/fr_dispatch/protocols.py:38 — Runner; :150 SessionStatus; :155 SessionInspector; :169 SessionNotes; :181 SessionActivity
- packages/fr-herdr/src/fr_herdr/hc_runner.py:343 — HerdrCoreRunner; :514 session_statuses; :518 session_notes returns "kind: msg"; :531 session_background
- packages/fr-herdr/src/fr_herdr/hc_runner.py:99 — find_terminal (by name, then by the fr_item label); :128 status_of (error maps to blocked)
- packages/fr-herdr/src/fr_herdr/hc_runner.py:58 — where_label "<space> / <tab>"
- packages/fr-herdr/src/fr_herdr/hc_session.py:510 — submit(--if idle|working; status_mismatch raises NothingSentError)
- packages/fr-herdr/src/fr_herdr/hc_session.py:489,496,192 — reported_harness, done_still, harness_in_foreground
- packages/fr-herdr/src/fr_herdr/hc_session.py:237,241 — read_text (plain text), opencode_input_empty
- packages/fr-herdr/src/fr_herdr/_hc.py:45 — _run_hc, the one subprocess seam
- tests/fixtures/hc/claude-blocked-trust.json — status.kind "permission", status.msg, top-level status_ms, parent, labels.where
- tests/fixtures/hc/omp-ready.json — status_ms, parent "t23"
- tests/unit/test_hc_runner.py:1304,1331 — `--if idle` for idle; no `--if done`
- tests/unit/test_triage_driver_layering.py — wave_driver*.py may not import fr_dispatch/fr.commands/typer; 1000-line cap
- tests/unit/test_tripwire_drive_pass_boundary.py:22-29 — SOURCES/CLOCKED
- spec R1-R20 against acceptance.yaml rows: every R is in at least one row
- spec "## Test Plan" heading is exact; Verification strategy candidate; no post-merge gate (q5)

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-29T09:17:12+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · a second activity model beside waits.Party, dwell and idle_session: check one can carry it

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Two orchestrator labels: the spec sends nothing, but decision q2 falls back to the driver's parent

R11 follows q2: with two or more labels the label does not decide, the driver's terminal or its parent is used, and fr reports the ambiguity.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A wait in a repo the pass could not read ends as 'no longer in flight', then comes back as a new wait

R4 and R6: a repo no pass could read keeps its batches and waits; ended waits are kept until a pass positively reads the batch as not in flight. The breakdown counts a batch without a record as unknown, so it adds up. R9 states the lost-record exception.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Sending to a done or working orchestrator: no `--if done` guard, and no rule for what counts as delivered

Measured in a separate hc core: a send to an idle, done and working omp answers `started: true`. The Design names the guard per status (`--if`, `done_still`) and maps each reply to delivered, undelivered or uncertain. New captures are part of the change.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: `input_empty` for Claude and for working screens has no captures, and hc's typing hold is unproven

Measured: omp's box in five states; `hc read` is plain text, so a Claude box with text is `unknown` and nothing is typed. The typing hold is cited from hc's manual, and the measured loss of a draft is recorded.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Writing the pages on a quiet pass makes forge reads, and an essential-only pass writes no pages

Stated: a wait that opened or ended makes the next quiet pass write the pages once, with a render's own reads; below the quota floor the pages wait (R8, Where it shows).

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The activity set duplicates `waits.Party`, the dwell ledger and `idle_session`, and reuses Summary's idle/stalled names

`idle_session` stays the one rule for owed work and defines `stalled`; `wait_of`, columns and dwell stay for the board's columns and the time per wave; on the card of a batch in flight the facts replace the dwell line's `waits for` part.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Before a PR exists, implementation and review cannot be told apart

The step is read from the run's cursor by the batch's branch, on the placement branch under quiet, so it is known before a PR exists. It is shown with the time it was read.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R17 promises no question text on the pages, but claude-cloud's note text stays on them

R17 is limited to herdr-core sessions, and the cloud carve-out says its row keeps the cloud's text. The classic herdr wording is corrected.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Headline order contradicts the rule for `unknown`, and some facts have no definition

A table defines every fact, its order and its age; unknown is last. A new wait's line is the line of its first notice.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R19's 'a page rendered by hand writes nothing' is not true today, and pages and status read outside hc are not covered

R19 reworded: no record written and nothing sent, and the record with its age where sessions cannot be read. `drive status` is specified without a driver and with a lease held elsewhere.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Falling back to the driver's parent picks the wrong terminal when the driver runs inside the orchestrator's own terminal

R11: when a coding agent runs in front in the driver's own terminal, that terminal is the orchestrator.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The scenario's controlled clock has no seam, and the watcher sits outside the driver's tripwires

The clock, the sleep and the runner loader are arguments of `SessionWatch`, used by the scenario through the candidate's Python. The tripwire covers the new module.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The scenarios skip the CI/queue transitions and conflicting signals the issues ask for

Both scenario lists extended: CI and queue transitions with a wait open, a wait that comes back unchanged, an unread repo, two labels. `status_ms` over a core restart is measured and part of the live walk.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: Design shape leaves out files the design changes

The shape names the missing modules, docs, tripwire and captures.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The `alert` command's interface is not specified

The alert command's words, working directory and time limit are specified; `uncertain` triggers it.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The cloud `drive pass` runs tick() against a host-only record that every wake starts without

The cloud pass keeps no record and gives no notices; its ages show as unknown.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: Overlap with batch-herdr-visible-workers on the 'Needs you' row of a waiting worker

The overlap is stated: whichever lands second keeps both facts in the row. `hc attach` is in `hc --help` and cited.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-29T09:17:12+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: The watcher thread's stop, and who writes the record, are underspecified

The watcher lives inside drive.lock, stops on every way out with a 65 s limit, and is the only writer of the record, replaced atomically.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-29T09:17:29+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  operator-wait-activity: none
  operator-wait-age: none
  operator-wait-docs: none
  operator-wait-live: none
  operator-wait-notices: none
  operator-wait-safe: none
  operator-wait-undelivered: none
row_kinds:
  operator-wait-activity: candidate
  operator-wait-age: candidate
  operator-wait-docs: none
  operator-wait-live: candidate
  operator-wait-notices: candidate
  operator-wait-safe: candidate
  operator-wait-undelivered: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-operator-wait-alerts--operator-waits-p2 created=2026-12-29T09:21:58+00:00 -->
### phase-split-2026-12-batch-operator-wait-alerts--operator-waits-p2 · decision · ask: super-fr#2292 is its own ask, the notices; phase 1 is super-fr#2291, the record they read

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-29T19:56:46+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the live walk runs before the merge, against the candidate build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
