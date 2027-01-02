<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-wave-operations

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:13:24+00:00 input=true -->
### brief · discovery · Issue super-fr#2312: Triage experience S3 wave-operations

Title: Triage experience: S3 wave-operations

Body: Replace Batches with Operations, preserving links and Kanban. Default to Flow by wave with issue membership, workflow and session evidence, PR versus queue CI, wait owner, dwell and gate holds. Summarise infrastructure, landed work and repetitive activity.

Batch brief: S3: Operations shows where each issue is, who is waiting, and which CI is running. Preserve Kanban and existing links. Prioritize after S2. Use available session evidence from #2291 and #2292, not a new live service. Deliver #2312 as the published triage-experience child S3 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Default to Flow by wave, retain Kanban, identify wait owner, CI context, gates and dwell. Use the actual #2291 and #2292 session evidence. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=settled-before created=2027-01-01T21:13:24+00:00 -->
### settled-before · discovery · What the operator settled before this run

From the fr-operations journal (local-views-exploration) and the epic: rename Batches to Operations; Flow replaces Kanban as the landing view and the last selected view is remembered per scope; the hybrid of compact batch rows, progress strips, separate PR and queue CI status and a contextual inspector; the drawer is the primary detail mechanism. Not asked again.

<!-- fr:journal kind=discovery scope=spec id=queue-ci-not-stored created=2027-01-01T21:13:24+00:00 -->
### queue-ci-not-stored · discovery · The check results of a queue build are not in the page's sources

facts.json holds check counts of a PR's head. For a queue entry the page has its state and its queue_built event; the slot checks are read live by the driver and stored nowhere. The epic rules out a new collector, so Operations shows state, slot, base and time, links to the commit's checks, and says the results are not on the page.

<!-- fr:journal kind=decision scope=spec id=strip-delivery-stages created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### strip-delivery-stages · decision · The progress strip shows six delivery stages, the same for every batch

Design, Build, PR CI, Approval, Queue, After merge, with the run's own step named under it, so rows compare at a glance. Not the run's own workflow steps.

<!-- fr:journal kind=decision scope=spec id=gates-rows-plus-group created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### gates-rows-plus-group · decision · Gate-held batches stay rows in their wave; other held PRs share one closed group

A wave with only gates left starts closed. Held merged PRs that belong to no batch are one closed section with a count. Not a single After merge section for all of it.

<!-- fr:journal kind=decision scope=spec id=needs-you-first created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### needs-you-first · decision · Rows that wait for the operator come first, the longest wait on top

Then the rest by stage. Rows may move when the page reloads.

<!-- fr:journal kind=decision scope=spec id=four-tabs created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### four-tabs · decision · The drawer has Summary, Session, CI and Timeline for a batch; Artifacts waits

The operator had agreed to five tabs earlier. The page's sources hold no spec or plan path, and a new read is outside this epic, so the operator chose four now.

<!-- fr:journal kind=decision scope=spec id=kanban-as-today created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### kanban-as-today · decision · A Kanban card expands in place as today and gets a link that opens the drawer

Flow rows open the drawer.

<!-- fr:journal kind=decision scope=spec id=publish-without-sessions created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### publish-without-sessions · decision · The published copy leaves out everything observed from sessions, and the activity log

Stage, PR, CI, queue state and gates stay. Follows the epic's Brief: keep private observations out of shared reports.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### verify-candidate · decision · Verified with the candidate strategy and a real browser; no gate after the merge

Install the build, run a scenario over fixture state, and drive the page with realistic data: wide, phone, light, dark, keyboard, scripts off.

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-01T21:13:24+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The page is renamed across the skill, its mirrors and several docs pages

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2027-01-01T21:13:24+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · A second view over the same board must not grow a second set of rules

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · A gated PR of a closed-out batch falls out of its wave or into the "no batch" group, against gates-rows-plus-group

check: decisions | codebase | consistency
target: spec
severity: high
evidence: decision gates-rows-plus-group; spec Background (Tester column), R5, R7, R13; lanes.py:118-122 (lane_of reads gate lanes only while closeout_event(batch) is None); lanes.py:203-221 ("A closed-out batch's PR is lane_of-less, so it is listed here"); kanban.py:1058-1063 (GatedCard has no batch id); batch_drive.py:809-827 (finished_waves counts an archived close-out as finished, gates or not); kanban.py:470-480 (column_of -> closing-out/done, wait None for done)
scope: the Flow grouping and finished-wave rule are this spec's; the misclassification is caused by them
Once a batch has a close-out event, its held gate no longer puts it in a lane. Its PR joins the board's `gated` list instead, the same list the spec calls "merged PRs that belong to no batch" (so the Background's "13 merged PRs that belong to no batch" is not established). A closing-out batch would then show as a row with no gate and again inside the no-batch group. An archived batch still held by `gate:tester` has wait None, and its wave counts as finished, so it leaves Flow. The decision says gate-held batches stay rows in their wave. The spec should derive gate holds for each batch from its own PR (`gated_pr_lane` on `batch_pr`) whatever its close-out state. The no-batch group should drop PRs that are some batch's PR. A wave with a held gate should not count as finished for Flow.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A second render with no session statuses still puts session values in the published copy

check: codebase | consistency
target: spec
severity: high
evidence: spec R20, "The published copy", Design shape flow line; kanban.py:776-778 (a dispatched batch's status defaults to "unknown"); kanban.py:494 jumpable + kanban.py:883 (show_jump True for "unknown"); kanban_render.py _body Session section and _card jump/status pill (≈455-475, 540-560); dwell.py:86-118 (the ledger's party is Card.wait, which session status decides); kanban_render.py:703-720 and 800-808 (dwell lines and Time per wave party rows from the ledger); drive_limits.py:393-411 (Record.workers, failed, watched) passed as `limits` to build_board and limits_notes; triage_kanban_cmd.py:711-770 (unread_notes, record_notes, limits_notes, sessions.notes)
scope: R20's copy is new here; the leak comes from the rendering the spec prescribes
`build_board(statuses={})` makes every dispatched batch "unknown", and `jumpable("unknown")` is true. So the copy's Kanban would carry status pills, a Session section and jump commands. The dwell ledger (the card dwell lines, the party rows of Time per wave) and `drive_limits.Record` (the driver's worker and session-read state, which reaches hints and notes) are also session-derived, and neither is named as dropped. The spec should list what the copy's render reuses (reads, overlaps, final_envs, gated, stops) and what it drops (statuses, background, session notes, observed/record, the ledger or at least its parties, limits, the log, session-derived notes). It should also say the copy's Kanban renders no status pill, Session section, jump or dwell party.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · In the copy, wait_of's CI answer is decided after the session rows, so without sessions it can name CI where the agent works

check: codebase | consistency
target: spec
severity: medium
evidence: waits.py:73-78 (rows 8-9 agent/background come before row 10 ci); spec "The published copy" ("steps 4 to 6 of the party rule read `not shown`"), R20 ("A party that only a session could tell reads `not shown`")
scope: the copy's party rule is this spec's
With no statuses, a batch whose agent is working and whose PR checks are pending reads `ci` instead of `agent`. So step 3's `ci`, not only steps 4-6, depends on a session in the copy. Mark `ci` from the board as `not shown` in the copy unless the checks are the only thing that can hold, or say that this is accepted and why.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The publish re-render needs a new write_board/publish contract through the driver's ports; the Design shape leaves those files out and names a driver page list that holds no Batches key

check: codebase | consistency
target: spec
severity: medium
evidence: triage_kanban_cmd.py:680-692 (write_board returns (Path, int)); triage_kanban_cmd.py:820-833 (publish reads the rendered file); wave_driver_execute.py:532-559 (the driver's _write_board -> ports.publish(scope, target, out, failures)); wave_driver_ports.py:608-609 (typed Callable[[Scope, Path, Path, set[str]], bool]); triage_batch_cmd.py:2271-2272 (port wiring); triage_drive_loop.py:497-500; triage_kanban_cmd.py:1020-1035 (watch); wave_driver_execute.py:685-688 (the driver's page list: overview, origins, architecture, history; no batches); triage_cmd.py:1527 (Overview's board= flag uses page("batches"))
scope: these are call sites of the change the spec describes
"write_board keeps what it built the page from" and "publish renders a second time" change both signatures. Every caller changes with them, and the driver's main path is `wave_driver_execute` plus its ports, which the shape leaves out. "The driver's page list … take[s] the new key" does not match the code: that list never names the board. Add `wave_driver_execute.py`, `wave_driver_ports.py`, `triage_batch_cmd.py` and `triage_cmd.py` to the Design shape. State the new contract, and fix the Names sentence. Also say how this fits the epic non-goal "no … driver changes".

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The published file would be renamed; "the name it is published under does not change" is not made true

check: codebase | consistency
target: spec
severity: medium
evidence: triage_kanban_cmd.py:828-829 (the copy is `tmp/<board.name>`); scope_config.py:211-218 ({board} is that path, {name} is board_name or default_board_name); plugins/super-fr/skills/fr-triage/SKILL.md:105 ("`{board}` is a temporary copy of `batches.html`")
scope: the rename is this spec's
After the rename `board.name` is `operations.html`. So a publish command that uploads `{board}` would publish a file with a new name, while `{name}` never depended on the file. The spec should say which name R20 keeps: a copy still named `batches.html`, or only `{name}`. It should also say what the docs tell operators whose publish command relies on the file name.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The stage table has no answer for several states it can be handed

check: codebase | consistency
target: spec
severity: high
evidence: spec "Stage" table, R8, R12; wave_queue.py:1630-1651 (STATE_KINDS includes unapproved, red, conflicts, gated, legacy, infrastructure hold); wave_queue.py:1694-1716 (ci-red at the PR's head reads `red at …`, as an eject does, wave_queue.py:1683-1690); wave_queue.py:630-645 (Replay.ejected); kanban.py:192 and views.py:172 (a repo with no queue config has no queue state); activity.py:89 (Forge.delivered) vs lanes.py:105 (cursor.kind == "deliver-done")
scope: the table is new in this spec and must cover what its inputs produce
The gaps:
(a) A delivered PR whose checks were not read matches neither PR CI nor Approval, so it falls to Build.
(b) An approved PR in a repo with no queue plan stays at Approval.
(c) `gated: ops-pre`, `conflicts`, `infrastructure hold` and `legacy` are not Queue rows, so an approved PR in those states reads as Approval.
(d) "An ejected queue entry marks Queue failed" cannot be read from the state string, because `red at` is also the PR's own red head. It must come from `Replay.ejected`/the eject event.
(e) The table does not say where "delivered" is read (the record's `Forge.delivered` or the PR cursor), which matters in the copy.
(f) R12's "by stage, the furthest first" does not rank `not started` and `not read` against the six stages.
Each needs a row or a rule.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Party rule step 4 sends a red, conflicting or unapproved batch to "the merge queue"

check: codebase
target: spec
severity: high
evidence: spec "Party" steps 4-6, R10; waits.py:75-76 (row 11: has_action → queue, e.g. warn/ci-rerun on a red PR); wave_queue.py:1823-1856 (states() knows every open batch PR, red or conflicting ones included); activity.py:58 (QUEUE_STATES = ready, in train, waiting: the states in which a batch waits in the merge queue)
scope: owner_of is this spec's
"`queue`, when the queue knows the entry: the merge queue" holds for any state `states()` returns. So a red PR the driver will re-run, a conflict or an `unapproved` entry reads "merge queue". Restrict step 4 to `activity.QUEUE_STATES`, as the activity facts do, and send the rest to step 6 or a named party. Two smaller gaps: a batch with several unsatisfied dependencies needs a rule for which batch is named, and a row whose board wait is None (the gated Done batch of s1) needs an outcome.

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The time rule's fact list misses parties, and the dwell ledger's parties are not the row's

check: codebase | consistency
target: spec
severity: medium
evidence: spec "Time", R11; waits.py:60-61 (a blocked session is `you`); activity.py:725-731 (_blocked_facts, kind `blocked`); activity.py:733-745 (_working_facts covers idle with background work); waits.py:18 and dwell.py:53-65 (the ledger keeps waits.Party: `queue` and `you` as the board said them, wait_since reset only when that changes)
scope: the time rule is this spec's
Problems:
- You: a blocked session with no reason is "you", but `blocked` is not among the facts that date "you".
- Background work, "CI, then you" and the driver name no dating facts, yet `working` dates background and `gone` could date the driver.
- The ledger's `queue` covers the merge queue, the driver and `not known`, and its `you` covers "CI, then you". So "when the ledger's party is the row's" has no defined mapping. When the row's party changes inside one ledger party, the ledger still gives the older start time.
List the dating facts for every row party, and give a mapping from ledger party to row party. Say that a row party the ledger does not hold alone gets `unknown`.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R5-R7's counts, "in flight" and "owe nothing more" are not mapped to the board's stages and columns

check: consistency | codebase
target: spec
severity: medium
evidence: spec R5, R6, R7; batch.py:59-69 (BatchStage: proposed, obsolete, cancelled, dispatched, pr-open, merged, partial, abandoned, left-scope); kanban.py:98-111 (columns closing-out, partial, obsolete)
scope: the counts are new and must partition every batch, as R6 requires
R6 says the four counts together are all of a wave's batches. But `obsolete` (never dispatched, waiting for `batch cancel`), `left-scope` (merged or not), `partial` and `closing-out` have no class. It is also undefined whether closing-out counts as "in flight" for R5's ordering and starting closed, and which landed batches "owe nothing more" under R7. Give the mapping from BatchStage and column, or state it in operations.py's model, so the counts can be tested.

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · With scripts off, Flow's batch links, the card's inspector link and the Kanban's controls do nothing, against R22

check: consistency | codebase
target: spec
severity: medium
evidence: spec R4, R16, R22; inspector.py:331-334 (the panel exists only once the script builds it); inspector.py:52-90 (the address is read only by script); kanban_render.py:810-814 (the cutoff chip always renders); kanban_render.py `button.jump` (script-only)
scope: R22 is new in this spec and covers the whole Operations page
A Flow batch link to `#inspect=batch:<id>` and R4's "link that opens its batch in the inspector" do nothing with scripts off. The Kanban's cutoff chip and jump buttons do nothing either, yet R22 says no control that does nothing shows. The spec should say that the batch link's href is `#card-<id>`, the Kanban card R22 says holds the details. The inspector link should be hidden until the script runs, or be that same link. The cutoff chip and jump buttons should be hidden until the script runs.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · For a batch that is not on the page, the inspector points to the Issues page; a Flow row must also be a link the inspector lists

check: codebase
target: spec
severity: low
evidence: inspector.py:552-572 (fill(): "Look for it on the Issues page", `ISSUES#inspect=<key>`); inspector.py:324-330 (listed() takes only DETAILS and A); spec "Batches in the inspector", R16
scope: batch keys are new here
On a page without batches (Overview following `#inspect=batch:x`), the inspector would send the reader to Issues, which never holds batches. The spec should say it links to Operations instead. Also say that Flow's batch is an `<a data-inspect>`, because `listed()` skips a table row and j/k would miss it.

<!-- fr:journal kind=finding scope=spec id=s12 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R18 does not say whether the tab survives an issue in between

check: consistency
target: spec
severity: low
evidence: spec R18, acceptance interaction tab-kept-on-next-batch; inspector.py:196-204 (Back/Forward keep every name but `inspect` from the current address)
scope: the tab's address rule is this spec's
"For an issue … the address carries none", yet the tab "stays when the reader moves to another batch". For batch (tab=ci) → issue → batch, the spec does not say whether the second batch opens on CI or Summary, or whether the tab is kept in memory or in the address. State it so the row can test it.

<!-- fr:journal kind=finding scope=spec id=s13 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · No acceptance row cites R22, R23, R24 or R25

check: consistency
target: spec
severity: medium
evidence: acceptance.yaml origins (R1-R21, R26 only); spec R22-R25; Verification ("nothing loaded from the network, and equal bytes from a second render")
scope: the rows are this feature's
Scripts-off, storage-off, phone width, colour, offline loading, identical bytes, no text into a script, and no change to the driver are checked by the scenario and the browser pass. But no row claims them, so nothing tracks them. Add them to the origins of fitting rows, or add rows. The links row also carries `link-does-not-change-remembered-view`, which is R3, not cited there.

<!-- fr:journal kind=finding scope=spec id=s14 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R14, R15 and R19 contradict each other about the Activity log

check: consistency | codebase
target: spec
severity: low
evidence: spec R14 ("Opening a section shows what the page shows today"), R15 ("always shown in full"), R19 ("No … log"), Design `digest` (newest 400 lines, at most 50 entries); drive_log.py:28 (KINDS: pass, action, transient, refusal, restart, stop, wait; no "warning"); kanban.py `NEEDS_YOU` hint with runner session notes; fr_dispatch/protocols.py:237-246 (SessionNotes: a cloud session's needs_action text)
scope: all three requirements are new here
The conflicts:
- Activity: R14 says opening Activity shows today's list, but R15 folds it.
- "Always shown in full" cannot hold past the 400-line window or the 50-entry cap.
- "A warning" is not a log kind: name the kind or the text it matches.
- "No log" conflicts with showing `drive.log`: say it means session logs.
- Question text: the Kanban hint carries runner notes, which "no question text" must allow or exclude.

<!-- fr:journal kind=finding scope=spec id=s15 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The Background misstates the published copy and the page order

check: codebase
target: spec
severity: low
evidence: records.py:458-464 (published_copy strips the nav block, templates and markers; forge links stay); kanban_render.py:833-836 (the body starts with Held elsewhere, then the queue, Time per wave, the columns, Activity)
scope: the Background frames this spec's R20 and R14
"Without links" should read "without the page nav and inspector content", and R20's "removes links" likewise. Issue and PR links to the forge stay. The page's list of sections leaves out Held elsewhere, which R14 then folds.

<!-- fr:journal kind=finding scope=spec id=s16 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The inputs for R14's queue counts and R9's "since when" are not where the Design says

check: codebase
target: spec
severity: low
evidence: kanban.py:439, 1085 (Board keeps only formatted `queue_lines`); wave_queue.py (QueueView: entries, landed, halted, hold); wave_queue.py:594-620 (Combo: slot, sha, base, release, no build time); wave_queue.py:1668-1684 (_Index.last holds each entry's last QueueBuiltEvent)
scope: the Card and Board additions are this spec's
Counting entries by state, the landed ones and halted or held needs the Board to keep each repo's `QueueView`, not the formatted line. The Design adds views only to Card. "Built at" is not in the replay's Combo. It is the time (`at`) of the entry's last `QueueBuiltEvent`. Say both.

<!-- fr:journal kind=finding scope=spec id=s17 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · R9's links to PR checks and commit checks have no rule for building their URLs

check: codebase
target: spec
severity: low
evidence: components.py:770-790 and 871-884 (Linker: an href comes only from an input's https URL or a github.com base plus a number); spec R9, R24
scope: the links are new in this spec
A link to a PR's checks and one to the queue commit's checks (`<base>/commit/<tip>/checks`) are new kinds of URL. The commit SHA comes from the queue record on the state ref. State how each URL is built (https only, the SHA checked as hex) and what the row shows on a forge that is not github.com.

<!-- fr:journal kind=finding scope=spec id=s18 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · Open cards, the scripts-off forwarding page and older state directories are not covered as R2 and R4 claim

check: codebase | consistency
target: spec
severity: low
evidence: kanban_render.py:163 (open cards are stored under `"fr-board:" + location.pathname`); spec R2, R4, Names; components.py:551-557 (pages_present counts registry files only)
scope: these follow from the rename
Open cards are stored under the page's path, so the rename drops them once, despite R4's "keeps … open cards": say that, as the spec says for folds. The forwarding page's plain link loses the part after `#` with scripts off, so "every old address keeps working" holds only with scripts on: state it. Until the first Operations render, the other pages' navs link no Operations page, and a full `batches.html` from an older fr stays. Say that this is accepted.

<!-- fr:journal kind=finding scope=spec id=s19 created=2027-01-01T21:31:08+00:00 state=open review_scope=in -->
### s19 · finding [open] (reviewer: in scope) · Messages outside the Design shape still name the Batches page

check: codebase
target: spec
severity: low
evidence: triage_queue_cmd.py:371 ("the Batches page does, in this repo's clone"); triage_kanban_cmd.py:800 ("the Batches page's old file was not removed"); triage_kanban_cmd.py:1075 (batches_command docstring/help)
scope: R1 renames the page everywhere the operator reads it
R26 covers the docs, not the CLI's own messages and help. Name these in the shape or widen R1/R26, so the CLI reference and its messages agree.

<!-- fr:journal kind=review scope=spec id=spec-review created=2027-01-01T21:31:08+00:00 -->
### spec-review · review · independent spec review: 19 findings

decisions: strip-delivery-stages (R8), needs-you-first (R12), four-tabs (R17, Non-goals), kanban-as-today (R4), publish-without-sessions (R20), verify-candidate (Verification), the settled-before discovery (R1, R3) and queue-ci-not-stored (R9) are honoured. gates-rows-plus-group is contradicted for closed-out batches (s1).
structure: `## Test Plan` heading exact; no rollout or after-merge section; every Design shape name verified or created.
verified:
- packages/fr/src/fr/triage/components.py:97-104 — PAGES entry batches/batches.html/Batches, Legacy(files=("board.html",))
- packages/fr/src/fr/triage/components.py:62-70 — Legacy(files, dirs)
- packages/fr/src/fr/triage/components.py:551-557 — pages_present
- packages/fr/src/fr/triage/components.py:579-586 — remove_legacy
- packages/fr/src/fr/triage/components.py:605-645 — refresh_navs iterates PAGES only (a forwarding page outside the registry is never touched)
- packages/fr/src/fr/triage/components.py:272-318 — TABS_SCRIPT, ARIA tabs, fr:anchor selects a panel
- packages/fr/src/fr/triage/components.py:322-420 — FOLD_SCRIPT key fr-triage:<scope>:<page>:fold:<id>, `changed` mark, fr:anchor
- packages/fr/src/fr/triage/components.py GRID_CSS — table.grid.stack
- packages/fr/src/fr/triage/components.py:763-765 — batch_href (Overview #batch-)
- packages/fr/src/fr/triage/shell.py:252-320 — page_shell, data-page, page script before SHELL_SCRIPT
- packages/fr/src/fr/triage/inspector.py:52-290 — frAddress (anchor, value, write, fr:anchor, fr:state)
- packages/fr/src/fr/triage/inspector.py:299-900 — INSPECT_SCRIPT, rows/templates by key, j/k over shown [data-inspect]
- packages/fr/src/fr/triage/records.py:330-372 — Records, templates data-record, MARKER
- packages/fr/src/fr/triage/records.py:458-464 — published_copy
- packages/fr/src/fr/triage/model.py:226 — BATCH_ID_RE `^[a-z][a-z0-9-]{0,39}$` (no `#`, no `:`)
- packages/fr/src/fr/triage/kanban.py:331-380 — Card (column, stage, wait, readiness, pr, after, events, runner, rationale)
- packages/fr/src/fr/triage/kanban.py:98-111 — twelve columns
- packages/fr/src/fr/triage/kanban.py:973-1088 — build_board, plan.queues, queue_lines, finished
- packages/fr/src/fr/triage/waits.py:37-81 — wait_of, `queue` for an unknown session (row 13)
- packages/fr/src/fr/triage/lanes.py:55-122 — lane_of, LaneVerdict
- packages/fr/src/fr/triage/lanes.py:_uncounted_doubt — a gate label not counted is said, never passed
- packages/fr/src/fr/triage/wave_queue.py:1823-1856 — states()
- packages/fr/src/fr/triage/wave_queue.py QueueView — entries, landed, halted, hold
- packages/fr/src/fr/triage/wave_queue.py:594-660 — Combo, Replay (slot, base, tip)
- packages/fr/src/fr/triage/activity.py:81-91 — Forge.step, step_read_at, delivered, queue
- packages/fr/src/fr/triage/activity.py:953 — card_lines
- packages/fr/src/fr/triage/activity.py:45-58 — FactKind, QUEUE_STATES
- packages/fr/src/fr/triage/dwell.py:53-65 — Ledger Entry wait, wait_since, wait_first_seen
- packages/fr/src/fr/triage/drive_log.py:28 — KINDS; DriveLog.tail
- packages/fr/src/fr/triage/kanban_render.py:765-848 — render_board, ACTIVITY 50 entries, page_shell("batches")
- packages/fr/src/fr/commands/triage_kanban_cmd.py:680-833 — write_board sources, publish via published_copy
- packages/fr/src/fr/commands/triage_kanban_cmd.py:1044,1102 — `batches` and hidden `board` commands
- packages/fr/src/fr/gates.py:27-41 — gates ops-pre, tester, ops-post
- packages/fr/src/fr/workflow/model.py:30-45 — steps brainstorm, spec-review, plan, plan-review, spec-plan-review
- tests/scenarios/ — directory exists, triage-operations.sh to be created
- plugins/super-fr/skills/fr-triage/SKILL.md:15,23,105,107; AGENTS.md:296; docs/explainers/fr-triage.md, fr-wave-driver.md; docs/reference/cli.md:206 — the pages R26 names exist

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:31:08+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · The published copy must hold nothing observed from a session, and a new kind of URL is built from queue-record shas

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: A gated PR of a closed-out batch falls out of its wave or into the "no batch" group, against gates-rows-plus-group

R5, R7, R13 and the Design derive a batch's gates from its own PR whatever its close-out state; a wave with an open gate stays in Flow; the no-batch group drops every batch's PR. Background corrected from live data: 11 of 14 belong to no batch.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A second render with no session statuses still puts session values in the published copy

The published copy section lists what the second render reuses and what it does not get (statuses, background, notes, record, ledger, limits, log, notes made from them) and what the published flag leaves out of card and page.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: In the copy, wait_of's CI answer is decided after the session rows, so without sessions it can name CI where the agent works

In the copy CI is a party only when the run delivered and checks run; everything a session could overrule reads not shown (R20, Design).

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The publish re-render needs a new write_board/publish contract through the driver's ports; the Design shape leaves those files out and names a driver page list that holds no Batches key

write_board returns a function that renders the copy and publish takes it; the execute, ports, batch and drive-loop modules are in the Design shape; the wrong sentence on the driver's page list is gone; R25 says what changes in the driver.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The published file would be renamed; "the name it is published under does not change" is not made true

R20: the file handed to the publish command is still called batches.html.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The stage table has no answer for several states it can be handed

Stage table rewritten: where delivered is read, unread checks, no queue, gated, conflicting and held entries, ejection from the replay, and the full order for R12.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Party rule step 4 sends a red, conflicting or unapproved batch to "the merge queue"

The merge queue is a party only for activity.QUEUE_STATES; several dependencies are all named; a gated landed batch has its own row in the table.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The time rule's fact list misses parties, and the dwell ledger's parties are not the row's

One table gives each party its condition and its only time source; the ledger dates only a lane's column and dependency; anything else is unknown.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R5-R7's counts, "in flight" and "owe nothing more" are not mapped to the board's stages and columns

R6 uses Overview's WAVE_COUNTS, which partition every stage; in flight and owing something are defined in R7 and the Design.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: With scripts off, Flow's batch links, the card's inspector link and the Kanban's controls do nothing, against R22

R22 names the controls hidden without scripts; a batch's name in Flow links to its Kanban card.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: For a batch that is not on the page, the inspector points to the Issues page; a Flow row must also be a link the inspector lists

For a batch not on the page the message links to Operations; Flow's batch name is an a[data-inspect].

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R18 does not say whether the tab survives an issue in between

R18: the tab is kept for the visit, also by way of an issue, and is in the address only while a batch is shown.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: No acceptance row cites R22, R23, R24 or R25

Rows triage-operations-everywhere (R22, R23) and triage-operations-safe (R24, R25) added; R2 now states that a link does not change the remembered view.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R14, R15 and R19 contradict each other about the Activity log

R14 refers to R15 for the log; R15 says within the newest 400 lines and names the kinds; R19 speaks of a session's log and keeps the cloud hint on its card.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The Background misstates the published copy and the page order

Background and the copy's Design text corrected.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The inputs for R14's queue counts and R9's "since when" are not where the Design says

Board keeps each repo's QueueView; the build time is the entry's last QueueBuiltEvent.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: R9's links to PR checks and commit checks have no rule for building their URLs

The Design gives both URL rules; elsewhere than github.com the short sha is text.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: Open cards, the scripts-off forwarding page and older state directories are not covered as R2 and R4 claim

R2, R4 and Names say what the rename does not carry over and what an older state directory shows.

<!-- fr:journal kind=finding scope=spec id=s19-resolved created=2027-01-01T21:31:08+00:00 state=fixed resolves=s19 -->
### s19-resolved · finding [fixed] · resolves s19: Messages outside the Design shape still name the Batches page

R26 covers help texts and messages; triage_cmd.py and triage_queue_cmd.py are in the Design shape.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-01T21:32:34+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-operations-ci: none
  triage-operations-docs: none
  triage-operations-everywhere: none
  triage-operations-flow: none
  triage-operations-gates: none
  triage-operations-inspect-batch: none
  triage-operations-links: none
  triage-operations-owner: none
  triage-operations-published: none
  triage-operations-safe: none
  triage-operations-summaries: none
row_kinds:
  triage-operations-ci: candidate
  triage-operations-docs: none
  triage-operations-everywhere: candidate
  triage-operations-flow: candidate
  triage-operations-gates: candidate
  triage-operations-inspect-batch: candidate
  triage-operations-links: candidate
  triage-operations-owner: candidate
  triage-operations-published: candidate
  triage-operations-safe: candidate
  triage-operations-summaries: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2027-01-batch-wave-operations--operations-p2 created=2027-01-01T21:36:05+00:00 -->
### phase-split-2027-01-batch-wave-operations--operations-p2 · decision · review-size: the model with the two views is one large read; the inspector's tabs, the published copy and the docs are another with browser evidence of their own

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T18:33:49+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
