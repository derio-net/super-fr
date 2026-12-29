<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-operator-wait-alerts--operator-waits

<!-- fr:journal kind=decision scope=plan id=p1-activity-not-fr-dispatch created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-activity-not-fr-dispatch · decision · activity.py keeps its own Seen; the soft point converts SessionObservation (phase 1)

`fr` may import `fr_dispatch` only at its soft points (test_import_direction), so
`fr.triage.activity.Seen` mirrors `SessionObservation` and the conversion (`seen_of`,
`session_reader`, `read_sessions`' `observed`) lives in `triage_kanban_cmd`. The watcher and
the pages read a runner through an `activity.Reader` callable.

<!-- fr:journal kind=decision scope=plan id=p1-reopen-needs-a-runner-time created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-reopen-needs-a-runner-time · decision · Only a wait with a runner time can come back as the same wait (phase 1)

R6 keeps the age of a wait that ended wrongly and comes back as the same question. Without
a runner time the identity is item, handle and reason "for as long as the block lasts", so a
block seen again after a positive end is a new wait: fr cannot tell it from a new question.

<!-- fr:journal kind=decision scope=plan id=p1-unknown-status-is-no-read created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-unknown-status-is-no-read · decision · A status read as `unknown` is treated as a failed read (phase 1)

It changes no fact and ends no wait (R6); the session keeps its last good observation and
shows `last seen <time>`. A blocked status with no reason is a positive read and ends a wait
as `blocked, reason unknown`.

<!-- fr:journal kind=decision scope=plan id=p1-gone-only-batch-and-closeout created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-gone-only-batch-and-closeout · decision · `session gone` is said of the batch's and the close-out's session only (phase 1)

A fresh conflict or archive-conflict session that finished is no news; their waits and
their other facts are still read.

<!-- fr:journal kind=decision scope=plan id=p1-readers-load-in-the-pass-thread created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-readers-load-in-the-pass-thread · decision · The watcher's runner readers are loaded in the pass's thread (phase 1)

`try_load` swaps the error console to capture a refusal, which is not safe from a second
thread, so `SessionWatch` resolves each runner's reader when it starts (from the record) and
on each `publish`; the thread only calls readers. Readers ask no preflight, like the driver's
own status reads, and a runner that cannot report status is read as "cannot say" (unknown
facts), never a warning.

<!-- fr:journal kind=decision scope=plan id=p1-plan-mode-reads-sessions created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-plan-mode-reads-sessions · decision · Plan mode and `--once` look at the sessions once, at the end of the pass (phase 1)

R19: a run without `--yes` shows the current state where it can read it, and saves nothing
(`SessionWatch(write=False)`). The summary line carries the breakdown in every mode, so the
four drive tests that pinned the bare counts now pin `in flight N (<breakdown>)`. The idle
probe tests (test_triage_batch_drive_idle) pin the idle probe's reads alone and stub the
watch's runner out.

<!-- fr:journal kind=decision scope=plan id=p1-board-probes-fresh-sessions created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-board-probes-fresh-sessions · decision · The board probes every session of a batch through `session_items` (phase 1)

T3.S3: `_probes` and the watcher share `session_watch.session_items`, so the board now also
reads a batch's fresh conflict and archive-conflict sessions (their waits reach Needs you
now); the batch's and close-out's ids are unchanged.

<!-- fr:journal kind=decision scope=plan id=p1-breakdown-wording created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-breakdown-wording · decision · Breakdown groups follow the table order, the waits last with the longest (phase 1)

`1 working, 3 wait for your answer, longest 17h 2m`, as the spec's example; a counted batch
the record lacks is `unknown`, and with no session read for 5 minutes every batch is
(`N unknown: no session read for 7m`). The groups are cut to `Summary.in_flight`, waits
first, so they always add up.

<!-- fr:journal kind=discovery scope=plan id=p1-backlog-asks-observers created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-backlog-asks-observers · discovery · The Backlog page now asks a runner that observes, not only one that gives notes (phase 1)

`read_sessions(notes_only=True)` skipped every runner without `SessionNotes`; a
`SessionObserver` is asked too, since its open waits are Needs you now rows.

<!-- fr:journal kind=discovery scope=plan id=p1-question-capture created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-question-capture · discovery · Captured: omp's open ask form in a disposable hc core (phase 1)

`tests/fixtures/hc/omp-blocked-question.json` (hc 0.1.23, omp 19.8): `status.state:
blocked`, `status.kind: question`, `status.msg` the question's text, `status_ms` the time
the form opened and unchanged while it stays open. Taken in a core of its own (HC_SESSION
and scratch XDG_* in a script), stopped afterwards; the operator's core was not touched.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-owed-phase-2 created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-docs-owed-phase-2 · discovery · Docs for the facts and `drive status`' new lines are owed by phase 2 (phase 1)

Phase 1 changes paths that docs pages cover (triage pages, the driver); per the plan the
pages (R20) are written in phase 2, which must edit or stamp them for `fr docs check`.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A batch dispatched in a carried repo is never published, so its question goes unseen until the repo is read (phase 1)

**p1-r1: a batch dispatched in a carried repo is never watched** (`W:463`, `W:187`), `in`: R3/R4
- **Wrong:** `publish_pass` treats carried repos as unread, and `project` drops all their batches. A partial pass still dispatches in carried repos, so the publish after the dispatch contains nothing.
- **Scenario (reproduced):** the pass printed `dispatch b2`, and b2's session asked a question at once. Three passes then printed `in flight 1 (1 unknown)`, the record stayed empty, and no wait line appeared. This lasts until the repo is read again, up to 15 minutes (`FULL_EVERY`).
- **Fix:** publish carried repos' flights that the record lacks or whose sessions changed. Keep the old forge side, and leave the repo out of `read_repos`.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · With a missing or reset record, quiet passes publish nothing and every batch stays unknown (phase 1)

**p1-r2: a missing or reset record stays empty through quiet passes** (`W:359-386`, `wave_driver_execute.py` `_quiet_pass`), `in`: R3/R4
- **Wrong:** a quiet pass publishes nothing, and the watcher only knows flights from the record.
- **Scenario (reproduced):** `pacing.json` was recent and `activity.json` absent, which is the state right after upgrading to this version or after a corrupt record. Every quiet pass printed `in flight 1 (1 unknown)` while the session waited on a question.
- **Fix:** seed the flights from `facts.json` and `judgements.yaml` at driver start, or publish them on a quiet pass when the record lacks a counted batch.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Failed session reads still refresh observed_at, so old "working" facts count as current for hours (phase 1)

**p1-r3: failed session reads still count as current** (`A:303-331`, `A:621-632`), `in`: R2, and the spec's "instead of showing old facts as current"
- **Wrong:** `observed_at` moves on every tick, even when no session was read. The five-minute staleness rule therefore never fires while hc is down.
- **Scenario (reproduced):** with every read failing for 17 hours, the breakdown said `1 working` and `drive status` said `as recorded 0m ago`. That is the misreport from #2291.
- **Fix:** track the last successful session read separately. Count a batch as unknown once its sessions have been unread for `STALE_AFTER`, but keep open waits with their "last seen".

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · _refuse_blocked puts status.msg, the question text, into errors that reach the driver's output and log (phase 1)

**p1-r4: question text still reaches the driver's output** (`packages/fr-herdr/src/fr_herdr/hc_session.py:366-373`), `in`: R17 is a phase 1 requirement and this path was left open
- **Wrong:** `_refuse_blocked` puts `status.msg` in the exception text.
- **Scenario:** with the new capture, `wait_turn_started` raised `omp in t1 is blocked (question Favourite colour); answer it, then retry` (reproduced). A worker that asks before its first turn is confirmed sends that text to stderr through `_keep_taken`, or to the driver's output and log through `_dispatch_failed` (*read*). The timeout errors also append the terminal's last screen lines through `_tail`.
- **Fix:** give only the kind for a question or permission, and leave out the screen tail when the terminal is blocked.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The single publication slot is lost on a failed tick or overwritten by the next pass (phase 1)

**p1-r5: a publication can be lost** (`W:319`, `W:366`), `in`: R4/R6
- **Wrong:** there is one slot. It is cleared before the tick succeeds, and the next publish overwrites it.
- **Scenario (both reproduced):**
  - A failed save dropped the publication, and the next good tick had no batches.
  - A publish for repo A followed by one for repo B, before a tick, lost A's. A hung hc read makes that likely.
- The read-then-clear on line 366 is also not atomic across threads.
- **Fix:** merge publications per repo under a small lock, and clear one only after its observation is saved.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The breakdown counts batches Summary.in_flight excludes, then truncates, so groups describe the wrong batches (phase 1)

**p1-r6: the breakdown describes the wrong batches** (`W:215`, `A:633-637`), `in`: R3
- **Wrong:** `counted` follows only the selection. `Summary.in_flight` also leaves out unread repos and refused repos. The extra entries are then cut by fact order, so the total is right but the groups are not.
- **Scenario (reproduced):** repo A was unread with a waiting batch, and repo B was read with a working one. The line said `1 wait for your answer` for an in-flight count that covers only the working batch.
- **Same cut, *read*:** a landed batch is still in the record when the summary prints before the next tick.
- **Fix:** pass the ids that the summary counts to `breakdown`, and show waits outside that set separately.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Close-out and archive-conflict sessions are never watched because landed batches are not published (phase 1)

**p1-r7: close-out and archive-conflict sessions are never watched** (`W:187`, `W:247`), `in`: the Design lists both among the sessions the record holds
- **Wrong:** `IN_FLIGHT` is only `dispatched` and `pr-open`, while these sessions exist after the batch has landed.
- **Scenario:** a merged batch with a runner close-out published no flights (reproduced). Its question gets no age, locator, wait line or phase 2 notice.
- **Fix:** publish landed batches with an unfinished close-out as `counted=False`. If the spec means otherwise, change the spec and remove the dead roles.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · Pages without a driver record replace the card's wait text with facts that lack CI, queue and approval (phase 1)

**p1-r8: pages without a driver record lose the forge state** (`W:229-275`, `kanban_render.py` `render_board`), `in`: regression on R1/R8
- **Wrong:** `page_record` builds an empty `Forge`, and its facts replace the card's `waits for …` text.
- **Scenario (reproduced):** a queued PR's card changed from `waits for queue` to `idle ≥0m`. Every cloud-driven scope and any other host sees this. The spec also wants cloud ages shown as unknown, not `≥0m`.
- **Fix:** fill the forge side from the page's own facts, or keep the old wait text when there is no record. Show ages as unknown there.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Stop waits up to 65s, twice on interrupt, before the lease release, but the supervisor kills after 10s (phase 1)

**p1-r9: a hung read makes the supervisor kill the driver** (`triage_drive_loop.py:669,677`, `W:398`), `in`: caused by the new stop
- **Wrong:** on SIGTERM the driver waits up to 65 seconds before `release_lease()`, but the supervisor sends SIGKILL after 10 (`supervise.py:36`).
- **Scenario (*read*):** an hc read hangs, the operator stops the supervisor, and the driver dies without releasing its lease or logging a clean stop.
- **Also (reproduced):** `stop()` runs twice on this path, so an unsupervised Ctrl-C waits up to 130 seconds and warns twice.
- **Fix:** make `stop()` idempotent, and either raise the supervisor's grace above the stop limit or kill the running hc call on stop.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · An output error inside tick's handler ends the watcher thread silently (phase 1)

**p1-r10: an output error ends the watcher silently** (`W:359-392`), `in`: R18
- **Wrong:** the `except` in `tick()` calls `_say`, which can raise again and end the thread.
- **Scenario (reproduced):** `_say` raised `OSError: no space`, and the thread died. The pass loop survives such errors, so the driver would run on with no watcher. A failing wait line also drops the remaining changes and `pages_owed`.
- **Fix:** guard `_say`, set `pages_owed` before printing, and catch everything in `_run`.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · An approved PR held by a gate is shown as waiting for your approval (phase 1)

**p1-r11: an approved PR held by a gate reads "waits for your approval"** (`W:200-203`), `in`: the Design requires `unapproved`
- **Wrong:** `plan.awaiting` also holds approved PRs that are gated (`batch_drive.py`, `_member_reports`).
- **Scenario (reproduced):** a delivered, green PR in queue state `gated: ops-pre` showed `waits for your approval`.
- **Fix:** require the queue state `unapproved`, or have the plan return unapproved ids separately.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · Named plan steps lack tests: partial and essential breakdowns, failing passes, the real thread, read_step (phase 1)

**p1-r12: tests miss the paths that fail above**, `in`: named plan steps have no test
- P1.T3.S1 names a breakdown on partial and essential-only passes, and a watcher that works through a pass that fails or never ends. I found no test for either.
- `Rig` replaces `SessionWatch.start` with one synchronous tick, so no drive test covers publish, thread and summary together.
- `read_step` has no test. The only close-out test checks `session_items`, not that a tick reads one.
- `test_the_thread_ticks_until_it_is_stopped` ends by comparing a value with itself.
- **Fix:** add drive-level tests for p1-r1, r2, r3, r5 and r6.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · First-seen forge and gone ages are shown as exact, without the at-least mark (phase 1)

**p1-r13: first-seen ages read as exact** (`A:415-433`, `A:480`), `in`
- **Wrong:** CI, queue, approval, completed and gone facts never carry `≥`.
- **Scenario (reproduced):** a first look at CI that was already running shows `CI running 0m`.
- **Fix:** mark a fact `at_least` when it already held at the first observation.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · Removing a repo's only batch from the judgements leaves it and its wait in the record (phase 1)

**p1-r14: a batch removed from the judgements can stay in the record** (`W:176`), `in`
- **Wrong:** `read_repos` comes from the remaining batches' repos.
- **Scenario (reproduced):** removing a repo's only batch left it in the record with its wait open. Phase 2 would keep escalating it.
- **Fix:** build `read_repos` from `facts.repos` less the unread ones.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · A skipped repo with only unselected batches is treated as read, so false flights are published (phase 1)

**p1-r15: a skipped repo with only unselected batches counts as read** (`W:463`), `in`
- **Wrong:** `driver._unread` lists only repos with selected batches.
- **Scenario (*read*):** in a named drive, a skipped repo's merged batch derives as `dispatched` because its PRs are missing, and is published as in flight. A real entry loses its CI and queue facts.
- **Fix:** add `facts.skipped` to `unread`.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · The Backlog says no session could be read even when no runner was asked (phase 1)

**p1-r16: the Backlog can wrongly say no session could be read** (`W:270-274`), `in`
- **Wrong:** the note appears whenever `observed` is empty, even if no runner was asked.
- **Scenario (*read*):** classic herdr has neither notes nor observations, so the Backlog skips it. With a driver record present, the page always carries the note.
- **Fix:** add the note only when a read was tried and failed.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · A landed batch kept for its close-out or a fresh conflict session keeps open waits of sessions no longer read, so they never end (phase 1)

**p1-r17 (P1): a landed batch keeps an open wait that nothing can end** (`packages/fr/src/fr/triage/session_watch.py:181-187` and `:221-228`; `packages/fr/src/fr/triage/activity.py:322-338`)
- **Wrong:** `_closing` is true for any landed, unfinished batch with a fresh session, including a plain `conflict` one. `project` then publishes the batch with only its `closeout` and `archive-conflict` items, which can be none. `observe` ends waits only when the batch leaves the flights, and `_observed` reads only the items still listed. So an open wait on the batch's own session or its conflict session is never read again and never ended.
- **Scenario:** a batch had a fresh conflict session, and that session or the batch's own one has a question open when the PR merges. A post-merge gate then holds the close-out for days. "Needs you now", the summary's `also waiting for your answer` and `drive status` show the wait all that time, even after it was answered. Phase 2 would escalate it.
- **Regression:** before this change the batch left the flights on landing and its waits ended as "no longer in flight", as R6 requires.
- **Fix:** end the open waits of items a read flight no longer lists, and publish a landed batch only when it has a close-out or archive-conflict item.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-29T11:29:33+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · A forge or gone fact first readable after the batch entered the record (seeded state, failed reads) still shows an exact age (phase 1)

**p1-r18 (P3): a fact first readable after the batch's first look still shows an exact age** (`packages/fr/src/fr/triage/activity.py:446-450`)
- **Wrong:** `_first` compares with `first_at`, which is when the batch entered the record, not when that fact could first be read.
- **Scenario 1:** the watch is seeded from last night's `facts.json` and ticks before the first collect ends. The live read then finds CI that has run for 40 minutes at a new head, and the card says `CI running 0m`.
- **Scenario 2:** hc is down when a batch enters the record. The first good read hours later says the session is absent, and it shows as `session gone 0m`.
- **Fix:** mark the fact `at_least` when it holds at the first live forge read, or at that session's first good read.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-29T11:29:33+00:00 phase=1 -->
### p1-review · review · phase 1 review: 18 findings, all in scope, all fixed (phase 1)

Findings: p1-r1, p1-r2, p1-r3, p1-r4, p1-r5, p1-r6, p1-r7, p1-r8, p1-r9, p1-r10, p1-r11, p1-r12, p1-r13, p1-r14, p1-r15, p1-r16, p1-r17, p1-r18. PhaseOneReview raised p1-r1 to p1-r16; PhaseOneFixCheck confirmed them fixed and raised p1-r17 and p1-r18; PhaseOneFixCheckTwo confirmed those two and raised nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A batch dispatched in a carried repo is never published, so its question goes unseen until the repo is read (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: With a missing or reset record, quiet passes publish nothing and every batch stays unknown (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Failed session reads still refresh observed_at, so old "working" facts count as current for hours (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: _refuse_blocked puts status.msg, the question text, into errors that reach the driver's output and log (phase 1)

Fixed in 7748bffe97 with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The single publication slot is lost on a failed tick or overwritten by the next pass (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The breakdown counts batches Summary.in_flight excludes, then truncates, so groups describe the wrong batches (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Close-out and archive-conflict sessions are never watched because landed batches are not published (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: Pages without a driver record replace the card's wait text with facts that lack CI, queue and approval (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Stop waits up to 65s, twice on interrupt, before the lease release, but the supervisor kills after 10s (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: An output error inside tick's handler ends the watcher thread silently (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: An approved PR held by a gate is shown as waiting for your approval (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: Named plan steps lack tests: partial and essential breakdowns, failing passes, the real thread, read_step (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: First-seen forge and gone ages are shown as exact, without the at-least mark (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: Removing a repo's only batch from the judgements leaves it and its wait in the record (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: A skipped repo with only unselected batches is treated as read, so false flights are published (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: The Backlog says no session could be read even when no runner was asked (phase 1)

Fixed in 1a3addddfa with a test that fails without it; confirmed by PhaseOneFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: A landed batch kept for its close-out or a fresh conflict session keeps open waits of sessions no longer read, so they never end (phase 1)

Fixed in 5fad77d7f8 with a test that fails without it; confirmed by PhaseOneFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-29T11:29:33+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: A forge or gone fact first readable after the batch entered the record (seeded state, failed reads) still shows an exact age (phase 1)

Fixed in 5fad77d7f8 with a test that fails without it; confirmed by PhaseOneFixCheckTwo, round 2.

<!-- fr:journal kind=discovery scope=plan id=p2-box-captures created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-box-captures · discovery · Captured: omp's and Claude's input box in a disposable hc core (phase 2) (phase 2)

hc 0.1.23, omp 19.8.16, Claude 2.1, model haiku, an hc core of its own (HC_SESSION and
scratch XDG_* in a script; its core id and pid differed from the operator's, its `hc ls`
was empty; stopped afterwards). omp's box is the line between the last two full-width
rules: blank after a turn when done, working, and with its ask form open; typed text
starts at its left edge. A fresh omp, before any turn, shows a hint far to the right in
the box, so fr reads that box as "cannot tell", not as empty. Claude's box is `❯` alone
after a turn, but right after the start it shows a suggestion (`❯ Try "..."`), which
plain text cannot tell from a draft. `hc send` of two lines to a done omp gave one turn
with both lines as one message. `hc send` to a terminal with a form open is refused
with kind `blocked` with or without `--if idle`; `--if idle` to a working one is
refused with `status_mismatch`; both type nothing. Enter answers an omp ask form.

<!-- fr:journal kind=discovery scope=plan id=p2-omp-predictions created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-omp-predictions · discovery · omp predicts the next prompt into its box: fr types no notice while it shows (phase 2) (phase 2)

The first live run delivered nothing: a few seconds after a turn, omp's composer
prediction (`composer.predictions`, on by default) puts a predicted prompt in the box,
left-aligned like typed text (captured as tests/fixtures/hc/omp-prediction.txt). `hc read`
is plain text, so fr cannot tell it from a draft and, per R12, types nothing: the notice
stays undelivered (said once, retried, alert command run). The reason now says "holds
text (a draft or a prediction)", and docs/herdr-control-sessions.md tells the operator to
set `composer.predictions: false` in the orchestrator's omp. The live walk's orchestrator
runs with that overlay (`omp --config`). An omp orchestrator with predictions on gets
notices only while its box is blank.

<!-- fr:journal kind=discovery scope=plan id=p2-live-walk created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-live-walk · discovery · Live walk operator-waits-live.sh: all six checks passed on the installed candidate (phase 2) (phase 2)

Run 2026-12-29 on this host against `.fr/candidate-install` of the feature branch, in an
hc core of its own (refused if its core id or pid were the operator's; its `hc ls` empty
before anything was created; core stopped and folders removed at the end), with real omp
19.8.16 sessions on anthropic/claude-haiku-5-5: an orchestrator labelled
fr_orchestrator=<scope id>, two workers with an open ask form each, a working peer. The
watch's clock was moved through its seam (`$SCENARIO_OFFSET`). Redacted output:
check 1 ok, one message names both waiting workers and not the peer; check 2 ok, two
restarts of the watch (SIGKILL) and one `hc server restart`: no message twice, the waits'
starts kept; check 3 ok, the draft stayed, the notice was undelivered, then arrived once
the box was empty; check 4 ok, nothing before 5 and 15 minutes, the reminder and the
escalation after; check 5 ok, both forms open and unanswered until one was answered, its
reminders ended and the other's went on; check 6 ok, the second question gave a new
notice at the first level; no question's text in the record, the watch's output or the
orchestrator's screen. `ok: operator-waits-live`. The first run failed check 1 on omp's
prediction (p2-omp-predictions); the second, with predictions off, passed.

<!-- fr:journal kind=decision scope=plan id=p2-timeout-by-cause created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-timeout-by-cause · decision · A timed-out send is told by its cause, and the seam keeps no kind for it (phase 2) (phase 2)

`_hc._run_hc` keeps raising a timeout with no kind (review l-tests-r6: it may have
acted). `hc_alert` reads `subprocess.TimeoutExpired` as the error's cause to say "gave no
answer in time"; either way the notice is uncertain, never sent again at that level.

<!-- fr:journal kind=decision scope=plan id=p2-sender-thread created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-sender-thread · decision · In the thread, a notice is sent from a thread of its own; its outcome is saved by the next tick or the stop (phase 2) (phase 2)

hc holds a send up to 60 s while a person types, so a send inside the tick would stop
observation for that long. The tick saves the intent with the observation, then the send
and the alert command run in a sender thread (one at a time); the next tick (woken by
the sender) or `stop` saves the outcome. `stop` waits for both threads within
STOP_LIMIT_S in total; past it, nothing more is said or saved, and the intent left
behind is an unsure notice at the next start. With no thread (`--once --yes`, tests,
scenario) the notice is given inline.

<!-- fr:journal kind=decision scope=plan id=p2-first-line-is-the-notice created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-first-line-is-the-notice · decision · A new wait's line carries its first notice's outcome; later notices are `notice:` lines (phase 2) (phase 2)

With notices on, the `wait:` line of a wait that opened is said once the notice's outcome
is known, ending in `; <level> notice delivered to tN` (or undelivered/unsure with why),
so there is no second line. Later notices are `notice: ...` lines; an undelivered one is
said once per level and reason. Plan mode and a watch without a scope id give no notice
and say the plain `wait:` line.

<!-- fr:journal kind=decision scope=plan id=p2-drive-status-label created=2026-12-29T12:30:37+00:00 phase=2 -->
### p2-drive-status-label · decision · `fr triage drive status` names the orchestrator label with the scope id (phase 2) (phase 2)

R20 asks how to label an orchestrator; the scope id is otherwise hard to find, so drive
status prints `notices: to the terminal labelled fr_orchestrator=<sid> (hc label ...)`.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · An undelivered notice is retried in a busy loop with no interval, and the record almost always says "being sent" (phase 2)

**p2-r1 · P1 · `packages/fr/src/fr/triage/session_watch.py:657-658` with `:583-590`: an undelivered notice is retried in a busy loop** · `in`: new sender thread
- **Wrong:** the sender sets `_wake` when it finishes. The woken tick settles the undelivered result, and `due()` owes the same notice again at once, so a new sender starts. The 15 s interval is never used.
- **Reproduced:** with `interval=15.0` and a fake orchestrator that always answers undelivered, there were 3600 sends and 3601 session reads in 2 s. The saved record had `sending` set in every sample.
- **Scenario:** an omp orchestrator shows a prediction overnight. The driver spawns `hc ls/get/read` plus one `hc get` per worker without pause, and rewrites `activity.json` each round. Pages and `drive status` mostly show "being sent" instead of the reason.
- **Fix:** let the wake settle the outcome, but retry an undelivered notice only after `interval`. While a retry runs, keep showing the last undelivered reason. Add a threaded test with an undelivered alerter; the existing ones tick by hand.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · The live walk's "already holds terminals" refusal kills every terminal of that core and stops it (phase 2)

**p2-r2 · P1 · `tests/scenarios/operator-waits-live.sh:73-75` with `:48-53`: the refusal kills every terminal of the core it refuses** · `in`: new script
- **Wrong:** `mine=1` is set before the "already holds terminals" check. When that check fails, `cleanup` runs `hc kill` on each terminal and then `hc server stop`. An empty `op_id` also passes the identity check at line 70.
- **Reproduced:** with a stub `hc` whose first two `server status` calls fail and whose later calls reach the "operator" core, the script printed `REFUSED … nothing was created`. It then ran `kill t1`, `kill t2` and `server stop`.
- **Scenario:** it needs the operator's status read to fail and the isolation to miss. That is the case this second guard exists for.
- **Fix:** set `mine=1` only after both checks pass. Refuse when the operator's core cannot be identified, unless it is positively not running. Make a failed `hc ls` a refusal too, because it now counts as 0 terminals.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The send's outcome is saved only after the alert command, so a crash turns undelivered into unsure and runs the alert twice (phase 2)

**p2-r3 · P2 · `session_watch.py:675-711`: the send's outcome is not saved until the alert command ends** · `in`: new ordering
- **Wrong:** the known outcome and the alert run stay in memory for up to 20 s more. A crash or an abandoned stop in that window turns either outcome into "unsure".
- **Reproduced:** I used an undelivered escalation and killed the driver during the alert command. After the restart it was "unsure", was never sent although the orchestrator was now reachable, and the alert command ran a second time.
- **Impact:** a notice known to be undelivered is dropped at the last level (R14). The alert command runs twice for one wait and level (R15). A send held for 60 s plus a 20 s alert also exceeds the 65 s stop limit without any crash.
- **Fix:** save the delivery before the alert command starts, and save an alert intent before running it.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · An omp draft that ends in a pasted rule line reads as an empty box and is typed over (phase 2)

**p2-r4 · P2 · `packages/fr-herdr/src/fr_herdr/hc_session.py:258-266,273-276`: a draft that ends in a rule line reads as an empty box** · `in`: new omp reader
- **Wrong:** any line of 20 or more `─` counts as a box border, even one inside the draft.
- **Reproduced:** in the captured draft screen, I made the draft `my draft`, then a pasted `────…` line, then a newline. `input_empty` returned True and `alert` sent.
- **Impact:** the notice is joined to the draft and submitted, which R12 forbids.
- **Fix:** accept only borders that start at column 0 and have the terminal's full width, and require the box to sit directly above the status line. Otherwise return None.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · A wait that ends during its first send is logged as ended and then as open (phase 2)

**p2-r5 · P2 · `session_watch.py:604-614,724-734`: a wait that ends during its first send is reported as ended, then as open** · `in`: new deferred line
- **Wrong:** the `wait:` line is held until the send's outcome is known, but `wait ended:` is printed at once.
- **Reproduced:** the output was `wait ended: a … working`, then `wait: a … waits for your answer … delivered to t5`.
- **Impact:** the last log line says an answered worker is waiting. Until the send returns, the new wait has no line at all. If the batch leaves the record meanwhile, the notice never gets a line (`:727`).
- **Fix:** print the opening line before any line that ends the wait. Word a late outcome as a notice for a wait that has ended.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · An alert command failure writes its full arguments, secrets included, to drive.log and the Batches page (phase 2)

**p2-r6 · P2 · `session_watch.py:735-736` with `packages/fr/src/fr/triage/scope_config.py:238`: an alert failure logs the full command line** · `in`: new log path
- **Wrong:** the failure cause contains every argument, the notice text and the command's own output. `warn` writes it to `drive.log`, and the Batches page shows the newest entries of that log. A `publish` failure goes only to the console.
- **Reproduced:** `run_alert` returned a cause containing `https://hooks.example/T0/SECRETTOKEN` and the notice text. Only credentials in the `user:pass@` part of a URL are masked.
- **Scenario:** a Slack or ntfy webhook fails once, and its secret URL appears on the published board.
- **Fix:** log only the program's name and the exit code or "timed out after 20s".

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · A labelled orchestrator that cannot be read is skipped, so the notice goes elsewhere and two labels can decide (phase 2)

**p2-r7 · P2 · `packages/fr-herdr/src/fr_herdr/hc_alert.py:88-91`: a labelled terminal that cannot be read is ignored** · `in`: new target lookup
- **Wrong:** every `NoTargetError` is skipped, including a timeout.
- **Reproduced:** with one labelled terminal whose `get` times out, the notice was delivered to the driver's own terminal. With two labelled terminals and one timeout, it went to the other one with no note, although R11 says the label then does not decide.
- **Impact:** the notice counts as delivered and is never sent to the right orchestrator at that level.
- **Fix:** skip only finished or missing terminals. Any other failure is an undelivered notice with its reason.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Default omp predictions can block every notice, the output names no remedy, and the docs understate Claude's suggestions (phase 2)

**p2-r8 · P2 · `hc_alert.py:151-155`, `docs/herdr-control-sessions.md:251-259`: with default settings an idle omp orchestrator may never get a notice, and the output does not say how to fix it** · `in`: this change's message and docs
- **Wrong:** `composer.predictions` is on by default. The line says only "holds text (a draft or a prediction); fr tries again". The remedy sits in one docs bullet, and neither `drive status` nor the fr-triage skill names it.
- **Docs error:** they say Claude shows a suggestion "right after the start". [Claude Code also suggests a next prompt after replies](https://code.claude.com/docs/en/interactive-mode), and `promptSuggestionEnabled: false` turns that off.
- **Scenario:** with no `alert` command, all three levels stay undelivered for as long as the prediction shows, which can be the whole night. Only the log, pages and `drive status` show it.
- **Fix:** name the setting in the undelivered reason and in `drive status`. Put a "before you rely on notices" step at the top of the docs section, covering both harnesses and recommending `alert`.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · drive status names a missing or unusable terminal as the orchestrator instead of saying why there is none (phase 2)

**p2-r9 · P2 · `hc_alert.py:55,59` with `packages/fr/src/fr/triage/activity.py:541-542,898-905`: `drive status` names a terminal that does not exist as the orchestrator** · `in`: new status line
- **Wrong:** a missing or finished target still returns its address, so the reason is dropped from the orchestrator line.
- **Reproduced:** for `hc has no terminal t0`, the status said `orchestrator: terminal t0`. By reading, a plain shell as parent gives the same result. Before the first notice there is no orchestrator line at all.
- **Fix:** record a terminal as the orchestrator only when it is a valid target, else show the reason. Say "not looked up yet" before the first notice.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · A sender thread that fails to start ends all later notices and makes stop raise (phase 2)

**p2-r10 · P3 · `session_watch.py:640-649,783-784`: a sender thread that cannot start ends all notices and breaks the stop** · `in`: new thread handling
- **Wrong:** `_notice` is set before `start()`, so a failed start leaves it pending forever.
- **Reproduced:** after one `can't start new thread`, nothing was sent, not even at 20 minutes. `stop()` then raised `RuntimeError: cannot join thread before it is started`.
- **Fix:** on a failed start, settle the notice as undelivered, since nothing was sent.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A clock step back before a wait's start raises in reached() and stops the watch from saving (phase 2)

**p2-r11 · P3 · `activity.py:438-441`: a clock that steps back stops the watch** · `in`: new function
- **Wrong:** when `now` is before the wait's start, the list of levels is empty and `[-1]` raises.
- **Reproduced:** 6 s back gave `list index out of range`, and the tick saved nothing. This repeats until the clock catches up.
- **Fix:** treat a negative age as zero.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · A tick in progress starts a new notice after stop was requested (phase 2)

**p2-r12 · P3 · `session_watch.py:588-614`: a tick in progress starts a new notice after the stop was asked for** · `in`: new notice step
- **Reproduced:** `stop()` was called during a session read, and the notice was sent afterwards.
- **Impact:** a send held by a typing person delays the exit by up to 65 s and can leave the notice unsure.
- **Fix:** give no new notice once `_stopping` is set. The next start gives it.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · A level is recorded as alerted with no alert command, and scope.yaml is read only at driver start without the docs saying so (phase 2)

**p2-r13 · P3 · `session_watch.py:692-711`, `packages/fr/src/fr/commands/triage_drive_loop.py:619-625`: a level counts as alerted when no alert command exists** · `in`: new bookkeeping
- **Wrong:** `alerted` is recorded even when `_alert_command` is None. `scope.yaml` is read only when the driver starts, and the docs do not say so.
- **Scenario (read, not run):** an escalation is undelivered. The operator adds `alert` and restarts the driver, and the command never runs for that wait.
- **Fix:** record `alerted` only when a command ran, and owe none while there is no command. Document the restart, or read the file for each notice as `publish` does.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · The live walk leaves omp session folders behind and its no-text check passes on an empty question text (phase 2)

**p2-r14 · P3 · `tests/scenarios/operator-waits-live.sh:46-56,268-275`: the walk leaves omp sessions behind, and its no-text check can pass empty** · `in`: new script
- **Wrong:** the header says it removes its folders on every exit. Two `--private-tmp-owa-live.*-w--` folders from earlier runs are in `~/.omp/agent/sessions` on this host.
- **Also:** an empty `status.msg` is skipped, yet the script still prints "no text: ok".
- **Fix:** remove the session folders for the walk's own directory in `cleanup`, and fail when a captured question text is empty.

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · A late notice outcome for an ended wait still says "fr tries again", and for a batch that left the record it describes the wait as open (phase 2)

**p2-r15 · P3 · `packages/fr/src/fr/triage/session_watch.py:797,803-805` with `:900-908`: a late outcome can still describe an ended wait as open**
- **Batch gone:** when the batch has left the record, the line is built from `job.record`, where the wait has not ended. The "notice for a wait that ended" wording is therefore skipped.
- **Retry claim:** `notice_line` also adds "fr tries again" to every undelivered outcome, although `due()` only looks at open waits.
- **Scenario:** a batch leaves flight while its first send is held, and hc then refuses the send. The log reads `wait: a …`, `wait ended: a … no longer in flight`, then `notice: a … waits for your answer …; new notice undelivered: …; fr tries again`. That last line is false, because nothing is retried.
- **Fix:** use the ended wording when the batch is gone, and add "fr tries again" only for an open wait.

<!-- fr:journal kind=finding scope=plan id=p2-r16 created=2026-12-29T13:15:28+00:00 phase=2 state=open review_scope=in -->
### p2-r16 · finding [open] (reviewer: in scope) · A clock step back pauses the retry of an undelivered notice until the clock passes its last try time plus the interval (phase 2)

**p2-r16 · P3 · `packages/fr/src/fr/triage/activity.py:490`: a clock that steps back pauses the retries**
- **Wrong:** `now - wait.tried_at` is negative after a step back, so an undelivered notice is not retried until the clock passes the old try time plus 15 s.
- **Scenario:** a notice is undelivered because of a draft, and the host clock is then corrected back by 10 minutes. The draft is cleared, but that level is not retried for about 10 minutes. The next level is delayed too, because it uses the same clock. Before this change the retry did not depend on the clock.
- **Fix:** also retry when `tried_at` is later than `now`.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-29T13:15:28+00:00 phase=2 -->
### p2-review · review · phase 2 review: 16 findings, all in scope, all fixed (phase 2)

Findings: p2-r1, p2-r2, p2-r3, p2-r4, p2-r5, p2-r6, p2-r7, p2-r8, p2-r9, p2-r10, p2-r11, p2-r12, p2-r13, p2-r14, p2-r15, p2-r16. PhaseTwoReview raised p2-r1 to p2-r14; PhaseTwoFixCheck confirmed them fixed and raised p2-r15 and p2-r16; PhaseTwoFixCheckTwo confirmed those two.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: An undelivered notice is retried in a busy loop with no interval, and the record almost always says "being sent" (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: The live walk's "already holds terminals" refusal kills every terminal of that core and stops it (phase 2)

Fixed in 0d609bdeed with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The send's outcome is saved only after the alert command, so a crash turns undelivered into unsure and runs the alert twice (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: An omp draft that ends in a pasted rule line reads as an empty box and is typed over (phase 2)

Fixed in 12fb78cf53 with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: A wait that ends during its first send is logged as ended and then as open (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: An alert command failure writes its full arguments, secrets included, to drive.log and the Batches page (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: A labelled orchestrator that cannot be read is skipped, so the notice goes elsewhere and two labels can decide (phase 2)

Fixed in 12fb78cf53 with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Default omp predictions can block every notice, the output names no remedy, and the docs understate Claude's suggestions (phase 2)

Fixed in 12fb78cf53 with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: drive status names a missing or unusable terminal as the orchestrator instead of saying why there is none (phase 2)

Fixed in 12fb78cf53 with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: A sender thread that fails to start ends all later notices and makes stop raise (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A clock step back before a wait's start raises in reached() and stops the watch from saving (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: A tick in progress starts a new notice after stop was requested (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: A level is recorded as alerted with no alert command, and scope.yaml is read only at driver start without the docs saying so (phase 2)

Fixed in bac0aab22e with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: The live walk leaves omp session folders behind and its no-text check passes on an empty question text (phase 2)

Fixed in 0d609bdeed with a test; confirmed by PhaseTwoFixCheck, round 1.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: A late notice outcome for an ended wait still says "fr tries again", and for a batch that left the record it describes the wait as open (phase 2)

Fixed in a9bb12423f with a test; confirmed by PhaseTwoFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=p2-r16-resolved created=2026-12-29T13:15:28+00:00 phase=2 state=fixed resolves=p2-r16 -->
### p2-r16-resolved · finding [fixed] · resolves p2-r16: A clock step back pauses the retry of an undelivered notice until the clock passes its last try time plus the interval (phase 2)

Fixed in a9bb12423f with a test; confirmed by PhaseTwoFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The pages and the skill say a quiet pass renders no page, but it now writes the Batches and Backlog pages after a wait or notice changed

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage.md still says every card's dwell line ends in "waits for ...", which the facts replace for a batch in flight

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The fr-triage skill and its two copies still say SIGKILL after 10 s; the supervisor now waits 80 s

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The docs promise that a question's text never reaches the pages, but a cloud session's text is still shown on the Backlog

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · herdr-control-sessions.md says fr has no capture of omp's screen and cannot see a draft, against its own new section and the code

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · The fact table and the text disagree on a failed read, and the five-minute limit after which a fact becomes unknown is not documented

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · shape.md shows the notice thread saving the outcome and running the alert before waking the watcher; the watcher saves it and starts the alert as a later job

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · fr-wave-driver.md says drive status always lists each batch's activity, but with another host's lease it only names that host

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · The two guides describe activity.py, session_watch.py, supervise.py and the alert setting without covering those files, so fr docs check will not flag them

Returned by LensDocs to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A failed save while settling a cut intent at the driver's start leaves `sending` set, so that wait gets no further notice or alert until a restart

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · One unreadable terminal makes session_notes raise and discards the statuses already read for every other session on the pages

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · The shape's sequence diagram says the notice thread saves the outcome and runs the alert, but the watcher's next tick does the save and starts the alert

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r12 · finding [open] (reviewer: in scope) · When the save of the last notice's outcome fails at the stop, stop() ignores it: the warning says no notice goes out, or nothing at all when that cause was already said, and the "last notice's outcome was not saved" branch can no longer run

Returned by LensFixCheck to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · observe_sessions drops every HcError, so an hc that is down or missing gives no warning in the watcher and can go unmentioned on the pages

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · A runner that fails to load is skipped silently by the watch, with its reason cached and never retried

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · A non-HcError failure before the send is recorded as unsure, so a notice that was never typed is not sent again at its level

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · Watch warnings are never re-armed after a success, so later alert failures are silent, while a failed save warns on every tick because of its random temp name

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · Notice reasons for a timeout or a missing hc read "(error)" or "(None)" and hide the cause

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The breakdown never says that no session was read for five minutes and shows old waits as current

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A session watch thread that cannot start raises out of _run_driver and ends the driver

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · A failed page write on a pass clears pages_owed, so later quiet passes do not write the pages again

Returned by LensErrors to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The free-text `where` label reaches the orchestrator's prompt, the alert command and the terminal with newlines and control characters intact, so a worker can forge lines in fr's notice

Returned by LensSecurity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-29T15:33:01+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · A failed `publish` command still prints its full arguments, secrets included, to the console; only the new `alert` path names just the program and exit code

Returned by LensSecurity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · SessionWatch.tick does seven jobs in one 60-line try with four linked locals, and _finish repeats its settle-save-say sequence

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r10 · finding [open] (reviewer: in scope) · _owes_from calls idle_session with a year-9999 clock and a made-up status, then adds the threshold back, instead of a shared owed-since function

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r11 · finding [open] (reviewer: in scope) · The operator-waits scenario fixture holds two copies of its setup, one per phase, and _until is copied into three test files

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r12 · finding [open] (reviewer: in scope) · The shape file's sequence diagram says the notice thread saves the outcome and runs the alert, but the watcher does the saving and starts a second thread

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · counted_ids re-implements drive_pass's in-flight rule, and the executor infers unstarted dispatches from a counter; return the id set on Pass

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · SessionWatch._read has an unreachable reader-load fallback that would load a runner in the watcher thread, against the recorded decision

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · Half of _closing is always true, since its only caller already requires a closeout or archive-conflict item

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · session_reader and orchestrator_alerter are parallel copies that give SessionWatch two loaders and two caches for one runner

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · The carried-repo flight merge rule is written twice, in session_watch._merged and activity._flown

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · Four builders describe the same wait, and notice_text rebuilds the tab and command wording instead of using locator

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · _completed_facts looks itself up in _FACTS and reruns every function above it, so table order is hidden logic

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · Misleading leftovers: a false import-cycle comment, the misnamed _never, a duplicate status set with a dead check, and two WorkItem builders

Returned by LensSimplicity to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The driver's own wiring of the alert command, and its run in the watcher's thread, have no test: dropping it leaves the tests green

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · No notice test uses two runners, so choosing the wrong runner's alerter passes

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r11 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r11 · finding [open] (reviewer: in scope) · operator-waits.sh runs no driver pass, though the spec says it covers a quiet pass

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Nothing tests that publish_pass marks unread, carried and refused repos as unread, so R4's rule can break unseen

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test has a shell in front while hc still reports an agent: without the foreground check a notice is typed into a shell

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No test has a multi-line omp draft with a blank first row: a first-row-only check would type over it

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · Ages without a runner time are tested only at the first look: an age that resets on every tick passes

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · A notice outcome saved by stop(), and an alerter or alert command that raises, have no test

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · A block without a reason, a changed reason and which ended waits the cap keeps are untested

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · The finished labelled terminal test never reaches its branch, because the fake ls hides finished terminals

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-29T15:33:01+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · Nothing tests that a changed notice outcome makes a quiet pass rewrite the pages

Returned by LensTests to a review that was abandoned (ticket 008cd7a27294); kept by fr at the abandon.
