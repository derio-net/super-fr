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

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-1 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-1 · finding [open] (reviewer: in scope) · The driver's page loses the ask hold of a carried repo and shows its PR as merging next, with no note (phase 1)

high · in scope: R3 and R5 are broken on the driver's own pages · `triage/wave_driver_snapshot.py:393`
- **Wrong:** `board_reads()` takes holds from the per-pass `_under_ask` cache. A paced pass skips carried repos in `_wave_queue_reads`, so the cache has no entry for them. No note says so either.
- **Case:** the clone says `git.push: ask`, PR #20's approval is recorded, and I called `snapshot(..., carried={REPO})`. The result was `holds={}`, `notes=()`, and the card read "Approved, merges next" with `ready={'x'}`. A live read of the same state says "queue held: git.push: ask".
- **Also for a carried repo:** a cancelled-only red PR falls back to a `failing-ci` Need. An unrecorded label reads "not read" with no page note.
- **Fix:** in `board_reads()`, ask for the hold of every repo with a configured queue and an open batch PR. That is a local settings read with no forge call. Keep the last re-run and approval answers for a carried repo at an unchanged head, and add a note for anything the pass did not read.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-2 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-2 · finding [open] (reviewer: in scope) · After a pass that raises in snapshot(), the stop render mixes the old snapshot with empty holds and shows a held PR as merging next (phase 1)

high · in scope: same cache, on the stop path · `wave_driver_snapshot.py:393`, `wave_driver_execute.py:217`, `triage_drive_loop.py:547`
- **Wrong:** a pass resets `_under_ask` before `snapshot()`. If the snapshot raises, `_board_snap` is still the previous pass's while the holds are empty. `_stop` then renders the board from that mix.
- **Case:** pass N shows "queue held". In pass N+1 `pr_view` raises `ForgeReadError`, and the page answers become "Approved, merges next" with `holds=[]`. I ran the snapshot and `board_reads()` steps; that `_stop` renders from them is from reading the code.
- **Fix:** build the `BoardReads` record once, when a snapshot succeeds, and store that. Clear it at pass start, or have `_stop` pass `reads=None` so the page reads live.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-3 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-3 · finding [open] (reviewer: in scope) · BoardReads.counted turns the driver's Waiting, Void, Held or other-head verdict into a counted approval (phase 1)

medium · in scope: the driver's judged approval is dropped · `board_reads.py:64` (`counted`)
- **Wrong:** any answer that is not `Unlabelled` returns the facts' `First`. A driver verdict of `Waiting` (conflict seen live, not in the facts), `Void` or `Held` therefore counts as approved. The head is not compared either.
- **Case:** `approvals={"x": Waiting("sha-20", "conflicts with main")}` gives "Approved, merges next" and `ready={'x'}`. `First("OLDHEAD")` does the same.
- **Fix:** count only a `First` at the same head. Return the driver's other verdicts as they are, cleaned, and treat a head mismatch as `NOT_READ`.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-4 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-4 · finding [open] (reviewer: in scope) · A gate-list failure gives a note ending in "None" because _Remembered sees only client errors (phase 1)

medium · in scope: R5 wants the reason, and it is lost · `board_reads.py:194`
- **Wrong:** the note prints `watched.error`, which only sees failures raised by the client. When the gate list fails (git or `.fr/ci.yaml`), `read_verdict` swallows it.
- **Case:** a clone path that does not exist, or `gate_checks: 5` in `.fr/ci.yaml`. The note ends "…is unknown and it shows red: None".
- **Fix:** capture the exception in the `gates` callable too, or take the cause from the `say` line that is discarded today.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-5 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-5 · finding [open] (reviewer: in scope) · A held repo's PR in a standing combination still reads "in train" in the queue line and queue list (phase 1)

medium · in scope: R3 says no surface shows a held repo's PR as queued · `wave_queue.py:1520`, `:1532`
- **Wrong:** `_state_of` returns `in train … slot k` before it looks at the hold. The verdict and the queue list then disagree.
- **Case:** a record with `a` built in slot 1, plus a hold. The queue line says "a in train m0m0… slot 1" while the readiness of `a` is `queue-held`. The R36a "waiting: gates of wave N" return sits before the hold as well (read in the code, not run).
- **Fix:** with `config.hold` set, return `waiting: <hold>` for open entries before both checks. Keep `landed`.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-6 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-6 · finding [open] (reviewer: in scope) · A PR the driver re-runs stays in the Reviewer lane as needs-you with "fix the failing checks", while no Need exists (phase 1)

medium · in scope: card, lane and Need disagree under R2 · `kanban.py` `_card`, `lanes.py`, `readiness.py`
- **Wrong:** a delivered PR with a `rerun` or `wait` verdict has no Need, but its card stays in "Needs you · Reviewer".
- **Case:** `RerunVerdict("wait")` gives column `needs-reviewer`, `needs_you=True`, wait `you/reviewer`, whose move "the session, working" and next action "fix the failing checks". The hint says the driver is waiting on the re-run, and `needs_you()` returns nothing.
- **Fix:** let `lane_of` skip the Reviewer lane while the driver owns the re-run. Have readiness name the driver as mover, with "re-run CI" or "wait for the re-run" as the next action.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-7 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-7 · finding [open] (reviewer: in scope) · The watch writes pacing.json on a rate limit after a driver has started, without looking for it (phase 1)

low · in scope: R10 says no pacing state · `triage_kanban_cmd.py:830`
- **Wrong:** if the collect fails on a rate limit after a driver has started, the watch calls `pacer.rate_limited()` without looking for the driver. That writes `pacing.json`, which the driver shares.
- **Case:** the lock appears during a collect that raises "API rate limit exceeded". `pacing.json` changed, and the "now holds the lock" line was not printed.
- **Fix:** call `driver_holds()` first in that `except` branch.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-8 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-8 · finding [open] (reviewer: in scope) · Notes are one per PR and can span lines, not one line per cause (phase 1)

low · in scope: R5 and the docs promise one line per cause · `board_reads.py`, `note()` and its callers
- **Wrong:** each note names its PR, so the de-duplication never merges anything. Line breaks in the error also survive.
- **Case:** one failed permission read for one login across five PRs gives 5 notes. A three-line `GhError` gives a three-line note, so `fr triage queue list` would print three stderr lines.
- **Fix:** group by repo and cause, list the PRs in one note, and pass the error through `one_line`.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-9 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-9 · finding [open] (reviewer: in scope) · The approve-pr Need for an uncounted label gives a contradictory or needless instruction (phase 1)

low · in scope: the new Need gives the wrong instruction · `views.py:477`
- **Wrong:** the text always ends "an account with write permission labels it approved-fr to merge", but the label is already on the PR.
- **Case:** with a triage-permission adder it first says to remove the label and add it again, then says to label it. With a failed read (HTTP 502) it asks for a label when the existing one may be valid.
- **Fix:** for an untrusted adder, end with the reason's own remedy. For an unread one, say that the approval could not be checked.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-10 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-10 · finding [open] (reviewer: in scope) · fr triage admit 5 tells the operator to use --repo, which admit does not have (phase 1)

low · in scope: the shared parser names an option `admit` lacks · `issue_ref.py:84`
- **Case:** `fr triage admit 5` prints "5: a bare number needs --repo owner/repo". `admit` has no `--repo`; it used to say to give `owner/repo#n` or the URL.
- **Fix:** word the refusal so it fits both commands, or let the caller supply the hint.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-11 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-11 · finding [open] (reviewer: in scope) · _approvals scans the whole queue once per approval instead of using a lookup (phase 1)

low · in scope: quadratic where a lookup would do · `board_reads.py:144`
- **Wrong:** `next(e.pr for e in queue if e.batch.id == bid)` scans the queue once per approval. By reading only; the queue is small in practice.
- **Fix:** build `{e.batch.id: e.pr}` once.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-12 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-a-12 · finding [open] (reviewer: in scope) · Tests hand-set the driver's state and raise only through the client, so they miss r1, r2 and r4; the shared_paths count test is vacuous (phase 1)

low · in scope: tests that miss r1, r2 and r4
- `test_the_drivers_answers_are_its_own_snapshots` sets `_board_snap` and `_under_ask` by hand, so no test covers a carried repo or a raised pass.
- The refused-read tests raise only through the client, never from the gate list.
- `test_shared_paths_never_compares_each_pair` counts calls to `path_match.same_file`, a name the module no longer has. An inlined pairwise loop would pass it.
- **Fix:** drive `snapshot()` with `carried`, and once with a raising client. Add a bad `.fr/ci.yaml` case. Count suffix lookups or comparisons another way.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-13 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=out -->
### earlier-review-a-13 · finding [open] (reviewer: out of scope) · A long unbroken repo name or release string in the report's heading or release line widens the Batches page past 390px (phase 1)

low · out of scope: the heading, not the table, and older than this change · `kanban_render.py` `report_table`
- **Case:** a repo name with 60 unbroken characters makes the Batches page 990px wide at a 390px viewport. A 90-character unbroken release string makes it 465px. History is unaffected.
- **Fix:** `overflow-wrap: anywhere` on the report's `h3` and `.meta`.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-14 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=out -->
### earlier-review-a-14 · finding [open] (reviewer: out of scope) · An issue number of thousands of digits raises an uncaught ValueError (phase 1)

low · out of scope: the old regexes did the same · `issue_ref.py`, `int(...)`
- **Case:** `o/r#` followed by 5,000 digits raises a bare `ValueError` from the parser, which neither command catches.
- **Fix:** bound the number's length in the regex.

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1-review-1 · review · independent phase review: 14 findings (phase 1)

PhaseReviewer raised p1-r1 to p1-r14 (12 in scope, 2 out) on 97d9262350. It ran 386 tests of nine files, probes for each finding, and its own browser pass at 390px, 320px and 1400px. Fixes are in 610bc6b685 and the commit after it.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-1 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-1 · finding [open] (reviewer: in scope) · A pass that fails in the collect or settle keeps the last pass's answers, so the stop page can show a PR whose label was removed as "Approved, merges next" (phase 1)

A pass that fails in the collect or settle keeps the last pass's answers, so the stop page can show a PR whose label was removed as "Approved, merges next"

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-2 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-2 · finding [open] (reviewer: in scope) · The driver's page shows a trusted label on a batch it did not select as not counted, with no note and a false "next render reads it again" (phase 1)

The driver's page shows a trusted label on a batch it did not select as not counted, with no note and a false "next render reads it again"

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-3 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-3 · finding [open] (reviewer: in scope) · An unselected batch red on cancelled jobs loses its failing-ci Need and says the driver re-runs CI, which the driver never does (phase 1)

An unselected batch red on cancelled jobs loses its failing-ci Need and says the driver re-runs CI, which the driver never does

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-4 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-4 · finding [open] (reviewer: in scope) · The carried-repo note says the facts' answers are used while a first label is not counted, and appears for PRs where no answer matters (phase 1)

The carried-repo note says the facts' answers are used while a first label is not counted, and appears for PRs where no answer matters

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-5 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-5 · finding [open] (reviewer: in scope) · A re-run read the forge refused leaves no note on the driver's own pages (phase 1)

A re-run read the forge refused leaves no note on the driver's own pages

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-6 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-6 · finding [open] (reviewer: in scope) · The conftest default for board reads gives no heads, so every first label is uncounted in page tests, against its own docstring (phase 1)

The conftest default for board reads gives no heads, so every first label is uncounted in page tests, against its own docstring

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-7 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-7 · finding [open] (reviewer: in scope) · On History at 390px a long repo name or release string is still cut off, because it wraps at the 542px cell and not the screen (phase 1)

On History at 390px a long repo name or release string is still cut off, because it wraps at the 542px cell and not the screen

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-8 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-b-8 · finding [open] (reviewer: in scope) · For an uncounted label the card's next action still says to label the PR, and the Need gives its remedy twice (phase 1)

For an uncounted label the card's next action still says to label the PR, and the Need gives its remedy twice

<!-- fr:journal kind=review scope=plan id=p1b-review created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1b-review · review · independent phase review b: 8 findings (phase 1)

PhaseReviewerB reviewed the phase and the fixes of the review before it, ran the related tests and its own browser pass at 390px, and raised 8 findings.

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-1 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-c-1 · finding [open] (reviewer: in scope) · In a repo held by ask settings, every open PR's card reads "needs you: queue held" and waits on the operator, even while its session works or the driver re-runs its CI (phase 1)

In a repo held by ask settings, every open PR's card reads "needs you: queue held" and waits on the operator, even while its session works or the driver re-runs its CI

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-2 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-c-2 · finding [open] (reviewer: in scope) · With an unresponsive forge the render waits the full 120s timeout once per labelled or red PR, and gives one note per PR instead of one per cause (phase 1)

With an unresponsive forge the render waits the full 120s timeout once per labelled or red PR, and gives one note per PR instead of one per cause

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-3 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-c-3 · finding [open] (reviewer: in scope) · A clone path that no longer exists reads as no hold and gives no note, so an approved PR shows as merging next (phase 1)

A clone path that no longer exists reads as no hold and gives no note, so an approved PR shows as merging next

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-4 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-c-4 · finding [open] (reviewer: in scope) · The docs stamp for fr-wave-driver.md and the drive_snapshot docstring still say the driver hands its pass's answers to its pages (phase 1)

The docs stamp for fr-wave-driver.md and the drive_snapshot docstring still say the driver hands its pass's answers to its pages

<!-- fr:journal kind=review scope=plan id=p1c-review created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1c-review · review · independent phase review c: 4 findings (phase 1)

PhaseReviewerC reviewed the phase and the fixes of the review before it, ran the related tests and its own browser pass at 390px, and raised 4 findings.

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-1 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-d-1 · finding [open] (reviewer: in scope) · In a repo held by ask settings, an approved green PR the queue ejected at its head reads "needs you: queue held" and waits on the operator while its session works (phase 1)

In a repo held by ask settings, an approved green PR the queue ejected at its head reads "needs you: queue held" and waits on the operator while its session works

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-2 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-d-2 · finding [open] (reviewer: in scope) · In a held repo a red, pending, re-run or conflicting PR's card says "Whose move: the operator, look at the PR" while its wait names the agent, CI or the queue (phase 1)

In a held repo a red, pending, re-run or conflicting PR's card says "Whose move: the operator, look at the PR" while its wait names the agent, CI or the queue

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-3 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-d-3 · finding [open] (reviewer: in scope) · Offline (gh's "error connecting to"), HTTP 401 and GraphQL rate-limit failures do not mark the forge down, so every PR is still asked and each labelled PR gets its own note (phase 1)

Offline (gh's "error connecting to"), HTTP 401 and GraphQL rate-limit failures do not mark the forge down, so every PR is still asked and each labelled PR gets its own note

<!-- fr:journal kind=review scope=plan id=p1d-review created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1d-review · review · independent phase review d: 3 findings (phase 1)

PhaseReviewerD reviewed the phase and the fixes of the review before it, ran the related tests and its own browser pass at 390px, and raised 3 findings.

<!-- fr:journal kind=finding scope=plan id=earlier-review-e-1 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-e-1 · finding [open] (reviewer: in scope) · In a held repo a PR in an open train that is red, conflicting, CI-pending or re-running still reads as stopped only by the hold: the card waits on the operator and the queue line hides its real state (phase 1)

In a held repo a PR in an open train that is red, conflicting, CI-pending or re-running still reads as stopped only by the hold: the card waits on the operator and the queue line hides its real state

<!-- fr:journal kind=finding scope=plan id=earlier-review-e-2 created=2026-12-25T10:01:25+00:00 phase=1 state=open review_scope=in -->
### earlier-review-e-2 · finding [open] (reviewer: in scope) · In a held repo an approved PR that is ejected or on the post-merge-gate waiting list shows "awaiting review", and the waiting one names the operator as mover while its card waits for the queue (phase 1)

In a held repo an approved PR that is ejected or on the post-merge-gate waiting list shows "awaiting review", and the waiting one names the operator as mover while its card waits for the queue

<!-- fr:journal kind=review scope=plan id=p1e-review created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1e-review · review · independent phase review e: 2 findings (phase 1)

PhaseReviewerE reviewed the phase and the fixes of the review before it, ran the related tests and its own browser pass at 390px, and raised 2 findings.

<!-- fr:journal kind=review scope=plan id=p1f-review created=2026-12-25T10:01:25+00:00 phase=1 -->
### p1f-review · review · independent phase review f: 0 findings (phase 1)

PhaseReviewerF reviewed the phase and the fixes of the review before it, ran the related tests and its own browser pass at 390px, and raised 0 findings.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-1-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-1 -->
### earlier-review-a-1-resolved · finding [fixed] · resolves earlier-review-a-1: The driver's page loses the ask hold of a carried repo and shows its PR as merging next, with no note (phase 1)

Reworked after the second review: the driver hands nothing over. Every render reads its own answers on the facts it draws, through the clones it was given.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-2-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-2 -->
### earlier-review-a-2-resolved · finding [fixed] · resolves earlier-review-a-2: After a pass that raises in snapshot(), the stop render mixes the old snapshot with empty holds and shows a held PR as merging next (phase 1)

Reworked after the second review: no answer outlives a render, so a pass that raises leaves none.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-3-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-3 -->
### earlier-review-a-3-resolved · finding [fixed] · resolves earlier-review-a-3: BoardReads.counted turns the driver's Waiting, Void, Held or other-head verdict into a counted approval (phase 1)

Reworked after the second review: answers and facts are of one render, so no head is compared.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-4-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-4 -->
### earlier-review-a-4-resolved · finding [fixed] · resolves earlier-review-a-4: A gate-list failure gives a note ending in "None" because _Remembered sees only client errors (phase 1)

The gate list's own failure is kept and printed.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-5-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-5 -->
### earlier-review-a-5-resolved · finding [fixed] · resolves earlier-review-a-5: A held repo's PR in a standing combination still reads "in train" in the queue line and queue list (phase 1)

A hold comes before the train and the waiting list in an entry's state.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-6-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-6 -->
### earlier-review-a-6-resolved · finding [fixed] · resolves earlier-review-a-6: A PR the driver re-runs stays in the Reviewer lane as needs-you with "fix the failing checks", while no Need exists (phase 1)

lane_of leaves the Reviewer lane while the driver re-runs CI; readiness names the driver as the mover.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-7-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-7 -->
### earlier-review-a-7-resolved · finding [fixed] · resolves earlier-review-a-7: The watch writes pacing.json on a rate limit after a driver has started, without looking for it (phase 1)

The watch looks for a driver before it records a rate limit.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-8-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-8 -->
### earlier-review-a-8-resolved · finding [fixed] · resolves earlier-review-a-8: Notes are one per PR and can span lines, not one line per cause (phase 1)

One note per repo and cause, listing its PRs, on one line.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-9-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-9 -->
### earlier-review-a-9-resolved · finding [fixed] · resolves earlier-review-a-9: The approve-pr Need for an uncounted label gives a contradictory or needless instruction (phase 1)

The Need tells an uncounted label's remedy, or that it could not be checked.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-10-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-10 -->
### earlier-review-a-10-resolved · finding [fixed] · resolves earlier-review-a-10: fr triage admit 5 tells the operator to use --repo, which admit does not have (phase 1)

The refusal fits both commands.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-11-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-11 -->
### earlier-review-a-11-resolved · finding [fixed] · resolves earlier-review-a-11: _approvals scans the whole queue once per approval instead of using a lookup (phase 1)

A lookup built once.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-12-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-12 -->
### earlier-review-a-12-resolved · finding [fixed] · resolves earlier-review-a-12: Tests hand-set the driver's state and raise only through the client, so they miss r1, r2 and r4; the shared_paths count test is vacuous (phase 1)

The driver's pages are tested through its checkouts; the gate-list failure has a test; the shared_paths test counts lookups.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-13-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-13 -->
### earlier-review-a-13-resolved · finding [fixed] · resolves earlier-review-a-13: A long unbroken repo name or release string in the report's heading or release line widens the Batches page past 390px (phase 1)

The reviewer tags it out; the operator asked for the fix here, in the question round before this record. The report's heading and release line wrap to the screen.

<!-- fr:journal kind=finding scope=plan id=earlier-review-a-14-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-a-14 -->
### earlier-review-a-14-resolved · finding [fixed] · resolves earlier-review-a-14: An issue number of thousands of digits raises an uncaught ValueError (phase 1)

The reviewer tags it out; the operator asked for the fix here, in the question round before this record. The issue number has a bound.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-1-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-1 -->
### earlier-review-b-1-resolved · finding [fixed] · resolves earlier-review-b-1: A pass that fails in the collect or settle keeps the last pass's answers, so the stop page can show a PR whose label was removed as "Approved, merges next" (phase 1)

The driver no longer keeps or hands over answers.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-2-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-2 -->
### earlier-review-b-2-resolved · finding [fixed] · resolves earlier-review-b-2: The driver's page shows a trusted label on a batch it did not select as not counted, with no note and a false "next render reads it again" (phase 1)

Every render reads the label's adder itself, selected batch or not.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-3-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-3 -->
### earlier-review-b-3-resolved · finding [fixed] · resolves earlier-review-b-3: An unselected batch red on cancelled jobs loses its failing-ci Need and says the driver re-runs CI, which the driver never does (phase 1)

Re-runs are read only for batches the driver selects.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-4-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-4 -->
### earlier-review-b-4-resolved · finding [fixed] · resolves earlier-review-b-4: The carried-repo note says the facts' answers are used while a first label is not counted, and appears for PRs where no answer matters (phase 1)

The carried-repo note is gone with the hand-over.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-5-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-5 -->
### earlier-review-b-5-resolved · finding [fixed] · resolves earlier-review-b-5: A re-run read the forge refused leaves no note on the driver's own pages (phase 1)

Every render writes its own notes, the driver's pages too.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-6-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-6 -->
### earlier-review-b-6-resolved · finding [fixed] · resolves earlier-review-b-6: The conftest default for board reads gives no heads, so every first label is uncounted in page tests, against its own docstring (phase 1)

The conftest stub gives no answers and says so.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-7-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-7 -->
### earlier-review-b-7-resolved · finding [fixed] · resolves earlier-review-b-7: On History at 390px a long repo name or release string is still cut off, because it wraps at the 542px cell and not the screen (phase 1)

The text wraps at the screen, not at the cell.

<!-- fr:journal kind=finding scope=plan id=earlier-review-b-8-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-b-8 -->
### earlier-review-b-8-resolved · finding [fixed] · resolves earlier-review-b-8: For an uncounted label the card's next action still says to label the PR, and the Need gives its remedy twice (phase 1)

The next action and the Need name one remedy.

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-1-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-c-1 -->
### earlier-review-c-1-resolved · finding [fixed] · resolves earlier-review-c-1: In a repo held by ask settings, every open PR's card reads "needs you: queue held" and waits on the operator, even while its session works or the driver re-runs its CI (phase 1)

The hold is the operator's move only for a PR that nothing else stops.

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-2-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-c-2 -->
### earlier-review-c-2-resolved · finding [fixed] · resolves earlier-review-c-2: With an unresponsive forge the render waits the full 120s timeout once per labelled or red PR, and gives one note per PR instead of one per cause (phase 1)

A forge that gives no answer is marked down for the render, with one note.

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-3-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-c-3 -->
### earlier-review-c-3-resolved · finding [fixed] · resolves earlier-review-c-3: A clone path that no longer exists reads as no hold and gives no note, so an approved PR shows as merging next (phase 1)

A clone that is gone is no clone.

<!-- fr:journal kind=finding scope=plan id=earlier-review-c-4-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-c-4 -->
### earlier-review-c-4-resolved · finding [fixed] · resolves earlier-review-c-4: The docs stamp for fr-wave-driver.md and the drive_snapshot docstring still say the driver hands its pass's answers to its pages (phase 1)

The stamp and the docstring say what the code does.

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-1-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-d-1 -->
### earlier-review-d-1-resolved · finding [fixed] · resolves earlier-review-d-1: In a repo held by ask settings, an approved green PR the queue ejected at its head reads "needs you: queue held" and waits on the operator while its session works (phase 1)

The card reads the queue state, so an ejected PR waits for its session.

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-2-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-d-2 -->
### earlier-review-d-2-resolved · finding [fixed] · resolves earlier-review-d-2: In a held repo a red, pending, re-run or conflicting PR's card says "Whose move: the operator, look at the PR" while its wait names the agent, CI or the queue (phase 1)

In a held repo a PR keeps the verdict it has without the hold, unless only the hold stops it.

<!-- fr:journal kind=finding scope=plan id=earlier-review-d-3-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-d-3 -->
### earlier-review-d-3-resolved · finding [fixed] · resolves earlier-review-d-3: Offline (gh's "error connecting to"), HTTP 401 and GraphQL rate-limit failures do not mark the forge down, so every PR is still asked and each labelled PR gets its own note (phase 1)

No network, a refused credential and a GraphQL rate limit mark the forge down; the label note no longer names the PR twice.

<!-- fr:journal kind=finding scope=plan id=earlier-review-e-1-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-e-1 -->
### earlier-review-e-1-resolved · finding [fixed] · resolves earlier-review-e-1: In a held repo a PR in an open train that is red, conflicting, CI-pending or re-running still reads as stopped only by the hold: the card waits on the operator and the queue line hides its real state (phase 1)

In a held repo a train member reads as its own readiness does.

<!-- fr:journal kind=finding scope=plan id=earlier-review-e-2-resolved created=2026-12-25T10:01:25+00:00 phase=1 state=fixed resolves=earlier-review-e-2 -->
### earlier-review-e-2-resolved · finding [fixed] · resolves earlier-review-e-2: In a held repo an approved PR that is ejected or on the post-merge-gate waiting list shows "awaiting review", and the waiting one names the operator as mover while its card waits for the queue (phase 1)

The operator moves only when the state is the hold itself; no fallback hint beside a held verdict.
