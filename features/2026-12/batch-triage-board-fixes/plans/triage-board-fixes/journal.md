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

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r1 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md:335 still says `fr triage queue list` reads only collected state and asks the forge nothing; it now makes live forge reads, and the page was only stamped

Lens round 1: fr-wave-driver.md:335 still says `fr triage queue list` reads only collected state and asks the forge nothing; it now makes live forge reads, and the page was only stamped

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r2 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md:795 says the Batches page works from the collected facts, but it now also reads three live answers at render

Lens round 1: fr-wave-driver.md:795 says the Batches page works from the collected facts, but it now also reads three live answers at render

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r3 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage.md:405 says a dead forge costs one timeout; the code stops per repo, so an org scope pays one timeout per repo

Lens round 1: fr-triage.md:405 says a dead forge costs one timeout; the code stops per repo, so an org scope pays one timeout per repo

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r4 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-triage.md:412 says a watch iteration dropped for a driver writes no facts, page or pacing state; at the looks before render and publish those are already written

Lens round 1: fr-triage.md:412 says a watch iteration dropped for a driver writes no facts, page or pacing state; at the looks before render and publish those are already written

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r5 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-triage.md:394 says the Need says `label not counted`; the approve-pr Need says "its label does not count" and suppresses the lane Need that has the phrase

Lens round 1: fr-triage.md:394 says the Need says `label not counted`; the approve-pr Need says "its label does not count" and suppresses the lane Need that has the phrase

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r6 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-triage.md:417 says lanes come only from the run cursor and merged gate labels, against the new text and lanes.py, which also use the judged approval and the driver's CI re-run

Lens round 1: fr-triage.md:417 says lanes come only from the run cursor and merged gate labels, against the new text and lanes.py, which also use the judged approval and the driver's CI re-run

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r7 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · The pages imply board approval matches the driver's, but the board does not check the head that was labelled, so a fork PR's label reads approved where the driver never records it

Lens round 1: The pages imply board approval matches the driver's, but the board does not check the head that was labelled, so a fork PR's label reads approved where the driver never records it

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r8 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · AGENTS.md:272 says judgements schemas 1–17 are read and 17 is written; line 337 and model.py say 18

Lens round 1: AGENTS.md:272 says judgements schemas 1–17 are read and 17 is written; line 337 and model.py say 18

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r1 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r1 · finding [open] (reviewer: in scope) · A CI re-run the forge refused is known only to the driver's memo, so the board keeps saying the driver re-runs CI and drops the failing-ci Need while the hand-back is unrecorded

Lens round 1: A CI re-run the forge refused is known only to the driver's memo, so the board keeps saying the driver re-runs CI and drops the failing-ci Need while the hand-back is unrecorded

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r2 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r2 · finding [open] (reviewer: in scope) · With no clone or an unfetched base, the unread .fr/ci.yaml gate list becomes a confident red verdict with no note, so a cancelled-only PR shows as failing-ci

Lens round 1: With no clone or an unfetched base, the unread .fr/ci.yaml gate list becomes a confident red verdict with no note, so a cancelled-only PR shows as failing-ci

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r3 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r3 · finding [open] (reviewer: in scope) · board_reads swallows any git error on the current clone and the page says "no local clone here", hiding the real cause and its remedy

Lens round 1: board_reads swallows any git error on the current clone and the page says "no local clone here", hiding the real cause and its remedy

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r1 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r1 · finding [open] (reviewer: in scope) · A token directly after an ANSI colour code escapes masking in fail_forge and board_reads.clean, so admit, issue show and the written board page show it in full

Lens round 1: A token directly after an ANSI colour code escapes masking in fail_forge and board_reads.clean, so admit, issue show and the written board page show it in full

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r2 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-security-r2 · finding [open] (reviewer: out of scope) · The driver queues and builds a PR force-pushed after its approved-fr label although it refused to record that approval, because its snapshot skips labelled_first; the board's read_board copies the same gap and shows it ready

Lens round 1: The driver queues and builds a PR force-pushed after its approved-fr label although it refused to record that approval, because its snapshot skips labelled_first; the board's read_board copies the same gap and shows it ready

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r1 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r1 · finding [open] (reviewer: in scope) · No test covers recollect passing before_write to collect_into; dropping it passes the watch and collect tests, and the watch would overwrite a new driver's facts

Lens round 1: No test covers recollect passing before_write to collect_into; dropping it passes the watch and collect tests, and the watch would overwrite a new driver's facts

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r2 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r2 · finding [open] (reviewer: in scope) · Live-read tests use one repo whose origin always matches; applying this clone's settings to every repo, or sharing one dead forge across repos, passes

Lens round 1: Live-read tests use one repo whose origin always matches; applying this clone's settings to every repo, or sharing one dead forge across repos, passes

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r3 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r3 · finding [open] (reviewer: in scope) · No test covers the driver giving its checkouts to write_backlog; deleting that argument passes every driver and page test run

Lens round 1: No test covers the driver giving its checkouts to write_backlog; deleting that argument passes every driver and page test run

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r4 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r4 · finding [open] (reviewer: in scope) · A hold's text is never tested for masking, nor the fail-closed except in _holds; removing either passes, and a token in settings.yaml does reach the raw reason

Lens round 1: A hold's text is never tested for masking, nor the fail-closed except in _holds; removing either passes, and a token in settings.yaml does reach the raw reason

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r5 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r5 · finding [open] (reviewer: in scope) · Three admit forge-error paths (comments read, second read, forge policy) have no masking test; printing the raw error passes

Lens round 1: Three admit forge-error paths (comments read, second read, forge policy) have no masking test; printing the raw error passes

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r6 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r6 · finding [open] (reviewer: in scope) · The fake forge ignores the commit asked for, so reading check runs at the wrong sha passes all board-read tests

Lens round 1: The fake forge ignores the commit asked for, so reading check runs at the wrong sha passes all board-read tests

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r7 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r7 · finding [open] (reviewer: in scope) · No live-read test has a ci none repo; ignoring ci_none in _reruns or in board_reads passes

Lens round 1: No live-read test has a ci none repo; ignoring ci_none in _reruns or in board_reads passes

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r8 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r8 · finding [open] (reviewer: in scope) · Acceptance row shared-files-same-answer cites a test that no longer exists, and the History phone-width test passes with the CSS rule that fixes the width deleted

Lens round 1: Acceptance row shared-files-same-answer cites a test that no longer exists, and the History phone-width test passes with the CSS rule that fixes the width deleted

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r9 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r9 · finding [open] (reviewer: in scope) · The fake driver in test_triage_kanban_cmd.py has an unused board_reads argument left from the dropped hand-over design

Lens round 1: The fake driver in test_triage_kanban_cmd.py has an unused board_reads argument left from the dropped hand-over design

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r9 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · fr-triage.md:394 says a push after the label does not count, but the driver counts a later head that cleanly keeps the change (fr-wave-driver.md:124, labelled_head.py:89); only the board does not until the driver records it

Lens round 2: fr-triage.md:394 says a push after the label does not count, but the driver counts a later head that cleanly keeps the change (fr-wave-driver.md:124, labelled_head.py:89); only the board does not until the driver records it

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r10 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · fr-triage.md:397-403 limits only the settings read to the local clone; the gate checks in .fr/ci.yaml come from it too, so another repo's cancelled-only PR can stay under Failing CI

Lens round 2: fr-triage.md:397-403 limits only the settings read to the local clone; the gate checks in .fr/ci.yaml come from it too, so another repo's cancelled-only PR can stay under Failing CI

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r11 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · fr-wave-driver.md:797-801 says the Batches page uses the facts and three live answers, against lines 370-372 and board_gated, which also read the last final release and the pass labels at render

Lens round 2: fr-wave-driver.md:797-801 says the Batches page uses the facts and three live answers, against lines 370-372 and board_gated, which also read the last final release and the pass labels at render

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r12 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-docs-accuracy-r12 · finding [open] (reviewer: out of scope) · fr-wave-driver.md:334 says `fr triage queue list` prints the Batches page's lines, but the command passes no gate window, vouch reader or final environments, so gated PRs can read as waiting there only

Lens round 2: fr-wave-driver.md:334 says `fr triage queue list` prints the Batches page's lines, but the command passes no gate window, vouch reader or final environments, so gated PRs can read as waiting there only

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r13 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-docs-accuracy-r13 · finding [open] (reviewer: out of scope) · AGENTS.md:273 says `facts.json` is schema 8; model.py:137 has 26

Lens round 2: AGENTS.md:273 says `facts.json` is schema 8; model.py:137 has 26

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r4 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r4 · finding [open] (reviewer: in scope) · After an ordinary push past the approved-fr label, the board says the patch-id "could not be read" though it never tries, hiding the driver's real reason and the re-label remedy

Lens round 2: After an ordinary push past the approved-fr label, the board says the patch-id "could not be read" though it never tries, hiding the driver's real reason and the re-label remedy

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r5 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r5 · finding [open] (reviewer: in scope) · An unread .fr/ci.yaml still gives a confident red with no note when the base requires some other check, because the new note is added only for an empty gate list

Lens round 2: An unread .fr/ci.yaml still gives a confident red with no note when the base requires some other check, because the new note is added only for an empty gate list

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r3 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r3 · finding [open] (reviewer: in scope) · redact's colour-code pattern misses other terminal sequences (ESC[?25h, ESC[>4;2m, ESC(B), so a token directly after one is still printed in full

Lens round 2: redact's colour-code pattern misses other terminal sequences (ESC[?25h, ESC[>4;2m, ESC(B), so a token directly after one is still printed in full

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r4 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-security-r4 · finding [open] (reviewer: out of scope) · safe_reason strips control characters before it redacts, so a token directly after a colour code is stored and shown in full in the queue's waiting reasons

Lens round 2: safe_reason strips control characters before it redacts, so a token directly after a colour code is stored and shown in full in the queue's waiting reasons

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r5 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r5 · finding [open] (reviewer: in scope) · The board's note for an unread push record is garbled ("the pushes's branch") because the shorter replacement in _approvals runs first and leaves the second one dead

Lens round 2: The board's note for an unread push record is garbled ("the pushes's branch") because the shorter replacement in _approvals runs first and leaves the second one dead

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r10 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r10 · finding [open] (reviewer: in scope) · The driver's re-run memo is tested only at its two ends; dropping it in write_board, write_backlog or board_reads, or dropping its done runs, passes, and the page says "re-run CI" again for a re-run the forge refused

Lens round 2: The driver's re-run memo is tested only at its two ends; dropping it in write_board, write_backlog or board_reads, or dropping its done runs, passes, and the page says "re-run CI" again for a re-run the forge refused

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r11 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r11 · finding [open] (reviewer: in scope) · No test covers write_board, write_backlog or queue list handing ci_none to the live reads; dropping it passes, and a ci none repo's delivered PR leaves the Reviewer lane

Lens round 2: No test covers write_board, write_backlog or queue list handing ci_none to the live reads; dropping it passes, and a ci none repo's delivered PR leaves the Reviewer lane

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r12 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r12 · finding [open] (reviewer: in scope) · The note for a PR base this clone never fetched has no test; removing that check passes and the PR shows red with no reason

Lens round 2: The note for a PR base this clone never fetched has no test; removing that check passes and the PR shows red with no reason

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r13 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r13 · finding [open] (reviewer: in scope) · The driver snapshot's labelled-head rule is tested only for a refusal; losing the patch-id passes, so a preview would plan a cleanly updated approved PR as unapproved

Lens round 2: The driver snapshot's labelled-head rule is tested only for a refusal; losing the patch-id passes, so a preview would plan a cleanly updated approved PR as unapproved

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r14 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r14 · finding [open] (reviewer: in scope) · views.py:611 hides a merge-stopped PR from Needs you now while the driver re-runs its CI, though its card is in the Reviewer lane; no test covers it and deleting the line passes

Lens round 2: views.py:611 hides a merge-stopped PR from Needs you now while the driver re-runs its CI, though its card is in the Reviewer lane; no test covers it and deleting the line passes

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r14 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r14 · finding [open] (reviewer: in scope) · fr-wave-driver.md:335 and the command's docstring say `fr triage queue list` changes nothing, but since the r12 fix it runs `git fetch --force --tags origin` in the operator's clone on every run there (release_facts.py:53)

Lens round 3: fr-wave-driver.md:335 and the command's docstring say `fr triage queue list` changes nothing, but since the r12 fix it runs `git fetch --force --tags origin` in the operator's clone on every run there (release_facts.py:53)

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r15 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r15 · finding [open] (reviewer: in scope) · fr-triage.md:410 says a dead forge costs one timeout per repo, but board_gated's tag fetch and per-PR vouch and typed reads bypass that stop, so each merged gated PR can add its own timeout

Lens round 3: fr-triage.md:410 says a dead forge costs one timeout per repo, but board_gated's tag fetch and per-PR vouch and typed reads bypass that stop, so each merged gated PR can add its own timeout

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r16 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r16 · finding [open] (reviewer: in scope) · fr-triage SKILL.md:102 and :105 still say `queue list` reads only the collected state and the lanes come from the cursor and gate labels alone, which this change made untrue and fixed only on the pages

Lens round 3: fr-triage SKILL.md:102 and :105 still say `queue list` reads only the collected state and the lanes come from the cursor and gate labels alone, which this change made untrue and fixed only on the pages

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r6 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r6 · finding [open] (reviewer: in scope) · With no clone or an unfetched base, a PR that really failed (no cancelled check) now gets a note saying whether it failed only on cancelled jobs is unknown, which is false and hides the PRs where the doubt is real

Lens round 3: With no clone or an unfetched base, a PR that really failed (no cancelled check) now gets a note saying whether it failed only on cancelled jobs is unknown, which is false and hides the PRs where the doubt is real

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r7 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r7 · finding [open] (reviewer: in scope) · fr triage queue list now runs git fetch --force --tags in the operator's clone on every call, overwriting local tags and able to stall, while its docstring and explainer say it writes and changes nothing

Lens round 3: fr triage queue list now runs git fetch --force --tags in the operator's clone on every call, overwriting local tags and able to stall, while its docstring and explainer say it writes and changes nothing

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r6 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r6 · finding [open] (reviewer: in scope) · redact's widened escape pattern takes a secret's first letter as the end of a bare ESC or a cut-off ESC[, so a token or Authorization header directly after one is printed in full, which it was not before the feature

Lens round 3: redact's widened escape pattern takes a secret's first letter as the end of a bare ESC or a cut-off ESC[, so a token or Authorization header directly after one is printed in full, which it was not before the feature

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r15 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r15 · finding [open] (reviewer: in scope) · No test covers queue list passing the gate window, vouch reader and final environments; dropping both arguments passes, and gated PRs would again read as waiting there only

Lens round 3: No test covers queue list passing the gate window, vouch reader and final environments; dropping both arguments passes, and gated PRs would again read as waiting there only

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r16 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r16 · finding [open] (reviewer: in scope) · Since the fix, two queue list unit tests run a real `git fetch --force --tags origin` in the developer's own checkout, because board_gated is not stubbed

Lens round 3: Since the fix, two queue list unit tests run a real `git fetch --force --tags origin` in the developer's own checkout, because board_gated is not stubbed

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r17 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-docs-accuracy-r17 · finding [open] (reviewer: out of scope) · `fr triage queue list` explains a gated PR's `waiting` line with "this view reads it only from the clone it runs in" (views.py:178), but the command never reads the last final release, as fr-wave-driver.md:338 says, so the reason is false inside the right clone

Lens round 4: `fr triage queue list` explains a gated PR's `waiting` line with "this view reads it only from the clone it runs in" (views.py:178), but the command never reads the last final release, as fr-wave-driver.md:338 says, so the reason is false inside the right clone

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r8 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r8 · finding [open] (reviewer: in scope) · When the gate list read raises (a 403 on the required checks, a malformed .fr/ci.yaml), a PR that really failed still gets a note saying its CI was not read and the cause is unknown, both false, instead of naming the gate list

Lens round 4: When the gate list read raises (a 403 on the required checks, a malformed .fr/ci.yaml), a PR that really failed still gets a note saying its CI was not read and the cause is unknown, both false, instead of naming the gate list

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r9 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-errors-r9 · finding [open] (reviewer: out of scope) · fr triage queue list, run in the repo's own clone, says a gated PR waits because this view reads the last final release only from the clone it runs in, though the command never reads it

Lens round 4: fr triage queue list, run in the repo's own clone, says a gated PR waits because this view reads the last final release only from the clone it runs in, though the command never reads it

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r7 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r7 · finding [open] (reviewer: in scope) · redact's raw first pass cuts a multi-part colour code at its `;`, so a token after `token=ESC[0;31m` or `Bearer ESC[1;32m` is printed in full by redact and safe_reason, which the third round masked

Lens round 4: redact's raw first pass cuts a multi-part colour code at its `;`, so a token after `token=ESC[0;31m` or `Bearer ESC[1;32m` is printed in full by redact and safe_reason, which the third round masked

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r8 created=2026-12-25T12:09:22+00:00 state=open review_scope=out -->
### earlier-l-security-r8 · finding [open] (reviewer: out of scope) · an opaque secret after `token=` or `Authorization: Bearer` and a multi-part colour code is printed in full, before this feature and now, because the value patterns stop at the `;` inside the escape sequence

Lens round 4: an opaque secret after `token=` or `Authorization: Bearer` and a multi-part colour code is printed in full, before this feature and now, because the value patterns stop at the `;` inside the escape sequence

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r17 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r17 · finding [open] (reviewer: in scope) · No test covers the unread-gate-list note for a re-run already under way (`wait`): narrowing the condition to `rerun` passes every test, and such a PR would show red with no note

Lens round 4: No test covers the unread-gate-list note for a re-run already under way (`wait`): narrowing the condition to `rerun` passes every test, and such a PR would show red with no note

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r18 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r18 · finding [open] (reviewer: in scope) · `fr triage queue list` now says of every repo's unread last final release "the Batches page does [read it]" (triage_queue_cmd.py:342), but that page reads it only for the repo whose clone it runs in (triage_kanban_cmd.py:423-430, fr-wave-driver.md:371-373), so for another repo of the scope the pointer is false

Lens round 5: `fr triage queue list` now says of every repo's unread last final release "the Batches page does [read it]" (triage_queue_cmd.py:342), but that page reads it only for the repo whose clone it runs in (triage_kanban_cmd.py:423-430, fr-wave-driver.md:371-373), so for another repo of the scope the pointer is false

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r9 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r9 · finding [open] (reviewer: in scope) · the shared issue-reference parser's refusals are printed unredacted, so `fr triage issue show` (which main masks) and `fr triage admit` print a credential carried in a mistyped issue URL's userinfo or `access_token=` query

Lens round 5: the shared issue-reference parser's refusals are printed unredacted, so `fr triage issue show` (which main masks) and `fr triage admit` print a credential carried in a mistyped issue URL's userinfo or `access_token=` query

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r18 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r18 · finding [open] (reviewer: in scope) · No test covers the reason `fr triage queue list` now gives for a waiting gated PR: with the `gated=` argument removed every test passes and the false "only from the clone it runs in" text returns

Lens round 5: No test covers the reason `fr triage queue list` now gives for a waiting gated PR: with the `gated=` argument removed every test passes and the false "only from the clone it runs in" text returns

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r10 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-errors-r10 · finding [open] (reviewer: in scope) · `fr triage issue show --repo <URL with a credential>` prints the credential in its refusal, which origin/main masked; a URL's `#access_token=` fragment is printed too

Lens round 6: `fr triage issue show --repo <URL with a credential>` prints the credential in its refusal, which origin/main masked; a URL's `#access_token=` fragment is printed too

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r10 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-security-r10 · finding [open] (reviewer: in scope) · `fr triage issue show` still prints a credential that main masks when it stands in a `--repo` URL (a pasted remote URL) or after `#access_token=`, because `check_repo` and the "is not an issue" refusal repeat the text and the r9 guard looks only at the reference for `@` or `?`; `fr triage admit` prints it from the fragment and from a `--host` URL's query

Lens round 6: `fr triage issue show` still prints a credential that main masks when it stands in a `--repo` URL (a pasted remote URL) or after `#access_token=`, because `check_repo` and the "is not an issue" refusal repeat the text and the r9 guard looks only at the reference for `@` or `?`; `fr triage admit` prints it from the fragment and from a `--host` URL's query

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r19 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r19 · finding [open] (reviewer: in scope) · The credential test for refused references has no `--repo` or URL-fragment case, and both still print the secret, which main masked

Lens round 6: The credential test for refused references has no `--repo` or URL-fragment case, and both still print the secret, which main masked

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r19 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-docs-accuracy-r19 · finding [open] (reviewer: in scope) · fr-triage.md:403-405 says any repo whose git settings ask shows its queue as held, but board_reads._holds only checks repos with an open batch PR, so a queue holding only operator-added PRs shows no hold and no note while the driver holds it

Lens round 7: fr-triage.md:403-405 says any repo whose git settings ask shows its queue as held, but board_reads._holds only checks repos with an open batch PR, so a queue holding only operator-added PRs shows no hold and no note while the driver holds it

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r20 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### earlier-l-tests-r20 · finding [open] (reviewer: in scope) · The credential test's query and fragment cases use only names `redact` already masks, so dropping `?` and `=` from the refusal check passes every test

Lens round 7: The credential test's query and fragment cases use only names `redact` already masks, so dropping `?` and `=` from the refusal check passes every test

<!-- fr:journal kind=finding scope=plan id=l-tests-r21 created=2026-12-25T12:09:22+00:00 state=open review_scope=in -->
### l-tests-r21 · finding [open] (reviewer: in scope) · No test covers an operator request that is over (removed, landed, closed or another scope's), so showing a false "queue is held" Need for an empty queue passes every test

Lens round 8: No test covers an operator request that is over (removed, landed, closed or another scope's), so showing a false "queue is held" Need for an empty queue passes every test

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-25T12:09:22+00:00 -->
### lens-review-1 · review · lens reviews: 8 rounds, 60 findings

Four fresh reviewers a round, one lens each (docs-accuracy, errors, security, tests). Rounds 1 to 7 led to fixes, each reviewed by the next round. Round 8, on 2f5561215a, raised one test gap.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r1-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r1 -->
### earlier-l-docs-accuracy-r1-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r1: fr-wave-driver.md:335 still says `fr triage queue list` reads only collected state and asks the forge nothing; it now makes live forge reads, and the page was only stamped

The paragraph says it reads the live answers too and prints what it could not read; the stamp line is gone, the page is edited.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r2-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r2 -->
### earlier-l-docs-accuracy-r2-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r2: fr-wave-driver.md:795 says the Batches page works from the collected facts, but it now also reads three live answers at render

The page names the three live answers.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r3-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r3 -->
### earlier-l-docs-accuracy-r3-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r3: fr-triage.md:405 says a dead forge costs one timeout; the code stops per repo, so an org scope pays one timeout per repo

One timeout per repo.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r4-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r4 -->
### earlier-l-docs-accuracy-r4-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r4: fr-triage.md:412 says a watch iteration dropped for a driver writes no facts, page or pacing state; at the looks before render and publish those are already written

The page and the docstring say what is already written stays.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r5-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r5 -->
### earlier-l-docs-accuracy-r5-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r5: fr-triage.md:394 says the Need says `label not counted`; the approve-pr Need says "its label does not count" and suppresses the lane Need that has the phrase

The Need is described by its own words.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r6-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r6 -->
### earlier-l-docs-accuracy-r6-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r6: fr-triage.md:417 says lanes come only from the run cursor and merged gate labels, against the new text and lanes.py, which also use the judged approval and the driver's CI re-run

The lane sentence names the approval and the re-run.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r7-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r7 -->
### earlier-l-docs-accuracy-r7-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r7: The pages imply board approval matches the driver's, but the board does not check the head that was labelled, so a fork PR's label reads approved where the driver never records it

Fixed here with l-security-r2: the board and the driver judge a first label by one rule, `approval.first_refusal`, the head included.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r8-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r8 -->
### earlier-l-docs-accuracy-r8-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r8: AGENTS.md:272 says judgements schemas 1–17 are read and 17 is written; line 337 and model.py say 18

The numbers are gone from the Batches paragraph; the one statement is in the waves paragraph.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r1-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r1 -->
### earlier-l-errors-r1-resolved · finding [fixed] · resolves earlier-l-errors-r1: A CI re-run the forge refused is known only to the driver's memo, so the board keeps saying the driver re-runs CI and drops the failing-ci Need while the hand-back is unrecorded

The driver's pages get a copy of its re-run memo, so a re-run the forge refused reads as red there. A page rendered outside the driver cannot know of a refusal the driver has not recorded.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r2-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r2 -->
### earlier-l-errors-r2-resolved · finding [fixed] · resolves earlier-l-errors-r2: With no clone or an unfetched base, the unread .fr/ci.yaml gate list becomes a confident red verdict with no note, so a cancelled-only PR shows as failing-ci

A note says that .fr/ci.yaml was not read, and why.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r3-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r3 -->
### earlier-l-errors-r3-resolved · finding [fixed] · resolves earlier-l-errors-r3: board_reads swallows any git error on the current clone and the page says "no local clone here", hiding the real cause and its remedy

Only NotAClone reads as no clone; any other git error is in the note.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r1-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r1 -->
### earlier-l-security-r1-resolved · finding [fixed] · resolves earlier-l-security-r1: A token directly after an ANSI colour code escapes masking in fail_forge and board_reads.clean, so admit, issue show and the written board page show it in full

`redact` puts an edge after a terminal sequence, so every mask matches behind it; unit tests and the scenario have the token right after the colour code.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r2-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r2 -->
### earlier-l-security-r2-resolved · finding [fixed] · resolves earlier-l-security-r2: The driver queues and builds a PR force-pushed after its approved-fr label although it refused to record that approval, because its snapshot skips labelled_first; the board's read_board copies the same gap and shows it ready

Small enough to fix here, as the brief asks for small findings: the snapshot that plans the queue judges a first label by `approval.first_refusal` (adder and labelled head), and so does the board. A drive test fails without it.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r1-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r1 -->
### earlier-l-tests-r1-resolved · finding [fixed] · resolves earlier-l-tests-r1: No test covers recollect passing before_write to collect_into; dropping it passes the watch and collect tests, and the watch would overwrite a new driver's facts

A test calls the real recollect.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r2-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r2 -->
### earlier-l-tests-r2-resolved · finding [fixed] · resolves earlier-l-tests-r2: Live-read tests use one repo whose origin always matches; applying this clone's settings to every repo, or sharing one dead forge across repos, passes

A two-repo test: one clone, one client per URL, one dead forge.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r3-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r3 -->
### earlier-l-tests-r3-resolved · finding [fixed] · resolves earlier-l-tests-r3: No test covers the driver giving its checkouts to write_backlog; deleting that argument passes every driver and page test run

The Backlog spy checks the driver's clones and memo.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r4-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r4 -->
### earlier-l-tests-r4-resolved · finding [fixed] · resolves earlier-l-tests-r4: A hold's text is never tested for masking, nor the fail-closed except in _holds; removing either passes, and a token in settings.yaml does reach the raw reason

A hold test with a token in the settings and one with a failing read.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r5-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r5 -->
### earlier-l-tests-r5-resolved · finding [fixed] · resolves earlier-l-tests-r5: Three admit forge-error paths (comments read, second read, forge policy) have no masking test; printing the raw error passes

A parametrised test over the comments, the second read and the policy.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r6-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r6 -->
### earlier-l-tests-r6-resolved · finding [fixed] · resolves earlier-l-tests-r6: The fake forge ignores the commit asked for, so reading check runs at the wrong sha passes all board-read tests

The fake answers only for the PRs' heads.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r7-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r7 -->
### earlier-l-tests-r7-resolved · finding [fixed] · resolves earlier-l-tests-r7: No live-read test has a ci none repo; ignoring ci_none in _reruns or in board_reads passes

A ci none test for read_board and for the wiring.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r8-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r8 -->
### earlier-l-tests-r8-resolved · finding [fixed] · resolves earlier-l-tests-r8: Acceptance row shared-files-same-answer cites a test that no longer exists, and the History phone-width test passes with the CSS rule that fixes the width deleted

The row names the test that exists; the History test checks the CSS rule.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r9-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r9 -->
### earlier-l-tests-r9-resolved · finding [fixed] · resolves earlier-l-tests-r9: The fake driver in test_triage_kanban_cmd.py has an unused board_reads argument left from the dropped hand-over design

The argument is gone; the fake carries the memo the driver reads.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r9-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r9 -->
### earlier-l-docs-accuracy-r9-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r9: fr-triage.md:394 says a push after the label does not count, but the driver counts a later head that cleanly keeps the change (fr-wave-driver.md:124, labelled_head.py:89); only the board does not until the driver records it

The page says the board does not count such a label until the driver records the approval.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r10-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r10 -->
### earlier-l-docs-accuracy-r10-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r10: fr-triage.md:397-403 limits only the settings read to the local clone; the gate checks in .fr/ci.yaml come from it too, so another repo's cancelled-only PR can stay under Failing CI

The page names the gate checks beside the settings, and the note.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r11-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r11 -->
### earlier-l-docs-accuracy-r11-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r11: fr-wave-driver.md:797-801 says the Batches page uses the facts and three live answers, against lines 370-372 and board_gated, which also read the last final release and the pass labels at render

The page also names the last final release and the pass labels.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r12-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r12 -->
### earlier-l-docs-accuracy-r12-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r12: fr-wave-driver.md:334 says `fr triage queue list` prints the Batches page's lines, but the command passes no gate window, vouch reader or final environments, so gated PRs can read as waiting there only

The page and the docstring name what the list does not read; passing the gate window there fetched tags, so it was taken out again.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r13-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r13 -->
### earlier-l-docs-accuracy-r13-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r13: AGENTS.md:273 says `facts.json` is schema 8; model.py:137 has 26

The number is gone.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r4-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r4 -->
### earlier-l-errors-r4-resolved · finding [fixed] · resolves earlier-l-errors-r4: After an ordinary push past the approved-fr label, the board says the patch-id "could not be read" though it never tries, hiding the driver's real reason and the re-label remedy

The board has its own words for a moved head, with the remedy.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r5-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r5 -->
### earlier-l-errors-r5-resolved · finding [fixed] · resolves earlier-l-errors-r5: An unread .fr/ci.yaml still gives a confident red with no note when the base requires some other check, because the new note is added only for an empty gate list

The note no longer needs an empty gate list.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r3-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r3 -->
### earlier-l-security-r3-resolved · finding [fixed] · resolves earlier-l-security-r3: redact's colour-code pattern misses other terminal sequences (ESC[?25h, ESC[>4;2m, ESC(B), so a token directly after one is still printed in full

The pattern takes every CSI and two-character sequence.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r4-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r4 -->
### earlier-l-security-r4-resolved · finding [fixed] · resolves earlier-l-security-r4: safe_reason strips control characters before it redacts, so a token directly after a colour code is stored and shown in full in the queue's waiting reasons

`safe_reason` masks before and after it strips.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r5-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r5 -->
### earlier-l-security-r5-resolved · finding [fixed] · resolves earlier-l-security-r5: The board's note for an unread push record is garbled ("the pushes's branch") because the shorter replacement in _approvals runs first and leaves the second one dead

The longer replacement runs first; the test checks it.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r10-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r10 -->
### earlier-l-tests-r10-resolved · finding [fixed] · resolves earlier-l-tests-r10: The driver's re-run memo is tested only at its two ends; dropping it in write_board, write_backlog or board_reads, or dropping its done runs, passes, and the page says "re-run CI" again for a re-run the forge refused

A test renders both pages with a memo.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r11-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r11 -->
### earlier-l-tests-r11-resolved · finding [fixed] · resolves earlier-l-tests-r11: No test covers write_board, write_backlog or queue list handing ci_none to the live reads; dropping it passes, and a ci none repo's delivered PR leaves the Reviewer lane

A test drives both pages and the list for a ci none repo.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r12-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r12 -->
### earlier-l-tests-r12-resolved · finding [fixed] · resolves earlier-l-tests-r12: The note for a PR base this clone never fetched has no test; removing that check passes and the PR shows red with no reason

The unfetched base has a case.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r13-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r13 -->
### earlier-l-tests-r13-resolved · finding [fixed] · resolves earlier-l-tests-r13: The driver snapshot's labelled-head rule is tested only for a refusal; losing the patch-id passes, so a preview would plan a cleanly updated approved PR as unapproved

A preview test with a push that kept the change.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r14-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r14 -->
### earlier-l-tests-r14-resolved · finding [fixed] · resolves earlier-l-tests-r14: views.py:611 hides a merge-stopped PR from Needs you now while the driver re-runs its CI, though its card is in the Reviewer lane; no test covers it and deleting the line passes

The line is gone, and a test holds the Need.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r14-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r14 -->
### earlier-l-docs-accuracy-r14-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r14: fr-wave-driver.md:335 and the command's docstring say `fr triage queue list` changes nothing, but since the r12 fix it runs `git fetch --force --tags origin` in the operator's clone on every run there (release_facts.py:53)

The list no longer reads the gate window, so it fetches no tags.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r15-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r15 -->
### earlier-l-docs-accuracy-r15-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r15: fr-triage.md:410 says a dead forge costs one timeout per repo, but board_gated's tag fetch and per-PR vouch and typed reads bypass that stop, so each merged gated PR can add its own timeout

The sentence is limited to these answers.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r16-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r16 -->
### earlier-l-docs-accuracy-r16-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r16: fr-triage SKILL.md:102 and :105 still say `queue list` reads only the collected state and the lanes come from the cursor and gate labels alone, which this change made untrue and fixed only on the pages

The skill says both, and the mirrors are regenerated.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r6-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r6 -->
### earlier-l-errors-r6-resolved · finding [fixed] · resolves earlier-l-errors-r6: With no clone or an unfetched base, a PR that really failed (no cancelled check) now gets a note saying whether it failed only on cancelled jobs is unknown, which is false and hides the PRs where the doubt is real

The note appears only where a gate list could make the PR a re-run.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r7-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r7 -->
### earlier-l-errors-r7-resolved · finding [fixed] · resolves earlier-l-errors-r7: fr triage queue list now runs git fetch --force --tags in the operator's clone on every call, overwriting local tags and able to stall, while its docstring and explainer say it writes and changes nothing

As l-docs-accuracy-r14: no fetch.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r6-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r6 -->
### earlier-l-security-r6-resolved · finding [fixed] · resolves earlier-l-security-r6: redact's widened escape pattern takes a secret's first letter as the end of a bare ESC or a cut-off ESC[, so a token or Authorization header directly after one is printed in full, which it was not before the feature

`redact` masks the text as it stands first, then with the edges.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r15-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r15 -->
### earlier-l-tests-r15-resolved · finding [fixed] · resolves earlier-l-tests-r15: No test covers queue list passing the gate window, vouch reader and final environments; dropping both arguments passes, and gated PRs would again read as waiting there only

The arguments are gone; the reason the list gives instead has a test.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r16-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r16 -->
### earlier-l-tests-r16-resolved · finding [fixed] · resolves earlier-l-tests-r16: Since the fix, two queue list unit tests run a real `git fetch --force --tags origin` in the developer's own checkout, because board_gated is not stubbed

The list no longer fetches, so its tests do not.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r17-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r17 -->
### earlier-l-docs-accuracy-r17-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r17: `fr triage queue list` explains a gated PR's `waiting` line with "this view reads it only from the clone it runs in" (views.py:178), but the command never reads the last final release, as fr-wave-driver.md:338 says, so the reason is false inside the right clone

The list passes its own reason.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r8-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r8 -->
### earlier-l-errors-r8-resolved · finding [fixed] · resolves earlier-l-errors-r8: When the gate list read raises (a 403 on the required checks, a malformed .fr/ci.yaml), a PR that really failed still gets a note saying its CI was not read and the cause is unknown, both false, instead of naming the gate list

The doubt is judged before the gate list is read, and the note names the gate list.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r9-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r9 -->
### earlier-l-errors-r9-resolved · finding [fixed] · resolves earlier-l-errors-r9: fr triage queue list, run in the repo's own clone, says a gated PR waits because this view reads the last final release only from the clone it runs in, though the command never reads it

As l-docs-accuracy-r17.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r7-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r7 -->
### earlier-l-security-r7-resolved · finding [fixed] · resolves earlier-l-security-r7: redact's raw first pass cuts a multi-part colour code at its `;`, so a token after `token=ESC[0;31m` or `Bearer ESC[1;32m` is printed in full by redact and safe_reason, which the third round masked

A masked value may hold a whole terminal sequence.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r8-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r8 -->
### earlier-l-security-r8-resolved · finding [fixed] · resolves earlier-l-security-r8: an opaque secret after `token=` or `Authorization: Bearer` and a multi-part colour code is printed in full, before this feature and now, because the value patterns stop at the `;` inside the escape sequence

As l-security-r7; an opaque secret has a case.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r17-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r17 -->
### earlier-l-tests-r17-resolved · finding [fixed] · resolves earlier-l-tests-r17: No test covers the unread-gate-list note for a re-run already under way (`wait`): narrowing the condition to `rerun` passes every test, and such a PR would show red with no note

A re-run under way has a case.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r18-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r18 -->
### earlier-l-docs-accuracy-r18-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r18: `fr triage queue list` now says of every repo's unread last final release "the Batches page does [read it]" (triage_queue_cmd.py:342), but that page reads it only for the repo whose clone it runs in (triage_kanban_cmd.py:423-430, fr-wave-driver.md:371-373), so for another repo of the scope the pointer is false

The reason says: in this repo's clone.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r9-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r9 -->
### earlier-l-security-r9-resolved · finding [fixed] · resolves earlier-l-security-r9: the shared issue-reference parser's refusals are printed unredacted, so `fr triage issue show` (which main masks) and `fr triage admit` print a credential carried in a mistyped issue URL's userinfo or `access_token=` query

A refusal repeats nothing that may hold a credential.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r18-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r18 -->
### earlier-l-tests-r18-resolved · finding [fixed] · resolves earlier-l-tests-r18: No test covers the reason `fr triage queue list` now gives for a waiting gated PR: with the `gated=` argument removed every test passes and the false "only from the clone it runs in" text returns

A test holds the reason.

<!-- fr:journal kind=finding scope=plan id=earlier-l-errors-r10-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-errors-r10 -->
### earlier-l-errors-r10-resolved · finding [fixed] · resolves earlier-l-errors-r10: `fr triage issue show --repo <URL with a credential>` prints the credential in its refusal, which origin/main masked; a URL's `#access_token=` fragment is printed too

One rule, `_quoted`, for the reference, `--repo` and `--host`.

<!-- fr:journal kind=finding scope=plan id=earlier-l-security-r10-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-security-r10 -->
### earlier-l-security-r10-resolved · finding [fixed] · resolves earlier-l-security-r10: `fr triage issue show` still prints a credential that main masks when it stands in a `--repo` URL (a pasted remote URL) or after `#access_token=`, because `check_repo` and the "is not an issue" refusal repeat the text and the r9 guard looks only at the reference for `@` or `?`; `fr triage admit` prints it from the fragment and from a `--host` URL's query

As l-errors-r10.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r19-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r19 -->
### earlier-l-tests-r19-resolved · finding [fixed] · resolves earlier-l-tests-r19: The credential test for refused references has no `--repo` or URL-fragment case, and both still print the secret, which main masked

The cases are in the test.

<!-- fr:journal kind=finding scope=plan id=earlier-l-docs-accuracy-r19-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-docs-accuracy-r19 -->
### earlier-l-docs-accuracy-r19-resolved · finding [fixed] · resolves earlier-l-docs-accuracy-r19: fr-triage.md:403-405 says any repo whose git settings ask shows its queue as held, but board_reads._holds only checks repos with an open batch PR, so a queue holding only operator-added PRs shows no hold and no note while the driver holds it

The settings are also read for a queue that holds only an operator's PR; spec R4 says so.

<!-- fr:journal kind=finding scope=plan id=earlier-l-tests-r20-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=earlier-l-tests-r20 -->
### earlier-l-tests-r20-resolved · finding [fixed] · resolves earlier-l-tests-r20: The credential test's query and fragment cases use only names `redact` already masks, so dropping `?` and `=` from the refusal check passes every test

Two cases with names `redact` does not know.

<!-- fr:journal kind=finding scope=plan id=l-tests-r21-resolved created=2026-12-25T12:09:22+00:00 state=fixed resolves=l-tests-r21 -->
### l-tests-r21-resolved · finding [fixed] · resolves l-tests-r21: No test covers an operator request that is over (removed, landed, closed or another scope's), so showing a false "queue is held" Need for an empty queue passes every test

A test-only change, made as the reviewer wrote it in the first commit after this record: a removed request leaves no hold.
