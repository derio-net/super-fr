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
