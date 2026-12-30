<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-triage-shell

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-29T23:00:11+00:00 input=true -->
### brief · discovery · The operator's brief (super-fr#2310)

Operator's dispatch: "batch triage-shell. Batch `triage-shell` of derio-net/super-fr: 1 issues, delivered as ONE pull request."

super-fr#2310, "Triage experience: S1 triage-shell":
"Consistent wide layout, navigation, typography and source dates. Remember section folds across refreshes. Replace Backlog with Overview: attention, active waves, next work and folded changes."

Batch note: "S1: one report shell and Overview with consistent navigation, source dates and persistent folds. Start after wave 39 in parallel with #2322. This opens S2, S11 and S12."

Why: "Start the Triage experience epic with #2310. Read the published triage-experience chart and its S1 decisions, use the epic child intake and cover the shared navigation, layout, source dates, persistent folds and Overview in the browser. Do not absorb later children or the cross-epic graph. Leave the PR draft; do not approve or merge."

<!-- fr:journal kind=decision scope=spec id=q1-names created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q1-names · decision · Rename to Overview and delete the old file

Question 1: what happens to the old Backlog names. Operator's answer: the same rename (overview.html, `fr triage overview`, `fr triage backlog` kept as an old name), and the old backlog.html is deleted, so bookmarks to it break. Not the recommended forwarding page.

<!-- fr:journal kind=decision scope=spec id=q2-layout created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q2-layout · decision · Sticky top bar, content up to 1600px

Question 2: the shared layout. Operator's answer: one top bar that stays visible (scope and page links), content up to 1600px, prose at a readable line length, boards at full width.

<!-- fr:journal kind=decision scope=spec id=q3-fonts created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q3-fonts · decision · Embed IBM Plex in each page

Question 3: typography given that reports work offline (epic D5). Operator's answer: embed IBM Plex in each page, accepting the larger files. Not the recommended system fonts.

<!-- fr:journal kind=decision scope=spec id=q4-long-lists created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q4-long-lists · decision · Group attention by kind, first rows shown

Question 4: long lists. Operator's answer: attention grouped by who or what must act, each group with its count and first 5 rows, next work with its first 10, the rest behind show all; nothing is dropped.

<!-- fr:journal kind=decision scope=spec id=q5-waves created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q5-waves · decision · Overview shows waves with work started

Question 5: which waves. Operator's answer: waves with work started and not finished, each summarised with its batch table; the other unfinished waves and the batches with no wave in a closed section.

<!-- fr:journal kind=decision scope=spec id=q6-batch-cards created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q6-batch-cards · decision · Batch cards stay on Overview in a closed section

Question 6: where the batch cards and planned merge order go. Operator's answer: one closed section at the bottom of Overview, so links to a batch still work; S3 moves them.

<!-- fr:journal kind=decision scope=spec id=q7-fold-news created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q7-fold-news · decision · A closed section stays closed and is marked changed

Question 7: new items in a section the reader closed. Operator's answer: it stays as left, with the new count and a changed mark until opened.

<!-- fr:journal kind=decision scope=spec id=q8-dates created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q8-dates · decision · Exact source times plus a counting age, no stale verdict

Question 8: how pages show the age of their sources. Operator's answer: one line in the same place on every page with exact UTC times and an age that keeps counting; no stale verdict.

<!-- fr:journal kind=decision scope=spec id=q9-verification created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q9-verification · decision · Verify with candidate, no gate after merge

Question 9: verification. Operator's answer: strategy candidate plus browser screenshots at desktop and phone width; nothing is held after the merge.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-29T23:00:11+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · five renderers move onto one shell; the old per-page chrome must really go

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T23:00:11+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · the page, file and command names change in the skill, its mirrors and the docs

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Renaming the page key `backlog` breaks hard-coded keys that the spec does not list

check: codebase
target: spec
severity: high
evidence: components.py:126-128 (`page()` raises KeyError for an unknown key); fragments.py:302-308 (`moved_notes` calls `page(key).title`); architecture.py:58-60 (MOVED "waves"/"operator-actions" → "backlog"); history.py:54 (MOVED {"waves": "backlog"}); render.py:444 (ISSUES_MOVED = dict.fromkeys(BACKLOG_GENERATED, "backlog")); components.py:708,713 (wave_href/batch_href use page('backlog')); origins.py:924; history.py:524; triage_cmd.py:1456,1473-1474,1501,1506; wave_driver_execute.py:612-618,658,664 ("backlog" key, `backlog_only`); wave_driver_ports.py:548; triage_batch_cmd.py:2264 (`_late("triage_cmd", "write_backlog")`)
scope: the rename is this change, and each of these sites stops working or raises because of it
The Design renames only render_backlog/write_backlog "with their callers". It leaves out the literal page key "backlog" in three MOVED maps, two href helpers, Origins, History and the driver's page loop. Once PAGES has no "backlog" entry, an older Architecture or History manifest that names `waves` raises KeyError in `moved_notes`. Every batch or wave link raises the same way. Fix: in §Overview, say the page key becomes `overview` and list every site above, with each MOVED value becoming "overview". Also say the MOVED maps learn the new section `other-waves`.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The Design shape leaves out files the Design text changes

check: design-shape
target: spec
severity: low
evidence: spec §Design shape vs §Overview ("with their callers (the driver's ports included)"); wave_driver_ports.py:548; wave_driver_execute.py:612; triage_batch_cmd.py:2264; triage_cmd.py:1419 (write_backlog lives here, not in render.py); fragments.py:302 (moved_notes); triage_kanban_cmd.py:778,806; triage_history_cmd.py:105; triage_origins_cmd.py:202; triage_architecture_cmd.py:123
scope: the picture is this spec's own and does not match its text
The shape draws only render.py, components.py, the five renderers, state_ref/state_sync and triage_cmd. It leaves out the driver port rename and the write_backlog → write_overview rename in triage_cmd.py. It also leaves out the per-page command modules, which must now pass `Source`s to the shell (History needs its latest snapshot time), and the docs and skills of R17. Fix: add wave_driver_ports.py, wave_driver_execute.py, triage_batch_cmd.py and the four triage_*_cmd.py modules. Add the docs and skill files, plus the MOVED maps from s1.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · An existing manifest puts the new `other-waves` section last, after All batches, and says nothing

check: consistency
target: spec
severity: medium
evidence: fragments.py:291-293 (a generated section the manifest does not name is appended after every entry); triage_history_cmd.py:66-68 and triage_architecture_cmd.py:102-104 say so in a note, but triage_cmd.py:1396-1412 (`_page_manifest`) does not; spec R11, §Overview ("The names an existing manifest uses keep working")
scope: `other-waves` is a section this change adds; where it lands under today's manifests is decided here
A manifest written for today's Backlog names since, needs, next-up, waves and batches. `other-waves` would then render after All batches and after any trailing fragments, which is not the R11 order. The page gives no note, unlike the History and Architecture commands. Fix: say where `other-waves` goes when a manifest names `waves` but not `other-waves` (for example, straight after `waves`). Or have the Overview command print the appended note the other pages print. Add this case to the scenario.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The spec does not say how the two wave sections are built (tabs or not, ids, filter toolbar, "newest")

check: consistency
target: spec
severity: medium
evidence: render.py:1236 (waves today are `tabs("wave", …)`, which is where the id `wave-panel-<key>` comes from); render.py:383,389 (KIND_FILTER_SCRIPT selects `#closing-order [role="toolbar"]` and `#waves [role="tabpanel"]`); render.py:1222-1225 (the Closing order toolbar sits inside the `waves` fold); views.py:959 (preselected_wave picks the selected tab); spec R13 "newest first", R14, §Overview "Each wave keeps the id `wave-panel-<key>`"
scope: the split into two sections is this change's design
R13 lists the active waves "newest first", each with a summary and a table. That reads as stacked blocks, but the spec never says whether the tabs go. It also does not give the fold ids of Active waves and Other unfinished waves, or say which of the two holds the kind toolbar. With waves split across two folds, KIND_FILTER_SCRIPT's `#waves [role=tabpanel]` misses Other unfinished waves, so R14 fails. Fix: state that waves are stacked `<div id="wave-panel-<key>">` blocks with no tabs, or keep tabs per section. Give the fold ids (for example `waves` and `other-waves`) and where the toolbar lives, and change the script's selector to cover both. Define "newest" as the highest wave number.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The "active wave" rule puts the no-wave group in Active waves, against R14

check: consistency
target: spec
severity: medium
evidence: batch_drive.py:806-807 (finished_waves skips batches with no wave, so it never holds the no-wave key); views.py:122 (UNWAVED = "none"); views.py:926-932 (waves() groups no-wave batches under UNWAVED); spec §Overview "A wave is active when finished_waves does not hold it and last_dispatch finds an event on one of its batches" vs R14 "and the batches with no wave"
scope: the rule is written in this spec
finished_waves never holds the no-wave group, so the Design's rule marks that group active as soon as one batch with no wave is dispatched. R14 sends those batches to Other unfinished waves. Fix: write the rule as "a wave key other than UNWAVED that finished_waves does not hold, with a dispatch event on one of its batches", and say the UNWAVED group always goes to Other unfinished waves.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The wave summary counts `partial` as "ended without merging", but a partial batch's PR merged

check: codebase
target: spec
severity: medium
evidence: batch.py:426 (`return "merged" if _all_closed(batch, facts) else "partial"`: a MERGED PR with members still open); batch.py:449-452 (UNSATISFIABLE: "merged with members still open"); spec §Overview "every other stage as ended without merging", R13
scope: the summary's buckets are defined here
`partial` is a batch whose PR merged while some of its issues stay open. The Design's catch-all puts it under "ended without merging", which misstates what happened. Fix: name the buckets one by one. Either merged = {merged, partial}, or partial gets its own bucket "merged, issues still open". Ended without merging = {cancelled, abandoned, obsolete, left-scope}. Change R13's wording to match.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R12 groups by "kind of need", which q4 did not ask for, and two kinds share one label

check: decisions
target: spec
severity: low
evidence: decision q4-long-lists ("attention grouped by who or what must act"); spec R12 ("groups its rows by kind of need"); views.py:417-433 (about 24 Need kinds); views.py:436-460 (NEED_LABELS: ledger-unread and gated-unread are both "Gate labels unread"; the role kinds read "Needs you · Tester"); spec mock "Tester 40 · DevOps 4"
scope: unsure whether "kind" is the actor q4 meant; tagged in, so the orchestrator can confirm
Grouping by Need.kind gives up to 24 groups, and two of them have the same name. The mock's "Tester" and "DevOps" are not the NEED_LABELS text either. Fix: define the group key and its display name. Either use Need.kind with NEED_LABELS, merging kinds that share a label, or use an explicit actor map. Say how that answers q4's "who or what must act".

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The wave's "needs you" count does not say how a Need row names a batch

check: consistency
target: spec
severity: low
evidence: views.py:434 (Need.ref is "the batch id, `<owner/repo>#<n>` (a gated PR), or issue key"); views.py:435 (href may be `#batch-<id>`); spec §Overview ""Needs you" counts the batches of the wave that a Needs-you-now row names"
scope: the count is new in this change
A row's ref can be a batch id, a gated PR or an issue key, so "names" can give different counts depending on how you read it. Fix: say exactly which match counts. For example, a batch counts when a row's `ref` is its id, its PR (`owner/repo#n`) or one of its member issue keys. Add a fixture row of each type to the scenario.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The spec does not say which folds pass `items`, or what ids the remembered blocks get

check: consistency
target: spec
severity: medium
evidence: spec R8 (any closed section) vs §Remembered sections ("A fold with no `items` never shows a mark"); components.py:653-678 (fold today: no items); fragments.py:335-353 (splice builds fragment and group folds); kanban_render.py:674-677 (`details.wave-time-block` has no id, so `data-remember` has nothing stable to key on); spec R8 "shows the new count"
scope: R7 and R8 are new requirements, and the design is where they get their reach
R8 applies to every closed section, but the design shows the mark only on folds given `items`, and no fold is named. For each page, list the folds that pass `items` and the identity used: Needs-you rows (kind, ref), Next-up refs, wave and batch ids, Since transitions (change, item), Issues by key. Say that authored-fragment folds never show a mark. Give the "Show all" and "Time per wave" blocks fixed ids, for example `wave-time-<wave|none>` and `needs-all-<kind>`. Say whether "the new count" means the fold's current total; data-rev holds only a hash, so it cannot give a count of what is new.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · Two promises in R2 and R3 (anchors clear of sticky bars, current link in view on a phone) have no design

check: consistency
target: spec
severity: medium
evidence: render.py:139-142 (the Issues `.bar` is sticky and flex-wraps, so its height changes with width); history.py:89 and history.py:445 (`nav.sticky`); spec §The shell ("`scroll-padding-top` covers both") vs R2 "a link to an anchor never lands under a sticky bar" and R3 "with the current page's link in view"
scope: the requirements are this spec's, and the design does not cover them
A fixed `scroll-padding-top` covers `--bar` plus one height for the page's own bar. The Issues filter bar wraps to two or three lines at 390px, and it sticks only inside its fold, so a fixed value is wrong at some widths. No design text keeps the current link in view when the top bar's links scroll sideways. Fix: give each page's own sticky bar a variable height (`--local`), either fixed in CSS with no wrapping or set by the script. Say how the current link is kept in view, for example scrolled into view on load, and what happens with scripts off.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R4 says a page "requests nothing", but authored fragments may load remote images, and the scenario checks only the head

check: consistency
target: spec
severity: medium
evidence: fragments.py:15-21 and fragments.py:47-53 (only javascript:, vbscript: and data:text/html URLs are refused, so `<img src="https://…">` is allowed); spec R4 "A page requests nothing from the network when it is opened"; spec §Verification "no `http` request in any page's head"; row triage-shell-offline
scope: R4 is written in this spec, and a fragment makes it false
Fragments are spliced into the body, so a page with an authored fragment can fetch from the network. The scenario would still pass because it checks only `<head>`. Fix: either narrow R4 to "fr's own markup requests nothing (authored fragments are the author's)", or have `validate_fragment` refuse remote `src`/`xlink:href`. In both cases, check the whole document in the scenario, not just the head.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The spec does not mention the existing scenarios and unit tests the rename breaks

check: codebase
target: spec
severity: medium
evidence: tests/scenarios/approver-list.sh:100-101; merge-train-label-gate.sh:98-99; merge-train-red-recovery.sh:111-112; operator-waits.sh:99; triage-board-truth.sh:43-45; triage-config-skew.sh:13-16; triage-nav-pages.sh:15,26; tests/scenarios/fixtures/epics/triage.py:163 (all read `backlog.html`); tests/unit/test_triage_components.py:233-236 (pins `backlog.html#…` hrefs); plus 30+ unit files importing render_backlog/write_backlog (test_triage_batch_board.py, test_triage_board_views.py, test_triage_drive_pages.py, …)
scope: these break only because of this rename
`fr triage backlog` will write overview.html and delete backlog.html, so every scenario that runs it and then reads `$state/backlog.html` fails. Some of them are evidence for other acceptance rows. Fix: in Verification or the scope, say these scenarios, the fixture and the unit tests move to overview.html and the new names. Keep one scenario that runs the old `backlog` command and checks the new file and the message.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Two older-fr cases are left out (stale in-page links to backlog.html, and Overview not rendered yet)

check: consistency
target: spec
severity: low
evidence: components.py:553-622 (refresh_navs replaces only the one-line `<nav class="pages">` block); history.py:520 (wave tables link `backlog.html#batch-…`); origins.py:924; components.py:512-517 (pages_present links overview only when overview.html exists); triage_cmd.py:1501-1505 (only the Overview render removes the old file); spec R16, decision q1-names
scope: unsure whether q1's "bookmarks break" covers links inside fr's own pages; tagged in
A page written by an older fr still carries `backlog.html#batch-…` and `#wave-panel-…` links in its body. Refreshing the nav does not change them, so they go dead once Overview's render deletes backlog.html. Also, on an upgraded scope where `fr triage batches` runs before `fr triage overview`, the navs drop the Backlog link while backlog.html is still there. Fix: either state both cases as accepted under q1, or have the refresh also rewrite `backlog.html#` hrefs. Add these cases to the scenario.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R10 and R17 leave out other places that still name the Backlog page or `fr triage backlog`

check: codebase
target: spec
severity: low
evidence: plugins/super-fr/skills/fr-audit/SKILL.md:108 and its mirrors .hermes/skills/fr/fr-audit/SKILL.md:108, .opencode/skills/fr-audit/SKILL.md:108 ("`fr triage backlog` stores a snapshot"); render.py:1558-1560 (page footer "Rendered by fr triage backlog"); triage_cmd.py:1376 (`--open` help "Open the Backlog"); triage_cmd.py:1572 ("fr triage render is now fr triage backlog"); triage_cmd.py:7 (module docstring)
scope: names this rename makes wrong
R17 lists the fr-triage skill, the docs and AGENTS.md, but the fr-audit skill and its two mirrors also tell readers to run `fr triage backlog`. The footer, the `--open` help and the `render` alias message also keep the old name. Fix: add the fr-audit skill and its mirrors to R17. State in R10 that the footer, the help texts and the old-name messages name Overview and `fr triage overview`.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-29T23:13:05+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The source labels are not fixed, the command name is dropped from mastheads, and unreadable times have no defined markup

check: consistency
target: spec
severity: low
evidence: spec R5 ("names its forge facts and its render") vs mock ("forge facts … · ranking … · page …"); components.py:686-690 (rendered_by writes "rendered <when> by <command>"; the spec removes it); architecture.py:383, history.py:596, origins.py:1006 (each masthead names its command); spec §Source dates ("`<time datetime="…">` with the exact UTC text") vs R5 ("a time fr cannot read is shown as it was written")
scope: R5 is this change's own requirement
R5 calls the render "render" and the mock calls it "page", and no label is fixed for History's snapshot or Origins' facts. With `rendered_by` removed, the masthead no longer says which command wrote the page, and the spec says neither that this is intended nor where the command now appears. Putting an unreadable string in a `datetime` attribute is invalid HTML. Fix: fix each label (for example forge facts, ranking, rendered, latest snapshot, defect facts). Say whether the command moves to the footer. Write an unreadable or `never` time as plain text with no `<time datetime>`.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-29T23:13:05+00:00 -->
### spec-review · review · independent spec review: 15 findings

verified:
- packages/fr/src/fr/triage/render.py:104-110 — FONTS loads IBM Plex from Google Fonts; imported by architecture.py:48, history.py:45, kanban_render.py:57, origins.py:72
- packages/fr/src/fr/triage/render.py:1543, kanban_render.py:818, history.py:591, origins.py:999, architecture.py:378 — five hand-written documents, six pages (render.py writes Backlog and Issues)
- packages/fr/src/fr/triage/components.py:174-178, render.py:116-118, origins.py:580-582 — `html, body { overflow-x: hidden }` and 1040px main; history.py:104-106 mixes widths; kanban_render.py:78 is full width
- packages/fr/src/fr/triage/components.py:148 CHROME_CSS, :174 BASE_CSS, :245 GUTTER_CSS, :686 rendered_by — exist as named
- packages/fr/src/fr/triage/components.py:653-678 — fold(id_, title, count, body, *, open_, heading); no items parameter today
- packages/fr/src/fr/triage/components.py:337-358 — FOLD_SCRIPT only reveals hash targets and remembers nothing
- packages/fr/src/fr/triage/kanban_render.py:164-275 — the Batches script keeps open cards and scroll position (plus the cutoff toggle) across its reload
- packages/fr/src/fr/triage/components.py:397-440 — COLUMN_SCRIPT key `fr-triage:<scope>:<kind>:<col>` does not collide with the proposed `fr-triage:<scope>:<page>:fold:<id>`
- packages/fr/src/fr/triage/components.py:58-65 Legacy(file, dir) single values; :78-121 PAGES with backlog Legacy("triage.html", "board"); :520-550 fragment_dir and remove_legacy
- packages/fr/src/fr/triage/components.py:553-622 — NAV_BLOCK, nav_html, page_header, strip_nav, refresh_navs
- packages/fr/src/fr/commands/triage_kanban_cmd.py:806 — the published Batches copy is `strip_nav` of the page
- packages/fr/src/fr/triage/render.py:429 BACKLOG_GENERATED = ("since", "needs", "next-up", "waves", "batches"); :441-444 the MOVED maps
- packages/fr/src/fr/triage/render.py:1565 render_backlog; commands/triage_cmd.py:1419 write_backlog; :1511 `backlog` command; :1562-1575 hidden `render` alias
- packages/fr/src/fr/commands/triage_kanban_cmd.py:1078,1110 — `board` alias of batches (amendment triage-page-names)
- packages/fr/src/fr/triage/batch_drive.py:795 finished_waves; batch.py:144 last_dispatch; batch.py:68-78 BATCH_STAGES (proposed, obsolete, cancelled, dispatched, pr-open, merged, partial, abandoned, left-scope)
- packages/fr/src/fr/triage/model.py:2294 — ranked_at is `date | None` (shown as YYYY-MM-DD, age in days)
- packages/fr/src/fr/triage/components.py:693-698 stamp_text — an unreadable time is shown as written
- packages/fr/src/fr/triage/state_ref.py:56-61 and state_sync.py:67-75 — backlog/ and board/ carried; overview/ to be added
- packages/fr/src/fr/triage/history.py:89,445 — the History section links are a sticky nav; render.py:139 the Issues `.bar` is sticky
- packages/fr/src/fr/triage/components.py:50-55 — FONT_TOKENS name IBM Plex Sans/Mono with system fallbacks
- packages/fr/pyproject.toml — hatchling wheel packages src/fr, so fonts/ ships through importlib.resources (precedent: acceptance/scaffold.py:576, harness/__init__.py:118)
- tests/unit/test_triage_render.py:946-961, test_triage_history.py:473 — node-run script tests already exist
- no existing `overview` command, key or file in packages/fr/src/fr (no clash)
- spec journal decisions q1–q9 — q1, q2, q3, q5, q6, q7, q8 and q9 are carried by R10, R2/R3, R4, R13/R14, R15, R8, R5/R6 and Verification; q4 is raised as s7
- "## Test Plan" heading exact; no rollout or after-merge section; acceptance rows link R1–R17

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T23:13:05+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · the rename moves many scenarios and unit tests, and the new scripts need behaviour tests

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Renaming the page key `backlog` breaks hard-coded keys that the spec does not list

Overview design: the key becomes `overview` at every site named (MOVED maps, href helpers, Origins, History, the driver's page loop).

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The Design shape leaves out files the Design text changes

Design shape redrawn with the driver ports, triage_cmd's writer, the per-page commands, the MOVED maps, skills and docs.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: An existing manifest puts the new `other-waves` section last, after All batches, and says nothing

R11: an unnamed section comes after the manifest's entries, as on every page, and the overview command now says so; the scenario covers it.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The spec does not say how the two wave sections are built (tabs or not, ids, filter toolbar, "newest")

Design: waves are stacked blocks, not tabs; fold ids `waves` and `other-waves`, the toolbar stays at the top of `waves`, the script acts on both; R13: highest wave number first.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The "active wave" rule puts the no-wave group in Active waves, against R14

Design: only a numbered wave can be active; UNWAVED always goes to Other unfinished waves.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The wave summary counts `partial` as "ended without merging", but a partial batch's PR merged

R13 and design: `partial` is its own count, merged with issues still open; the ended bucket names its four stages.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R12 groups by "kind of need", which q4 did not ask for, and two kinds share one label

R12: groups are the labels a row shows (NEED_LABELS), which say who or what must act; kinds with one label are one group.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The wave's "needs you" count does not say how a Need row names a batch

Design: a batch needs you when a row's ref is its id, its PR or one of its issue keys, counted once; the scenario has a row of each.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The spec does not say which folds pass `items`, or what ids the remembered blocks get

Design: a table of the folds that pass items and each item's identity; fixed ids for the show-all and wave-time blocks; the count is the current total.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: Two promises in R2 and R3 (anchors clear of sticky bars, current link in view on a phone) have no design

Design: page-own sticky bars are one line high at every width with a fixed `--local`; a script scrolls the bar to the current link, the reader does with scripts off.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R4 says a page "requests nothing", but authored fragments may load remote images, and the scenario checks only the head

R4 narrowed to fr's own markup; the scenario checks the whole document.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The spec does not mention the existing scenarios and unit tests the rename breaks

Verification lists the scenarios, the fixture and the unit tests that move to the new names.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Two older-fr cases are left out (stale in-page links to backlog.html, and Overview not rendered yet)

Both cases stated in the design as following from the operator's choice to delete the old file.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R10 and R17 leave out other places that still name the Backlog page or `fr triage backlog`

R17 adds fr-audit and its mirrors; R10 covers the footer, help texts and alias messages.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-29T23:13:05+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The source labels are not fixed, the command name is dropped from mastheads, and unreadable times have no defined markup

R5 fixes the labels and moves the command to the footer; the design writes a missing or unreadable time as plain text.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-29T23:13:38+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-folds-remembered: none
  triage-overview: none
  triage-shell-docs: none
  triage-shell-offline: none
  triage-shell-one-frame: none
  triage-shell-source-dates: none
row_kinds:
  triage-folds-remembered: candidate
  triage-overview: candidate
  triage-shell-docs: none
  triage-shell-offline: candidate
  triage-shell-one-frame: candidate
  triage-shell-source-dates: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-triage-shell--triage-shell-p2 created=2026-12-29T23:15:56+00:00 -->
### phase-split-2026-12-batch-triage-shell--triage-shell-p2 · decision · ask: Overview is its own reviewable ask, on top of the shell every page shares

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-30T06:50:31+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
