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
