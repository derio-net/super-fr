<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-wave-operations--operations

<!-- fr:journal kind=decision scope=plan id=published-name-kept created=2027-01-01T23:21:07+00:00 phase=1 -->
### published-name-kept · decision · The copy handed to `publish` keeps the name batches.html, and leaves Flow out until phase 2 (phase 1)

`components.published_name("operations")` is the first forwarded old name, so the
published address holds (R20). `records.published_copy` also strips the view control
and Flow, so the copy carries no party or age it did not carry before; phase 2 replaces
this with a copy rendered without the sessions.

<!-- fr:journal kind=decision scope=plan id=sections-as-folds created=2027-01-01T23:21:07+00:00 phase=1 -->
### sections-as-folds · decision · The four sections are folds built in kanban_render, their bodies keep their section classes (phase 1)

`held_section`, `queue_section`, `wave_time_section` and `activity_section` return a
`fold` with a summary line (`fold(line=...)`, new); the body keeps `<section
class="queue">` etc., so History and the existing tests read the same markup. The
queue's line is `queue_summary(board.queue_views)`, states nearest to landing first.

<!-- fr:journal kind=discovery scope=plan id=activity-order-400 created=2027-01-01T23:21:07+00:00 phase=1 -->
### activity-order-400 · discovery · The page reads the newest 400 log lines oldest first; digest folds routine kinds (phase 1)

`_activity_entries` reads `drive_log.SHOWN` (400) lines oldest first; `digest` folds
every line of one routine kind (collect, quiet pass, claim refresh, adopt, a queue line
repeating the one before for its repo) into one line at the place of its newest. A
routine kind met once is still a folded line ("1 line").

<!-- fr:journal kind=finding scope=plan id=fixture-pre-gate-party created=2027-01-01T23:21:07+00:00 phase=1 state=open review_scope=in -->
### fixture-pre-gate-party · finding [open] (reviewer: in scope) · A PR in the DevOps lane read "you · reviewer" because the board's awaiting came first (phase 1)

The party table's reviewer row read `Card.awaiting` alone; the board's own wait names
the lane's person first (`wait_of` row 2), so "the board's awaiting" holds only when
nothing before it in the board's wait does (`not needs_you`). Code, not fixture.

<!-- fr:journal kind=finding scope=plan id=landed-gates-own-pr created=2027-01-01T23:21:07+00:00 phase=1 state=open review_scope=in -->
### landed-gates-own-pr · finding [open] (reviewer: in scope) · A landed batch's gates were read only from the collected gate-labelled list (phase 1)

`_landed_gates` found no gate when the batch's merged PR was not in `gated_prs` /
`passed_prs`; it now reads the batch's own PR with its counted labels too (R13).

<!-- fr:journal kind=finding scope=plan id=gated-card-padding created=2027-01-01T23:21:07+00:00 phase=1 state=open review_scope=in -->
### gated-card-padding · finding [open] (reviewer: in scope) · A gated PR's Kanban card had no padding, its text cut at the bar (seen in the browser) (phase 1)

`div.card[data-gated-pr]` has no summary to pad it; a rule of its own now does.

<!-- fr:journal kind=discovery scope=plan id=browser-evidence created=2027-01-01T23:21:07+00:00 phase=1 -->
### browser-evidence · discovery · The browser pass ran over a copy of the live scope and the scenario's fixture (phase 1)

Chrome headless through `~/.cache/fr/scratch/operations-p1/shot.py` and
`run-shots.sh` (outside the repo) over file:// pages: the live copy rendered into
`after/` (original never written), the fixture of
tests/scenarios/fixtures/triage-operations.py in `fixture/`, a halted queue and a scope
with no wave in flight from `variants.py`. No page scrolled sideways (scrollWidth ==
clientWidth at 1440 and 390) and no script error was reported. Live shots are taken
below the masthead, so no local path of its notes is kept. Page size of the live
copy: 2,653,369 bytes before, 2,770,398 after.

<!-- fr:journal kind=finding scope=plan id=fixture-pre-gate-party-resolved created=2027-01-01T23:21:07+00:00 phase=1 state=fixed resolves=fixture-pre-gate-party -->
### fixture-pre-gate-party-resolved · finding [fixed] · resolves fixture-pre-gate-party: A PR in the DevOps lane read "you · reviewer" because the board's awaiting came first (phase 1)

operations._awaited; test_a_gate_before_the_merge_is_devops_even_while_the_pr_awaits_its_approval

<!-- fr:journal kind=finding scope=plan id=landed-gates-own-pr-resolved created=2027-01-01T23:21:07+00:00 phase=1 state=fixed resolves=landed-gates-own-pr -->
### landed-gates-own-pr-resolved · finding [fixed] · resolves landed-gates-own-pr: A landed batch's gates were read only from the collected gate-labelled list (phase 1)

kanban._landed_gates; test_a_landed_batchs_gates_come_from_its_own_pr_also_outside_the_gated_list

<!-- fr:journal kind=finding scope=plan id=gated-card-padding-resolved created=2027-01-01T23:21:07+00:00 phase=1 state=fixed resolves=gated-card-padding -->
### gated-card-padding-resolved · finding [fixed] · resolves gated-card-padding: A gated PR's Kanban card had no padding, its text cut at the bar (seen in the browser) (phase 1)

.card[data-gated-pr] padding; test_a_gated_pr_card_pads_its_own_content

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2027-01-01T23:21:07+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a scenario, its fixture builder and a browser pass: the code they found wrong was fixed under its own red test, and nothing of the two new files repeats the other

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The published copy now carries up to 400 driver log lines instead of 50, with session tabs and reach commands (phase 1)

- **Where:** `commands/triage_kanban_cmd.py:675`, `triage/records.py:472`
- **Cause:** the page now reads 400 log lines, up from 50, and `published_copy` strips Flow but not Activity.
- **Input:** on the live copy, the published file held 218 whole log lines, where the base handed out at most 50. They include `wait` lines with the tab name and the command that reaches the session.
- **Why it matters:** phase 1 must leak no more than `2eed1618cc`. `test_the_published_copy_leaves_flow…` never looks at Activity.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · digest folds failed claim refreshes into the routine "claim refresh" line (phase 1)

- **Where:** `triage/drive_log.py:160`
- **Cause:** the routine rule matches only the prefix `refresh `. The driver writes `refresh X: failed: …` through the same line (`_claim_write` in `wave_driver_execute.py`).
- **Input:** one failure between two successes gives a single folded line. The live logs hold 9 such failures.
- **Why it matters:** R15 folds routine lines only. The tests use only successful refreshes.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Links to cards in waves the 30-day cutoff hides show nothing, including three live Flow rows that wait for you (phase 1)

- **Where:** `triage/kanban_render.py:206`, `triage/operations_render.py:141`
- **Cause:** the anchor shows the Kanban, but the "last 30 days" cutoff keeps the card hidden.
- **Input:** on the live copy, all 16 batch links in waves 9 and 2 are dead. Three are rows that wait for you: `model-bindings`, `opencode-observe-2` and `drive-scoped-collect`. `batches.html#card-arch-card-clip` fails too.
- **Why it matters:** R2 says the link opens the card and brings it into view. The base hid old cards the same way, but R2 is new, and so are Flow's links.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A reload loses the Kanban a link opened once an issue is inspected (phase 1)

- **Where:** `triage/operations_render.py:130`
- **Input:** open `#card-w7-red`, click the issue in the card, reload. Inspecting removes the anchor and nothing records the view, so the page returns to Flow. With `view=flow` in the address the result is the same.
- **Why it matters:** R21 keeps the view over a reload, and the page reloads itself every 30 seconds by default.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A delivered PR with no checks reported yet shows PR CI as passed and asks for approval (phase 1)

- **Where:** `triage/operations.py:133`
- **Input:** a delivered PR with counts 0/0/0 in a repo that has CI. The strip ticks PR CI, the stage is Approval (or Queue when approved), and the party is `you · reviewer`.
- **Why it matters:** the driver's own rule (`checks_verdict`) treats this as pending, never green. Flow guesses a pass.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Queue CI attaches an old combination to a PR whose head moved, mixing the PR's own red with queue CI (phase 1)

- **Where:** `triage/kanban.py:1034`, `triage/operations_render.py:212`
- **Cause:** the combination is picked by batch name and never compared with the PR's current head, as `_state_of` does.
- **Input:** build at head 1, push head 2 with a red check. The row says `queue CI: red at 2222…: 1 failing check(s), slot 1 on …, checks of c0ffee…`.
- **Why it matters:** the PR's own failure is presented as queue CI and links to a build of other code. R9 keeps the two apart.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · A malformed gate label that holds a batch is not named on its row, which says finished (phase 1)

- **Where:** `triage/operations.py:431`
- **Input:** a merged PR labelled `gate:tester@` with its close-out archived. The row reads `you · tester`, while "now" says only `finished` (or `archive PR pending` when the close-out has started).
- **Why it matters:** R13 requires the gate to be named. `gate_holds` ignores the malformed hold that `gated_pr_lane` reports.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · A gate on a cancelled batch's merged PR is in no row and in no section of Flow (phase 1)

- **Where:** `triage/operations.py:484` and `:544`
- **Input:** a batch dispatched, then cancelled, its PR merged by hand with `gate:tester`. The batch is no row, and its PR is left out of the no-batch section because it has a batch.
- **Why it matters:** the Kanban still lists it under Needs you · Tester, so Flow silently drops a held gate.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The nowrap "for" cell pushes a wave's rows outside their card at 390px and off screen below that (phase 1)

- **Where:** `triage/operations_render.py:68` (`white-space: nowrap`)
- **Input:** `2d 10h, last seen 2026-12-30 12:30 UTC`. At 390px the card ends at 374 and the content at 384. At 375px and below the text runs past the screen, and the page does not scroll to it.
- **Why it matters:** R23. A scroll-width check reads 0 here, so it misses this.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · Back after following a batch link keeps the Kanban while the address says view=flow (phase 1)

- **Where:** `triage/operations_render.py:145`
- **Input:** choose Flow, click a batch name, press Back. The address says `#view=flow` and the page shows the Kanban.
- **Why it matters:** the address and the view disagree (R3).

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · gate:ops-pre is not named on a row whose lane is another one in a repo without a queue (phase 1)

- **Where:** `triage/operations.py:435`
- **Input:** a PR labelled `gate:ops-pre` whose run is blocked on a step gate, in a repo with no queue. The row shows `you · developer` and no gate.
- **Why it matters:** R13 names each gate that still holds the batch.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · The queue's closed line omits a release on hold and the section stays closed (phase 1)

- **Where:** `triage/kanban_render.py:641`
- **Cause:** `queue_summary` reads `halted` and `hold` but not `QueueView.release_hold`.
- **Input:** a view with a held release returns no stop, and the section stays closed.
- **Why it matters:** the hidden line is the one that tells the operator to run `fr triage queue retry` (R14).

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · With several open waits the row dates from the first recorded, not the longest (phase 1)

- **Where:** `triage/operations.py:324`
- **Cause:** it takes the first wait recorded, not the oldest.
- **Input:** waits of 5 minutes and 10 hours give `5m`.
- **Why it matters:** this breaks R11, and R12's "longest wait on top".

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · The scenario never shows the merge queue or other batches as a party, and one unit test is a tautology (phase 1)

- **Scenario:** it never shows `the merge queue` or `other batches` as a party. Its train row reads `you · reviewer` because the offline approval is unread, and nothing asserts that.
- **Unit test:** `test_the_kanbans_columns_pills_and_the_stored_ledger_do_not_change` (`tests/unit/test_triage_operations.py:500`) only checks that frozen objects did not change, and never checks the ledger.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · A delivered PR in a repo with no CI now reads "CI, then you · reviewer" and no longer counts as waiting for you (phase 1)

A delivered PR in a repo with no CI now reads "CI, then you · reviewer" and no longer counts as waiting for you

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · A card in an old wave that a link opened is hidden again by the page's own 30-second reload, while the address still names it (phase 1)

A card in an old wave that a link opened is hidden again by the page's own 30-second reload, while the address still names it

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · Closing the inspector undoes a view chosen while it was open, because the step back restores the older entry's view (phase 1)

Closing the inspector undoes a view chosen while it was open, because the step back restores the older entry's view

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · After a card link, a view chosen while the inspector was open is lost at the page's next reload, because the close keeps the older entry's anchor and the anchor wins over view= on load (phase 1)

After a card link, a view chosen while the inspector was open is lost at the page's next reload, because the close keeps the older entry's anchor and the anchor wins over view= on load

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2027-01-02T01:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · A column the reader collapses, or a cutoff set again, is undone by every reload while the address still names a card it hides (phase 1)

A column the reader collapses, or a cutoff set again, is undone by every reload while the address still names a card it hides

<!-- fr:journal kind=review scope=plan id=review-p1 created=2027-01-02T01:02:09+00:00 phase=1 -->
### review-p1 · review · Phase 1 reviewed: 14 findings, then 5 more in fixes; all fixed and checked in three rounds (phase 1)

Reviewer ReviewOperationsP1 raised p1-r1 to p1-r14 on 2eed1618cc..9a3bed159d. FixCheckP1 confirmed them and raised p1-r15 to p1-r17; FixCheckP1b confirmed those and raised p1-r18 and p1-r19; FixCheckP1c confirmed those and raised nothing.

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2027-01-02T01:02:09+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-1 · lens · The phase 1 reviewer found several rules tested only on the successful form of their input (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The published copy now carries up to 400 driver log lines instead of 50, with session tabs and reach commands (phase 1)

3e6fff1ae3: the published copy leaves the Activity section out. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: digest folds failed claim refreshes into the routine "claim refresh" line (phase 1)

9637a831af: a routine kind matches the driver's success form only. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Links to cards in waves the 30-day cutoff hides show nothing, including three live Flow rows that wait for you (phase 1)

a2b68f96bf: a card an address or a row names is shown though the cutoff hides its wave. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A reload loses the Kanban a link opened once an issue is inspected (phase 1)

a2b68f96bf: the view a link opened is in the address. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A delivered PR with no checks reported yet shows PR CI as passed and asks for approval (phase 1)

aec401bcfb: unreported checks are pending by checks_verdict. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Queue CI attaches an old combination to a PR whose head moved, mixing the PR's own red with queue CI (phase 1)

aec401bcfb: a combination counts only at the PR's head. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: A malformed gate label that holds a batch is not named on its row, which says finished (phase 1)

aec401bcfb: a malformed hold is named with its fix. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: A gate on a cancelled batch's merged PR is in no row and in no section of Flow (phase 1)

aec401bcfb: a gate on a batch's merged PR keeps it a row whatever its stage. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The nowrap "for" cell pushes a wave's rows outside their card at 390px and off screen below that (phase 1)

aec401bcfb, 0f9f4e2010: the cell wraps; no box leaves its card at 320px. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: Back after following a batch link keeps the Kanban while the address says view=flow (phase 1)

a2b68f96bf: Back restores the view of the entry it returns to. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: gate:ops-pre is not named on a row whose lane is another one in a repo without a queue (phase 1)

aec401bcfb: ops-pre by the DevOps lane's own rule. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: The queue's closed line omits a release on hold and the section stays closed (phase 1)

aec401bcfb: a release on hold is on the closed line and opens the section. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: With several open waits the row dates from the first recorded, not the longest (phase 1)

aec401bcfb: the oldest wait dates the row. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: The scenario never shows the merge queue or other batches as a party, and one unit test is a tautology (phase 1)

aec401bcfb, 87b934f0c8: both parties in the scenario, a guard that can fail. Confirmed by FixCheckP1.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: A delivered PR in a repo with no CI now reads "CI, then you · reviewer" and no longer counts as waiting for you (phase 1)

16b29d6d8b: one answer to whether CI is owed. Confirmed by FixCheckP1b.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: A card in an old wave that a link opened is hidden again by the page's own 30-second reload, while the address still names it (phase 1)

16e68e805c: a load shows the card the address names. Confirmed by FixCheckP1b.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: Closing the inspector undoes a view chosen while it was open, because the step back restores the older entry's view (phase 1)

281c123d25: the inspector's own close takes only the issue back. Confirmed by FixCheckP1b.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: After a card link, a view chosen while the inspector was open is lost at the page's next reload, because the close keeps the older entry's anchor and the anchor wins over view= on load (phase 1)

80d44207f3, 91cac2b8bb: moving on drops the anchor and what the entry kept for it. Confirmed by FixCheckP1c.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2027-01-02T01:02:09+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: A column the reader collapses, or a cutoff set again, is undone by every reload while the address still names a card it hides (phase 1)

80d44207f3, 91cac2b8bb: a column's or the cutoff's toggle counts as moving on. Confirmed by FixCheckP1c.

<!-- fr:journal kind=decision scope=plan id=tab-owned-by-entry created=2027-01-02T02:51:10+00:00 phase=2 -->
### tab-owned-by-entry · decision · The tab belongs to a history entry like the item and the view; the visit's choice is kept in every entry fr writes (phase 2)

`ADDRESS_SCRIPT`'s OWN is now inspect, tab and view, so Back and Forward take the tab
with the item; the inspector's own close writes `tab: null` with `inspect: null`, so no
tab outlives its batch in the address. The tab chosen for the visit is kept in
`history.state.v` (`frAddress.visit`), written only once a choice exists, so a reload
and the page's own 30-second reload keep it also while an issue is shown. An address
naming only the item and its tab keeps the other names (view, filters). Pages with no
batch never write a tab or `v`: an issue behaves exactly as before.

<!-- fr:journal kind=decision scope=plan id=copy-from-shared-inputs created=2027-01-02T02:51:10+00:00 phase=2 -->
### copy-from-shared-inputs · decision · The published copy is `operations_copy.Shared.copy`, a second board and render given only what Shared lists (phase 2)

`write_board` builds one `Shared` (facts, ranking, merge stops, claims id, ci_none, envs,
gated window, overlaps, board reads, forge budget, skew banner, and the notes made from
these plus the driver's stop) and returns `Written(path, cards, copy)`. The full page adds
statuses, session notes, background, limits, the record, the ledger and the log; `copy`
calls `build_board` and `render_operations(published=True)` without them (statuses is
now optional in `build_board`). `publish` takes the function and calls it only when
scope.yaml has a `publish` command; the watch, the supervisor's render and the driver's
port pass `written.copy`. The copy's parties come from `operations.PUBLISHED`.

<!-- fr:journal kind=decision scope=plan id=record-shares-card-text created=2027-01-02T02:51:10+00:00 phase=2 -->
### record-shares-card-text · decision · A batch's record reuses the card's and Flow's helpers for every value (phase 2)

`kanban_render` exposes `readiness_rows(whose=False)`, `pr_rows`, `lifecycle_rows`,
`timeline`, `member_item`, `focus_command`, `lag_line`, `next_action` and `STATUS_LABELS`;
`operations.row_of` gives Flow's row and the record the same stage, party and facts;
`operations.hint_of` drops a blocked session's runner words from Flow and the record
(R19), so only the Kanban card keeps them.

<!-- fr:journal kind=discovery scope=plan id=page-weight-batch-records created=2027-01-02T02:51:10+00:00 phase=2 -->
### page-weight-batch-records · discovery · Embedding every batch's record grows the live Operations page from 2.77 MB to 4.42 MB (phase 2)

273 batches, one template each (the Kanban's inspect links mark every card). Rendered
over the scratch copy of the live scope; nothing loads from the network and the page
opened without error in Chrome. Records are built lazily but every marked key is embedded.

<!-- fr:journal kind=discovery scope=plan id=browser-evidence-p2 created=2027-01-02T02:51:10+00:00 phase=2 -->
### browser-evidence-p2 · discovery · The phase 2 browser pass ran over a copy of the live scope and the scenario fixture, outside the repo (phase 2)

~/.cache/fr/scratch/operations-p2/ (render.py renders a copy with no runner and a stub
gh; run-shots.sh takes 30+ shots with Chrome headless). Session-tab and Kanban shots use
the fixture, so no live tab, handle or terminal is kept; live shots show forge data only.
No script error; no sideways scroll; inspector boxes in bounds at 1440, 390 and 320.

<!-- fr:journal kind=finding scope=plan id=column-test-red-at-head created=2027-01-02T02:51:10+00:00 phase=2 state=fixed review_scope=in -->
### column-test-red-at-head · finding [fixed] (reviewer: in scope) · test_triage_board_columns failed at the branch head; the Kanban script wired column toggles itself (phase 2)

Phase 1's Kanban script matched `button.coltoggle` clicks and set collapsed columns by
hand. COLUMN_SCRIPT now announces a toggle (`fr:column`) and exposes `frColumns.set`; the
Kanban script uses both, and the test passes.

<!-- fr:journal kind=finding scope=plan id=kanban-pill-overflow created=2027-01-02T02:51:10+00:00 phase=2 state=fixed review_scope=in -->
### kanban-pill-overflow · finding [fixed] (reviewer: in scope) · A card's wait pill ran past its card in narrow Kanban columns (seen in the browser) (phase 2)

`.pill` is nowrap; inside a card it now wraps at the card's width with a rounded
rectangle. Checked in Chrome at 1440 and 390: no pill outside its card.

<!-- fr:journal kind=finding scope=plan id=queue-ci-words-closed-pr created=2027-01-02T02:51:10+00:00 phase=2 state=fixed review_scope=in -->
### queue-ci-words-closed-pr · finding [fixed] (reviewer: in scope) · The CI tab said "no queue build for this PR" for a batch with no PR or a merged one (seen in the browser) (phase 2)

It now says `no PR yet` or `none, the PR is not open`; test_what_the_page_does_not_hold_is_said
pins both.

<!-- fr:journal kind=finding scope=plan id=flow-hint-runner-words created=2027-01-02T02:51:10+00:00 phase=2 state=fixed review_scope=in -->
### flow-hint-runner-words · finding [fixed] (reviewer: in scope) · Flow's row fell back to the card's hint, which carries a blocked cloud session's runner words (phase 2)

R19 keeps those words on the Kanban card alone; Flow and the record use `hint_of`.
test_a_blocked_cloud_sessions_words_stay_on_its_card_alone covers it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2027-01-02T02:51:10+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

docs, the scenario and a browser pass: each defect the browser showed was fixed under its own test where a test can see it (queue CI's words); the two CSS fixes have no non-browser test, and no new code repeats another

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · The published copy's cards carry "the session, working" and the `fr triage batch focus` jump command (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · A tab= typed onto the issue or missing batch already shown stays in the address (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · Each batch's record repeats its card's timeline, CI facts and PR block, over half of the 1.57 MB added (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · The copy's tests pass with most of its party table removed and never check for the focus command or a raising copy (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · AGENTS.md and a touched docstring still say Batches, and _facts duplicates records._values (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · The published copy no longer names the gate that holds a merged PR of no batch, though R20 keeps gates (phase 2)

Returned by FixCheckP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · The tests for the tabs' source times pass when the render time is shown as the time of the session read, because every time in them is the same (phase 2)

Returned by FixCheckP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · The published copy says "session running, no PR yet" for batches whose session is blocked or gone (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The published copy says batches are held by the outstanding and worker limits, computed from defaults (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The published copy names the merge queue as the party of an undelivered run, which a session overrules (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · The published copy's "finished waves: History" link points to a page that is not published (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · An error other than TriageError or OSError while rendering the copy escapes publish and the driver's pass (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · The Session and Summary tabs give the render time as the time of session reads that failed or never happened (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Summary shows the card's status hint as the next action, contradicting Now and Waits for (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2027-01-02T04:57:48+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · After a batch is closed, a view address or a history step writes tab= with no batch shown (phase 2)

Returned by ReviewOperationsP2 to a review that was abandoned (ticket d8206dc6e47a); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r16 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r16 · finding [open] (reviewer: in scope) · A stopped driver's message, which can quote a session's terminal, status and last lines, is printed in the published copy (phase 2)

- **Where:** `commands/triage_kanban_cmd.py:761-764` puts `stopped_line(refusal)` into `Shared.notes`, as a source no session can fill.
- **Path:**
  - When a fresh conflict session does not start its turn, `fr_herdr/hc_session.py` raises an error that names the terminal and its status and ends with the terminal's "last lines".
  - `wave_driver_recovery._start_fresh` wraps that text in a `TransientPassFailure`.
  - The tenth failed pass in a row records it in `driver.yaml`, and `_stop` then renders and publishes.
- **Input:** I raised the error with fr's own `wait_turn_started` over a stubbed terminal, recorded it with `record_refusal`, and rendered the copy. I did not run the driver loop itself. The copy said `omp in t12 did not start a turn … its last lines: > plan: drop the customer table first > reading secrets.env`.
- **Why it matters:** R20 allows no status, terminal or tab in the copy, and R19 allows no session log on any page.
- **Fix direction:** the copy should say that the driver stopped, when and with which cause, without the message.

<!-- fr:journal kind=finding scope=plan id=p2-r17 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r17 · finding [open] (reviewer: in scope) · The next action of a reviewer row says to approve a red PR, or that a session fr did read could not be read (phase 2)

- **Where:** `_review_action`, `operations.py:443`.
- **Red PR (`w7-red`):** the action is `PR #103 is delivered: approve it`, while its CI tab says `fix the failing checks`. The board itself never asks for approval of a red PR.
- **Undelivered green PR (`o-step`, session read as `working`):** the action is `not known: its session could not be read`. That is false, and its verdict says `let the session finish, or focus it`.

<!-- fr:journal kind=finding scope=plan id=p2-r18 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r18 · finding [open] (reviewer: in scope) · The next action says the board gives no reason for an obsolete, not driven or idle batch, though the card's hint gives it (phase 2)

- **Where:** `_need_action`, `operations.py:452`, accepts only hints that start with `needs you`, or a blocked card.
- **Inputs:** each of these gets `not known: the board needs you and does not say why`:
  - an obsolete batch, whose hint is `obsolete: every member closed, retire it with batch cancel`
  - a batch with the hint `not driven`
  - an idle session, whose hint is `idle, dispatched 1560 min ago, no PR…`

<!-- fr:journal kind=finding scope=plan id=p2-r19 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in same-as=p2-r8 -->
### p2-r19 · finding [open] (reviewer: in scope) (same as p2-r8) · A finished or cancelled batch's Summary says it waits for the driver, which acts next, contradicting Now (phase 2)

- **Input:** `w5-done`, one of p2-r8's own inputs, reads Now `finished`, Waits for `the driver`, Next action `nothing for you to do: the driver acts next`.
- **How common, on the live copy:**
  - 225 finished and 19 cancelled batches read that way.
  - 12 more cancelled ones read `not known: its session could not be read`.
- **Cause:** the last two rows of `PARTIES` catch batches that owe nothing. The Kanban already treats a Done card as waiting for no one.
- **What is fixed:** the status hint is gone, and `w7-question` now says `answer it in its session`.

<!-- fr:journal kind=finding scope=plan id=p2-r20 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r20 · finding [open] (reviewer: in scope) · The next action says the merge queue merges an undelivered or red PR, also when only the operator can move it (phase 2)

- **Where:** the `_queued` row, `operations.py:498`. It also matches `waiting: not delivered: …`.
- **Input:** a red PR whose head has no run cursor. Summary says `nothing for you to do: the merge queue merges it`. Its verdict says it is the operator's move: `merge it by hand after review, or deliver it through a run`.
- **Also seen with:** a repo with no clone, a red PR at a step, and the fixture's `w7-queued`.
- **Why it matters:** it tells the operator to do nothing when only they can act.

<!-- fr:journal kind=finding scope=plan id=p2-r21 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r21 · finding [open] (reviewer: in scope) · Rendering the published copy reads the forge again for the typed obligations of merged PRs, against R25 (phase 2)

- **Where:** `Shared.gated` carries the live `typed` reader, and `Shared.board()` runs it a second time for the copy.
- **Input:** on the live state with a logging `gh` stub, `copy()` alone ran `gh pr view 2396 …`.
- **Why it matters:**
  - R25 allows no new forge read, and the Design says the copy reuses the answers.
  - Every publishing pass pays for the read again, and the second answer can differ from the page's.

<!-- fr:journal kind=finding scope=plan id=p2-r22 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r22 · finding [open] (reviewer: in scope) · The published copy says "step not read" for a step that was read, and undercounts how many batches wait for you (phase 2)

- **Step:** `w7-question` reads `step not read` in the copy, while the page shows `Build: implement-phase`. The step was read; the copy was not given it.
- **Count:** the wave header counts only the parties the copy shows. Live wave 40 says `1 waits for you` where the page says 3, and the fixture's wave 7 says 3 where the page says 5.
- **Where:** `operations.py:195` and `operations_render.py:307`.

<!-- fr:journal kind=finding scope=plan id=p2-r23 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r23 · finding [open] (reviewer: in scope) · The copy's dependency hint matches "waits on" while the board says "waits for", so waiting rows read not shown (phase 2)

- **Where:** `COPY_HINTS`, `operations.py:538`, looks for `waits on `. An ordinary waiting batch's hint is `waits for w7-ci (it is pr-open)`.
- **Effect:** every such row says Now `not shown` beside `other batches: w7-ci`.
- **Test gap:** the test passes only because it makes up a `waits on` hint.

<!-- fr:journal kind=finding scope=plan id=p2-r24 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r24 · finding [open] (reviewer: in scope) · In a held repo, a batch whose PR the queue ejected reads you while its verdict says the session's move: held_readiness leaves mover at operator (phase 2)

- **Where:** `held_readiness` in `readiness.py` replaces `whose_move` and the next action, but leaves the new `mover` field at `operator`. The party table reads `mover`.
- **Input:** approved PR, ejected red at its head, repo held by `git.push: ask`, session working.
- **Result:** the verdict says `the session, working`, while the row says `you`. Before the fix it said `the agent`.
- **Fix:** set `mover` wherever `whose_move` is replaced, including when it is taken from the verdict without the hold.

<!-- fr:journal kind=finding scope=plan id=p2-r25 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r25 · finding [open] (reviewer: in scope) · A delivered PR whose CI still runs reads you · reviewer and counts as waiting for you in a repo with no queue.ci, against R10 (phase 2)

- **Where:** `_ci_then_review` in `operations.py` now gives way whenever the verdict is the operator's move. That is every PR in a repo with no `queue.ci`; the halted-queue verdict has the same mover.
- **Input:** delivered PR, checks pending, no `queue.ci`. Page and copy both changed from `CI, then you · reviewer` to `you · reviewer`, and the wave counts 1.
- **Why it matters:** R10 says such a PR reads `CI, then you · reviewer` and does not count.
- **Test:** `test_one_answer_to_whether_ci_is_owed…` passes only because the fix added a `queue.ci` config to it.

<!-- fr:journal kind=finding scope=plan id=p2-r26 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r26 · finding [open] (reviewer: in scope) · A green PR whose run cursor was not read shows an empty Next action and waits for you · reviewer, though the move is the driver's (phase 2)

- **Input:** no cursor read yet, or a read that failed without a known cause; green checks.
- **Result:** Summary shows `you · reviewer` with a blank Next action, and the verdict says it is the driver's move.
- **Cause:** `_reviews` rightly lets go, but `_needs_you` then takes the batch. Its hint is `""` by design, so `_need_action` prints nothing. The comment "which the board always words" is not true here.
- **Test gap:** the combination test always sets a hint.

<!-- fr:journal kind=finding scope=plan id=p2-r27 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r27 · finding [open] (reviewer: in scope) · Beside the driver, the next action says the queue merges a PR it ejected, or tells you to look at a PR whose cursor was not read (phase 2)

- **Ejected PR:** an approved PR ejected red or for a conflict reads `none: the queue merges it`, beside `queue CI: red at …: its combination failed`. Before, it said `the driver acts next`. `in_queue_order` changes the verdict to `not-queued` but keeps the old next action.
- **Cursor not read:** `w7-queued` with its session gone reads `the driver` and `look at the PR`.

<!-- fr:journal kind=finding scope=plan id=p2-r28 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r28 · finding [open] (reviewer: in scope) · An unknown session status makes a merged batch, a CI re-run or an ejected PR read not known, though the move is the driver's (phase 2)

- **Cause:** `_unread` no longer requires that there is no PR.
- **Inputs:** with an unknown session status, each of these reads `not known: its session could not be read`, where it used to read `the driver`:
  - a merged batch whose close-out is due
  - a red PR whose CI the driver re-runs
  - an approved PR the queue ejected
- **Fix:** let this row hold only when there is no PR or the verdict is the session's move.

<!-- fr:journal kind=finding scope=plan id=p2-r29 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r29 · finding [open] (reviewer: in scope) · The published copy names you · reviewer for a PR whose run has not delivered, which a session's question overrules on the page, against R20 (phase 2)

- **Cause:** `_reviews` adds the board's `awaiting` to the copy's table. Without a lane, that is an undelivered green PR.
- **Input:** no cursor, no clone, or a halted or unconfigured queue. With the session blocked, the page says `you`, `answer it in its session`; the copy says `you · reviewer`.
- **Why it matters:** R20 wants `not shown` where a session could overrule, and the Design allows `you` only for a gate or a lane. The copy said `not shown` before.

<!-- fr:journal kind=finding scope=plan id=p2-r30 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r30 · finding [open] (reviewer: in scope) · In a held repo, an approved green PR whose conflict was handed back at this head, or whose dependency's merge is stopped, reads you with an empty Next action: _need_action has no fallback when the card's hint is a status or a wait (phase 2)

operations.py: _needs_you takes the batch because the card needs the operator for the queue hold, but an earlier branch in kanban.py had worded the hint as a status or a wait, so no text was left.

<!-- fr:journal kind=finding scope=plan id=p2-r31 created=2027-01-02T09:31:12+00:00 phase=2 state=open review_scope=in -->
### p2-r31 · finding [open] (reviewer: in scope) · In a repo that is held while its queue is halted, an approved green PR reads you beside the next action none: waiting: held: held_readiness keeps the operator as mover but words the action as none (phase 2)

readiness.py: the function kept the operator as mover but always worded the action as none: <state>.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2027-01-02T09:31:12+00:00 phase=2 -->
### review-p2 · review · Phase 2 reviewed twice, then checked in rounds: 31 findings, all fixed (phase 2)

ReviewOperationsP2 raised p2-r1 to p2-r13 and FixCheckP2 p2-r14 and p2-r15; that review was voided, because its fix changed a file no finding covered, and issued again. ReviewOperationsP2b confirmed them but for p2-r8, which it kept as p2-r19, and raised p2-r16 to p2-r23. FixCheckP2b confirmed those and raised p2-r24 to p2-r29; FixCheckP2c confirmed those and raised p2-r30 and p2-r31; FixCheckP2d confirmed those and raised nothing. The screenshots are ReviewOperationsP2b's, taken before the last three fixes; those of the delivered branch are taken at deliver.

<!-- fr:journal kind=decision scope=plan id=review-limit-delegated created=2027-01-02T09:31:12+00:00 phase=2 -->
### review-limit-delegated · decision · The extra round after the limit was granted by the operator's orchestrator under his delegation, not typed by him (phase 2)

fr's question review-rounds-feat-batch-wave-operations-862a9520fbc2 was answered One more round by the wave orchestrator's session through this session's form, so fr reads the answer as the operator's. The operator's instruction, read in that session (30 December 22:35): if session reviewers ask for a 3rd review, you decide based on the context and answer them so they can continue. It covers the number of review rounds only. Nothing was left open after the round, so nothing was marked under it. The orchestrator says it answered none of the seven design questions; those stand as the operator's.

<!-- fr:journal kind=decision scope=plan id=party-table created=2027-01-02T09:31:12+00:00 phase=2 -->
### party-table · decision · One table decides whom a batch waits for, since when and what comes next; it has 15 rows where the spec's R10 has 12 (phase 2)

It is PARTIES in operations.py, first match, and a row holds only when it has a next action. Beside the spec's rows: no one, for a batch that owes nothing; you, when the PR's verdict is the operator's move; you, for a batch the drive does not select. What Overview lists under Needs you now reads you here, or CI, then you: the row reads views.needs_you itself. A merge queue is named only for an approved, delivered PR that is not red, not ejected and selected. A status is never given as an action.

<!-- fr:journal kind=decision scope=plan id=copy-parties created=2027-01-02T09:31:12+00:00 phase=2 -->
### copy-parties · decision · The published copy names a party only by the rows no session fills (phase 2)

Rows of the table marked for the copy: no one, the gate, CI then you, the reviewer, the other lanes, other batches, CI and the merge queue, the last three of a PR only once its run delivered. Everything else reads not shown, and the copy gives no next action. It can differ from the page where the page's row comes from a session or a need, for example an open question.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: The published copy's cards carry "the session, working" and the `fr triage batch focus` jump command (phase 2)

The live and fixture copies hold no focus command and no Whose move; w7-step reads Next action not shown, and restoring the old rows fails the copy's tests. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: The published copy says "session running, no PR yet" for batches whose session is blocked or gone (phase 2)

No "session running" in either copy; w7-gone, w7-question and live roadmap-priority read not shown. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The published copy says batches are held by the outstanding and worker limits, computed from defaults (phase 2)

No "held by the" in either copy; the copy of a batch the default limits hold prints an empty hint. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The published copy names the merge queue as the party of an undelivered run, which a session overrules (phase 2)

Live issue-filters and wave-operations, both undelivered at plan-review, read not shown; dropping the delivered guard fails a test. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: The published copy's "finished waves: History" link points to a page that is not published (phase 2)

Both copies say "finished waves: History" as plain text with no history.html link. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: An error other than TriageError or OSError while rendering the copy escapes publish and the driver's pass (phase 2)

publish catches every Exception; narrowing it back to TriageError and OSError fails the test that runs the command, watch, driver pass and supervisor. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: The Session and Summary tabs give the render time as the time of session reads that failed or never happened (phase 2)

w7-after names no session read and w7-question dates its Session tab 2026-12-30 12:30, its own last good read, not the render. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: After a batch is closed, a view address or a history step writes tab= with no batch shown (phase 2)

762 random Chrome steps with Close, Back, Forward and typed view addresses never left tab= without a batch shown. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: A tab= typed onto the issue or missing batch already shown stays in the address (phase 2)

Typing tab=ci onto an issue or batch:gone is stripped at once, on Operations, Overview, Issues and History. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: Each batch's record repeats its card's timeline, CI facts and PR block, over half of the 1.57 MB added (phase 2)

273 live batch templates are 0.83 MB instead of 1.57 MB, and every CI and Timeline panel fills from its own card. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: The copy's tests pass with most of its party table removed and never check for the focus command or a raising copy (phase 2)

Removing the CI or the merge queue row of PUBLISHED fails a test, as do the restored focus command and a raising copy that escapes. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: AGENTS.md and a touched docstring still say Batches, and _facts duplicates records._values (phase 2)

AGENTS.md says Operations and Kanban card in both places, the _write_board docstring says Operations, and _facts is gone for records.record_values. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: The published copy no longer names the gate that holds a merged PR of no batch, though R20 keeps gates (phase 2)

The fixture copy shows gadgets#300 with gate:tester, you, tester in Flow and on its Kanban card, without the pass command. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: The tests for the tabs' source times pass when the render time is shown as the time of the session read, because every time in them is the same (phase 2)

Dating the session read or the activity record by the render time, or by observed_at, now fails the four-panels test each time. Confirmed by ReviewOperationsP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r16-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r16 -->
### p2-r16-resolved · finding [fixed] · resolves p2-r16: A stopped driver's message, which can quote a session's terminal, status and last lines, is printed in the published copy (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r17-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r17 -->
### p2-r17-resolved · finding [fixed] · resolves p2-r17: The next action of a reviewer row says to approve a red PR, or that a session fr did read could not be read (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r18-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r18 -->
### p2-r18-resolved · finding [fixed] · resolves p2-r18: The next action says the board gives no reason for an obsolete, not driven or idle batch, though the card's hint gives it (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r19-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r19 -->
### p2-r19-resolved · finding [fixed] · resolves p2-r19: A finished or cancelled batch's Summary says it waits for the driver, which acts next, contradicting Now (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r20-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r20 -->
### p2-r20-resolved · finding [fixed] · resolves p2-r20: The next action says the merge queue merges an undelivered or red PR, also when only the operator can move it (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r21-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r21 -->
### p2-r21-resolved · finding [fixed] · resolves p2-r21: Rendering the published copy reads the forge again for the typed obligations of merged PRs, against R25 (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r22-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r22 -->
### p2-r22-resolved · finding [fixed] · resolves p2-r22: The published copy says "step not read" for a step that was read, and undercounts how many batches wait for you (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r23-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r23 -->
### p2-r23-resolved · finding [fixed] · resolves p2-r23: The copy's dependency hint matches "waits on" while the board says "waits for", so waiting rows read not shown (phase 2)

Fixed in 5f115271c9. Confirmed by FixCheckP2b.

<!-- fr:journal kind=finding scope=plan id=p2-r24-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r24 -->
### p2-r24-resolved · finding [fixed] · resolves p2-r24: In a held repo, a batch whose PR the queue ejected reads you while its verdict says the session's move: held_readiness leaves mover at operator (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r25-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r25 -->
### p2-r25-resolved · finding [fixed] · resolves p2-r25: A delivered PR whose CI still runs reads you · reviewer and counts as waiting for you in a repo with no queue.ci, against R10 (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r26-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r26 -->
### p2-r26-resolved · finding [fixed] · resolves p2-r26: A green PR whose run cursor was not read shows an empty Next action and waits for you · reviewer, though the move is the driver's (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r27-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r27 -->
### p2-r27-resolved · finding [fixed] · resolves p2-r27: Beside the driver, the next action says the queue merges a PR it ejected, or tells you to look at a PR whose cursor was not read (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r28-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r28 -->
### p2-r28-resolved · finding [fixed] · resolves p2-r28: An unknown session status makes a merged batch, a CI re-run or an ejected PR read not known, though the move is the driver's (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r29-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r29 -->
### p2-r29-resolved · finding [fixed] · resolves p2-r29: The published copy names you · reviewer for a PR whose run has not delivered, which a session's question overrules on the page, against R20 (phase 2)

Fixed in ff249e21d5 and 8a08ae7e4a: one table in operations.py decides the party, its time and the next action. Confirmed by FixCheckP2c.

<!-- fr:journal kind=finding scope=plan id=p2-r30-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r30 -->
### p2-r30-resolved · finding [fixed] · resolves p2-r30: In a held repo, an approved green PR whose conflict was handed back at this head, or whose dependency's merge is stopped, reads you with an empty Next action: _need_action has no fallback when the card's hint is a status or a wait (phase 2)

Fixed in d6fdfc02ff. Confirmed by FixCheckP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r31-resolved created=2027-01-02T09:31:12+00:00 phase=2 state=fixed resolves=p2-r31 -->
### p2-r31-resolved · finding [fixed] · resolves p2-r31: In a repo that is held while its queue is halted, an approved green PR reads you beside the next action none: waiting: held: held_readiness keeps the operator as mover but words the action as none (phase 2)

Fixed in d6fdfc02ff. Confirmed by FixCheckP2d.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md's closed list of parties leaves out `CI, then you · reviewer`, which does not count as waiting for you

**r1 · medium · `docs/fr-triage.md:603-604`: the list of parties leaves out `CI, then you · reviewer`.**
- The page gives a closed list: you, the agent, background work, CI, the merge queue, other batches or the driver.
- A delivered PR whose checks run reads `CI, then you · reviewer` (`triage/operations.py:299` and the `ci-then-you` row of `PARTIES`, from `:583`). `Owner.yours` excludes it from the wave's "wait for you" count.
- A reader sees "you · reviewer" on a row that the header doesn't count, and nothing explains it. Spec R10 and R26 ask for this.
- Add the party and say it doesn't count as waiting for you yet.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage.md says the merge queue is a closed section, but a halted or held queue, or a release on hold, starts open

**r2 · medium · `docs/fr-triage.md:609-611`: a halted or held merge queue is not closed.**
- The page says the merge queue, Time per wave, the held issues and the log "are each a closed section".
- `queue_summary` (`triage/kanban_render.py:770-782`) opens the queue section on a halt, a hold or a release on hold. I ran it with a halted view and got `('1 ready · halted (push refused)', True)`.
- The page leaves out the one case where the section asks for attention (R14).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage.md says every log line but four routine kinds is shown whole; repeated queue lines fold too, and only the newest 400 lines are read

**r3 · low · `docs/fr-triage.md:611-613`: the log description is wrong about repeated queue lines and gives no limit.**
- It lists four routine kinds and says the log "shows every other line whole".
- `digest` (`triage/drive_log.py:197-232`) also folds a queue line that repeats the one before it for its repo. Three equal lines gave one whole line and `queue o/r, the same line again: 2 lines, …`.
- Only the newest 400 lines are read (`SHOWN`), which this page doesn't say.
- `docs/fr-wave-driver.md:905-909` states both correctly, so the two pages contradict each other.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-triage.md says queue CI always has a link to its checks; only an entry built in a slot on github.com has one

**r4 · low · `docs/fr-triage.md:602`: queue CI often has no link.**
- The page says PR CI and queue CI are "two entries, each with a link to its own checks".
- `_queue_ci` (`triage/operations_render.py:227-249`) adds a link only for an entry built in a slot, and only on github.com. Otherwise it prints the commit as text, or nothing.
- The scenario pins the unlinked form: `queue CI: waiting: CI running`.
- The page also doesn't say that a queue build's results are not shown, which the row itself says.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-triage.md's list of wave header counts leaves out "merged with issues still open"

**r5 · low · `docs/fr-triage.md:592-593`: the wave header's groups are incomplete.**
- It lists merged, in flight, waiting and ended without merging.
- `WAVE_COUNTS` (`triage/views.py:128-134`) has a fifth group, `merged with issues still open`. The same page names it for Overview, so the two sections differ.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · The help of `fr triage operations` and cli.md say Flow shows each unfinished wave; a finished wave with an open gate is in Flow too

**r6 · low · `commands/triage_kanban_cmd.py:1099`, copied to `docs/reference/cli.md:206`: "each unfinished wave's batches" is wrong.**
- `finished_waves` (`triage/batch_drive.py:809-826`) counts a wave as finished once every batch is archived or ended.
- `owes` (`triage/operations.py`) still gives a row to an archived batch whose gate is open, so a finished wave can be in Flow. Spec R5 wants that, and the fixture's `w6-closed` is such a batch.
- Say "each wave that still owes something", as the two explainers do, then regenerate the CLI list.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · The fr-triage skill and its mirrors still name `board --watch` in the driver paragraph instead of `operations --watch`

**r7 · low · `plugins/super-fr/skills/fr-triage/SKILL.md:103` and both mirrors: an old command name remains.**
- The driver paragraph still says "`board --watch` paces the same way".
- `board` is now a hidden old name (`commands/triage_kanban_cmd.py:1144`), and line 107 of the same skill uses `fr triage operations --watch`. R26 covers the skill.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · The docs stamp says fr-audit.md names no triage page, but that page describes the Architecture page and its command

**r8 · low · `.docs-reviews/feat-batch-wave-operations.yaml:3`: the stamp's reason is false.**
- It says `fr-audit.md` "names no triage page".
- That page describes the Architecture page and its `fr triage architecture render` command (lines 171-203), and the audit skill lists Architecture among the six triage pages.
- The page does still hold. The reason should be that it doesn't name the Batches page.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · shape.md names `kanban` as an old command (it is `board`) and says the copy is made only for `--publish`, though the driver and supervisor make it too

**r9 · low · `shape.md`: two statements contradict the diff.**
- "`kanban` and `batches` stay as old names": the old names are `batches` and `board` (`commands/triage_kanban_cmd.py:1144`). `fr triage kanban` answers `No such command 'kanban'`.
- "the copy, made only for `--publish`": the driver (`triage/wave_driver_execute.py:559`) and the supervisor (`commands/triage_drive_loop.py:500`) also render it, without that flag, when `scope.yaml` has a `publish` command.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2027-01-02T16:03:41+00:00 state=open review_scope=out -->
### l-docs-accuracy-r10 · finding [open] (reviewer: out of scope) · The pages say a blocked cloud session's text shows on Overview only; its Kanban card on Operations holds it too

**r10 · low · out of scope · `docs/fr-wave-driver.md:961-964`, `docs/fr-triage.md:544-545`: the privacy note misses a place.**
- Both pages say a blocked cloud session's text shows on Overview, and the driver page warns about it before you publish pages.
- The batch's Kanban card on Operations holds the same text (`triage/kanban.py:953-957`), and R19 keeps it there.
- Someone who shares `operations.html` by hand isn't warned. The `--publish` copy is not affected. This was already so before the change.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The Operations page's Activity section prints a stalled session's last terminal lines from drive.log, and its window grew from 50 to 400 lines, against R19

**l-security-r1 · in · P2 (confidence 0.85): the Activity section prints a stopped session's terminal lines, and this change widens its window from 50 to 400 log lines.**
- **Input:** an hc session that stalls.
  - `fr_herdr/hc_session.py:361-388` raises an error ending in `its last lines:` and the terminal tail.
  - `wave_driver_recovery.py` (`_start_fresh`) wraps that error, and `triage_drive_loop.py` writes the full message to `drive.log` as `transient` and `refusal`.
- **What happens:** `_activity_entries` (`triage_kanban_cmd.py:670`) now reads `SHOWN = 400` lines, and `digest` (`drive_log.py`) keeps every non-routine line whole.
- **Evidence:** I raised the error with fr's own `wait_running` over a stubbed terminal, then logged it with 60 later lines.
  - `operations.html` held the planted terminal line twice.
  - The old 50-line window no longer held it.
  - The masthead and the published copy did not contain it.
- **What should happen:** R19 allows no session log on any page, and `driver_record.stopped_note` already hides this same message in the masthead for that reason. R15 asks for refusals and transient failures whole, so the two requirements conflict here.
- **Fix direction:** cut the text from `its last lines:` on when the page shows the entry, or before it is logged.
- **Reach:** local page only. The live log copy holds no such line today.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2027-01-02T16:03:41+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · Overview's stopped-driver row prints the refusal's message, which can quote a session's terminal; fr does not publish that page and the base did the same

**l-security-r2 · out · P3 (confidence 0.9): Overview's line about a stopped driver can quote a session's terminal.**
- **Can it?** Yes. `views.py:589` puts `stopped_line(refusal)` in the "Needs you now" row, and that includes `refusal.message`. With the input above, the row printed the planted terminal line.
- **Where is the page published?** fr does not publish it.
  - `publish_board` is called only for the Operations copy.
  - The state ref's `REF_FILES` lists neither the rendered pages nor `driver.yaml` nor `drive.log`.
  - It leaves the host only if the operator shares `overview.html` by hand.
- **Did this change cause it?** No. The same call is in the base at `views.py:578`, and the `views.py` diff does not touch it. This change removed the same text from the Batches page's notes. Operations calls `needs_you` without the driver, so the row cannot reach the copy.
- **Fix direction:** use `stopped_note(refusal, page=True)` on Overview too.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2027-01-02T16:03:41+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · The published copy's note on stale in-progress labels prints the local --dir path, user name included, as the base did

**l-security-r3 · out · P3 (confidence 0.8): the published copy prints the local `--dir` path in a note.**
- **Input:** a scope run with `--dir /Users/<name>/…` that has closed issues still labelled `fr:in-progress`.
- **What happens:** `in_progress_note(facts, scope_args)` goes into `Shared.notes`, so the copy shows three commands with the full path and the user name. I saw this on a copy of the live state.
- **Cause:** the base published the same note. It is not session data, so R20 is not broken.
- **Fix direction:** give the copy the count without the commands.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · The shape file says kanban and batches stay as old command names, but the old names are batches and board, and fr triage kanban does not exist

**l-security-r4 · in · P3 (confidence 1.0): the shape file names an old command that does not exist.**
- **Where:** `shape.md` says "`fr triage operations`; kanban and batches stay as old names".
- **What the code does:** the old names are `batches` and `board` (`triage_kanban_cmd.py:1144`). `fr triage kanban` answers `No such command 'kanban'`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · Card.handed_back uses a new event walk that ignores continues_move, so after a runner move a handed-back ejected PR reads the driver instead of the agent; the same name means something else inside _card

**l-simplicity-r1 · P2 · `_handed_back` is a new event walk that gets a runner move wrong**
- **Where:** `kanban.py:849` and `:1077`; read by `_turn` in `operations.py`.
- **Cause:** it stops at any `DispatchEvent`. The repo's other per-dispatch walks (`handbacks_since`, `held_conflict`) skip a move's own dispatch with `continues_move`, because the hand-back carries over a move.
- **Input:** an approved PR, ejected red at its head, `red_handback` delivered to its session, session idle.
- **What happens:** the row reads `the agent`. Append a move (`replacement` plus its `dispatch`) and it reads `the driver`, "nothing for you to do: the driver acts next". The driver's own `red_decision` still answers `skip`, so nothing acts next.
- **What should happen:** the row stays the agent's.
- **Naming:** inside `_card`, the local `handed_back` (`:936`, a conflict at this head that is not held) means something other than the field `Card.handed_back` (`:1077`).
- **Fix:** put the lookup in `handback_rules.py` beside its siblings, use `continues_move`, and give the two values different names.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · The shape file says kanban and batches stay as old command names, but the code registers batches and board, and fr triage kanban does not exist

**l-simplicity-r2 · P2 · The shape file names an old command that does not exist**
- **Where:** `shape.md` says "`fr triage operations`; kanban and batches stay as old names".
- **Evidence:** the code registers `batches` and `board` (end of `triage_kanban_cmd.py`). `fr triage kanban --help` answers "No such command 'kanban'".
- **Fix:** write "batches and board".

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · HintKind says a hint is never read from its words, yet hint_of, _lane_hint and _stop_hint still match text, and the kinds session and lane are never read

**l-simplicity-r3 · P3 · `hint_kind` was added so that no one reads a hint's words, yet three readers still do**
- **Where:** `HintKind` at `kanban.py:201` says it is "never read from its words".
- **Evidence:** only `need` and `waits` are ever read (`operations.py:406`, `:539`). `session` and `lane` are set and never read.
- **The readers that still match text:** `hint_of` (`:136`) tests `startswith(NEEDS_YOU)`, `_lane_hint` (`:616`) compares the full string, and `_stop_hint` (`:621`) tests a prefix.
- **Why it matters:** rewording a hint can change what the page or the published copy prints.
- **Fix:** have `hint_of` and `_lane_hint` read the kind, and give a merge stop its own kind. Otherwise drop the unused kinds and the claim.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · _dead and the "cannot land: re-plan or cancel" branch of _need_next are never reached from a real board, and add a fourth source to the hardest function to read

**l-simplicity-r4 · P3 · `_dead` and its "cannot land: re-plan or cancel" text are never reached from a real board**
- **Where:** `operations.py:396` and the `last` branch of `_need_next` (`:523`).
- **Evidence:** removing it changed 0 of 1,936 generated boards. I also built cancelled, abandoned and unknown dependencies, with and without a wave. Each already carried Overview's `blocked-batch` need, or the obsolete reason, which wins. Only a hand-made card in `test_each_row_of_the_party_table…` reaches the text.
- **Cost:** it adds a fourth source to `_need_next`, the hardest function here to read in one pass, and it imports the private `waits._DEAD`.
- **Fix:** delete `_dead`, the import, the branch and the hand-made case.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · Card.awaiting is set by the board and by several tests but nothing reads it any more

**l-simplicity-r5 · P3 · `Card.awaiting` has no reader**
- **Where:** set at `kanban.py:1069`, declared at `:441`.
- **Evidence:** the party table stopped using it when the reviewer row moved to the lane. Nothing in `packages/` reads the field, but the tests still set it as if it mattered (`_pr_card`, two party tests, the "reset every field" test, the copy's table test).
- **Fix:** remove the field, its comment and those test settings.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · The readiness rows left out beside the party are listed three times (the whose option, _copy_rows, the inspector's label match), and the whose docstring names a caller that is gone

**l-simplicity-r6 · P3 · The facts left out beside the party are listed in three places, and one docstring describes a caller that is gone**
- **Where:** `readiness_rows(whose=False)` drops "Whose move". Its only caller, `_copy_rows`, then drops "Next action" and "Command" by label. `inspector.py:715` drops all three again by comparing `<dt>` text.
- **Stale text:** the docstring says `whose` is for the batch's record, but the record now clones the card in the browser.
- **Why it matters:** renaming a label in Python silently puts the second answer back in the CI tab.
- **Fix:** drop the `whose` option, and mark those rows in the markup (for example `data-card-only`) so the script does not match words.
- **Same origin:** `lag_line` and `pr_rows` were split out for the record and now have one caller each, in their own module.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · _owner decides the copied time and the ledger source by which function object sits in PartyRow.since, which the table does not show

**l-simplicity-r7 · P3 · `PartyRow` does not say everything `_owner` decides from it**
- **Where:** `operations.py:684` and `:687`.
- **Cause:** whether the copy may show a row's time, and whether the dwell ledger is named as a source, depend on which function object sits in `row.since`.
- **Why it matters:** wrapping `_column_since`, or adding a second ledger-dated function, silently drops "dwell ledger" from Summary's sources. Nothing in the table shows that.
- **Fix:** let the time function return its source with the time, for example a `source` on `Since`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · owner_of and FORWARD_SCRIPT exist only for tests, and operations.py declares IN_FLIGHT and LANDED again though batch_drive has them

**l-simplicity-r8 · P3 · Code kept only for tests, and constants declared again**
- `owner_of` (`operations.py:672`) has no production caller. `row_of` builds the same `_Ask` and calls `_owner`, so the party tests enter by a door the page does not use.
- `FORWARD_SCRIPT` (`components.py:601`) is read only by a test. The page calls `_forward_script(key)`.
- `IN_FLIGHT` and `LANDED` (`operations.py:73-74`) repeat the constants of the same name and value in `batch_drive`, which the module already imports from.
- **Fix:** test through `row_of(...).owner`, drop `FORWARD_SCRIPT`, and import the two sets.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · The party tests are tied to hard-coded row numbers and two table-size counts, so adding a row breaks them with no behaviour broken

**l-simplicity-r9 · P3 · The party tests are tied to row numbers and table sizes**
- **Where:** `_expected` returns hard-coded row numbers 1 to 15, and `_copy_expected` and `_broken` test sets of those numbers. `test_triage_operations_copy.py:192` asserts that 8 rows are copied, and `:259` asserts `len(COPY_HINTS) == 7`.
- **Why it matters:** inserting one row means renumbering every later return and each set, although no behaviour broke. The two counts catch nothing that the cases beside them do not.
- **Fix:** name the rows, compare by name, and delete the two counts. The generated test itself is worth keeping: most clauses I removed changed its answers.

**Matters of taste, not findings**
- `Gates`, three fields of `GatedCard` and `Card.bad_holds` carry the same gate facts. One type would do.
- The front session's status is worked out in `_card`, in the card renderer and in `operations._front`. A `Card.front_status` property would serve all three.
- `_board(party)` is a factory with one caller.
- `_tone` still compares `whose_move` with a string, though `Readiness.mover` now exists.
- The Kanban's wait pill and Flow's party can differ for one batch on the same page. The spec keeps `wait_of` unchanged, so I did not raise it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · test_gate_vocabulary fails at HEAD: operations.py:707 and :717 spell the old gate's word in two new literals, so the full suite is red

**l-tests-r1 · P1 · confidence 0.99 · `packages/fr/src/fr/triage/operations.py:707` and `:717`**
- `tests/unit/test_gate_vocabulary.py::test_no_source_names_the_old_gate_outside_its_one_reader` fails at HEAD in the worktree (1 failed, 50 passed).
- It reports the two new literals `"you · devops"`. The tripwire allows that word only as a `Role` constant or a lane name.
- The full suite, and so CI, is red. Build the words from the existing role or lane, as `_role_of` does, rather than widening the tripwire.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · triage-operations.sh fails when its two renders fall in different minutes: the same filter keeps the activity record, dwell ledger, session reads and Session tab stamps

**l-tests-r2 · P2 · confidence 0.98 · `tests/scenarios/triage-operations.sh:145-152`**
- This is the known fact you asked me to judge: it is a real defect of this change. The scenario fails whenever the two renders fall in different minutes.
- I put `sleep 62` between the renders, and it ended with `SCENARIO FAIL: a second render of the same state wrote other bytes`.
- More stamps leak than the two you named. The diff shows:
  - `activity record of …`
  - `dwell ledger of …`
  - `session reads of …` (12 lines)
  - 10 bare `<when>` values in the Session tab
- Stripping only the two named stamps would leave it flaky. Replace each render's own minute with a placeholder in both files, or give both renders one clock.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test checks what write_board passes through Shared.needs and Shared.board: dropping the merge stops, no-CI repos, gated inputs, environments or session statuses passes every test

**l-tests-r3 · P2 · confidence 0.95 · `packages/fr/src/fr/triage/operations_copy.py:92-124`**
- No test checks that `write_board` hands the page's sources through `Shared`. The generated party-table test (`_make`) calls `needs_you` and `build_board` itself, so it bypasses `Shared.needs` and `Shared.board`.
- Each of these survives:
  - `Shared.board` with `stops={}`, `ci_none=()`, no `gated`, or no `final_envs`
  - `Shared.needs` with the sessions' statuses ignored, without `reads`, or without `ci_none` and `stops`
- With `stops={}`, a stopped merge never shows on Operations or in the copy. With `ci_none=()`, a repo with no CI reads `CI, then you · reviewer` again (the p1-r15 defect).
- One `write_board` test should use a stop, a no-CI repo, a final environment and a gated PR, and read the rows.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · R5's "waves in flight first" is untested: removing it from the sort passes, because the live wave is also the highest in both fixtures

**l-tests-r4 · P2 · confidence 0.97 · `packages/fr/src/fr/triage/operations.py:852`**
- R5 puts waves with a batch in flight first. Removing `not w.open` from the sort survives.
- In both fixtures the live wave also has the highest number (`_world`: wave 5; the scenario: wave 7), so the two rules give the same order.
- Needed: a live wave numbered below one that has only gates left.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The queue entry's ejected-at-live-head check, its base and its build time are untested in _queue_entries; a re-pushed PR would read as still ejected

**l-tests-r5 · P2 · confidence 0.95 · `packages/fr/src/fr/triage/kanban.py:1131-1135`**
- Three changes to the queue entry survive:
  - `ejected=bool(head)`, without comparing it to the live head
  - `base=combo.tip`
  - `built_at=None`
- I ran the first on a PR ejected at an old head and then pushed again. The correct code says `the merge queue` with Queue current. The mutant says `the driver` with Queue failed.
- The other two make queue CI name the wrong base and drop its "since" (R9). The render test plants a finished `QueueEntry`, and the builder test checks only slot and tip.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The failure path of Once is untested: a failed typed-obligations read turned into "owes nothing" passes every test

**l-tests-r6 · P2 · confidence 0.93 · `packages/fr/src/fr/triage/operations_copy.py:49-54`**
- The failure path of `Once` has no test. Replacing `self.answers[key] = exc` with `()` survives.
- With that change, a failed read of a merged PR's typed obligations becomes "owes nothing", on the page and in the copy. `gated_merged` would otherwise mark the repo unread.
- Needed: a reader that raises, asserting that both the call and `replay` raise.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · The copy's "every source a session fills" test does not plant sessions.notes, so a runner's error text leaking into the published copy passes

**l-tests-r7 · P2 · confidence 0.9 · `tests/unit/test_triage_operations_copy.py:60-95`, `packages/fr/src/fr/commands/triage_kanban_cmd.py:765`**
- The test says it plants a marker in every source a session fills, but `sessions.notes` is not one of them. That is the note made when a runner's `session_notes` raises, and it quotes the runner's error.
- Adding `*sessions.notes` to the copy's notes survives, so an R20 leak there would go unseen.
- Adding the unread-session notes or the record notes is caught only by the scenario, not by a unit test.
- Needed: a runner whose `session_notes` raises with the marker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · The rule that the copy prints no verdict of an unlisted kind is untested: removing all three COPY_VERDICTS checks passes

**l-tests-r8 · P3 · confidence 0.9 · copy allow-list, `kanban_render.py:478`, `:486`, `:679` and `operations.py:657`**
- "A verdict of a kind not listed is not printed" has no test. Removing all three `COPY_VERDICTS` checks survives, and so does changing `"conflicting": False` to `True`.
- `COPY_HINTS` has such a test; the verdicts need the same, with one kind removed from the table.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · Untested paths: the wave fold's changed mark, the close-out session in the Session tab, an ejected Queue mark at another stage, the empty Flow line, a forwarding page that cannot be written

**l-tests-r9 · P3 · confidence 0.9 · smaller paths with no test.** Each of these survives:
- the wave fold's `items` made constant, so the `changed` mark never appears (`operations_render.py:324`)
- the Session tab without its close-out session and close-out focus command (`operations_render.py:470`, `:482`)
- an ejected entry marking Queue failed only when the stage is Queue, against R8's "whatever the current stage is"
- the "No batch owes anything now." line removed (`operations_render.py:357`), which acceptance names as the state `no-active-wave`
- `forward_legacy` moved outside its `try`, so a `batches.html` that cannot be written ends the command instead of warning (`triage_kanban_cmd.py:814`)

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · shape.md says kanban and batches stay as old command names; they are batches and board, and fr triage kanban does not exist

**l-tests-r10 · P3 · confidence 0.99 · `shape.md`**
- It says "`fr triage operations`; kanban and batches stay as old names". The old names are `batches` and `board`, and `fr triage kanban` answers `No such command 'kanban'`.
- I found no other contradiction with the diff.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2027-01-02T16:03:41+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · fr-triage.md and fr-wave-driver.md say only the terminal's last lines are left out of a log line, but the cut also drops what follows them

Raised by LensFixCheck in the first fix round: without_terminal (drive_log.py) keeps nothing after the marker, so the failure's cause and when the next pass runs go too.

<!-- fr:journal kind=finding scope=plan id=overview-approve-red created=2027-01-02T16:03:41+00:00 state=open review_scope=out -->
### overview-approve-red · finding [open] (reviewer: out of scope) · Overview asks to approve a delivered PR whose CI is red while its session already has the failure

Input: a delivered, unapproved PR that is red and was handed back to its session less than 30 minutes ago. Overview lists `batch b: PR #7 is delivered: approve it`. views.needs_you drops the failing-ci row for it, and the lane loop then adds the reviewer row. Nobody should approve a red PR. Found while building Operations' party table, which does not repeat it; older than this change.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2027-01-02T16:03:41+00:00 -->
### review-lenses · review · The whole change reviewed through four lenses: 31 findings in scope, all fixed and checked in two rounds

LensDocs, LensSecurity, LensSimplicity and LensTests read 2eed1618cc..d6fdfc02ff. Three findings were older than this change and are out of scope, and a fourth was found while building. LensFixCheck confirmed 30 fixes and raised l-docs-accuracy-r11; LensFixCheck2 confirmed that. The tests lens found the unit suite red on the branch, which the selections run before had missed; the whole suite was then run to its end.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md's closed list of parties leaves out `CI, then you · reviewer`, which does not count as waiting for you

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage.md says the merge queue is a closed section, but a halted or held queue, or a release on hold, starts open

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-triage.md says every log line but four routine kinds is shown whole; repeated queue lines fold too, and only the newest 400 lines are read

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-triage.md says queue CI always has a link to its checks; only an entry built in a slot on github.com has one

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-triage.md's list of wave header counts leaves out "merged with issues still open"

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: The help of `fr triage operations` and cli.md say Flow shows each unfinished wave; a finished wave with an open gate is in Flow too

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: The fr-triage skill and its mirrors still name `board --watch` in the driver paragraph instead of `operations --watch`

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: The docs stamp says fr-audit.md names no triage page, but that page describes the Architecture page and its command

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: shape.md names `kanban` as an old command (it is `board`) and says the copy is made only for `--publish`, though the driver and supervisor make it too

shape.md corrected on the fr branch (c764309350). Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The Operations page's Activity section prints a stalled session's last terminal lines from drive.log, and its window grew from 50 to 400 lines, against R19

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: The shape file says kanban and batches stay as old command names, but the old names are batches and board, and fr triage kanban does not exist

shape.md corrected on the fr branch (c764309350). Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: Card.handed_back uses a new event walk that ignores continues_move, so after a runner move a handed-back ejected PR reads the driver instead of the agent; the same name means something else inside _card

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: The shape file says kanban and batches stay as old command names, but the code registers batches and board, and fr triage kanban does not exist

shape.md corrected on the fr branch (c764309350). Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: HintKind says a hint is never read from its words, yet hint_of, _lane_hint and _stop_hint still match text, and the kinds session and lane are never read

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: _dead and the "cannot land: re-plan or cancel" branch of _need_next are never reached from a real board, and add a fourth source to the hardest function to read

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: Card.awaiting is set by the board and by several tests but nothing reads it any more

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: The readiness rows left out beside the party are listed three times (the whose option, _copy_rows, the inspector's label match), and the whose docstring names a caller that is gone

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: _owner decides the copied time and the ledger source by which function object sits in PartyRow.since, which the table does not show

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: owner_of and FORWARD_SCRIPT exist only for tests, and operations.py declares IN_FLIGHT and LANDED again though batch_drive has them

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: The party tests are tied to hard-coded row numbers and two table-size counts, so adding a row breaks them with no behaviour broken

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: test_gate_vocabulary fails at HEAD: operations.py:707 and :717 spell the old gate's word in two new literals, so the full suite is red

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: triage-operations.sh fails when its two renders fall in different minutes: the same filter keeps the activity record, dwell ledger, session reads and Session tab stamps

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test checks what write_board passes through Shared.needs and Shared.board: dropping the merge stops, no-CI repos, gated inputs, environments or session statuses passes every test

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: R5's "waves in flight first" is untested: removing it from the sort passes, because the live wave is also the highest in both fixtures

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The queue entry's ejected-at-live-head check, its base and its build time are untested in _queue_entries; a re-pushed PR would read as still ejected

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The failure path of Once is untested: a failed typed-obligations read turned into "owes nothing" passes every test

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: The copy's "every source a session fills" test does not plant sessions.notes, so a runner's error text leaking into the published copy passes

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: The rule that the copy prints no verdict of an unlisted kind is untested: removing all three COPY_VERDICTS checks passes

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: Untested paths: the wave fold's changed mark, the close-out session in the Session tab, an ejected Queue mark at another stage, the empty Flow line, a forwarding page that cannot be written

Fixed in the commits b5fc81358a to 0ee34a46c6. Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: shape.md says kanban and batches stay as old command names; they are batches and board, and fr triage kanban does not exist

shape.md corrected on the fr branch (c764309350). Confirmed by LensFixCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2027-01-02T16:03:41+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: fr-triage.md and fr-wave-driver.md say only the terminal's last lines are left out of a log line, but the cut also drops what follows them

Fixed in 9c8b757913. Confirmed by LensFixCheck2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2027-01-02T16:03:41+00:00 state=open resolves=l-docs-accuracy-r10 out_of_scope=true -->
### l-docs-accuracy-r10-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r10: The pages say a blocked cloud session's text shows on Overview only; its Kanban card on Operations holds it too

The Kanban card held that text before this change, and both pages already left it out; the published copy does not hold it.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2027-01-02T16:03:41+00:00 state=open resolves=l-security-r2 out_of_scope=true -->
### l-security-r2-resolved · finding [out-of-scope] · resolves l-security-r2: Overview's stopped-driver row prints the refusal's message, which can quote a session's terminal; fr does not publish that page and the base did the same

The same call is in the base (views.py at 2eed1618cc); this change does not touch it, and fr does not publish Overview.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2027-01-02T16:03:41+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: The published copy's note on stale in-progress labels prints the local --dir path, user name included, as the base did

The base published the same note; it is no session data, so R20 holds.

<!-- fr:journal kind=finding scope=plan id=overview-approve-red-resolved created=2027-01-02T16:03:41+00:00 state=open resolves=overview-approve-red out_of_scope=true -->
### overview-approve-red-resolved · finding [out-of-scope] · resolves overview-approve-red: Overview asks to approve a delivered PR whose CI is red while its session already has the failure

Overview's needs_you behaved so before this change, which keeps every need it lists.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved-2 created=2027-01-02T17:35:13+00:00 state=open resolves=l-docs-accuracy-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2426 -->
### l-docs-accuracy-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2426] · resolves l-docs-accuracy-r10: The pages say a blocked cloud session's text shows on Overview only; its Kanban card on Operations holds it too

Filed at deliver as https://github.com/derio-net/super-fr/issues/2426.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved-2 created=2027-01-02T17:35:13+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2427 -->
### l-security-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2427] · resolves l-security-r2: Overview's stopped-driver row prints the refusal's message, which can quote a session's terminal; fr does not publish that page and the base did the same

Filed at deliver as https://github.com/derio-net/super-fr/issues/2427.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2027-01-02T17:35:13+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/2428 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2428] · resolves l-security-r3: The published copy's note on stale in-progress labels prints the local --dir path, user name included, as the base did

Filed at deliver as https://github.com/derio-net/super-fr/issues/2428.

<!-- fr:journal kind=finding scope=plan id=overview-approve-red-resolved-2 created=2027-01-02T18:03:09+00:00 state=open resolves=overview-approve-red out_of_scope=true answered_by=operator -->
### overview-approve-red-resolved-2 · finding [out-of-scope] · resolves overview-approve-red: Overview asks to approve a delivered PR whose CI is red while its session already has the failure

The operator answered: leave it out of this PR and open the issue in derio-net/super-fr. Overview behaved so before this change.

<!-- fr:journal kind=finding scope=plan id=overview-approve-red-resolved-3 created=2027-01-02T18:03:26+00:00 state=open resolves=overview-approve-red tracked_by=https://github.com/derio-net/super-fr/issues/2433 -->
### overview-approve-red-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2433] · resolves overview-approve-red: Overview asks to approve a delivered PR whose CI is red while its session already has the failure

Filed at deliver as https://github.com/derio-net/super-fr/issues/2433.
