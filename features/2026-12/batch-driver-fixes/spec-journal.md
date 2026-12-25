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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R8: ports.now_after(other) is passed a batch id, but now_after takes a Batch

check: codebase
target: spec
evidence: spec §"The clock port"; packages/fr/src/fr/triage/wave_driver_recovery.py:491 (`also: Sequence[str]`), :531-532 (`for other in also: write(other, PostMergeEvent(... datetime.now(UTC)))`); packages/fr/src/fr/triage/wave_driver_ports.py:477 (`now_after: Callable[[Batch], datetime]`); packages/fr/src/fr/commands/triage_batch_cmd.py:467-471 (`_now_after(batch)` reads `batch.events`), :453-456 (`event_writer.write` already moves an older event up to the batch's last time)
scope: the Design's fix does not type-check as written. Plan P1.T4.S2 repeats it.
`other` is a batch id string, so `self.ports.now_after(other)` fails on `batch.events`. The reason the spec gives, that the loader refuses events out of time order, is already handled: `event_writer` re-reads the batch and moves an older event up to its last event's time. Write `PostMergeEvent(kind="post_merge", at=self.ports.now())` and drop that sentence, or look the batch up in `judgements.batches` first. Fix the spec and P1.T4.S2 to match.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R8 says every time the driver writes comes from its clock port, but queue events still use the system clock

check: codebase
target: spec
evidence: R8 ("Every time the driver writes comes from its clock port"); packages/fr/src/fr/triage/queue_exec.py:1806 (`QueuePorts.now: Callable[[], datetime] = _utcnow`), :755-758 (`_utcnow` returns `datetime.now(UTC)`); packages/fr/src/fr/triage/wave_driver_queue.py:101-121 (`_queue_executor` builds `QueuePorts(...)` with no `now=`); brief super-fr#1801 ("Siblings bypass it too")
scope: R8 claims more than the Design does, and #1801 asks for the siblings too. I am unsure whether queue_exec counts as a driver module; tagged in.
Every queue event the executor records (queue_built, queue_land, train_open, train_end, ...) is stamped by `_utcnow`, because the driver never passes its clock. The tripwire reads only wave_driver*.py and operator_entries.py, so it will not catch this. Pass `now=self.ports.now` in `_queue_executor` and test it with the fixed clock, or narrow R8 to the three sites and say why the executor stays on the system clock.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R2: the fallback runner for a hand-made close-out is not the runner the archive-conflict session was started on

check: codebase
target: spec
evidence: R2; Design §Sessions ("falling back to `_session_runner` for `None`"); plan P1.T1.S2 (`_session_runner(batch, last_dispatch(batch))`); packages/fr/src/fr/triage/wave_driver_archive.py:146-147 (`name = event.runner if ... != "hand" else launch.runner`, with `launch = self._launch(...)`); packages/fr/src/fr/triage/wave_driver_reads.py:713-716 (`_launch` uses `adapter.runner_for(batch)`); packages/fr/src/fr/triage/wave_driver_recovery.py:325-326 (`_session_runner` returns `last.runner` when a dispatch exists)
scope: this change adds the probe. A session looked up on the wrong runner is never closed, which is the bug R1 fixes.
After a hand close-out, `_hand_back_archive` starts the fresh session on the adapter's runner (`launch.runner`). The planned fallback asks the last dispatch's runner, which differs when the driver's adapter is not the one that dispatched (cloud versus host). Use the starter's own rule: `_session_runner(batch, None)` (adapter.runner_for, else batch.launch.runner), or one helper that both the starter and `fresh_sessions` call. Have R2 say "the runner `_hand_back_archive` starts it on", and add a test where the dispatch runner and the adapter runner differ.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The spec has no `## Test Plan` while artifacts.test_plan is on

check: consistency
target: spec
evidence: spec headings: Requirements, Design, Design shape, Verification, Out of scope, Implementation Plans; settings artifacts.test_plan: on
scope: a required artifact of this spec is missing.
fr reads the Test Plan only from a heading that is exactly `## Test Plan`. The spec has none, and `## Verification` lists only the acceptance rows' strategies. Add a `## Test Plan` that names, for each of R1 to R15, the test that proves it. The plan's RED steps already hold most of these, so the two documents can be kept the same.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R13: which repos count as read (and so spend a queue change) is not defined

check: consistency
target: spec
evidence: R13; Design ("keeps the old mark of a repo that was carried, skipped or unread"; `_settled` "and the repo was not read"); plan P1.T6.S3 ("`_record_pass` says which repos were read"); packages/fr/src/fr/triage/wave_driver_snapshot.py:132-133 (unread = facts.skipped plus `unclone_reasons`), :165 (`release_held = facts.release_refusals()`), :279-280 (queue reads skip `{*unread, *carried, *release_held}`); packages/fr/src/fr/triage/wave_driver_queue.py:136-137 (`_settled`'s unread = skipped plus `_placement_memo` UNREAD); packages/fr/src/fr/triage/wave_driver_execute.py:271 (a `queue-held` queue runs no executor); packages/fr/src/fr/triage/pacing.py:164-165 (after_collect's failed = skipped plus rate-limited)
scope: R12 and R13 depend on this set, and the spec leaves it to the implementer.
There are three different "unread" sets in the code today. If the mark is spent on a collect read, a repo with no clone, a release refusal, an unreadable placement or a held queue spends the operator's change without acting on it, and it waits for the 15-minute full pass again. If the mark is spent only when the queue was planned, a repo this driver can never plan (no clone) is collected on every pass for ever. Define one set in the spec, used by both `record_summary` and `_settled`. A transient reason (skipped, rate-limited, placement unread, queue-held) keeps the change owed; a lasting reason (no clone) spends it. Add tests for both kinds.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Replay.retried is never cleared when the release program answers that nothing is owed, so a stuck release is later reported falsely

check: consistency
target: spec
evidence: Design §Waking ("`Replay.retried`, cleared by a release train, a slot built with a release, a block, a refusal or a cancel"; "the release program may answer that nothing is owed, which writes no event"); packages/fr/src/fr/triage/wave_queue.py:589-694 (replay); packages/fr/src/fr/triage/wave_driver_queue.py:81 (`RELEASE_TRIES = 10`), :141-149 (waiting, tries, stuck)
scope: this flag is new in this change, and the case below follows from its rule.
Take a plain `--retry`, then a PR train whose slots carry no release because nothing is owed. `retried` stays true. Each `queue_built` or `queue_land` the driver writes then makes the mark unspent again. If the repo goes unread for 10 passes in a row (a rate limit, an outage), `_settled` counts a release owed and names "the release of <repo>" as blocked, though nothing is owed. Clear `retried` on any later `train_open` or `queue_built`, since either shows the release program was consulted for the train. Add the case to the `replay(...).retried` test.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R14: under queue.trust_merge_ref, a train's result can land on the PR's head, which is not probed for operator entries

check: codebase
target: spec
evidence: R14 ("the first pass after a result lands the train or hands it back"); packages/fr/src/fr/triage/queue_exec.py:1709-1721 (`merge_ref_prover` proves a slot from PR CI when `trust_merge_ref`); packages/fr/src/fr/triage/model.py QueueTrustedEvent (a slot proven by `pull_request` runs of its PR); packages/fr/src/fr/triage/probe.py:62-79 (`_live_heads` probes batch PR heads and archive PRs only); packages/fr/src/fr/triage/wave_queue.py Combo.heads
scope: a gap in R14's promise. I am unsure how often trust_merge_ref proves a train slot; tagged in.
With trust on, a lone combination is proven by its PR's own CI, which reports on the PR head and not on the slot tip. Batch PR heads are already probed. An operator entry's (`queue add`) head is not, so a train that holds only an operator entry does not wake on its result. Plan P1.T6.S1 tests exactly that kind of train for the essential-only read. Have `train_tips` also return the members' heads (`Combo.heads`), deduped against `_live_heads`, or state in R14 that only slot-tip checks wake a pass.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R10: later set-aside copies are named `.pre-s1-2`, `.pre-s1-3`, ..., so they fall to 'no' and fail open

check: codebase
target: spec
evidence: Design §Which cached scopes count ("carries `.pre-s1` after the name, and counts as its scope"); packages/fr/src/fr/triage/state_home.py:543 (`_free(parent, f"{cache.name}{PRE_S1}")`), :564-570 (`_free` adds `-2`, `-3`, ...); :365 (state_home itself globs `{name}{PRE_S1}*`); plan P1.T5.S1 tests only `derio-net--widgets.pre-s1`
scope: the new `covers` rule would skip a covering scope, which is the fail-open R11 forbids.
A directory named `derio-net--widgets.pre-s1-2` with no readable facts.json does not match its name under rule 1, and rule 3 then answers no. Its state repo is never read. Strip `.pre-s1` and an optional `-<n>` before matching, as state_home's own glob does, and add that directory to the parametrised test.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R11's refusal text cannot reach the adopt-quiet inventory, which keeps its JSON shape and its own codes

check: consistency
target: spec
evidence: R10 (names the adopt-quiet inventory), R11 ("The refusal names each cached scope directory ..."); packages/fr/src/fr/commands/placement_cmd.py:197, :214 (`state_repos` is a list of strings), :215 (`busy(repo)` without a product, so no state-branch lines); scripts/fr-adopt-quiet.py:581, :614-617 (the script reads the remotes itself), :620-623 (fixed codes, "never the forge's or a reader's own words"); plan P1.T5.S2 ("the inventory's JSON keeping its shape")
scope: R11 as written applies to a surface the Design does not change.
In the inventory, the script reads an unreadable state repo itself, so no move_blockers message is ever shown there. Say in R11 that the named directory and the retire remedy are in `fr placement move` and `convert` (`busy` with a product clone), and that the inventory refuses as before. Otherwise widen the inventory's answer and change the script too, which the plan's files do not include.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The Design shape and Design text leave out changes the plan makes

check: consistency
target: spec
evidence: Design shape (wave_driver_execute.py annotated only "the clock port"; wave_driver_ports.py absent); packages/fr/src/fr/triage/wave_driver_ports.py:370-374 (`_settled` and `_record_pass` protocol stubs); packages/fr/src/fr/triage/wave_driver_execute.py:346-350 (calls `_settled(plan, facts, judgements, left)` and `_record_pass(paced, summary, releasing)`); plan P1.T4.S2 ("triage_batch_cmd's `_now_after` reads the module's `_now()`"), not in the Design
scope: the picture does not match the change.
R13 needs `_settled` to see the plan's marks and the read set, and `_record_pass` to pass the read repos to `record_summary`. That changes the call in wave_driver_execute.py and the stubs in wave_driver_ports.py, and the shape shows neither. The `_now_after` change to one clock appears only in the plan. Add both files to the shape with their real reason, and add the `_now_after` change to §The clock port, or drop it from the plan.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · plan: task 2 has no REFACTOR step and gives no reason

check: plan
target: plan
evidence: 01.yaml task 2 (P1.T2.S1 RED, P1.T2.S2 GREEN, then task 3)
scope: the TDD shape fr-goal-light requires for its one agentic phase.
Every other code task ends in a REFACTOR step or a conditional one. Task 2 ends at GREEN with no reason given. Add "No refactor: a one-line rule change" or a REFACTOR step.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · plan: steps name a test helper that does not exist and a docs page they do not identify

check: plan
target: plan
evidence: P1.T4.S1(a) (`_drive("--once", "--yes")` in tests/unit/test_triage_default_checkout.py, which has only `_build` at :37 and patches `_default_toplevel`; `_drive` lives in tests/unit/test_triage_batch_drive_cmd.py:749); P1.T7.S1 ("the page on `fr placement move`", unnamed); _prose.md ("Other batches of this wave own ... the placement texts")
scope: the executor would guess, and possibly edit a page another batch owns.
Name the helper to use: move the step to test_triage_batch_drive_cmd.py's `_drive`, or have the step add a CLI helper. Name the placement page (for example docs/explainers/fr-wave-driver.md:419 or docs/reference/cli.md:272) and confirm it is outside the "placement texts" another batch owns, or stamp it instead of editing it.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · plan: no test that the driver's own queue writes settle back to a quiet pass

check: plan
target: plan
evidence: Design ("a queue event costs one more read of its repo"); R15; P1.T6.S2 (tests quiet after "no release is owed", and today's probes with no train or change)
scope: R15's cost claim rests on driver writes converging, and no planned test pins that.
Every acting queue pass writes events (queue_built, queue_trusted, queue_land, train_end). Their marks are stored as they stood before the writes, so the next pass reads the repo again. Add a fake-drive test: after a pass that lands a train, the next pass reads the repo once, and the one after it is quiet with today's probes. A writer that records an event on every read would then fail CI instead of reading the repo on every pass.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-25T06:45:49+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · plan: tier `standard` is thin for R12 to R15

check: plan
target: plan
evidence: 01.yaml `tier: standard`, `estimate_lines: 900`; packages/fr/src/fr/bindings/choose.py:20 (`PHASE_TIERS = ("mechanical", "standard", "hard")`)
scope: I am unsure; under "Opus only" the binding may resolve to the same model, so this may change nothing.
One phase makes eight fixes, and R12 to R15 change pacing state shared by the host loop, the cloud pass and the board, where s5, s6 and s13 show the easy mistakes. Bind the phase to `hard`, or say in _prose.md why `standard` is enough.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-25T06:45:49+00:00 -->
### spec-review · review · independent spec review: 14 findings

verified:
- packages/fr/src/fr/triage/handback_rules.py:112 — takes_message (idle, done)
- packages/fr/src/fr/triage/handback_rules.py:212-219 — fresh_conflicts(since_dispatch=False) counts over the whole batch
- packages/fr/src/fr/triage/handback_rules.py:222, :270 — conflict_item_id, archive_conflict_item_id
- packages/fr/src/fr/triage/wave_driver_recovery.py:417 — a fresh conflict is numbered over the whole batch plus 1, on the dispatch's runner
- packages/fr/src/fr/triage/wave_driver_archive.py:174-177 — a fresh archive conflict is numbered over the whole batch plus 1
- packages/fr/src/fr/triage/wave_driver_reads.py:505-541 — _sessions probes the batch and close-out only, per runner, keeping only live sessions
- packages/fr/src/fr/triage/wave_driver_reads.py:673-704 — _close_sessions reports busy and failed closes
- packages/fr/src/fr/triage/wave_driver_snapshot.py:298-308 — finished batches are passed to _sessions
- packages/fr/src/fr/triage/batch_drive.py:1338-1361 — step 5 items, filtered by snap.sessions
- packages/fr/src/fr/commands/triage_kanban_cmd.py:149-171 — probe_item payload (group)
- packages/fr/src/fr/triage/drift.py:243 — plan_drift compares with "idle"
- packages/fr/src/fr/triage/batch.py:958-970 — _PATH, _URL, cited_paths(text) strips URLs only
- packages/fr/src/fr/triage/batch.py:994 and packages/fr/src/fr/triage/wave_overlap.py:59-61 — the only cited_paths callers
- packages/fr/src/fr/triage/model.py:959 — Facts.repos
- packages/fr/src/fr/triage/wave_overlap.py:161 — overlap_brief_lines
- packages/fr/src/fr/commands/triage_batch_cmd.py:2437-2453, 2327-2330 — the toplevel is resolved twice (quiet_toplevel, then default_clone)
- packages/fr/src/fr/triage/checkouts.py:64-108, 121-127 — default_clone sets checkouts only on a matching origin; quiet_toplevel
- packages/fr/src/fr/commands/triage_batch_cmd.py:1897-1932 — loop_command, _names_repo
- packages/fr/src/fr/triage/wave_driver.py:77, 99 — single_pass and checkout_paths attributes
- packages/fr/src/fr/triage/wave_driver_recovery.py:532, wave_driver_archive.py:116, wave_driver_execute.py:984 — the three datetime.now sites
- tests/unit/test_tripwire_drive_pass_boundary.py:22-26, 69-82 — SOURCES lacks operator_entries.py; _is_ports_fail matches ports and self.ports only
- packages/fr/src/fr/triage/operator_entries.py:64, 154, 245, 325, 348 — top-level functions taking `driver`
- packages/fr/src/fr/triage/model.py:164, 246-260 — SCOPE_NAME_LIMIT 80, Scope.name and how a long group name is cut
- packages/fr/src/fr/triage/state_home.py:73 — PRE_S1
- packages/fr/src/fr/triage/move_blockers.py:50-53 — cache_dirs ignores its repo
- packages/fr/src/fr/triage/move_blockers.py:183-213, 262-282 — cached_state_repos, _state_repos, busy
- packages/fr/src/fr/commands/placement_cmd.py:76-85, 197-215 — _triage_busy and _inventory call cache_dirs and cached_state_repos
- scripts/fr-adopt-quiet.py:581, 614 — reads answer["state_repos"]
- packages/fr/src/fr/triage/probe.py:96-109 — releasing_repos (release_train, or asked and not blocked)
- packages/fr/src/fr/triage/probe.py:148-159, 213-234, 237-305 — probe_set, pass_kind, PassPlan, plan_pass reading closing, deadline and releasing
- packages/fr/src/fr/triage/pacing.py:154-188 — after_collect clears the summary; record_summary
- packages/fr/src/fr/commands/triage_cmd.py:880-907 — plan_paced_pass, shared with the board
- packages/fr/src/fr/commands/triage_kanban_cmd.py:752-759 — the board plans board=True and calls after_collect
- packages/fr/src/fr/commands/triage_drive_cmd.py:521-522 — the cloud pass paces through make_pacer and before_pass
- packages/fr/src/fr/triage/wave_driver_execute.py:126-127, 346-350, 362-376 — the quiet pass returns early; _settled and _record_pass are skipped when a pass fails
- packages/fr/src/fr/triage/wave_queue.py:507-518, 566-694 — latest_record, Replay fields (train, release_train, blocked, asked, refused)
- packages/fr/src/fr/triage/wave_driver_queue.py:81, 124-169 — RELEASE_TRIES, _settled, _record_pass
- packages/fr/src/fr/triage/model.py:1694-1897, 2182-2183 — queue events, QueueRequest, Judgements.queue_requests
- packages/fr/src/fr/commands/triage_queue_cmd.py:153, 352, 382, 436-448 — queue add, remove, retry, release --retry/--version/--cancel
- tests/unit/ — every test module the plan names exists
- docs/explainers/fr-wave-driver.md, docs/explainers/fr-triage.md, docs/herdr-control-sessions.md — exist
- spec-journal decisions d1 (verify none, gate developer), d2 (R4, R5), d3 (R12) — honoured
- acceptance.yaml — all six rows link spec R ids and are in the phase's acceptance list

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-25T06:45:49+00:00 lens=errors step=spec-plan-review -->
### lens-errors-1 · lens · The move's refusals and the pacing's owed changes must fail closed on every unreadable source

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R8: ports.now_after(other) is passed a batch id, but now_after takes a Batch

The Design now stamps with ports.now() and says that event_writer clamps.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R8 says every time the driver writes comes from its clock port, but queue events still use the system clock

R8 covers the queue's events; _queue_executor passes the port.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R2: the fallback runner for a hand-made close-out is not the runner the archive-conflict session was started on

R2 and the Design use the starter's rule, _launch.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-25T06:45:49+00:00 state=refuted resolves=s4 -->
### s4-resolved · finding [refuted] · resolves s4: The spec has no `## Test Plan` while artifacts.test_plan is on

A Test Plan holds only the post-merge steps no pre-merge strategy can exercise (fr-goal §1). This change has none; the per-requirement tests are in the plan. The spec now says so.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R13: which repos count as read (and so spend a queue change) is not defined

R13 and the Design define one unread set for both users, and say what spends a change.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Replay.retried is never cleared when the release program answers that nothing is owed, so a stuck release is later reported falsely

A train opened or a slot built after the retry clears it.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R14: under queue.trust_merge_ref, a train's result can land on the PR's head, which is not probed for operator entries

R14 and the Design probe the members' heads too.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R10: later set-aside copies are named `.pre-s1-2`, `.pre-s1-3`, ..., so they fall to 'no' and fail open

The Design covers .pre-s1-<n>.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R11's refusal text cannot reach the adopt-quiet inventory, which keeps its JSON shape and its own codes

R11 is limited to move and convert; the inventory refuses as before.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The Design shape and Design text leave out changes the plan makes

The Design shape names wave_driver_ports.py and the changed calls; the clock section names _now_after.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-25T06:45:49+00:00 state=refuted resolves=s11 -->
### s11-resolved · finding [refuted] · resolves s11: plan: task 2 has no REFACTOR step and gives no reason

The refactor reason belongs to the phase's step record, whose resolve enforces it; at plan time it would be a guess (fr-plan, Refactor step shape).

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-25T06:45:49+00:00 state=refuted resolves=s12 -->
### s12-resolved · finding [refuted] · resolves s12: plan: steps name a test helper that does not exist and a docs page they do not identify

test_triage_default_checkout.py imports _drive at line 21 and uses it at 64, 74, 95 and 125. The placement page is now named in the spec's Out of scope: one section of docs/explainers/fr-triage.md.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-25T06:45:49+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: plan: no test that the driver's own queue writes settle back to a quiet pass

The Design states that the pass after a writing pass reads once and the next is quiet, and that a test pins both.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-25T06:45:49+00:00 state=refuted resolves=s14 -->
### s14-resolved · finding [refuted] · resolves s14: plan: tier `standard` is thin for R12 to R15

All three tiers are bound to one model here, and the spec settles the pacing design, so no judgement is left open.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-25T06:46:45+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  drift-rehomes-done-sessions: none
  finished-batch-closes-conflict-sessions: none
  issue-citations-are-not-paths: none
  queue-change-wakes-the-driver: none
  train-result-wakes-the-driver: none
  unrelated-scope-never-blocks-a-move: none
row_kinds:
  drift-rehomes-done-sessions: none
  finished-batch-closes-conflict-sessions: none
  issue-citations-are-not-paths: none
  queue-change-wakes-the-driver: none
  train-result-wakes-the-driver: none
  unrelated-scope-never-blocks-a-move: none
run_gate: developer
run_kind: candidate
```
