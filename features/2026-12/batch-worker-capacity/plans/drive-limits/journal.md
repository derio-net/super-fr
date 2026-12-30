<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-worker-capacity--drive-limits

<!-- fr:journal kind=decision scope=plan id=wc-limits-module created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-limits-module · decision · drive_limits imports activity.Seen only under TYPE_CHECKING (phase 1)

activity -> dwell -> kanban -> drive_limits is a cycle at import; the rules duck-type a `Seen` (status, reason, background) and treat a str as why a read failed.

<!-- fr:journal kind=decision scope=plan id=wc-cap-refused created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-cap-refused · decision · `_cap_refused` now names the kind a refused start reads as (warn or held) (phase 1)

A worker limit filled within the pass reports `held` with the plan's words; an outstanding count that disagrees with the plan stays the old `planned, but the executor counts ...` warning, now naming `--max-inflight`.

<!-- fr:journal kind=discovery scope=plan id=wc-idle-probe-double-read created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-idle-probe-double-read · discovery · a pass now reads each runner twice: the worker limit's read and the idle probe (phase 1)

tests/unit/test_triage_batch_drive_idle.py isolates the worker read (`triage_batch_cmd.observe` patched) to keep testing the idle probe alone; a runner that cannot be loaded is warned once with the worker read's consequence, which comes first. Folding the idle probe onto the same read is left as it is.

<!-- fr:journal kind=discovery scope=plan id=wc-generic-held-phrase created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-generic-held-phrase · discovery · a card held by anything but a limit now reads `held`, not `held by the in-flight cap` (phase 1)

The old phrase named the cap for every `held` action (a claim, a quota hold, a runner refusal); a limit's hold now names its limit (`held_phrase`).

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-30T14:28:36+00:00 phase=1 lens=tests step=implement-phase -->
### lens-tests-1 · lens · the executor's substitution and slot count are new seams; check the scenario and unit cases cover each (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · `_drift` now runs before the actions, so a red or conflict hand-back in the same pass goes to the session being re-homed, and a refused message is retried to the archived session forever (phase 1)

**p1-r1 · P1 · in scope: moving `_drift` before the actions sends a hand-back to a session that is being replaced.**
- **Where:** `wave_driver_execute.py:340`.
- **Input:** a claude-cloud batch that is idle, was started on another fr major, and has a red PR.
- **What happens:** I ran `drive pass` on that input. The outbox was `[rehome s-b3, message s-b3, status]`, and the pass said `handed-back (pending) to its session`. The re-home request archives `s-b3` first, so the message then goes to the archived session.
- **Why it does not recover:** when the agent answers `refused`, `Mailbox._apply` queues the message again with the same old session id. My mailbox probe showed `message:2`, `:3`, `:4`, all to `s-old`, without end. The `red_handback` event says `delivered: session`, so that head is never handed back again.
- **On origin/main:** `_drift` ran last, so the message came first and the queue drained. The same probe in that order leaves an empty outbox.
- **Also affected:** the conflict-probe and queue hand-backs go through the same message path (by reading, not probed).
- **Fix:** do not hand work to a batch re-homed in this pass, or re-target a refused message to the item's current session.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · One failed runner load is cached for the process, so its idle workers count as unknown and hold worker slots until the driver restarts (phase 1)

**p1-r2 · P2 · in scope: one failed runner load makes its workers hold slots until the driver restarts.**
- **Where:** `wave_driver_slots.py:104`, through `_try_runner`, which caches the name in `_unloadable` for the life of the process.
- **What happens:** I made the first load fail and later ones succeed. The second and third `_read_workers` still returned `state unknown: runner 'fake' could not be loaded`, although `driver.runner("fake")` worked in between.
- **Why it matters:** that cache used to cost only session closing and the idle probe. Now idle workers fill `--max-workers` for good, against R4 ("counts again from the next read"). The session watch already retries failed loads on later passes.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A batch in flight whose repo is cut from a truncated repo list is skipped by `_read_workers`, so its working worker frees a slot (phase 1)

**p1-r3 · P2 · in scope: a batch in flight whose repo is missing from a truncated repo list frees its worker slot.**
- **Where:** `wave_driver_slots.py:74` (`if repo is None: continue`).
- **Input:** facts with a `repos` truncation warning and the batch's repo cut from the list. The batch's worker is working.
- **What happens:** the batch's stage is still `dispatched`, but `_read_workers` returned `{}`. An unreadable state became a free slot, which the module says it never allows, so a batch of another repo can start over the limit.
- **Fix:** count such a batch as `state unknown` while it is in flight.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · With a runner down, substitution tries every proposed batch each pass (30 attempts and 123 forge calls at --max-inflight 1) (phase 1)

**p1-r4 · P2 · in scope: when a runner is down, every pass tries every proposed batch.**
- **Where:** `wave_driver_slots.py:181-195` (`_substitute`).
- **What happens:** with 30 proposed batches, `--max-inflight 1` and a runner whose `dispatch` raises, one pass made 30 dispatch attempts and 123 forge calls.
- **On origin/main:** a failing `dispatch` was tried only for planned starts (one here), and a `preflight` refusal ended the driver.
- **Why it matters:** each attempt does the per-issue forge reads and posts then withdraws claims. On herdr it can also open a terminal. This repeats on every pass that is not quiet.
- **Fix:** stop substituting onto a runner once it has refused for a cause that is not specific to the batch, or cap the substitutes per pass.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · When drive-limits.json cannot be replaced, the stale held list wakes every pass, so no pass is quiet again (phase 1)

**p1-r5 · P2 · in scope: if `drive-limits.json` cannot be replaced, no pass is quiet again.**
- **Where:** `wave_driver_slots.py:258-298`.
- **What happens:** `_wake_repos` trusts the old record's `held` list and never checks that the batch is still proposed. With a readable old record and `save_record` raising ENOSPC, 8 passes made 8 collects and 0 were quiet. The control with working writes made 2 collects and 6 quiet passes. The held batch had already started in the first pass.
- **Fix:** wake only for a held batch that is still `proposed`, or remember the last holds in memory.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · A runner that cannot be loaded at dispatch still ends the driver with exit 2, against R10's single exception (phase 1)

**p1-r6 · P2 · in scope: a runner that cannot be loaded at dispatch still ends the driver.**
- **Where:** `batch_dispatch.py:829`.
- **What happens:** with p1 and p2 proposed and `load_runner` refusing, `--once --yes --single-pass` exits 2 with `error: runner 'fake' is not installed`, and p2 is never tried.
- **Why it matters:** R10 says a runner that fails to start a batch does not end the driver, and allows one exception, the unrecorded live session. A batch on another, working runner is blocked too.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · The record keeps named batch ids as typed, so upper-case names make the pages count no outstanding batch and disagree with the driver (phase 1)

**p1-r7 · P3 · in scope: batch ids typed in upper case make the pages count nothing as outstanding.**
- **Where:** `wave_driver_slots.py:264` writes `self.named` as typed; `views.py:288` compares it with lower-case ids.
- **What happens:** the driver accepts `D1 P1`. The record then holds `('D1', 'P1')`. The driver held p1 at `--max-inflight 1`, while the page plan built from that record had `outstanding {}` and `dispatch p1`. That breaks R11.
- **Fix:** record the resolved batch ids.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · `batch merge` ends each pass with outstanding and worker counts against default limits it does not have, from workers it did not read (phase 1)

**p1-r8 · P3 · in scope: `batch merge` prints counts against limits it does not have.**
- **Where:** `wave_driver_execute.py:410`.
- **What happens:** every `batch merge` pass now ends with, for example, `outstanding 1 of 4, workers 1 of 4`. It read no worker, so that figure is every batch in flight in the scope, and 4 is only the default. The code beside it says `batch merge` has no limits of its own, and it writes no record for that reason.
- **Test gap:** the new merge test checks only that `worker limit` is absent, so it misses this.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · `_substitute` re-parses judgements.yaml for every held batch after a start that did not happen (31 loads for 30 held) (phase 1)

**p1-r9 · P3 · in scope: `judgements.yaml` is parsed again for every held batch.**
- **Where:** `wave_driver_slots.py:189`.
- **What happens:** when a planned start does not happen and the limit is still full, each held action reloads and validates the whole file. I counted 31 loads for 30 held batches. The cost is held batches times file size, although nothing changes between holds.
- **Fix:** reuse the loaded judgements until a start or a hand-back writes.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · No test fails when re-home slots, the ledger times, the limits in driver_brief, --max-workers in loop_command or the pages' use of the record break; the spec's owed re-home and lost-claim tests are missing (phase 1)

**p1-r10 · P2 · in scope: required behaviours have no test that fails when they break.** I applied these five mutants together and ran the related test files. All 865 tests passed, and the counters showed the re-home, brief, loop-command and page mutants were reached:
- `_drift` returns no re-homed batches and the driver forgets them.
- `_rehome_times` returns nothing, so the ledger is ignored.
- `driver_brief` drops both limits.
- `loop_command` drops `--max-workers`.
- `write_board` and `write_backlog` ignore the record.

The spec's "Tests beside the plan's" explicitly owes the re-home cases: same pass, next pass from the ledger, and from memory. `test_a_rehome_takes_a_slot_before_any_start` passes the set in by hand, so it never runs `_drift`. I also found no test for the owed case of a substituted batch whose claim is lost.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · The explainer's quiet-pass and exit-code text omits the new wake and exit 1, and AGENTS.md, wave_queue.py and the cloud runner still name the removed cap (phase 1)

**p1-r11 · P3 · in scope: some docs and comments still describe the old behaviour.**
- `docs/explainers/fr-wave-driver.md:430` lists what wakes a pass and says "A pass that finds none of this is quiet". It omits the freed worker slot, which only a later section mentions.
- `docs/explainers/fr-wave-driver.md:981-983` gives exit 1 only for a failed forge write. A runner that refuses or fails to start now exits 1 too.
- `AGENTS.md:508` and `wave_queue.py:324` still name the deleted `cap_occupants`.
- `fr_claude_cloud/runner.py:74` still says "in-flight cap". Step P1.T4.S3 was to remove these.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · Two starts in a row that fail for a batch's own cause (a harness or model the runner does not take) stop the runner for the pass, so on every pass the later batches on it are never tried, against R10 (phase 1)

**p1-r12 · P2 · in scope: two batches that can never start block every later batch on their runner.**
- **Where:** `S:181-190`, `S:267` and `S:281`. `_down` counts every `RunnerDispatchError`, including causes that belong to one batch.
- **Input:** two batches early in the order with a harness the runner does not take. `can_dispatch` checks `payload["harness"]` (`fr_claude_cloud/runner.py:83`, `fr_herdr/runner.py:441`), and `resolve_launch` does not validate it. A model that herdr's `validate_model` refuses does the same.
- **What happens:** both fail on every pass. `_down` is reset each pass and the order does not change, so the third and later batches on that runner are never tried.
- **Why it matters:** before this fix they were started. R10 says the slot goes to the next batch in the same pass, and the spec review raised this same starvation.
- **Docs:** the explainer (`:623-625`) does not mention the rule either.
- **Fix:** count only causes that belong to the runner (a failed load, a `preflight` refusal), or cap the attempts per pass and rotate which batches are tried.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · The hand-back is postponed only for the pass that asked for the re-home; while a claude-cloud re-home is still pending on a later pass, it goes to the old session and is recorded as delivered (phase 1)

**p1-r13 · P2 · in scope: the postponed hand-back can still go to the old session one pass later.**
- **Where:** `R:448` looks only at this pass's re-homes, and `_slots_begin` replaces that set on every pass.
- **Input:** a claude-cloud re-home that is still pending on the next pass. This is a normal state: the agent must wait for the session's next idle, and a result with no session means "asked again next pass" (`mailbox.py`, `_apply`).
- **What happens:** `Mailbox.status` (`mailbox.py:311`) ignores a pending re-home and still reports the old session. If that reads idle, `runner.message` sends the hand-back to the old session id and `red_handback` is recorded as delivered. The outbox again holds the re-home before the message, as in p1-r1.
- **Why it matters:** on origin/main the hand-back in the re-home's own pass was queued before the re-home. The fix now moves it into this window.
- **Fix:** treat a batch as being re-homed while its runner holds a pending `rehome` request.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=out -->
### p1-r14 · finding [open] (reviewer: out of scope) · `Mailbox._apply` queues a refused message again to the same recorded session id, so a message to an archived session is retried without end (also on origin/main) (phase 1)

**p1-r14 · out of scope: a refused message is queued again to the same session without end.** `mailbox.py:444-447` re-queues with `request["session"]`, not the item's current session. This change does not touch that code. It makes p1-r13 worse, because a hand-back sent to an archived session never recovers.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · `drive_snapshot` (views.py) does not pass the record's `failed` starts to the planner, so the Batches page and Next up show a batch whose start failed as the next start while the driver starts another one (phase 1)

**p1-r15 · P2 · in scope: the Batches page and Next up do not use the new start order.**
- **Where:** `views.py:274-290` builds the pages' snapshot from the same `drive-limits.json` record. It passes on the limits, workers and selection, but not `failed`. Only `wave_driver_snapshot.py:377` sets `failed_starts`.
- **Input:** one free slot, `p1` and `p2` recorded as failed, and `p3` never tried.
- **What happens:** the driver plans `p3`. Next up (`views.py:846`) and the board's cards (`kanban.py:528`) show `p1` as the next start and `p3` as held by the limit.
- **Why it matters:** `next_up` promises "the driver's order", and the spec has the pages plan from this record. Before this change the two orders agreed.
- **Fix:** pass `failed_starts=dict(limits.failed) if limits is not None else {}` in `drive_snapshot`.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-30T15:56:46+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · The explainer still says an idle worker holds no slot, but a worker whose re-home is pending now holds one and takes no hand-back; the page does not name that state, against R13 (phase 1)

**p1-r16 · P3 · in scope: the explainer's rule for the worker limit is no longer true.**
- **Where:** `docs/explainers/fr-wave-driver.md`, "Why are there two limits?", says a worker that is idle or done with nothing in the background holds no slot. The session-watch section above it says the same.
- **What happens:** `S:109-118` now counts an idle worker for as long as its re-home is pending, with the words `being re-homed`. The page does not mention that state, or that hand-backs wait for it.
- **Why it matters:** R13 asks this page to say what counts. The change edited the page for p1-r12 only.
- **Fix:** add the pending re-home to the list of what counts as active, and say that a hand-back waits for it.

<!-- fr:journal kind=decision scope=plan id=wc-runner-down created=2026-12-30T15:56:46+00:00 phase=1 -->
### wc-runner-down · decision · Two starts in a row that did not happen stop a runner for the pass, and failed starts rotate to the back (phase 1)

A runner that is down would otherwise be tried for every proposed batch (30 attempts, 123 forge calls). One refused start still gives its slot to the next batch (R10); a batch whose start failed goes behind those that have not failed, oldest failure first, so two that can never start do not block the rest.

<!-- fr:journal kind=review scope=plan id=phase-1-review created=2026-12-30T15:56:46+00:00 phase=1 -->
### phase-1-review · review · Independent review of phase 1: 16 findings, 15 in scope and fixed, 1 out of scope (phase 1)

PhaseReview traced R1 to R13, probed the pass, the record and the quiet wake, ran the focused tests and the scenario, and raised p1-r1 to p1-r11. Three fix checks by fresh agents (FixCheckOne, FixCheckTwo, FixCheckThree) confirmed each fix and raised p1-r12 to p1-r16; the last raised nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: `_drift` now runs before the actions, so a red or conflict hand-back in the same pass goes to the session being re-homed, and a refused message is retried to the archived session forever (phase 1)

Fixed in 9989a868f2; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: One failed runner load is cached for the process, so its idle workers count as unknown and hold worker slots until the driver restarts (phase 1)

Fixed in 44be87f900, 19ccc767a9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A batch in flight whose repo is cut from a truncated repo list is skipped by `_read_workers`, so its working worker frees a slot (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: With a runner down, substitution tries every proposed batch each pass (30 attempts and 123 forge calls at --max-inflight 1) (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: When drive-limits.json cannot be replaced, the stale held list wakes every pass, so no pass is quiet again (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: A runner that cannot be loaded at dispatch still ends the driver with exit 2, against R10's single exception (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: The record keeps named batch ids as typed, so upper-case names make the pages count no outstanding batch and disagree with the driver (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: `batch merge` ends each pass with outstanding and worker counts against default limits it does not have, from workers it did not read (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: `_substitute` re-parses judgements.yaml for every held batch after a start that did not happen (31 loads for 30 held) (phase 1)

Fixed in 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: No test fails when re-home slots, the ledger times, the limits in driver_brief, --max-workers in loop_command or the pages' use of the record break; the spec's owed re-home and lost-claim tests are missing (phase 1)

Fixed in da17877387, 44be87f900; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: The explainer's quiet-pass and exit-code text omits the new wake and exit 1, and AGENTS.md, wave_queue.py and the cloud runner still name the removed cap (phase 1)

Fixed in 63fd1dcdaf, 4101065d87; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: Two starts in a row that fail for a batch's own cause (a harness or model the runner does not take) stop the runner for the pass, so on every pass the later batches on it are never tried, against R10 (phase 1)

Fixed in 0e464e9d99; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: The hand-back is postponed only for the pass that asked for the re-home; while a claude-cloud re-home is still pending on a later pass, it goes to the old session and is recorded as delivered (phase 1)

Fixed in 4a7608ca4f; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=open resolves=p1-r14 out_of_scope=true -->
### p1-r14-resolved · finding [out-of-scope] · resolves p1-r14: `Mailbox._apply` queues a refused message again to the same recorded session id, so a message to an archived session is retried without end (also on origin/main) (phase 1)

On origin/main too: Mailbox._apply re-queues a refused message with the session id it was first sent to. This change does not touch that code, and no longer sends a hand-back to a session that is being re-homed.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: `drive_snapshot` (views.py) does not pass the record's `failed` starts to the planner, so the Batches page and Next up show a batch whose start failed as the next start while the driver starts another one (phase 1)

Fixed in 74e85afa13; confirmed by fix check round 3.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-30T15:56:46+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: The explainer still says an idle worker holds no slot, but a worker whose re-home is pending now holds one and takes no hand-back; the page does not name that state, against R13 (phase 1)

Fixed in 74e85afa13; confirmed by fix check round 3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The change fragment is in `.changes/`, but this quiet repo's gate reads only the feature's root on `fr`, so check-change-fragment.py fails

r1 · P1 · in: the change fragment is in the place this repo no longer reads.**
- **Where:** `.changes/feat-batch-worker-capacity.yaml:1-2`.
- **Problem:** this repo is quiet, so `scripts/check-change-fragment.py:413` reads the fragment only from the feature's root on `fr`. The feature directory there has no `change.yaml`.
- **Evidence:** `check-change-fragment.py ebbf5e5f…` prints `ERROR: user-observable changes need a change fragment in the feature's root on fr`.
- **Fix:** run `fr change add --bump minor --summary "…" --branch feat/batch-worker-capacity` and drop the `.changes/` file.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · The stamps for fr-dispatch.md and dispatch-lifecycle.md say only a comment changed, but the change adds the RehomeTracker protocol, which neither page documents

r2 · P2 · in: two review stamps are false, and the pages they cover are now incomplete.**
- **Where:** `.docs-reviews/feat-batch-worker-capacity.yaml:6-7` says of `fr-dispatch.md` and `dispatch-lifecycle.md` that "only a comment in the cloud runner changed".
- **Problem:** the change adds the public optional protocol `RehomeTracker` (`fr_dispatch/protocols.py:272`) and implements it in `fr_claude_cloud/runner.py:129`.
- **Why it matters:** both pages describe the optional runner protocols (`docs/reference/dispatch-lifecycle.md:237-268`, `docs/explainers/fr-dispatch.md:306-319`) and neither names this one. A runner author who implements re-homing asynchronously cannot learn that the driver needs `rehome_pending`.
- **Fix:** document it in the reference page at least, and correct the stamps.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md:466 says a gated PR's session holds no slot, but an active one holds a worker slot; only the outstanding limit spares it

r3 · P2 · in: the page says a gated pull request's session holds no slot.**
- **Where:** `docs/explainers/fr-wave-driver.md:466`, "its session holds no slot".
- **Problem:** the waiting list now spares only the outstanding limit (`drive_limits.py:89-107`). `active_workers` takes no waiting list.
- **Input:** a gated pull request on the waiting list whose session still works. The probe gave workers `{'g': 'working'}` and outstanding `{}`.
- **Also:** it contradicts line 617 of the same page, which says "no outstanding slot".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md:426-429 says a freed worker slot wakes a pass without reading a repo, but the held batches' repos are read

r4 · P2 · in: the wake after a freed worker slot is described as reading no repo.**
- **Where:** `docs/explainers/fr-wave-driver.md:426-429`: "plans again and may dispatch, without reading a repo for it. So does … a worker slot that freed".
- **Problem:** the held batches' repos join `always` (`pacing.py:150`, fed by `wave_driver_slots.py:_wake_repos`), and `probe.plan_pass` (`probe.py:338-342`) reads them.
- **Evidence:** the probe with one woken repo gave `kind='partial', only={'o/a'}`.
- **Fix:** move this case to the list of repos that are read.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-wave-driver.md:813 says the next pass starts a held batch when a worker goes idle, but the pass stays quiet while either limit is still full

r5 · P3 · in: "the next pass starts a held batch" is too strong.**
- **Where:** `docs/explainers/fr-wave-driver.md:813-814`, and "while a limit held a batch" at `:428-429`.
- **Problem:** `_wake_repos` returns nothing while the recorded outstanding count is full, or while the workers read now still fill the limit.
- **Input:** `--max-inflight 1`, one delivered batch waiting for approval, one held batch. The worker goes idle, the pass stays quiet and nothing starts.
- **Fix:** say "when both limits then have room".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-wave-driver.md:799 says a landed batch counts after 24 hours only while its worker works, but a blocked or waiting worker counts too

r6 · P3 · in: the 24-hour rule leaves out blocked workers.**
- **Where:** `docs/explainers/fr-wave-driver.md:799-800`: "after that only while its worker still works".
- **Problem:** `active_workers` also keeps blocked and waiting workers (`_ORDER`, `drive_limits.py`).
- **Input:** a batch that landed 48 hours ago, whose session waits on a question and was in the last reading. The probe returned `waits for your answer`, so it still holds a slot. The page tells the operator it does not.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · fr-wave-driver.md:771 and the fr-triage skill say an idle worker holds no slot and omit background work and the 5-minute case (the skill also the pending re-home)

r7 · P3 · in: two texts say an idle worker holds no slot, with too few exceptions.**
- **Where:** `docs/explainers/fr-wave-driver.md:771-773` allows only the re-home exception. `plugins/super-fr/skills/fr-triage/SKILL.md:102` says flatly "an idle or done worker holds none".
- **Problem:** an idle worker also holds a slot with background work (`_session_words`) and for 5 minutes after a start or hand-back (`recent`). The skill also omits the pending re-home (`REHOMING`, `wave_driver_slots.py:_read_workers`) and that hand-backs wait for it.
- **Input:** a session idle with a background test run counts as `working`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · The `drive status` section of fr-wave-driver.md omits the limits it now prints, and what it prints for them when another host drives

r8 · P3 · in: the `drive status` section leaves out the limits.**
- **Where:** `docs/explainers/fr-wave-driver.md:709-717` lists what the command shows, and what it shows while another host drives.
- **Problem:** the command now prints both limits, both counts, who is in each and what is held. With another host's lease it prints `limits: read on the host that drives (…)` (`triage_drive_cmd.py:_limits_lines`).
- **Also:** line 811 says without condition that `drive status` shows the limits from the record, which is untrue in that second case.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · fr-wave-driver.md never says that a live session with no recorded dispatch still ends the driver with exit 2, against its general claim about failed starts

r9 · P3 · in: the page does not name the one refused start that still ends the driver.**
- **Where:** `docs/explainers/fr-wave-driver.md:624-625` and `:987-990`.
- **Problem:** the page says a batch that fails to start is reported and the next one may start. When the runner already holds the batch's session and no dispatch is recorded, `batch_dispatch.py:951-952` still refuses, and the driver stops with exit 2. Spec R10 names this exception and the skill states it, but the explainer never does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · The covers lists of fr-wave-driver.md and host-capacity.md omit drive_limits.py and triage_drive_cmd.py, so a change to the limits does not flag the pages that explain them

r10 · P3 · in: the page that explains the limits does not cover their code.**
- **Where:** the `covers:` list of `docs/explainers/fr-wave-driver.md:11-29`.
- **Problem:** it names neither `packages/fr/src/fr/triage/drive_limits.py` (every counting rule, the quoted hold line, the record) nor `commands/triage_drive_cmd.py` (the cloud default of 3, the `drive status` output). `docs/host-capacity.md:7-10` also describes both limits and covers neither file.
- **Input:** change `RECENT` from 5 to 10 minutes. `fr docs check` then asks only for `fr-triage.md`, which does not state the number.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · The fr-triage skill says each pass prints both counts and leaves drive-limits.json, but a quiet pass does neither and a run without --yes writes no record

r11 · P3 · in: the skill says each pass leaves `drive-limits.json`.**
- **Where:** `plugins/super-fr/skills/fr-triage/SKILL.md:102`: "each pass ends with both counts and leaves `drive-limits.json`".
- **Problem:** a quiet pass does neither (`wave_driver_execute.py:_quiet_pass`), and a run without `--yes` writes no record (`_record_limits` is under `if self.yes`). The explainer limits the counts to passes that are not quiet, but at `:810` it also omits `--yes` for the record.
- **Input:** run `drive` without `--yes`, then `drive status`. It shows the previous record, or says no driver has run.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-30T18:30:25+00:00 state=open review_scope=out -->
### l-docs-accuracy-r12 · finding [open] (reviewer: out of scope) · AGENTS.md:1166 gives `.changes/<branch-slug>.yaml` as the fragment's path, but under quiet the gate reads only the copy on `fr`

r12 · out: `AGENTS.md` gives the `repo` placement's fragment path as the rule.**
- **Where:** `AGENTS.md:1166-1180`: "The fragment is one file, `.changes/<branch-slug>.yaml`", with quiet "also" finding one on `fr`.
- **Problem:** in this quiet repo the gate reads only the `fr` copy (`check-change-fragment.py:413-414`), and `fr change add` is never named. This text is older than the change, and following it leads to r1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A runner that raises in can_dispatch, preflight or existing_dispatches aborts the whole pass: no "not started" line, later batches untried, no record written, and ten such passes stop the loop, against R10

l-errors-r1 · P2 · in scope: a runner that raises before `dispatch` still aborts the whole pass.**
- **Where:** `triage/batch_dispatch.py:945-951`. Only a returned refusal or an exception from `runner.dispatch` becomes `RunnerDispatchError`. An exception from `can_dispatch`, `preflight` or `existing_dispatches` escapes `_start` (`wave_driver_slots.py:318`).
- **Real trigger:** herdr's `preflight` checks only PATH and environment variables. `existing_dispatches` then runs `herdr tab list`, which raises `HerdrError` when the server does not answer. herdr-core's `find_terminal` can raise `HcError` in the same place.
- **Probe:** p1 was on a runner whose `existing_dispatches` raises, and p2 on a healthy runner. `--once --yes --single-pass` exited 1 after posting both claims. It printed no `dispatch p1: not started` line, never tried p2, and wrote no `drive-limits.json`.
- **In a loop (read from the code, not run):** each pass ends as a transient failure, and the tenth in a row stops the driver (`MAX_FAILED_PASSES`). R10 says such a runner uses no slot, does not end the driver, and gives the slot to the next batch.
- **Also lost:** `_record_limits` (`wave_driver_execute.py:403`) runs only when a pass completes. In a second probe p1 was refused and p2 then raised. p1's failed start was not recorded, so the rotation from p1-r12 forgets it.
- **Fix:** turn an exception from these three calls into `RunnerDispatchError` in a driver pass. Keep the exit 2 for a session that is confirmed live but not recorded.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · Past 24 hours one failed read drops a still-working worker from the record for good, so its slot stays free after reads recover, while the warning says it keeps its slot

l-errors-r2 · P2 · in scope: after 24 hours, one failed read frees a working worker's slot for good, while the warning says the slot is kept.**
- **Where:** `triage/drive_limits.py:157`, `:231` and `:323`, with the warning text at `wave_driver_slots.py:35`.
- **Input:** a batch cancelled two days ago whose worker still works and is in the last record. I read it four times: working, `hc timed out`, working, working.
- **What happens:** the results were `{'d1': 'working'}, {}, {}, {}`. The failed read drops the batch from the record. `candidates` then never looks at it again, although the runner says `working` again.
- **What the operator sees:** `could not be read (hc timed out); its workers are not read, so each keeps its slot`. That is false here.
- **Spec:** R5 lets an unread worker past 24 hours not count. R4 says a worker that resumes counts again from the next read, and that never happens.
- **Fix:** keep the batch in the "previously working" set until a good read says it is idle, done or absent. Make the warning true for this case.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · An unusable or unwritten drive-limits.json silently loses the previously working workers, the failed-start order and the wake; _read_workers also ignores the in-memory _kept_limits

l-errors-r3 · P2 · in scope: when `drive-limits.json` is unusable or was never written, the driver frees slots and says nothing.**
- **Where:** `triage/wave_driver_slots.py:73`, `:138` and `:380`. All three discard the note that `load_record` returns.
- **Unreadable record:** with a good record, a long-landed worker that still works gave `{'d1': 'working'}`. With the file truncated to `{`, the same read gave `{}`, and nothing was printed. The failed-start order and the wake of a held batch are lost silently in the same way.
- **Unwritable record:** `_failed_starts` and `_wake_repos` use the in-memory `_kept_limits`, but `_read_workers` reads only the disk. With `d1` working in `_kept_limits` and no file, it returned `{}`. So after a failed write the driver forgets a worker it just counted.
- **Fix:** read the record through one helper that prefers `_kept_limits`, and report an unusable file once with what is lost.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · An unreadable rehomes.yaml becomes an empty ledger, so a worker re-homed under 5 minutes ago frees its slot, and the warning does not say so

l-errors-r4 · P3 · in scope: an unreadable `rehomes.yaml` frees the slot of a worker that was just re-homed.**
- **Where:** `triage/wave_driver_slots.py:178-180`. The error becomes an empty ledger.
- **Input:** a restarted driver, a re-home recorded at the current time, and a runner that reads idle.
- **What happens:** with a good ledger the result was `{'d1': 'just started'}`. With the file set to `rehomes: [` it was `{}`, so a new batch can start over the worker limit. This breaks the module's own rule that an unreadable state is never a free slot.
- **Message:** `re-homes not read: …` does not say that a slot may have been freed or what to do.
- **Fix:** while the ledger cannot be read, count in-flight batches on runners that can re-home as `state unknown`. At least name the consequence in the warning.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · With an unusable record the pages and drive status also say "no driver has run on this host", which is false, and a test pins that text

l-errors-r5 · P3 · in scope: an unusable record is reported as "no driver has run on this host".**
- **Where:** `triage/drive_limits.py:359` and `:378`, and `_limits_lines` in `commands/triage_drive_cmd.py`.
- **Input:** a `drive-limits.json` that contains `{`.
- **What happens:** the page notes were `…drive-limits.json: not usable…` followed by `limits: no driver has run on this host, so the pages use the defaults`. The second line is false and contradicts the first. `drive status` builds the same pair of lines.
- **Test:** `test_without_a_record_the_page_note_says_so_and_names_the_defaults` pins this wrong text for the unreadable case.
- **Fix:** when there is a note, say only that the defaults are used because the record cannot be read.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · On classic herdr the driver never reads session_background, so an idle worker with background work holds no worker slot, against R3

l-errors-r6 · P2 · in scope, outside the lens: on classic herdr, an idle worker with background work holds no slot.**
- **Where:** `observe` in `commands/triage_batch_cmd.py`, through `triage_kanban_cmd._observe:301-304`. For a runner without `observe_sessions` it reads only `session_statuses`.
- **Why it matters:** `fr_herdr/runner.py` has no `observe_sessions`. It reports background work through `session_background`, which the pages do read (`triage_kanban_cmd.py`, about line 473) and the driver does not.
- **Probe:** d1's worker was idle and `session_background` named it. At `--max-workers 1` the plan was `dispatch p1`. R3 counts such a worker as active.
- **Fix:** for a runner with `session_background` and no `observe_sessions`, read it in `observe`. Treat a failed background read as unknown, not idle.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No driver test covers how `_read_workers` gathers landing times, the previous record, uncarried runners and a batch's second session; breaking all four passes, and a working conflict session then frees its slot

l-tests-r1 · P2 · The worker reading is tested only with hand-made input.** `wave_driver_slots.py:72-91` gathers landing times, the previous record, runners this driver does not carry, and each batch's sessions. `test_triage_drive_limits.py` builds its `Reading` by hand, so it skips that step. All four of these passed:
- **Only the first session read** (`session_items(...)[:1]`). Input: a batch whose own session is idle while its fresh conflict session has worked for over 5 minutes. Its slot becomes free, which is over-admission.
- **`landed = {}`.** Input: dispatched two days ago, merged an hour ago, worker still working. It no longer counts (R5).
- **`previous = frozenset()`.** Input: landed three days ago and still working. It no longer counts (R5).
- **Sessions on a runner this driver does not carry are dropped.** Input: a `claude-cloud` batch in flight under the host driver. It holds no slot (R3).

The spec's list of owed tests names the landed and other-runner cases. Fix: add `_read_workers` tests for these four, next to the p1-r3 test.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No test checks that the supervised, printed and self-re-homed commands pass on `--max-workers`; dropping it at all three call sites passes

l-tests-r2 · P2 · Nothing checks that commands pass `--max-workers` on.** R1 says supervised, printed and re-homed commands carry both limits. The tests call `loop_command` and `driver_brief` directly, so these passed:
- `max_workers=None` at `triage_drive_loop.py:586`, the supervised child;
- `max_workers=None` at `triage_batch_cmd.py:2475`, the printed command;
- `limits=(4, None)` at `triage_drive_cmd.py:612`, the re-homed cloud driver.

With the first, `--supervise --yes --max-inflight 5 --max-workers 2` silently runs with 5 workers. Fix: assert the option in these three tests:
- `test_supervise_runs_the_same_arguments_less_supervise_and_takes_no_lock`;
- a single-pass notice test;
- `test_a_new_major_rehomes_the_driver_itself_and_its_lease_carries_over`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The stop-asking-a-runner rule is tested only with one runner that always fails; removing the reset after a success, or sharing one count across runners, passes

l-tests-r3 · P2 · The rule that stops asking a runner is tested with one runner that always fails.** The rule is at `wave_driver_slots.py:220` and `:323`. Two broken versions passed:
- **No reset after a successful start.** With failure, success, failure, the runner is wrongly stopped and later batches are not tried.
- **One count shared by all runners.** Two failures on runner A also stop runner B.

Both break R10, where the slot goes to the next batch. Fix: add a fail/succeed/fail case and a two-runner case.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The Backlog and Batches page test checks only the limits note; pages that plan with the defaults, and `drive status` without the unreadable-record note, pass

l-tests-r4 · P2 · The page test checks the note, not the plan.** `test_triage_render.py:273-292` looks for `--max-inflight 5, --max-workers 2`, which `page_notes` prints by itself. These passed:
- `limits` not given to the Backlog (`triage_cmd.py:1521`), the board (`triage_kanban_cmd.py:739`) or Next up (`render.py:1041`);
- the record's selection ignored (`views.py:289`);
- the unreadable-record note dropped from `drive status` (`triage_drive_cmd.py:1006`).

The pages could then show the driver's limits while planning cards with the defaults (R11). Fix: give that test a proposed batch held by a recorded worker, and assert its card and its Next up reason on the written pages.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The owed test of published sessions after a substituted start is missing, and `activity.json` marks the substitute `counted: false` until the next planned pass

l-tests-r5 · P3 · The owed check on published sessions after a substitution is missing, and the published flag is wrong for one pass.** With `d1` live, `p1` refused and `p2` started in its place, `activity.json` holds `{'d1': True, 'p2': False}` for `counted`. The cause is that `publish_pass` (`wave_driver_execute.py:386`) uses `plan.in_flight`, which lacks the substitute. The next pass corrected it, and I found no wrong output from it. Fix: publish with the same set as the summary breakdown, and assert it in the refused-start test.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r13 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md:242 and herdr-control-sessions.md:509-517 still say a failed background read costs one note and happens only when the Batches page is drawn; it now makes every session of that runner unknown, and the driver reads it too, so that page's stamp is false

l-docs-accuracy-r13 (P3):** two pages describe the old background read.
  - `docs/reference/dispatch-lifecycle.md:242-243` and `docs/herdr-control-sessions.md:516-517` say a failed read costs one note and no background reading. It now makes every session of that runner unread, so the page shows them as unknown.
  - The herdr page also says the screens are read "when the Batches page is drawn". The driver's passes and its session watch now read them too.
  - That page's stamp in `.docs-reviews/` says the change alters nothing it says, which is false.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · A working worker whose read fails just before the 24-hour mark is neither in previous() nor in still_watched, so it is never read again and its slot stays free, while the warning says it is read again

l-errors-r7 (P3):** a read failure that spans the 24-hour mark still loses a working worker.
  - Example: a batch landed 23h58m ago, its worker works, and the read fails. The record holds `state unknown`, which `previous()` skips (`drive_limits.py:356`). `still_watched` skips it too, because it is under 24 hours old (`:258`).
  - After 24 hours the batch is no longer a candidate, so its slot stays free after reads recover. The warning says it is read again.
  - Fix: also watch a batch under 24 hours that was seen working and is now unread.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A failed session_background read replaces every status with an error, working and blocked ones too, so on classic herdr a blocked worker shows unknown and its new wait is neither recorded nor announced

l-errors-r8 (P2):** a failed background read throws away good statuses.
  - `triage_kanban_cmd.py:308-310` replaces every status with an error string, including `working` and `blocked`, which need no background read.
  - On classic herdr, if `agent list` fails while `tab list` works, a blocked worker shows as unknown. The session watch then leaves it out (`session_watch.py:563`), so a new wait is neither recorded nor announced. Before this fix the status was kept.
  - Fix: mark only `idle` and `done` sessions unread.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · fr-herdr's session_background silently skips a pane it cannot read, so the driver counts that worker as idle and frees its slot, against the rule that an unread state is never a free slot

l-errors-r9 (P3):** one unreadable pane still frees a slot.
  - `packages/fr-herdr/src/fr_herdr/runner.py:252-259` silently skips a pane it cannot read, so `_observe` reports that worker as idle with no background work. The driver now uses this for its limit, against the rule that an unread state is never a free slot.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · No test checks that the pages plan with the record's named batches; ignoring limits.named at views.py:289 still passes

l-tests-r6 (P3):** no test checks that the pages use the record's named batches.
  - `views.py:289` reads `limits.named`. LensTests listed ignoring it as a surviving mutation under l-tests-r4, and the new page test sets no `named`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · No driver test checks that the uncleared batches are saved as watched in drive-limits.json; the only test builds the Record by hand, so dropping it from _record_limits passes

l-tests-r7 (P3):** no driver test covers saving `watched`.
  - `test_triage_drive_limits.py:264` builds the `Record` by hand. Dropping `watched=` at `wave_driver_slots.py:400`, or the assignment at `:119`, would bring l-errors-r2 back with no test aimed at it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r14 · finding [open] (reviewer: in scope) · fr-dispatch.md:307-310 and the SessionActivity docstring (protocols.py:249) still say the Batches page uses SessionActivity to show background work; the fix removed its only production caller, so implementing it alone has no effect

l-docs-accuracy-r14 (P3):** `docs/explainers/fr-dispatch.md:307-310` still says the Batches page uses `SessionActivity` to show `waits for background`.
  - The fix removed the only production call to `session_background`, so a runner that implements only `SessionActivity` now has no effect on that page.
  - This contradicts `dispatch-lifecycle.md:242-243`. The docstring at `packages/fr-dispatch/src/fr_dispatch/protocols.py:249` makes the same old claim.
  - **Fix:** correct both texts, or remove the unused protocol and its two methods.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · fr-herdr's _list_agents turns an empty or malformed agent list answer into no agents, so observe_sessions reports every idle worker as idle with no pane read and its slot is freed; _list_tabs refuses the same answer

l-errors-r10 (P3):** an `agent list` answer that holds no list still frees slots.
  - `_run_herdr` returns `{}` for empty output (`_herdr.py:69`), and `_list_agents` turns that into no agents (`runner.py:653-656`).
  - `observe_sessions` then reports every idle worker as idle with no background work, although no pane was read.
  - `_list_tabs` refuses the same kind of answer (`runner.py:649`).
  - **Fix:** make `_list_agents` refuse it too.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · The classic runner's new causes insert herdr's raw stderr or stdout, multi-line and unfiltered, into driver lines, pages and drive-limits.json, against the SessionObserver rule that a cause never holds what a session shows; the removed code put it on one line

l-errors-r11 (P3):** the new causes carry herdr's raw error text.
  - `runner.py:258` and `:755` insert `{exc}`, which holds the whole stderr, or stdout when stderr is empty (`_herdr.py:63`).
  - The `SessionObserver` contract says a cause never holds what a session shows (`protocols.py:201`, `dispatch-lifecycle.md:254-255`). The hc runner meets it through `_hc.cause`.
  - The text is also no longer put on one line. The removed code used `one_line(exc)`, and the old test's two-line error was dropped. A multi-line error now breaks the driver's lines and goes into `drive-limits.json`.
  - **Fix:** give a short cause of fr's own, as `_hc.cause` does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r15 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md:242-243 says an unread pane's cause gives the herdr command's exit status, but _cause (runner.py:759-766) gives herdr's error code when there is one, and no exit status for a timeout, a missing herdr or an unreadable answer

l-docs-accuracy-r15 (P3):** `docs/reference/dispatch-lifecycle.md:242-243` says the cause is "which herdr command failed and its exit status".
  - `_cause` gives the exit status only when herdr printed no JSON error code (`runner.py:759-766`).
  - herdr's captured refusals do carry a code, for example `tests/fixtures/herdr/server-not-running.json`. A reader then sees `herdr error server_not_running` and no exit status.
  - A timeout, a missing `herdr` or an unreadable answer also gives no exit status.
  - **Fix:** say "and why, in short: herdr's error code, its exit status, or that it did not answer".

<!-- fr:journal kind=finding scope=plan id=l-errors-r12 created=2026-12-30T18:30:25+00:00 state=open review_scope=in -->
### l-errors-r12 · finding [open] (reviewer: in scope) · restart.py:518-519 says _listed copies the runner's _list_agents guards, which this change made untrue: _listed still reads an agent list answer with no list as no agents, so a restart's name note says "pane not listed" and hides the cause

l-errors-r12 (P3):** the docstring at `packages/fr-herdr/src/fr_herdr/restart.py:518-519` says `_listed` copies the guards of the runner's `_list_agents`. This change made that untrue.
  - `_listed` still reads an answer with no list as no agents (`:521-522`). `_restore_name` then reports `pane <id> not listed` (`:503`, `:509`), which hides the real cause.
  - The behaviour is older than this change and affects only a note about a lost name. The mismatch with `_list_agents` is new.
  - **Fix:** make `_listed` refuse such an answer too. `_restore_name` already catches the exception and reports it.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-30T18:30:25+00:00 -->
### lens-review-1 · review · Lens review (docs-accuracy, errors, tests): 34 findings, 33 in scope and fixed, 1 out of scope

LensDocs, LensErrors and LensTests reviewed the whole diff, with probes and 23 mutants in scratch copies. Four fix checks by fresh agents confirmed every fix; the fourth round was the operator's choice and raised nothing.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The change fragment is in `.changes/`, but this quiet repo's gate reads only the feature's root on `fr`, so check-change-fragment.py fails

Fixed in 4e38e72fa5; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: The stamps for fr-dispatch.md and dispatch-lifecycle.md say only a comment changed, but the change adds the RehomeTracker protocol, which neither page documents

Fixed in dbdaab1971; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-wave-driver.md:466 says a gated PR's session holds no slot, but an active one holds a worker slot; only the outstanding limit spares it

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md:426-429 says a freed worker slot wakes a pass without reading a repo, but the held batches' repos are read

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-wave-driver.md:813 says the next pass starts a held batch when a worker goes idle, but the pass stays quiet while either limit is still full

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-wave-driver.md:799 says a landed batch counts after 24 hours only while its worker works, but a blocked or waiting worker counts too

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: fr-wave-driver.md:771 and the fr-triage skill say an idle worker holds no slot and omit background work and the 5-minute case (the skill also the pending re-home)

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: The `drive status` section of fr-wave-driver.md omits the limits it now prints, and what it prints for them when another host drives

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: fr-wave-driver.md never says that a live session with no recorded dispatch still ends the driver with exit 2, against its general claim about failed starts

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: The covers lists of fr-wave-driver.md and host-capacity.md omit drive_limits.py and triage_drive_cmd.py, so a change to the limits does not flag the pages that explain them

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: The fr-triage skill says each pass prints both counts and leaves drive-limits.json, but a quiet pass does neither and a run without --yes writes no record

Fixed in 898f65e898; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-30T18:30:25+00:00 state=open resolves=l-docs-accuracy-r12 out_of_scope=true -->
### l-docs-accuracy-r12-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r12: AGENTS.md:1166 gives `.changes/<branch-slug>.yaml` as the fragment's path, but under quiet the gate reads only the copy on `fr`

AGENTS.md's text on the fragment's path is older than this change, which only followed it once. The fragment itself is where the gate reads it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A runner that raises in can_dispatch, preflight or existing_dispatches aborts the whole pass: no "not started" line, later batches untried, no record written, and ten such passes stop the loop, against R10

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: Past 24 hours one failed read drops a still-working worker from the record for good, so its slot stays free after reads recover, while the warning says it keeps its slot

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: An unusable or unwritten drive-limits.json silently loses the previously working workers, the failed-start order and the wake; _read_workers also ignores the in-memory _kept_limits

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: An unreadable rehomes.yaml becomes an empty ledger, so a worker re-homed under 5 minutes ago frees its slot, and the warning does not say so

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: With an unusable record the pages and drive status also say "no driver has run on this host", which is false, and a test pins that text

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: On classic herdr the driver never reads session_background, so an idle worker with background work holds no worker slot, against R3

Fixed in 577d7341ba; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No driver test covers how `_read_workers` gathers landing times, the previous record, uncarried runners and a batch's second session; breaking all four passes, and a working conflict session then frees its slot

Fixed in 9896fc81d9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No test checks that the supervised, printed and self-re-homed commands pass on `--max-workers`; dropping it at all three call sites passes

Fixed in 9896fc81d9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The stop-asking-a-runner rule is tested only with one runner that always fails; removing the reset after a success, or sharing one count across runners, passes

Fixed in 9896fc81d9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The Backlog and Batches page test checks only the limits note; pages that plan with the defaults, and `drive status` without the unreadable-record note, pass

Fixed in 9896fc81d9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The owed test of published sessions after a substituted start is missing, and `activity.json` marks the substitute `counted: false` until the next planned pass

Fixed in 9896fc81d9; confirmed by fix check round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r13 -->
### l-docs-accuracy-r13-resolved · finding [fixed] · resolves l-docs-accuracy-r13: dispatch-lifecycle.md:242 and herdr-control-sessions.md:509-517 still say a failed background read costs one note and happens only when the Batches page is drawn; it now makes every session of that runner unknown, and the driver reads it too, so that page's stamp is false

Fixed in 1f55ad85d2; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: A working worker whose read fails just before the 24-hour mark is neither in previous() nor in still_watched, so it is never read again and its slot stays free, while the warning says it is read again

Fixed in 058d4847b8; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A failed session_background read replaces every status with an error, working and blocked ones too, so on classic herdr a blocked worker shows unknown and its new wait is neither recorded nor announced

Fixed in 2e0b544278; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: fr-herdr's session_background silently skips a pane it cannot read, so the driver counts that worker as idle and frees its slot, against the rule that an unread state is never a free slot

Fixed in 2e0b544278; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: No test checks that the pages plan with the record's named batches; ignoring limits.named at views.py:289 still passes

Fixed in a7a42d05c5; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: No driver test checks that the uncleared batches are saved as watched in drive-limits.json; the only test builds the Record by hand, so dropping it from _record_limits passes

Fixed in 2e0b544278; confirmed by fix check round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r14 -->
### l-docs-accuracy-r14-resolved · finding [fixed] · resolves l-docs-accuracy-r14: fr-dispatch.md:307-310 and the SessionActivity docstring (protocols.py:249) still say the Batches page uses SessionActivity to show background work; the fix removed its only production caller, so implementing it alone has no effect

Fixed in fec1dc8ee8, e4ce3876fe; confirmed by fix check round 3.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: fr-herdr's _list_agents turns an empty or malformed agent list answer into no agents, so observe_sessions reports every idle worker as idle with no pane read and its slot is freed; _list_tabs refuses the same answer

Fixed in fec1dc8ee8; confirmed by fix check round 3.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: The classic runner's new causes insert herdr's raw stderr or stdout, multi-line and unfiltered, into driver lines, pages and drive-limits.json, against the SessionObserver rule that a cause never holds what a session shows; the removed code put it on one line

Fixed in fec1dc8ee8; confirmed by fix check round 3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-docs-accuracy-r15 -->
### l-docs-accuracy-r15-resolved · finding [fixed] · resolves l-docs-accuracy-r15: dispatch-lifecycle.md:242-243 says an unread pane's cause gives the herdr command's exit status, but _cause (runner.py:759-766) gives herdr's error code when there is one, and no exit status for a timeout, a missing herdr or an unreadable answer

Fixed in c3e7736162; confirmed by fix check round 4.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12-resolved created=2026-12-30T18:30:25+00:00 state=fixed resolves=l-errors-r12 -->
### l-errors-r12-resolved · finding [fixed] · resolves l-errors-r12: restart.py:518-519 says _listed copies the runner's _list_agents guards, which this change made untrue: _listed still reads an agent list answer with no list as no agents, so a restart's name note says "pane not listed" and hides the cause

Fixed in c3e7736162; confirmed by fix check round 4.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved-2 created=2026-12-30T19:29:57+00:00 phase=1 state=open resolves=p1-r14 tracked_by=https://github.com/derio-net/super-fr/issues/2364 -->
### p1-r14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2364] · resolves p1-r14: `Mailbox._apply` queues a refused message again to the same recorded session id, so a message to an archived session is retried without end (also on origin/main) (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2364.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved-2 created=2026-12-30T19:29:57+00:00 state=open resolves=l-docs-accuracy-r12 tracked_by=https://github.com/derio-net/super-fr/issues/2365 -->
### l-docs-accuracy-r12-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2365] · resolves l-docs-accuracy-r12: AGENTS.md:1166 gives `.changes/<branch-slug>.yaml` as the fragment's path, but under quiet the gate reads only the copy on `fr`

Filed at deliver as https://github.com/derio-net/super-fr/issues/2365.
