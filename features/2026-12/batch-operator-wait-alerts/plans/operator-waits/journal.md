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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · fr-triage.md gives `waits for tester 45m` as a card's dwell line, which no card can show; the code prints `waits for you 45m`

**l-docs-accuracy-r10 · P2 · `docs/explainers/fr-triage.md:517`** · `in`: the fix for r2 added this sentence
- **Wrong:** the page says any other card's dwell line shows "for example `waits for tester 45m`". No card can show that. The line prints the wait's party (`dwell.py:194`), and the parties are `you`, `agent`, `background`, `ci`, `queue` and `dependency` (`waits.py:20`). The tester is a role of `you`.
- **Checked with a scratch script:** a card in the Tester lane gives `in Needs you · Tester 3h 0m · waits for you 45m`.
- **Scenario:** an operator searches the board for "waits for tester" to find the walks they owe, and finds nothing. The page also contradicts its own list of parties a few paragraphs earlier.
- **Fix:** write `waits for you 45m`, and "names the party it waits for" instead of "names who or what it waits for".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · fr-wave-driver.md says a quiet pass prints what the sessions do and writes the pages after a wait changed, also for the cloud driver, which has no session watch and does neither

**l-docs-accuracy-r11 · P3 · `docs/explainers/fr-wave-driver.md:429-431`, also `:977-978` and `:1000-1002`** · `in`: new text, too broad
- **Wrong:** the section describes a pass "of a looping driver, or of the cloud driver". It then says a quiet pass "still prints what the sessions do" and writes the Batches and Backlog pages after a wait changed. Only the host loop sets a session watch (`triage_drive_loop.py:700`). `fr triage drive pass` is paced and can be quiet (`triage_drive_cmd.py:576-578`), but it has no watch. Its quiet pass prints only the probe count and writes no page (`wave_driver_execute.py:394-408`, `session_watch.py:1003`).
- **Scenario:** an operator of a cloud-driven scope sees a quiet pass and an unchanged board. They conclude that no session is blocked, because the page says a quiet pass would have shown it.
- **Fix:** limit the sentences to a looping driver on the host. Add that the cloud driver's quiet pass says nothing about sessions and writes no page.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r12 · finding [open] (reviewer: in scope) · AGENTS.md says no page holds a session's text, but the Backlog shows a blocked cloud session's text, as the user pages now say

**l-docs-accuracy-r12 · P3 · `AGENTS.md:346`** · `in`: new line, missed by the fix for r4
- **Wrong:** "No field, line, notice or page holds a session's text." The Backlog does hold it for a cloud session: `session_notes` returns the `needs_action` text (`fr_claude_cloud/runner.py:119-121`) and `views.py:754` prints it. The three user pages now say so, and this line contradicts them.
- **Scenario:** a maintainer relies on this rule when changing what is published, and treats the Backlog of a cloud scope as free of session text.
- **Fix:** limit the sentence to the activity record, the notices and herdr-core questions. Name the cloud's **Session blocked** row as the exception.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-docs-accuracy-r13 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md leaves out how a SessionObserver reports the sessions it could not read (Observations.unread, or raising), so a runner written from it fails without a cause

**l-docs-accuracy-r13 · P3 · `docs/reference/dispatch-lifecycle.md:247-251`** · `in`: the contract grew in this change and the reference did not
- **Wrong:** the page says `observe_sessions` returns one observation per item it could read. It does not say how a runner reports the others. The contract is to return `Observations` with `unread`, the cause per item, and to raise when the whole read failed (`protocols.py:192`, `:213`). fr takes the causes only from that type (`triage_kanban_cmd.py:300`).
- **Scenario:** someone writes a runner from this page and returns a plain dict without the failed items. The driver then prints no warning, and the pages carry no "could not read" note (`triage_kanban_cmd.py:447`). The operator sees only "last seen", then "unknown", with no cause.
- **Fix:** add that an item it could not read is left out, that `Observations.unread` gives its cause without session text, and that raising means the whole read failed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13 created=2026-12-29T16:17:25+00:00 state=open review_scope=in same-as=l-errors-r2 -->
### l-errors-r13 · finding [open] (reviewer: in scope) (same as l-errors-r2) · The Backlog page drops the notes of a failed session read: with hc down and no activity record it shows no wait and no note, and with a record it gives no cause (same as l-errors-r2)

**l-errors-r13 · P3 · `packages/fr/src/fr/commands/triage_cmd.py:1481-1490`: the Backlog still does not say that hc is down** · `in`: the new wait rows depend on this read (same as l-errors-r2)
- **Fixed part:** the watcher and the Batches page now give the cause.
- **Wrong:** `write_backlog` uses `session_reads.failed` but drops `session_reads.notes`. `page_record` adds a note only when the record has a `read_at`.
- **Reproduced:** the runner raised `hc is not on PATH`.
  - With no activity record, the Backlog had no wait row and no note at all.
  - With a record, it said "some sessions could not be read here", without the cause.
  - The Batches page showed the cause both times.
- **Scenario:** you run `fr triage backlog` on a host with no driver record while hc is down. "Needs you now" looks empty although workers wait.
- **Fix:** when `failed` is set, add the failed reads' notes to the Backlog's notes.

<!-- fr:journal kind=finding scope=plan id=l-errors-r14 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-errors-r14 · finding [open] (reviewer: in scope) · With --once --yes, a failed save of a sent notice's outcome is ignored by stop(): the only warning says no notice goes out, and the next start calls the delivered notice unsure

**l-errors-r14 · P3 · `W:870-871` with `W:704-710`: `--once --yes` says no notice went out when one did** · `in`: new inline path
- **Wrong:** with no thread, `stop()` returns before it looks at a finished job whose outcome was not saved. The fix for r12 covers only the threaded driver.
- **Reproduced:** the intent was saved, the notice was delivered, then the second save failed with a full disk.
  - The only output was "no wait is said and no notice goes out until it is". One notice had been sent.
  - The next start called that notice "unsure".
- **Fix:** in `stop()`, also finish a job that is done when there is no thread, and print the same "outcome was not saved" warning.

<!-- fr:journal kind=finding scope=plan id=l-errors-r15 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-errors-r15 · finding [open] (reviewer: in scope) · pages_owed is only in memory, so a driver restart before the next pass forgets it and quiet passes leave an ended or changed wait wrong on the pages

**l-errors-r15 · P3 · `W:444`: a restart forgets that the pages are owed** · `in`: new in-memory flag
- **Wrong:** `pages_owed` starts as False in every new driver, and a first pass can be quiet. `_found_lost` also prints a notice as unsure without owing the pages.
- **Reproduced:** a wait ended and the pages were owed. A new watch on the same record had `pages_owed` False, also after three more ticks.
- **Scenario:** a worker is answered, and the driver restarts before its next pass. The pages keep "Waits for your answer" until a pass that is not quiet. R8 promises the current or next pass.
- **Fix:** start with `pages_owed = True` when the loaded record holds batches.

<!-- fr:journal kind=finding scope=plan id=l-errors-r16 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-errors-r16 · finding [open] (reviewer: in scope) · A failed publish command counts as a written page, so later quiet passes do not try again and the published board lacks the new wait

**l-errors-r16 · P3 · `X:497-498` with `X:410-418`: a failed `publish` counts as a written page** · `in`: new quiet-pass write
- **Wrong:** `_write_board` returns True whatever `publish` did, so `_write_owed` clears the debt.
- **Reproduced:** with a stub `publish` that failed, `pages_owed` was False afterwards.
- **Scenario:** you read the published board away from the host. A question opens, the quiet pass writes the page, and the upload fails once. Later quiet passes do not try again, so the published board lacks the wait until a pass that is not quiet.
- **Fix:** let `publish` report whether it worked, and keep the pages owed when it did not.

<!-- fr:journal kind=finding scope=plan id=l-errors-r17 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-errors-r17 · finding [open] (reviewer: in scope) · An alert command that cannot start is reported without the cause, and one that exits 0 but prints a non-UTF-8 byte raises UnicodeDecodeError and is reported as failed

**l-errors-r17 · P3 · `packages/fr/src/fr/triage/gitseam.py:1901-1907`: the alert command's failure hides its cause, and a success can read as a failure** · `in`: new function
- **Cause hidden:** a missing program and a file without execute permission both give `<name> could not be started` (reproduced). The operator cannot tell a wrong name from a wrong mode.
- **False failure:** `_run` decodes the output as text. A command that exited 0 but printed one non-UTF-8 byte raised `UnicodeDecodeError` (reproduced), although the docstring says "Never raises". By reading, the watch then reports "the alert command failed" for a command that worked.
- **Fix:** add the `strerror` of the `OSError` behind the `GitError`; it holds no argument. Discard the command's output, or read it as bytes.

<!-- fr:journal kind=finding scope=plan id=l-errors-r18 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-errors-r18 · finding [open] (reviewer: in scope) · A run step that can no longer be read is kept and shown as current, with no read time, because read_step swallows every error and step_read_at is never shown

**l-errors-r18 · P3 · `A:364-371`, `A:731-739`, `W:175-176`: a run step that can no longer be read is shown as current** · `in`: new fallback
- **Wrong:** `read_step` turns every error into None, and `_flown` then keeps the old step. `step_read_at` is stored but shown nowhere. The spec says a step is shown with the time it was read.
- **Reproduced:** a step was read once, then not for 10 hours. The card and `drive status` both said `working: implementing 10h 0m`.
- **Scenario:** a run file cannot be parsed after a change. The card says "implementing" while the run is in review, and nothing hints that the step is old.
- **Fix:** show the step's read time when it is older than the forge read, or drop the step after a limit.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-29T16:17:25+00:00 state=open review_scope=out same-as=l-security-r2 -->
### l-security-r3 · finding [open] (reviewer: out of scope) (same as l-security-r2) · A failed `publish` command still prints its full arguments, secrets included, to the console; only the new `alert` path names just the program and exit code (same as l-security-r2)

**l-security-r3 · P3 · `out` · `packages/fr/src/fr/triage/gitseam.py:1910` (`run_publish`), printed by `triage_kanban_cmd.py:793` (`publish`)**
- **Why `out`:** `run_publish` and its warning existed before this change, and the feature does not alter them.
- **What is wrong:** a failed `publish` command prints its full argument list to stderr.
- **Reproduced:** `run_publish` returned `` `false -H 'Authorization: Bearer SECRET'` failed in /tmp: exit 1 ``. The new `run_alert_command` returned only `false exited 1`.
- **Scenario:** a scope publishes its board with a token in an argument, and one upload fails. The token is then in the terminal's scrollback, or in any file that captures the driver's stderr.
- **Fix:** in a separate change, give `publish` the same "program and exit code" cause.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-simplicity-r13 · finding [open] (reviewer: in scope) · A driver restart forgets that the pages are owed: pages_owed starts False and _found_lost bypasses _commit, so quiet passes leave an open wait or an unsure notice off the pages until the next pass that is not quiet

**l-simplicity-r13 · P2 · `W:444`, `W:635-656`: a driver restart forgets that the pages are owed** · `in`: new code (an ordinary finding, partly outside this lens)
- **Wrong:** `pages_owed` lives only in memory and starts as False. `_found_lost` also changes the record and says a line without going through `_commit`. `_commit` calls itself "the one way the record moves on" and is where the pages become owed.
- **Scenario:** a wait opens while the driver sleeps between passes, and the driver restarts before the next page write. The new driver finds the wait already in the record, so nothing "moved", and quiet passes write no page. I ran the real drive this way with three quiet passes:
  - With an open wait already in the record, it wrote 0 boards and 0 pages, while each summary said `1 wait for your answer`.
  - With a notice cut by the restart, it said `reminder notice unsure` and again wrote 0 boards and 0 pages.
- **Effect:** R8 says the pages follow at the next pass, a quiet one included. Here they wait for the next pass that is not quiet; a full pass is due every 15 minutes.
- **Fix:** start with `pages_owed` true when the loaded record holds any wait. That costs one page write per start and covers both cases. Then correct `_commit`'s docstring, or send `_found_lost` through it.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r14 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-simplicity-r14 · finding [open] (reviewer: in scope) · The notice times are written twice: _NEXT hard-codes "reminder at 5m" and "escalation at 15m" beside LEVEL_AFTER, so changing the rule makes the notice text false

**l-simplicity-r14 · P3 · `A:595-599` and `A:435-439`: the notice times are written twice** · `in`: new code
- **Wrong:** `LEVEL_AFTER` holds the 5 and 15 minutes as the rule. `_NEXT` repeats them as the fixed texts `reminder at 5m` and `escalation at 15m`.
- **Scenario:** someone changes the escalation to 10 minutes in `LEVEL_AFTER`. Notices then go out at 10 minutes, but still tell the orchestrator "escalation at 15m".
- **Fix:** build the words from `LEVELS` and `LEVEL_AFTER`: the next level's name and its time, or `escalation` for the last level.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r15 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-simplicity-r15 · finding [open] (reviewer: in scope) · read_step rewrites drift.branch_cursors, and one unrelated run file that is not YAML hides the step of the batch

**l-simplicity-r15 · P3 · `W:157-178`: `read_step` rewrites `drift.branch_cursors`, and does it less well** · `in`: new duplicate
- **Wrong:** the repo already has a helper that returns the run cursors naming a branch (`packages/fr/src/fr/triage/drift.py:79`). `read_step` repeats its file filter and parsing, but one bad file ends the whole read.
- **Scenario:** under the `repo` placement the view holds every run file in the tree. I gave it a good cursor for the batch plus an unrelated file that is not YAML. `read_step` returned None, while `branch_cursors` still found the right cursor. The card then says "working" instead of "implementing" or "reviewing" until a cursor is read at the PR's head, and nothing says why.
- **Fix:** loop over `branch_cursors(view, branch, commit).values()`, then apply `cursor_position` and `fold_positions`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r16 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-simplicity-r16 · finding [open] (reviewer: in scope) · Unread sessions travel in a hidden attribute of the Observations dict subclass, so a runner or wrapper that returns the typed plain dict drops them with no warning

**l-simplicity-r16 · P3 · `packages/fr-dispatch/src/fr_dispatch/protocols.py:192-216`, `K:292-305`: unread sessions travel in a hidden attribute of a dict subclass** · `in`: new protocol
- **Wrong:** `observe_sessions` is typed as a plain `dict`, but the reasons for missing items sit on `Observations.unread`, which the caller finds with `isinstance`. `_observe` then turns this into a third form, `Seen | str` per item. The protocol is new, so there is no old caller to protect.
- **Scenario:** a second runner, or a wrapper that filters or copies the result, returns a plain dict as the type allows. The left-out sessions then give no warning in the watch. On the pages `failed` stays False and there is no note. That is the silence l-errors-r2 was about.
- **Fix:** return one mapping of item id to `SessionObservation | str`, the form `activity.Reader` already uses. Then delete `Observations` and the `isinstance` branch.

<!-- fr:journal kind=finding scope=plan id=l-tests-r12 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r12 · finding [open] (reviewer: in scope) · The run's step is tested only under the repo placement, which the batch engine refuses: reading it wrongly under quiet or stealth passes

**l-tests-r12: the run's step is tested only under the `repo` placement, which the batch engine refuses** (`session_watch.py:166`, `test_session_watch.py:303`), `in`: `read_step` is new.
- **Wrong:** the test's view has `placement = "repo"`. Real drivers serve only quiet and stealth repos, where the step must be read at the placement branch. The drive leg of `operator-waits.sh` is quiet, but it has no run cursor.
- **Survives:** always reading at `origin/<branch>`. On this repo's own quiet view, today's code gives `lens-review`; reading at `origin/<branch>` gives `None`.
- **Scenario:** a refactor drops the placement check. Every worker without a PR then shows plain "working", so implementing and reviewing can't be told apart (R1). `read_step` swallows the error, so nothing says so.
- **Fix:** add a quiet case that asserts `commit is None` and the step. Ideally also put a cursor on the `fr` branch in the scenario and check the card.

<!-- fr:journal kind=finding scope=plan id=l-tests-r13 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r13 · finding [open] (reviewer: in scope) · The guards that keep a watch failure from ending the driver have no test, and the test named for an exception in tick raises none there

**l-tests-r13: the guards that keep a watch failure from ending the driver have no test** (`session_watch.py:571`, `:993`; `triage_drive_loop.py:618`), `in`: R18 is new here.
- **Wrong:** `test_an_exception_in_tick_is_one_warning_and_the_next_tick_runs` (`test_session_watch.py:396`) raises nothing in `tick`. The save fails, and `_save` handles that itself.
- **Survives:** removing each of these guards:
  - the one in `tick`
  - the one in `publish_pass`
  - the one for a scope id that cannot be made
- **Scenario:** `observe` or `project` raises on odd state. With `--once --yes` the pass ends in a traceback, after it has already acted.
- **Fix:** make `activity.observe` raise once and assert one warning, then a good tick. Make `project` raise in a drive and assert that the pass still prints its summary. Make `scope_id` raise and assert that the drive runs without notices.

<!-- fr:journal kind=finding scope=plan id=l-tests-r14 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r14 · finding [open] (reviewer: in scope) · Nothing tests when an idle close-out session owes work, so one that never shows as stalled passes

**l-tests-r14: nothing tests when an idle close-out session owes work** (`session_watch.py:143`), `in`: `session_items` is new.
- **Survives:** passing `owes_from(False)` for the close-out. The only `owes_from` assertion is on a batch's own session.
- **Scenario:** a close-out session stops without its archive PR. Its card says "idle" for ever, never "stalled".
- **Fix:** project a landed batch with a runner close-out and assert its `owes_from` is the close-out time plus the threshold. Assert `None` once its archive PR exists.

<!-- fr:journal kind=finding scope=plan id=l-tests-r15 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r15 · finding [open] (reviewer: in scope) · No test stops the watch when the driver ends by an unexpected error: the thread may outlive drive.lock unseen

**l-tests-r15: no test stops the watch when the driver ends by an unexpected error** (`triage_drive_loop.py:726`), `in`: the spec says the thread stops "on every way out".
- **Wrong:** the lifecycle tests cover normal ends, a refusal, an interrupt and a lost supervisor. Each of these stops the watch before the last `finally`.
- **Survives:** replacing that `finally`'s `watch.stop()` with `pass`.
- **Scenario:** a pass raises. `drive.lock` is released while the thread still runs, so it can write the record or send a notice beside the next driver. The outcome of a notice in progress is also lost.
- **Fix:** add a `RuntimeError` case to the lifecycle tests and assert that `stop` comes before `unlock`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r16 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r16 · finding [open] (reviewer: in scope) · A seeded watch is never tested with a selection, so a first quiet pass that counts batches outside it passes

**l-tests-r16: a seeded watch is never tested with a selection of batches** (`session_watch.py:272`), `in`: `seed` is new.
- **Wrong:** the selection test runs a full pass, which sets the counted batches itself. The seeded quiet-pass test selects nothing.
- **Survives:** ignoring `named` in `offline_flights`.
- **Scenario:** `drive b2` starts with no record and its first pass is quiet. The line says "in flight 1" but its groups also count b1, which breaks R3.
- **Fix:** repeat the seeded quiet-pass test with two batches and `b2` selected.

<!-- fr:journal kind=finding scope=plan id=l-tests-r17 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r17 · finding [open] (reviewer: in scope) · No test publishes one batch twice before a tick or changes counted on a carried one: a new session there can be dropped unseen

**l-tests-r17: the new sessions and count of a repo that was not read are only partly tested** (`session_watch.py:399`, `activity.py:352`), `in`: both merges are new.
- **Wrong:** `test_two_publications_before_a_tick_are_merged_per_repo` never publishes the same batch twice.
- **Survives:**
  - dropping the second publication's sessions for a batch already waiting to be taken
  - not updating `counted` for a carried batch
- **Scenario:** a pass publishes a batch, then starts another session for it before the next tick while its repo is carried. The new session is not watched until a later pass, so its question gets no notice.
- **Fix:** publish one batch twice before a tick, the second time unread, with a conflict session and another `counted`. Assert both on the record.

<!-- fr:journal kind=finding scope=plan id=l-tests-r18 created=2026-12-29T16:17:25+00:00 state=open review_scope=in -->
### l-tests-r18 · finding [open] (reviewer: in scope) · An alert command whose thread cannot start has no test: counting it as run passes, and the alarm is lost

**l-tests-r18: an alert command whose thread cannot start has no test** (`session_watch.py:722`, `:805`), `in`: the `dropped` state is new.
- **Wrong:** `test_a_sender_thread_that_cannot_start_is_an_undelivered_notice` covers only the send.
- **Survives:** recording a command that never started as run.
- **Scenario:** the host is short of threads during an escalation with a lost orchestrator. The command never ran but counts as run for that level, so the operator's last alarm is lost.
- **Fix:** fail the thread start for the alert job only. Assert one warning, `alerted` still unset, and one run on a later tick.

<!-- fr:journal kind=review scope=plan id=lens-review-2 created=2026-12-29T16:17:25+00:00 -->
### lens-review-2 · review · lens review: 21 new findings in scope, all fixed; one out of scope

Findings: l-docs-accuracy-r10, l-docs-accuracy-r11, l-docs-accuracy-r12, l-docs-accuracy-r13, l-errors-r13, l-errors-r14, l-errors-r15, l-errors-r16, l-errors-r17, l-errors-r18, l-security-r3, l-simplicity-r13, l-simplicity-r14, l-simplicity-r15, l-simplicity-r16, l-tests-r12, l-tests-r13, l-tests-r14, l-tests-r15, l-tests-r16, l-tests-r17, l-tests-r18. The first issue of this review was abandoned after its fix check named a change outside its findings; five fresh reviewers then answered every earlier finding as fixed, except l-errors-r2, which came back as l-errors-r13. LensFixCheckTwo confirmed the 21 as fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The pages and the skill say a quiet pass renders no page, but it now writes the Batches and Backlog pages after a wait or notice changed

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage.md still says every card's dwell line ends in "waits for ...", which the facts replace for a batch in flight

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The fr-triage skill and its two copies still say SIGKILL after 10 s; the supervisor now waits 80 s

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The docs promise that a question's text never reaches the pages, but a cloud session's text is still shown on the Backlog

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: herdr-control-sessions.md says fr has no capture of omp's screen and cannot see a draft, against its own new section and the code

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: The fact table and the text disagree on a failed read, and the five-minute limit after which a fact becomes unknown is not documented

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: shape.md shows the notice thread saving the outcome and running the alert before waking the watcher; the watcher saves it and starts the alert as a later job

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: fr-wave-driver.md says drive status always lists each batch's activity, but with another host's lease it only names that host

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: The two guides describe activity.py, session_watch.py, supervise.py and the alert setting without covering those files, so fr docs check will not flag them

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A failed save while settling a cut intent at the driver's start leaves `sending` set, so that wait gets no further notice or alert until a restart

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: One unreadable terminal makes session_notes raise and discards the statuses already read for every other session on the pages

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: The shape's sequence diagram says the notice thread saves the outcome and runs the alert, but the watcher's next tick does the save and starts the alert

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r12 -->
### l-errors-r12-resolved · finding [fixed] · resolves l-errors-r12: When the save of the last notice's outcome fails at the stop, stop() ignores it: the warning says no notice goes out, or nothing at all when that cause was already said, and the "last notice's outcome was not saved" branch can no longer run

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: A runner that fails to load is skipped silently by the watch, with its reason cached and never retried

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: A non-HcError failure before the send is recorded as unsure, so a notice that was never typed is not sent again at its level

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: Watch warnings are never re-armed after a success, so later alert failures are silent, while a failed save warns on every tick because of its random temp name

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: Notice reasons for a timeout or a missing hc read "(error)" or "(None)" and hide the cause

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The breakdown never says that no session was read for five minutes and shows old waits as current

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A session watch thread that cannot start raises out of _run_driver and ends the driver

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: A failed page write on a pass clears pages_owed, so later quiet passes do not write the pages again

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The free-text `where` label reaches the orchestrator's prompt, the alert command and the terminal with newlines and control characters intact, so a worker can forge lines in fr's notice

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: SessionWatch.tick does seven jobs in one 60-line try with four linked locals, and _finish repeats its settle-save-say sequence

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r10 -->
### l-simplicity-r10-resolved · finding [fixed] · resolves l-simplicity-r10: _owes_from calls idle_session with a year-9999 clock and a made-up status, then adds the threshold back, instead of a shared owed-since function

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r11 -->
### l-simplicity-r11-resolved · finding [fixed] · resolves l-simplicity-r11: The operator-waits scenario fixture holds two copies of its setup, one per phase, and _until is copied into three test files

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r12 -->
### l-simplicity-r12-resolved · finding [fixed] · resolves l-simplicity-r12: The shape file's sequence diagram says the notice thread saves the outcome and runs the alert, but the watcher does the saving and starts a second thread

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: counted_ids re-implements drive_pass's in-flight rule, and the executor infers unstarted dispatches from a counter; return the id set on Pass

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: SessionWatch._read has an unreachable reader-load fallback that would load a runner in the watcher thread, against the recorded decision

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: Half of _closing is always true, since its only caller already requires a closeout or archive-conflict item

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: session_reader and orchestrator_alerter are parallel copies that give SessionWatch two loaders and two caches for one runner

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: The carried-repo flight merge rule is written twice, in session_watch._merged and activity._flown

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: Four builders describe the same wait, and notice_text rebuilds the tab and command wording instead of using locator

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: _completed_facts looks itself up in _FACTS and reruns every function above it, so table order is hidden logic

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: Misleading leftovers: a false import-cycle comment, the misnamed _never, a duplicate status set with a dead check, and two WorkItem builders

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The driver's own wiring of the alert command, and its run in the watcher's thread, have no test: dropping it leaves the tests green

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: No notice test uses two runners, so choosing the wrong runner's alerter passes

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r11-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r11 -->
### l-tests-r11-resolved · finding [fixed] · resolves l-tests-r11: operator-waits.sh runs no driver pass, though the spec says it covers a quiet pass

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Nothing tests that publish_pass marks unread, carried and refused repos as unread, so R4's rule can break unseen

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test has a shell in front while hc still reports an agent: without the foreground check a notice is typed into a shell

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No test has a multi-line omp draft with a blank first row: a first-row-only check would type over it

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: Ages without a runner time are tested only at the first look: an age that resets on every tick passes

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: A notice outcome saved by stop(), and an alerter or alert command that raises, have no test

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: A block without a reason, a changed reason and which ended waits the cap keeps are untested

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: The finished labelled terminal test never reaches its branch, because the fake ls hides finished terminals

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: Nothing tests that a changed notice outcome makes a quiet pass rewrite the pages

Fixed before 5c6d7c89c0; confirmed by the second review's prior-findings answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: fr-triage.md gives `waits for tester 45m` as a card's dwell line, which no card can show; the code prints `waits for you 45m`

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: fr-wave-driver.md says a quiet pass prints what the sessions do and writes the pages after a wait changed, also for the cloud driver, which has no session watch and does neither

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r12 -->
### l-docs-accuracy-r12-resolved · finding [fixed] · resolves l-docs-accuracy-r12: AGENTS.md says no page holds a session's text, but the Backlog shows a blocked cloud session's text, as the user pages now say

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-docs-accuracy-r13 -->
### l-docs-accuracy-r13-resolved · finding [fixed] · resolves l-docs-accuracy-r13: dispatch-lifecycle.md leaves out how a SessionObserver reports the sessions it could not read (Observations.unread, or raising), so a runner written from it fails without a cause

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r13 -->
### l-errors-r13-resolved · finding [fixed] · resolves l-errors-r13: The Backlog page drops the notes of a failed session read: with hc down and no activity record it shows no wait and no note, and with a record it gives no cause (same as l-errors-r2)

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r14-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r14 -->
### l-errors-r14-resolved · finding [fixed] · resolves l-errors-r14: With --once --yes, a failed save of a sent notice's outcome is ignored by stop(): the only warning says no notice goes out, and the next start calls the delivered notice unsure

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r15-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r15 -->
### l-errors-r15-resolved · finding [fixed] · resolves l-errors-r15: pages_owed is only in memory, so a driver restart before the next pass forgets it and quiet passes leave an ended or changed wait wrong on the pages

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r16-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r16 -->
### l-errors-r16-resolved · finding [fixed] · resolves l-errors-r16: A failed publish command counts as a written page, so later quiet passes do not try again and the published board lacks the new wait

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r17-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r17 -->
### l-errors-r17-resolved · finding [fixed] · resolves l-errors-r17: An alert command that cannot start is reported without the cause, and one that exits 0 but prints a non-UTF-8 byte raises UnicodeDecodeError and is reported as failed

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r18-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-errors-r18 -->
### l-errors-r18-resolved · finding [fixed] · resolves l-errors-r18: A run step that can no longer be read is kept and shown as current, with no read time, because read_step swallows every error and step_read_at is never shown

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-29T16:17:25+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: A failed `publish` command still prints its full arguments, secrets included, to the console; only the new `alert` path names just the program and exit code (same as l-security-r2)

`run_publish` and its warning existed before this change, which does not alter them. A failed `publish` command prints its full arguments to the console; the new `alert` command names only its program and exit code.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r13 -->
### l-simplicity-r13-resolved · finding [fixed] · resolves l-simplicity-r13: A driver restart forgets that the pages are owed: pages_owed starts False and _found_lost bypasses _commit, so quiet passes leave an open wait or an unsure notice off the pages until the next pass that is not quiet

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r14-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r14 -->
### l-simplicity-r14-resolved · finding [fixed] · resolves l-simplicity-r14: The notice times are written twice: _NEXT hard-codes "reminder at 5m" and "escalation at 15m" beside LEVEL_AFTER, so changing the rule makes the notice text false

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r15-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r15 -->
### l-simplicity-r15-resolved · finding [fixed] · resolves l-simplicity-r15: read_step rewrites drift.branch_cursors, and one unrelated run file that is not YAML hides the step of the batch

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r16-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-simplicity-r16 -->
### l-simplicity-r16-resolved · finding [fixed] · resolves l-simplicity-r16: Unread sessions travel in a hidden attribute of the Observations dict subclass, so a runner or wrapper that returns the typed plain dict drops them with no warning

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r12-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r12 -->
### l-tests-r12-resolved · finding [fixed] · resolves l-tests-r12: The run's step is tested only under the repo placement, which the batch engine refuses: reading it wrongly under quiet or stealth passes

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r13-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r13 -->
### l-tests-r13-resolved · finding [fixed] · resolves l-tests-r13: The guards that keep a watch failure from ending the driver have no test, and the test named for an exception in tick raises none there

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r14-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r14 -->
### l-tests-r14-resolved · finding [fixed] · resolves l-tests-r14: Nothing tests when an idle close-out session owes work, so one that never shows as stalled passes

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r15-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r15 -->
### l-tests-r15-resolved · finding [fixed] · resolves l-tests-r15: No test stops the watch when the driver ends by an unexpected error: the thread may outlive drive.lock unseen

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r16-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r16 -->
### l-tests-r16-resolved · finding [fixed] · resolves l-tests-r16: A seeded watch is never tested with a selection, so a first quiet pass that counts batches outside it passes

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r17-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r17 -->
### l-tests-r17-resolved · finding [fixed] · resolves l-tests-r17: No test publishes one batch twice before a tick or changes counted on a carried one: a new session there can be dropped unseen

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r18-resolved created=2026-12-29T16:17:25+00:00 state=fixed resolves=l-tests-r18 -->
### l-tests-r18-resolved · finding [fixed] · resolves l-tests-r18: An alert command whose thread cannot start has no test: counting it as run passes, and the alarm is lost

Fixed before 5c6d7c89c0; confirmed by LensFixCheckTwo, round 2.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-29T16:35:50+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/2332 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2332] · resolves l-security-r3: A failed `publish` command still prints its full arguments, secrets included, to the console; only the new `alert` path names just the program and exit code (same as l-security-r2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2332.

<!-- fr:journal kind=finding scope=plan id=handback-r1 created=2026-12-29T20:10:04+00:00 state=open review_scope=in -->
### handback-r1 · finding [open] (reviewer: in scope) · With fr's own omp extension active its footer is a second line below the box, so an empty box read as unknown and no notice could reach the orchestrator

Found by the orchestrator's review of PR #2327 at 6dc46fd522: input_empty wanted exactly one line below omp's box.

<!-- fr:journal kind=finding scope=plan id=handback-r1-resolved created=2026-12-29T20:10:22+00:00 state=fixed resolves=handback-r1 -->
### handback-r1-resolved · finding [fixed] · resolves handback-r1: With fr's own omp extension active its footer is a second line below the box, so an empty box read as unknown and no notice could reach the orchestrator

input_empty knows fr's own footer line exactly; any other text there stays unknown. Fresh review by FooterFixReview: correct, three small notes fixed. Read-only check on a real super-fr omp terminal: empty box True, a box with text False.
