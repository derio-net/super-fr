<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-triage-interactions

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-31T07:08:02+00:00 input=true -->
### brief · discovery · Issue super-fr#2311: Triage experience S2 triage-interactions

Title: Triage experience: S2 triage-interactions

Body: Inspect a real issue without losing list position. Share the resizable drawer, deep links, keyboard controls, small-screen return path, compact filters and saved views across reports.

<!-- fr:journal kind=discovery scope=spec id=boundaries created=2026-12-31T07:08:02+00:00 -->
### boundaries · discovery · What the epic leaves to later children

S3 owns the Operations page with batch, session and CI detail; S4 separate issue and PR searches, other filters, grouping and total (matching) counts; S5 Follow; S9 the inspector for an earlier time. S2 builds the shared inspector, keys and filter bar they use. The operator agreed the drawer (non-modal, resizable, right-hand, full screen with Back on a phone) in the fr-operations exploration.

<!-- fr:journal kind=decision scope=spec id=click-opens-drawer created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### click-opens-drawer · decision · A plain click on an issue opens the drawer on every page

Operator, round 1 question 1: rows and keys alike. Ctrl/Cmd-click and middle-click still go to GitHub, and the drawer has a link there. Not taken: keys keep going to GitHub with a small inspect button beside them.

<!-- fr:journal kind=decision scope=spec id=drawer-subjects created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### drawer-subjects · decision · The drawer shows issues on every page and open PR rows on Issues

Operator, round 1 question 2. Not taken: issues only; batches too, which S3 redraws.

<!-- fr:journal kind=decision scope=spec id=filter-reach created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### filter-reach · decision · One shared filter bar on Issues, Overview and Origins, with today's filters

Operator, round 1 question 3: any-of within a filter, all-of across filters. S4 adds separate searches, new filters, grouping and total (matching) counts. Not taken: Issues only; a restyle with today's logic.

<!-- fr:journal kind=decision scope=spec id=saved-views created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### saved-views · decision · Named views in the browser, built-in ones for today's chips, and a link that carries the view

Operator, round 1 question 4. Views are per scope and page. Not taken: named views only.

<!-- fr:journal kind=decision scope=spec id=keys created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### keys · decision · Page-wide keys j, k, Enter, Esc, / and ?, with a way to switch them off

Operator, round 1 question 5. They never act while a field has the focus. Not taken: arrow keys only while the list or drawer has the focus.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy, no gate

Operator, round 1 question 6: a scenario over the installed build, scripts under node, and a real browser over realistic data at desktop and phone width, light and dark. Not taken: a tester gate after the merge.

<!-- fr:journal kind=decision scope=spec id=published-copy-has-no-records created=2026-12-31T07:08:02+00:00 decided_by=operator -->
### published-copy-has-no-records · decision · The published Batches copy carries no inspector content

epic:triage-experience#D5 keeps private observations out of shared reports. The records hold the ranking's detail and notes, which the published copy never held, so publishing removes them and the keys stay links.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-31T07:08:02+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · New embedded issue text, address-driven state and a published copy: injection and leaks

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-31T07:08:02+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · Four filter scripts become one and six pages share one inspector: no second convention may remain

<!-- fr:journal kind=decision scope=spec id=filter-list-as-offered created=2026-12-31T07:23:46+00:00 -->
### filter-list-as-offered · decision · The filter list of R15 is the one the operator chose

The option the operator picked in round 1 question 3 names the filters: Issues (stage, tier, size, severity, theme, verified, CI, conflicts), Overview (issue kind, batch stage) and Origins (state, category). The decision filter-reach shortened that to 'today's filters'. R15 follows the option as offered.

<!-- fr:journal kind=finding scope=spec id=first-review-1 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-1 · finding [open] (reviewer: in scope) · History entries: browser Back does not close the inspector, undoes filter changes and moves the reader's place

check: consistency
target: spec
severity: high
evidence: spec Design › The inspector's script › *Address* ("Opening pushes one history entry, everything else replaces it … an entry without one … leaves the inspector and the filters as they are"); R3; R7; R8; components.py:412-428 (FOLD_SCRIPT `reveal` on `hashchange`); components.py:303-321 (TABS_SCRIPT `fromHash` on `hashchange`)
scope: the change brings in history entries and the Back rule, so these gaps come from this spec
The design contradicts the requirements in three ways.
(1) A page loaded with no hash, or reached by an anchor, has an unmarked entry. A click then pushes `#inspect=x`, and Back pops to the unmarked entry. By the stated rule that leaves the inspector open, which breaks R8 ("Back closes an inspector that a click opened").
(2) Filters changed while the inspector is open only replace the pushed entry. Back then returns to the marked entry from before the open and "applies what it says", which brings back the old filters. That breaks R3 (closing changes no filter).
(3) Back to an anchor entry (`#batch-x`) fires `hashchange`. FOLD_SCRIPT and TABS_SCRIPT then open the sections around the target and scroll to it, so the reader's place is lost.
R7's Back control is also not defined against this history: `history.back()` or close-and-replace?
Fix: on load, mark the current entry with `replaceState`. On Back, apply only the inspector part of the popped entry and keep the current filters, search and sort. Have the fold and tab scripts ignore a `hashchange` that comes from fr's own popstate. State that the Back control is `history.back()` when the open pushed an entry, and close-plus-replace when the page was loaded at an `#inspect=` address.

<!-- fr:journal kind=finding scope=spec id=first-review-2 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-2 · finding [open] (reviewer: in scope) · An anchor and the state cannot share the address, so R19 conflicts with R8, R9 and R17, and the fold and tab scripts are not changed

check: consistency
target: spec
severity: medium
evidence: R8, R9, R17, R19; Design *Address* ("A hash whose first pair has no `=` is an anchor and belongs to the fold and tab scripts, as today"); components.py:412-423 and 303-310 (both decode the whole hash and call `getElementById`); kanban_render.py:216 (`!location.hash`); Design shape (components.py lists no PAGE_SCRIPT change)
scope: R19's "leaves an open inspector open" and the clearing of filters are new in this change
After following `#batch-foo` with the inspector open, the address names neither the inspected issue nor the filters. R8 and R17 no longer hold, and a reload drops the inspector (R9).
The "first pair" wording suggests a combined form (`#batch-foo&inspect=…`). Today's FOLD_SCRIPT and TABS_SCRIPT would look up the whole string as an id and find nothing, yet the shape leaves them untouched.
R19's "the filters are cleared for it" also has no mechanism in the Design. The Design does not say which script clears the filters, that it must do so before FOLD_SCRIPT's `reveal` scrolls, whether the clearing is stored (R18), or what happens when every item of an `#inspect=` issue is hidden by a filter in the same address.
Fix: either define the combined hash (anchor first, then pairs), make the fold and tab scripts and the Batches check read only the anchor part through `frAddress`, and add them to the shape; or exempt anchor entries from R8, R9 and R17 explicitly. Also specify the clear-for-anchor step, when it runs and what it stores.

<!-- fr:journal kind=finding scope=spec id=first-review-3 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-3 · finding [open] (reviewer: in scope) · The shell's script runs after the page's script, so `frAddress` and the inspector listener do not exist yet when FILTER_SCRIPT and the Batches script need them

check: codebase
target: spec
severity: medium
evidence: shell.py:286 (`{page_script}<script>{SHELL_SCRIPT}</script>`: the page's script first); shell.py:190 (SHELL_SCRIPT); Design ("`INSPECT_SCRIPT` … part of `SHELL_SCRIPT`"; "One function pair, `frAddress.read` and `frAddress.write`"); kanban_render.py:216 (synchronous `location.hash` test)
scope: the order is a consequence of where this design puts the code
FILTER_SCRIPT reads filters from the address when it loads, and the Batches script decides on scroll restore when it loads. Both run as the page's own script, before SHELL_SCRIPT defines `frAddress`.
Likewise, the first `fr:filtered` event from FILTER_SCRIPT fires before the inspector's position-text listener (in SHELL_SCRIPT) is registered.
Fix: put `frAddress` (and the listener registry, if needed) in a shell prelude script emitted before the page's script, or state where FILTER_SCRIPT goes and that callers defer to DOMContentLoaded. Name the order in the Design.

<!-- fr:journal kind=finding scope=spec id=first-review-4 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-4 · finding [open] (reviewer: in scope) · inspector.py as drawn creates an import cycle: shell → inspector → render → shell

check: codebase
target: spec
severity: medium
evidence: render.py:54 (`from fr.triage.shell import Source, page_shell` at module top); shell.py:30 (imports only components); render.py:448 `issue_title`, :454 `inline`, :98 `EXCERPT`, :505-527 `Nested` and `_duplicates_block` (what `_row`'s detail uses); Design shape (inspector.py holds `issue_record` and `INSPECT_SCRIPT`/`INSPECT_CSS`; shell.py uses `SHELL_SCRIPT + INSPECT_SCRIPT`)
scope: a module layout this spec introduces
`issue_record` takes over `_row`'s detail code and needs render.py's helpers. shell.py must import INSPECT_SCRIPT and INSPECT_CSS from inspector.py, and render.py imports shell at module top.
Importing render would then reach inspector.py while render is only partly initialised, and `from fr.triage.render import inline` raises ImportError.
Fix: keep the script and CSS constants in a module with no render dependency (components.py, or a separate script module that shell imports), or move `inline`, `issue_title` and the other helpers below shell. Draw the result in the shape.

<!-- fr:journal kind=finding scope=spec id=first-review-5 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-5 · finding [open] (reviewer: in scope) · Batches and Possible duplicates write issue links without the Linker, and render_board has no inputs for records

check: codebase
target: spec
severity: medium
evidence: kanban_render.py:307-311 `_member` (title linked with `_link`, :274-278); kanban_render.py:555 `_held_item`; kanban_render.py:366 `_other_pr` (key as a plain span); render.py:541-544 `_possible_duplicates.link`; kanban_render.py:750-762 `render_board(board, …)` (no Facts, Judgements or Linker); triage_kanban_cmd.py:689,752 (write_board holds facts and judgements but passes only `board`); spec Background ("Origins and Architecture write some of their own") and Design ("The links Origins, Architecture and the duplicates block write by hand go through it")
scope: R2 requires a key on every page to open the inspector; these links are the ones the design misses
Batches does not use the Linker at all. Its members are title links, and the design names no route by which they get `data-inspect`.
`render_board` also cannot build `issue_record`, because it receives no Issue, Judgement, batches or patterns.
Issues' Possible duplicates writes its own links too.
Fix: list `_member`, `_held_item`, `_other_pr` and `_possible_duplicates` as links that go through the Linker. Say that `render_board` takes the facts and judgements (or a prebuilt `Records` and Linker) from `write_board`. Add both to the shape for kanban_render.py and triage_kanban_cmd.py.

<!-- fr:journal kind=finding scope=spec id=first-review-6 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-6 · finding [open] (reviewer: in scope) · R15 adds tier, severity, theme and an Origins category filter beyond the operator's "today's filters"

check: decisions
target: spec
severity: medium
evidence: decision `filter-reach` ("One shared filter bar … with today's filters … S4 adds separate searches, new filters"); R15; render.py:386-401 (today's chips: in-flight, untouched, verified, XS&S, done, red CI, conflicts); origins.py:858-862,880-882 (Origins filters by state only)
scope: it widens the scope the operator fixed in this spec's own Q&A
Today's chips map to stage, size, verified, CI and conflicts. Tier, severity and theme on Issues, and category on Origins, are new filters, and the operator gave new filters to S4.
Fix: drop the new dimensions from R15, or record an operator decision that accepts them as part of "today's filters" re-expressed as dimensions.

<!-- fr:journal kind=finding scope=spec id=first-review-7 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-7 · finding [open] (reviewer: in scope) · Which item carries which filter value is unstated, so the "no value does not match" rule would hide whole sections

check: consistency
target: spec
severity: medium
evidence: R14, R15; render.py:1132 (wave rows carry only `data-kinds`); render.py:832-833 (batch cards carry only `data-stage`); render.py:365 (kind filter acts on wave rows only); render.py:713 (PR rows carry `data-stage="pr-ready"`); render.py:588-590 (unranked rows: size `-`, theme ""); Design › filter bar (items carry `data-f-<dimension>`)
scope: the any-of/all-of rule and the no-value rule are new here
R15 applies both Overview filters over Active waves, Other unfinished waves and All batches. If items keep today's data, a stage filter hides every wave row and a kind filter hides every card.
PR rows carrying a stage would match an issue stage filter, which goes against R15 ("stage … for issues").
R14's "not set" escape is promised but never assigned to a filter (size `-`, empty theme and missing severity on unranked issues).
The bar's count would count a batch twice when it is both a wave row and a card.
Fix: add a table of item → `data-f-*` values (wave rows: their batch's stage and kinds; cards: their kinds and stage; PR rows: CI and conflicts only). Name the filters that offer "not set", and say the Overview count is distinct batches.

<!-- fr:journal kind=finding scope=spec id=first-review-8 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-8 · finding [open] (reviewer: in scope) · R21 leaves out browser storage as untrusted input; saved views and remembered filters need the address's rules

check: consistency
target: spec
severity: medium
evidence: R21 ("no text from the facts, the ranking or the address reaches a script or is read as markup"); R16 and R18 (views and filters kept in the browser); R17 (only the address drops unknown filters and values); Design keys `fr-triage:<scope>:<page>:views` and `:filters`; lens-security-1
scope: saved views and remembered filters are new storage this change reads back
Pages are opened from `file://`. In Chromium every local file shares one localStorage, so any HTML file the reader opens can write these keys.
View names and filter values read back from storage reach the bar's markup. A view saved under an older render can also name values the page no longer has, and the spec says nothing about that case.
Fix: add browser storage to R21. Say that view names and values are shown as text only and checked against the page's dimensions, and that a view or remembered filter naming a missing value drops it and the bar says so, as R17 does for the address.

<!-- fr:journal kind=finding scope=spec id=first-review-9 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-9 · finding [open] (reviewer: in scope) · The manifest name `filter-bar` does not exist

check: codebase
target: spec
severity: low
evidence: Design ("An authored manifest names the bar on Issues as `filter-bar`, as today"); no `filter-bar` anywhere in the worktree; render.py:409-414 (`FILTER_BAR` belongs to `backlog`); render.py:1588 (bar inside the `backlog-by-tier` fold)
scope: the spec claims a current behaviour that does not exist
Today the bar is not a manifest entry: it comes with the `backlog` section.
Fix: say "the bar comes with `backlog`, as today", or define `filter-bar` as a new manifest name, with how it is resolved and what happens when it is moved.

<!-- fr:journal kind=finding scope=spec id=first-review-10 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-10 · finding [open] (reviewer: in scope) · The placement of the Overview bar and the "link target" reason for `#closing-order` disagree with the code

check: consistency
target: spec
severity: low
evidence: render.py:1290 and render.py:1331-1334 (`#closing-order` sits inside the Active waves fold); no in-tree link to `#closing-order` (only tests/scenarios/triage-shell.sh:162 and tests/unit/test_triage_board_views.py:638); Design table ("above Active waves") against Design text ("comes with the first section it acts on that the page shows")
scope: placement and id are decided by this change
Nothing links to `#closing-order`, so "because it is a link target" is unsupported.
The table says the bar sits above Active waves, while the text says it comes with the first section shown. Only the latter covers a manifest without `waves`. It is also unclear whether the bar stays inside the fold, where it would vanish when Active waves is collapsed even though it still filters other sections.
Fix: give the real reason for keeping the id (external bookmarks) or drop it. State one placement rule, outside any fold.

<!-- fr:journal kind=finding scope=spec id=first-review-11 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-11 · finding [open] (reviewer: in scope) · The size claim is wrong for Origins and Architecture, and too low for records

check: codebase
target: spec
severity: low
evidence: Design ("about 0.9 MB to Overview, Batches and History … and more to no other page"); origins.py:837-847 (Origins rows are `<tr>`, with no detail to clone); architecture.py:204-207 (`_issue_ref` keys); R4 (adds kind, tier, closed date, parent, batch wave and stage, which `_row`'s detail lacks today, render.py:614-650)
scope: a performance estimate the spec states for this change
Every Origins row and every Architecture key needs a template under the template rule, so those pages grow too.
Records hold more than today's 1.4 KB row, so 0.9 MB is a lower bound.
Fix: restate the estimate per page, including Origins and Architecture, or drop the "no other page" clause. Keep "the delivery measures it".

<!-- fr:journal kind=finding scope=spec id=first-review-12 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-12 · finding [open] (reviewer: in scope) · The example and the shape use `pr-open` as an issue stage

check: consistency
target: spec
severity: low
evidence: Design *Address* (`#inspect=super-fr%232311&stage=pr-open,in-progress`); Design shape mockup (`#2310 … pr-open`); stage.py:18 (issue stages: closed, merged, pr-ready, pr-draft, in-progress, blocked, backlog); batch_drive.py:130 (`pr-open` is a batch stage)
scope: the spec's own example and picture
On Issues, R17 would drop `pr-open` as a value the page does not have.
Fix: use `pr-ready` (or `pr-draft`) in the example and the mockup.

<!-- fr:journal kind=finding scope=spec id=first-review-13 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-13 · finding [open] (reviewer: in scope) · The Linker's "keys that can be inspected" and how page_shell learns the marked keys are undefined

check: consistency
target: spec
severity: low
evidence: Design ("`Linker` gains the set of keys that can be inspected … in `key_link` and `prose`"; "for each key that the body marks with `data-inspect`"); components.py:841-849 (`key_link`), :868-879 (`prose` links a bare `#n` in single-repo scopes, PR or issue); R2 ("any other pull request reference stays a link")
scope: the marking rule is new
If open PR keys are in the set on Issues, a `#n` in a detail or note that points at an open PR gets marked, which goes against R2.
Links inside a record whose keys have no template are marked, and "a click there follows the link to the forge" needs the script to fall through when it finds neither a row nor a template.
`page_shell` receives the body as text, so it would have to scan for `data-inspect`. The spec does not say whether it scans or the Linker records what it marked.
Fix: define the set (issue keys with a row or template on this page, plus open PR rows on Issues only), say that the script lets the default happen without a record, and say how the marked keys reach `page_shell`.

<!-- fr:journal kind=finding scope=spec id=first-review-14 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-14 · finding [open] (reviewer: in scope) · What a pull request record shows is undefined, and features are an input the requirements never show

check: consistency
target: spec
severity: low
evidence: R2 (open PR rows open in the inspector); R4 (issue fields only); Design ("`pr_record` does the same for `_pr_row`"; `issue_record` takes "the batches, features and patterns"); render.py:683-734 (`_pr_row`: anchor, CI, merge state, delivery, delivery note, collected time)
scope: content requirements of this change
There is no requirement, visual state or test for the PR inspector beyond `pull-request-open`.
Features feed `issue_record`, but R4 lists nothing from them.
Fix: add a requirement sentence for an open PR (its row's facts, the source and its time), and either add the feature to R4 or drop it from the inputs.

<!-- fr:journal kind=finding scope=spec id=first-review-15 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-15 · finding [open] (reviewer: in scope) · Acceptance rows: R13's phone layout sits under a row not linked to R13, and some claims have no interaction

check: consistency
target: spec
severity: low
evidence: acceptance.yaml `triage-inspect-phone` (origin R7 only) holds `filters-phone`; `triage-filter-bar` (R13-R15) has no phone state; R18 ("an address that carries filters … does not replace what is remembered"), R8 ("moving to another issue adds no step to the history") and R12 ("a screen reader is told") have no interaction in any row
scope: the rows this spec creates
The browser evidence can pass every row while these claims go unchecked.
Fix: move `filters-phone` to `triage-filter-bar`, or add R13 to the phone row's origin. Add `address-filters-keep-remembered` to `triage-saved-views`, `next-adds-no-history-step` to `triage-inspect-link`, and `issue-announced` to `triage-inspect-keys`.

<!-- fr:journal kind=finding scope=spec id=first-review-16 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-16 · finding [open] (reviewer: in scope) · The spec cites D5 for keeping private observations out, but that rule is in the epic's Brief

check: decisions
target: spec
severity: low
evidence: spec intro ("It keeps to `epic:triage-experience#D5`: pages work offline, and private observations stay out of the published copy"); epics/triage-experience/epic.md:44 (D5: offline, live detail read-only, no logs or transcripts); epic.md:19 (Brief: "Keep private observations out of shared reports")
scope: a wrong reference in this spec
Fix: cite D5 for offline and the epic's Brief for private observations. Also note D5's "never embed logs or transcripts", which the records keep to.

<!-- fr:journal kind=finding scope=spec id=first-review-17 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-17 · finding [open] (reviewer: in scope) · On Batches, the cards opened to show an inspected issue would be remembered, despite "for that visit"

check: codebase
target: spec
severity: low
evidence: R8 ("opening the sections around it for that visit"); kanban_render.py:166-168,219 (a `toggle` listener in capture phase saves every open card to `fr-board:<path>`)
scope: interaction between this change's reveal and the existing Batches memory
Any card the inspector opens is saved and reopened on every later reload or visit.
Fix: say that a reveal from the inspector does not reach the Batches memory (for example, `save` ignores toggles the reveal caused), or narrow R8 for Batches.

<!-- fr:journal kind=finding scope=spec id=first-review-18 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### first-review-18 · finding [open] (reviewer: in scope) · The Design and its shape leave out the docs, the new scenario and the changes to the fold and tab scripts

check: consistency
target: spec
severity: low
evidence: R23 (skill, mirrors, docs page); plugins/super-fr/skills/fr-triage/SKILL.md, .opencode/skills/fr-triage/SKILL.md, .hermes/skills/fr/fr-triage/SKILL.md, docs/explainers/fr-triage.md (all exist); Verification (new tests/scenarios/triage-interactions.sh); first-review-2 (components.py FOLD_SCRIPT and TABS_SCRIPT)
scope: the shape is meant to be the whole change
Fix: add these files to the Design shape, with one line in the Design for R23.

<!-- fr:journal kind=finding scope=spec id=first-review-19 created=2026-12-31T07:47:46+00:00 state=open review_scope=out -->
### first-review-19 · finding [open] (reviewer: out of scope) · The judgement key drops the owner, so `#inspect=<key>` collides for repos with the same name under different owners

check: codebase
target: spec
severity: low
evidence: model.py:355-357 (`issue_key` → `<repo-name>#<n>`); components.py:808 (`keys.setdefault`, first one wins); epic Vocabulary ("An issue number alone is not unique across repositories")
scope: pre-existing key grammar that this change inherits; out of scope
In a scope that spans owners, `alice/fr#5` and `bob/fr#5` share one key, one template and one address.
Fix (separately): a key that carries the owner, or a refusal of such scopes.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-31T07:47:46+00:00 -->
### spec-review-1 · review · independent spec review: 19 findings

raised: first-review-1 … first-review-18 in scope (1 high, 7 medium, 10 low), first-review-19 out of scope
verified:
- packages/fr/src/fr/triage/render.py:657 — an Issues row is `<details class="row">` with no id
- packages/fr/src/fr/triage/render.py:228-299 — `SCRIPT`, the Issues chips (all must match), under `fr-triage:view` with no scope (:230)
- packages/fr/src/fr/triage/render.py:302-349 — `STAGE_FILTER_SCRIPT` (shows the stage of a card a `#batch-<id>` hash names, and the merge order follows the cards)
- packages/fr/src/fr/triage/render.py:355-384 — `KIND_FILTER_SCRIPT` on `#closing-order [role="toolbar"]`
- packages/fr/src/fr/triage/render.py:386-401 — `FILTER_BAR` and the four sort orders
- packages/fr/src/fr/triage/render.py:581 `_row`, :683 `_pr_row`, :512 `_duplicates_block`, :849 `_stage_filter`
- packages/fr/src/fr/triage/origins.py:588-626 — `STATE_FILTER_SCRIPT`; :819 `_issue_row`; :849 `_issue_table` (`#issue-table`)
- packages/fr/src/fr/triage/architecture.py:204 — `_issue_ref`
- packages/fr/src/fr/triage/components.py:780 `Linker`, :841 `key_link`, :868 `prose`, :613 `strip_nav`, :267 `TABS_SCRIPT`, :335 `FOLD_SCRIPT`, :433 `PAGE_SCRIPT`
- packages/fr/src/fr/triage/shell.py:190 `SHELL_SCRIPT`, :233 `page_shell` (body inside `<main>`, scripts after it at :286), :258 `data-scope` and `data-page`
- packages/fr/src/fr/triage/kanban_render.py:154-264 — Batches `SCRIPT`: reload timer, open cards and scroll kept under `fr-board:<path>`, scroll restored only without a hash (:216)
- packages/fr/src/fr/commands/triage_kanban_cmd.py:788-800 — `publish` hands over `strip_nav` of the page
- packages/fr/src/fr/triage/model.py:577-615 — Issue has labels, closed_at, prs, native (parent), body; :1272-1294 Judgement has tier, theme, cx, verified, detail, note, kind, severity, duplicate_of
- packages/fr/src/fr/triage/origins.py:101-120,403-413 — OriginIssue and Origin hold every field R5 lists
- packages/fr/src/fr/triage/stage.py:35 `IN_FLIGHT`; render.py:96-97 `DONE` and `UNTOUCHED` — the sets the built-in views reproduce
- shell.py:73-76 and render.py:113-114 — `--local` sticky bar and scroll-padding
- plugins/super-fr/skills/fr-triage/SKILL.md and its mirrors, docs/explainers/fr-triage.md — R23's targets exist
- spec `## Test Plan` heading is exact; no post-merge command outside it; Verification lists the one `verify: none` row
- decisions click-opens-drawer, drawer-subjects, saved-views, keys, verification and published-copy-has-no-records are honoured (R2, R4, R16-R17, R10-R11, Verification, R22)
- acceptance.yaml — R1 to R23 each appear in some row's origin

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Esc and the close control do not close the inspector after the reader follows an anchor link while it is open

check: consistency
target: spec
severity: medium
evidence: R8 ("The Back control, the close control and `Esc` do the same as the browser's Back, or, when the page was opened at that address, just close"); R19 ("Following such a link keeps an open inspector"); Design › The address ("A link the reader followed … marks the entry, adds the current state to the address after the anchor"; "Back and Forward … Only the inspected issue is taken from it")
scope: the history rule and R19's open-inspector-on-anchor are both new in this change
Here is the sequence. A click opens issue x and pushes E1 `#inspect=x`. The reader then follows `#batch-y`, so the browser pushes E2, which the address script turns into `#batch-y&inspect=x`. Esc now does "the same as the browser's Back" and returns to E1, which still names x, so the inspector stays open. Esc and the close control do nothing visible.
Fix: close calls `history.back()` only when the current entry is the one the open pushed (record that in `history.state`). Every other close is close-and-replace. Add the case to the node tests and to `triage-inspect-link`'s interactions.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Parked and Closed but in progress write issue links by hand, and neither the Background list nor the design covers them

check: codebase
target: spec
severity: medium
evidence: render.py:1195 (`_parked`: `_link(i.key, i.url)`), render.py:1193 (its "duplicate of" link), render.py:1476 (`_closed_in_progress`: `_link(e.title, e.url)` / `_link(e.key, e.url)`), render.py:929-933 (`_link` has no Linker); spec Background ("Others are written by hand: Origins (`_issue_row`), Architecture (`_issue_ref`), Batches (`_member`, `_held_item`), and Possible duplicates and the duplicates block on Issues"); R2
scope: R2 requires every issue key on every page to open the inspector; these links on Issues are outside the design's list
Parked issues are open issues with no row on Issues, because they leave the tier sections (render.py:1572-1580, 1174-1199). Their keys would stay forge links and get no template. The Background claim is therefore incomplete, and R2 fails on the Parked and Closed but in progress sections.
Fix: add `_parked` and `_closed_in_progress` to the Background's hand-written list and to the "go through the Linker" sentence. Have the scenario check that a parked key is marked and has a template.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R5's link to the issue on Issues lands on the "not held" message for every issue Issues has no row or template for

check: consistency
target: spec
severity: medium
evidence: R5 ("Every page but Issues links to the same issue on Issues when that page is there"); R8 ("An address naming an issue the page does not hold opens the inspector with a message"); Design ("one `<template>` for each marked key that has no row"); render.py:1561-1590 (rows only for unranked open issues and tiered judged issues that are not duplicates and not set apart), render.py:1448-1466 (awaiting-live); origins.py:850-857 (Origins rows come from `origins-facts.json`, not the facts Issues renders)
scope: the cross-page link and the embedding rule are both introduced here
Many issues have no row or template on Issues: closed issues with no judgement (most of Origins' 753), judged duplicates, set-apart issues, and parked issues. For these `issues.html#inspect=<key>` has nothing to clone, so the link R5 promises opens a "not held" message.
Fix: link to Issues only for keys Issues embeds. Its row keys follow from the same facts and judgements through `classify`, so a shared function can compute them. Otherwise, state in R5 that the link is offered only when Issues shows the issue, and add a scenario check.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · On Issues, page_shell's scan of the body cannot tell a record's own marked links from page links

check: consistency
target: spec
severity: low
evidence: Design ("`page_shell` … reads the markers from the body it is given, as `strip_nav` reads the nav block"; "A record's own links are marked too but add no template"); shell.py:233-288 (`body` is a string); render.py:640-647 (an Issues row's detail is the record and carries `inline(..., linker)` links), render.py:512-526 (the duplicates block)
scope: the marker-and-template rule is new here
On Issues the rows that hold records are part of the body being scanned. A detail, note or duplicates-block reference is marked exactly like a page link, so a regex scan templates those keys too. That contradicts "add no template" and the scenario's "one template per marked key".
Fix: give a record's internal links a marker the scan can tell apart (for example `data-inspect-ref`, which the script follows but the scan ignores). Otherwise have the Linker or `Records` collect the page-level keys it marked and pass them to `page_shell` instead of scanning.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Removing `#closing-order` also removes Overview's per-kind counts of open issues, and nothing replaces them

check: codebase
target: spec
severity: low
evidence: render.py:1282-1294 (the kind toolbar's buttons hold `kind_counts`: "The numbers count open issues"); views.py:1017-1027 (`kind_counts`); tests/unit/test_triage_board_views.py:498-520 (counts pinned); spec Design ("The kind toolbar `#closing-order` … and the stage fieldset are removed"); Verification ("what they check stays"); R14 (a filter lists values with names, no counts)
scope: the removal is this change's
Today the toolbar is visible even with scripts off and shows defect, feature, parked and unkinded open-issue counts. The new bar is hidden until its script shows it and lists values without counts. The counts disappear, while the Verification says the tests that check them keep what they check.
Fix: say where the open-issue counts by kind live now (for example beside each kind value in the bar, plus a scripts-off line in Active waves). Otherwise state that they are dropped and retire those tests.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The Issues bar stays inside the `backlog-by-tier` fold, so closing that fold hides the bar while its filters still act on PRs and Awaiting live

check: consistency
target: spec
severity: low
evidence: render.py:1587-1590 (`FILTER_BAR + folds` inside `fold("backlog-by-tier", …)`); Design ("On Issues the bar comes with the `backlog` section, as today"; Overview's bar goes "outside every fold, so a closed section never hides it"); Design table (the Issues bar filters pull request rows); render.py:747, 1460 (PR and awaiting-live rows live in other folds)
scope: the design adopts the outside-every-fold rule for Overview but not for Issues
Fold state is remembered (S1) and filters are remembered (R18). A reader who closes Backlog by tier still has PR and Awaiting live rows hidden by filters, but cannot see a chip, the count or Clear. That goes against R13.
Fix: place the Issues bar outside the fold, before the first section it acts on, as on Overview. Keep it owned by `backlog` for the manifest.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The address cannot say "no filters", so after Clear a copied address shows the other machine's remembered list

check: consistency
target: spec
severity: low
evidence: R17 ("carries the current filters, search and sort once the reader changes them, … so a copied address shows the same list on another machine"); R18 ("An address that carries filters wins for that visit"); Design › The address (only `name=value` pairs; nothing marks an empty filter set)
scope: the address format is defined here
After Clear, or after removing the last chip with the default sort, there is nothing to write. The address then looks exactly like one that carries no filter state. On another machine R18 applies that machine's remembered filters, so the list differs and R17 fails.
Fix: once the reader changes anything, write an explicit state (for example the sort always, or an empty `f=`) so that "no filters" is distinguishable from "not given". Add the case to the node tests.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · A reload re-announces the anchor and scrolls to it, which breaks R9's "a reload keeps the scroll position"

check: consistency
target: spec
severity: low
evidence: R9 ("A reload, the Batches page's own included, keeps … the scroll position of the page"); Design › The address ("On load it announces an anchor once"); Design › Reload ("The Batches script restores its scroll position unless the address holds an anchor"); kanban_render.py:216-218; components.py:412-428 (the fold script scrolls to the target)
scope: R9 is a requirement this change adds; the load rule is this design's
The anchor stays in the address until fr itself changes the entry, and scrolling is not such a change. A reader who followed `#batch-x` and scrolled away is therefore taken back to the anchor by a manual reload or by Batches' timed reload.
Fix: on a reload (navigation type `reload`), announce no anchor and let the Batches script restore its scroll, as the inspector already does. Otherwise narrow R9 to "unless the address holds an anchor".

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · On History the inspected issue's item sits in a wave-detail row that is not a `details`, and the design names no way to open it

check: codebase
target: spec
severity: low
evidence: history.py:110-117 (`button.wave-toggle` sets `row.hidden`), history.py:514-521 (`tr.wave-detail` `hidden`, holding `wave_table`'s key links); R8 ("brings the issue's item into view, opening the sections around it for that visit"); Design › Place and Items (only `details` and folds are named)
scope: R8's reveal is new here and History is one of the pages R1 covers
On History, `#inspect=<key>` for an issue of a finished wave finds its item inside a hidden row that the fold reveal does not open, so the item cannot be brought into view.
Fix: say that the reveal also opens a History wave-detail row through its toggle (`aria-expanded` and `hidden`), and that this is not remembered. Add a `history-open` link interaction.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-31T07:47:46+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · No row or named test covers R19's inspected-but-filtered issue or R9's card that is not remembered

check: consistency
target: spec
severity: low
evidence: R19 ("An inspected issue whose items a filter hides opens in the inspector, and the filters stay"); R9 ("A card opened only to show an inspected issue is not remembered as opened"); acceptance.yaml `triage-inspect-link` interactions (only `link-to-filtered-out-batch` and `batches-reload-keeps-issue-and-scroll`); Verification's node list (no such case named)
scope: the rows and the test list are this spec's
Both behaviours are easy to get wrong: clearing filters for an inspect address, or saving the revealed card. The browser evidence and the node list can pass without exercising either.
Fix: add `inspect-address-under-filter-keeps-filters` and `revealed-card-not-remembered` to `triage-inspect-link`, and name both in the node test list.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-31T07:47:46+00:00 state=open review_scope=out -->
### s11 · finding [open] (reviewer: out of scope) · The inspect key still drops the owner, so the spec's "never mix" claim fails for repos with the same name under different owners (same as first-review-19)

check: codebase
target: spec
severity: low
evidence: components.py:796-813 (`keys.setdefault(issue_key(repo, number), url)`: first one wins); model.issue_key → `<repo-name>#<n>`; spec Design ("`prose` matches by the reference's own `owner/repo`, so two repositories with the same number never mix")
scope: the key grammar predates this change; same as first-review-19
`alice/fr#5` and `bob/fr#5` share one marker, one template and one address. Fix separately: use a key that carries the owner, or refuse such scopes. Meanwhile, qualify the claim to "repositories with different names".

<!-- fr:journal kind=review scope=spec id=spec-review-2 created=2026-12-31T07:47:46+00:00 -->
### spec-review-2 · review · independent spec review: 11 findings

raised: s1-s10 in scope (3 medium, 7 low), s11 out of scope (same as first-review-19). Prior findings first-review-1 to first-review-18 are fixed in the text; first-review-19 remains and is out of scope.
verified:
- packages/fr/src/fr/triage/render.py:657 — an Issues row is `<details class="row">` with no id
- packages/fr/src/fr/triage/render.py:228-299 — `SCRIPT`, the chips all must match; `fr-triage:view` with no scope (:230)
- packages/fr/src/fr/triage/render.py:302-349 `STAGE_FILTER_SCRIPT`, :355-384 `KIND_FILTER_SCRIPT`, :386-401 `FILTER_BAR` (four sort orders), :1587-1590 the bar inside `backlog-by-tier`
- packages/fr/src/fr/triage/render.py:441 `esc`, :448 `issue_title`, :454 `inline`, :499 `_safe_url`, :505 `Nested`, :512 `_duplicates_block`, :98 `EXCERPT`, :536 `_possible_duplicates`, :581 `_row`, :683 `_pr_row` (CI, merge, delivery and note, anchor, collected time), :713 PR rows carry `data-stage="pr-ready"`
- packages/fr/src/fr/triage/render.py:1132 wave rows carry only `data-kinds`; :833 cards only `data-stage`; :1290 `#closing-order`
- packages/fr/src/fr/triage/stage.py:18-36 — issue stages (`pr-ready` valid) and `IN_FLIGHT`; render.py:96-97 `DONE`, `UNTOUCHED`
- packages/fr/src/fr/triage/components.py:267 `TABS_SCRIPT`, :335 `FOLD_SCRIPT` (both on `hashchange` and their own click handlers), :433 `PAGE_SCRIPT`, :613 `strip_nav`, :780 `Linker`, :841 `key_link`, :868 `prose`
- packages/fr/src/fr/triage/shell.py:190 `SHELL_SCRIPT`, :233 `page_shell`, :286 the page script before the shell script (Background claim true)
- packages/fr/src/fr/triage/kanban_render.py:154-264 Batches `SCRIPT` (`save` on every toggle, scroll restored only with no hash :216), :307 `_member`, :555 `_held_item`, :754 `render_board` (no facts or Linker today), :51 imports from render
- packages/fr/src/fr/commands/triage_kanban_cmd.py:660 `write_board` holds facts and judgements (:689); :790-800 `publish` uses `strip_nav`
- packages/fr/src/fr/triage/origins.py:588 `STATE_FILTER_SCRIPT`, :819 `_issue_row`, :849 `_issue_table`; architecture.py:204 `_issue_ref`; history.py:495 Linker and :503 `wave_table`
- import direction: render.py:54 imports shell; batch.py imports neither render nor shell; a renderer-free inspector.py plus a records.py holding the helpers creates no cycle (first-review-4)
- plugins/super-fr/skills/fr-triage/SKILL.md, .opencode/skills/fr-triage/SKILL.md, .hermes/skills/fr/fr-triage/SKILL.md, docs/explainers/fr-triage.md exist; tests/scenarios/ holds triage-shell.sh (triage-interactions.sh is new)
- decision filter-list-as-offered matches the option text the operator picked (orchestrator transcript: "Issues (stage, tier, size, severity, theme, verified, CI, conflicts), Overview (issue kind, batch stage) and Origins (state, category)"); click-opens-drawer, drawer-subjects, saved-views, keys, verification and published-copy-has-no-records are honoured
- spec `## Test Plan` heading is exact; no post-merge command outside it; R1-R23 each appear in some row's origin

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T07:47:46+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · History, anchor and reload rules can only be caught by script tests and a browser

<!-- fr:journal kind=finding scope=spec id=first-review-1-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-1 -->
### first-review-1-resolved · finding [fixed] · resolves first-review-1: History entries: browser Back does not close the inspector, undoes filter changes and moves the reader's place

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-2-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-2 -->
### first-review-2-resolved · finding [fixed] · resolves first-review-2: An anchor and the state cannot share the address, so R19 conflicts with R8, R9 and R17, and the fold and tab scripts are not changed

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-3-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-3 -->
### first-review-3-resolved · finding [fixed] · resolves first-review-3: The shell's script runs after the page's script, so `frAddress` and the inspector listener do not exist yet when FILTER_SCRIPT and the Batches script need them

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-4-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-4 -->
### first-review-4-resolved · finding [fixed] · resolves first-review-4: inspector.py as drawn creates an import cycle: shell → inspector → render → shell

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-5-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-5 -->
### first-review-5-resolved · finding [fixed] · resolves first-review-5: Batches and Possible duplicates write issue links without the Linker, and render_board has no inputs for records

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-6-resolved created=2026-12-31T07:47:46+00:00 state=refuted resolves=first-review-6 -->
### first-review-6-resolved · finding [refuted] · resolves first-review-6: R15 adds tier, severity, theme and an Origins category filter beyond the operator's "today's filters"

The option the operator picked in question 3 names these filters (decision filter-list-as-offered); the second reviewer confirmed it against the session.

<!-- fr:journal kind=finding scope=spec id=first-review-7-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-7 -->
### first-review-7-resolved · finding [fixed] · resolves first-review-7: Which item carries which filter value is unstated, so the "no value does not match" rule would hide whole sections

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-8-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-8 -->
### first-review-8-resolved · finding [fixed] · resolves first-review-8: R21 leaves out browser storage as untrusted input; saved views and remembered filters need the address's rules

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-9-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-9 -->
### first-review-9-resolved · finding [fixed] · resolves first-review-9: The manifest name `filter-bar` does not exist

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-10-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-10 -->
### first-review-10-resolved · finding [fixed] · resolves first-review-10: The placement of the Overview bar and the "link target" reason for `#closing-order` disagree with the code

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-11-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-11 -->
### first-review-11-resolved · finding [fixed] · resolves first-review-11: The size claim is wrong for Origins and Architecture, and too low for records

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-12-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-12 -->
### first-review-12-resolved · finding [fixed] · resolves first-review-12: The example and the shape use `pr-open` as an issue stage

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-13-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-13 -->
### first-review-13-resolved · finding [fixed] · resolves first-review-13: The Linker's "keys that can be inspected" and how page_shell learns the marked keys are undefined

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-14-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-14 -->
### first-review-14-resolved · finding [fixed] · resolves first-review-14: What a pull request record shows is undefined, and features are an input the requirements never show

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-15-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-15 -->
### first-review-15-resolved · finding [fixed] · resolves first-review-15: Acceptance rows: R13's phone layout sits under a row not linked to R13, and some claims have no interaction

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-16-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-16 -->
### first-review-16-resolved · finding [fixed] · resolves first-review-16: The spec cites D5 for keeping private observations out, but that rule is in the epic's Brief

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-17-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-17 -->
### first-review-17-resolved · finding [fixed] · resolves first-review-17: On Batches, the cards opened to show an inspected issue would be remembered, despite "for that visit"

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-18-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=first-review-18 -->
### first-review-18-resolved · finding [fixed] · resolves first-review-18: The Design and its shape leave out the docs, the new scenario and the changes to the fold and tab scripts

Spec corrected; the second reviewer read it as fixed.

<!-- fr:journal kind=finding scope=spec id=first-review-19-resolved created=2026-12-31T07:47:46+00:00 state=open resolves=first-review-19 out_of_scope=true -->
### first-review-19-resolved · finding [out-of-scope] · resolves first-review-19: The judgement key drops the owner, so `#inspect=<key>` collides for repos with the same name under different owners

The key grammar <repo-name>#<n> predates this change and every page and file of the scope uses it.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Esc and the close control do not close the inspector after the reader follows an anchor link while it is open

Spec corrected. Closing goes back only from the entry the open pushed, else replaces it.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Parked and Closed but in progress write issue links by hand, and neither the Background list nor the design covers them

Spec corrected. Parked and Closed but in progress are listed and go through the Linker.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R5's link to the issue on Issues lands on the "not held" message for every issue Issues has no row or template for

Spec corrected. Issues embeds a record for every issue of the facts with no row; the link shows only for those.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: On Issues, page_shell's scan of the body cannot tell a record's own marked links from page links

Spec corrected. Issues passes its keys itself; the scan runs on bodies that hold no record.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Removing `#closing-order` also removes Overview's per-kind counts of open issues, and nothing replaces them

Spec corrected. The counts become a line of text in Active waves.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The Issues bar stays inside the `backlog-by-tier` fold, so closing that fold hides the bar while its filters still act on PRs and Awaiting live

Spec corrected. The bar stands outside every fold on every page.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The address cannot say "no filters", so after Clear a copied address shows the other machine's remembered list

Spec corrected. The address writes filter=none.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: A reload re-announces the anchor and scrolls to it, which breaks R9's "a reload keeps the scroll position"

Spec corrected. A reload announces no anchor and Batches restores its scroll.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: On History the inspected issue's item sits in a wave-detail row that is not a `details`, and the design names no way to open it

Spec corrected. The reveal opens a History wave row through its button.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-31T07:47:46+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: No row or named test covers R19's inspected-but-filtered issue or R9's card that is not remembered

Spec corrected. Rows and node cases added.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-31T07:47:46+00:00 state=open resolves=s11 out_of_scope=true -->
### s11-resolved · finding [out-of-scope] · resolves s11: The inspect key still drops the owner, so the spec's "never mix" claim fails for repos with the same name under different owners (same as first-review-19)

The key grammar <repo-name>#<n> predates this change and every page and file of the scope uses it.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-31T07:48:22+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-filter-bar: none
  triage-inspect-content: none
  triage-inspect-docs: none
  triage-inspect-issue: none
  triage-inspect-keys: none
  triage-inspect-link: none
  triage-inspect-phone: none
  triage-interactions-offline: none
  triage-saved-views: none
row_kinds:
  triage-filter-bar: candidate
  triage-inspect-content: candidate
  triage-inspect-docs: none
  triage-inspect-issue: candidate
  triage-inspect-keys: candidate
  triage-inspect-link: candidate
  triage-inspect-phone: candidate
  triage-interactions-offline: candidate
  triage-saved-views: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-triage-interactions--triage-interactions-p2 created=2026-12-31T07:55:10+00:00 -->
### phase-split-2026-12-batch-triage-interactions--triage-interactions-p2 · decision · review-size: the inspector with the address code and the filter bar with saved views are each a large script with browser evidence of their own

<!-- fr:journal kind=finding scope=spec id=first-review-19-reopen-1 created=2026-12-31T21:53:54+00:00 state=open resolves=first-review-19 -->
### first-review-19-reopen-1 · finding [open] · resolves first-review-19: The judgement key drops the owner, so `#inspect=<key>` collides for repos with the same name under different owners

Reopened: carried to the leftovers phase 3, which fixes it.

<!-- fr:journal kind=finding scope=spec id=first-review-19-resolved-2 created=2026-12-31T22:51:55+00:00 state=refuted resolves=first-review-19 -->
### first-review-19-resolved-2 · finding [refuted] · resolves first-review-19: The judgement key drops the owner, so `#inspect=<key>` collides for repos with the same name under different owners

No scope can hold two repos of one name: `_group_scope` (triage_cmd.py) refuses it with exit 2 for every --repo command, and every page reads facts through `matches(scope)`, so alice/fr#5 and bob/fr#5 never reach one page. A page's Linker holds only its scope's items, so a reference to another owner's same-named repo gets no link and no marker. Pinned by test_a_scope_of_two_owners_repos_sharing_a_name_never_reaches_a_page (overview, batches, origins, architecture, history, batch drive refuse it with its facts planted on disk; a mutation dropping the refusal writes the pages) and test_a_reference_to_another_owners_repo_of_the_same_name_is_never_marked, in tests/unit/test_triage_records.py (c9c4a84e77).

<!-- fr:journal kind=finding scope=spec id=s11-resolved-2 created=2026-12-31T23:10:40+00:00 state=refuted resolves=s11 -->
### s11-resolved-2 · finding [refuted] · resolves s11: The inspect key still drops the owner, so the spec's "never mix" claim fails for repos with the same name under different owners (same as first-review-19)

The same claim as first-review-19: a scope with two repos of one name is refused before any page is written; test_triage_records.py pins it (c9c4a84e77).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-01T17:29:57+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
