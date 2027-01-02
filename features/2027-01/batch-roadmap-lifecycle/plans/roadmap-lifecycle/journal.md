<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-lifecycle--roadmap-lifecycle

<!-- fr:journal kind=decision scope=plan id=workstreams-without-judgements created=2027-01-02T10:39:05+00:00 phase=1 -->
### workstreams-without-judgements · decision · workstreams(found, facts, charts) takes no judgements, and reads closed members through Initiative.merged (phase 1)

The spec sketches `workstreams(found, facts, judgements, charts)`. Parking and the batches are
already on the initiatives (`Member.parked`, `Initiative.merged`), so a judgements argument
would be unused. `initiatives` computes `merged_work` once per closed member (memoised per
issue, batches indexed by key) and stores it on `Initiative.merged`; `workstreams` reads it,
so completion (R8) and the stages read one answer and merged work is read once.

<!-- fr:journal kind=decision scope=plan id=render-roadmap-takes-lifecycles created=2027-01-02T10:39:05+00:00 phase=1 -->
### render-roadmap-takes-lifecycles · decision · render_roadmap takes lifecycles as a required keyword; write_overview builds them once (phase 1)

Every caller passes `lifecycles=workstreams(found, facts, charts)`; the page never builds them
itself, so there is one build per write. Lifecycle rows are `div.lc-row`, not `article`, so the
card count and the readers that take every `<article>` as a card stay right.

<!-- fr:journal kind=decision scope=plan id=tab-set-helper created=2027-01-02T10:39:05+00:00 phase=1 -->
### tab-set-helper · decision · components.tab_set is the one generated tab set; its panels are sections on lines of their own (phase 1)

Roadmap's two views are `tab_set("Roadmap views", [priority, lifecycle])` over the existing
TABS_SCRIPT. The panel label is an h2 (`.panel-label`, the shared rule widened from
h3.panel-label). Each panel and its body start a line, so line-oriented readers (the
triage-roadmap scenario's `section`) still find a fold at a line start; `section` now also
stops at `</section>`.

<!-- fr:journal kind=discovery scope=plan id=state-copy-pushes created=2027-01-02T10:39:05+00:00 phase=1 -->
### state-copy-pushes · discovery · A copy of a scope's state directory that keeps .git and .state-ref still pushes the state branch (phase 1)

Rendering Roadmap with `fr triage overview --dir <copy>` over a copy of
~/.cache/fr/triage/derio-net--super-fr that kept its `.git` and `.state-ref` pushed
refs/heads/fr-triage/s-f7ea4061 on the forge (edc7a2fd0 -> f326f7b97, one commit replacing the
latest snapshot); a second run's push was refused by its lease. Reported to the orchestrator
at once, who is handling the ref; nothing else was pushed. From then on: copy only the input
files (facts.json, judgements.yaml) into a fresh directory with no repository of its own
(`git -C <copy> remote -v` finds none), render with pushes made impossible
(GIT_CONFIG_COUNT/url.file:///nonexistent/.pushInsteadOf for https://github.com/), and render the
live page through the library (`read_charts`, `initiatives`, `workstreams`, `render_roadmap`)
rather than the command. The old copies were deleted.

<!-- fr:journal kind=discovery scope=plan id=live-measurements created=2027-01-02T10:39:05+00:00 phase=1 -->
### live-measurements · discovery · Live scope: 75 initiatives; page 1,016,531 -> 1,345,689 bytes; build and render ~1.2 s before and after (phase 1)

Rendered from a scratch copy of the live scope's facts and judgements (944 issues), the
charts read from this clone at its fetched tip, twice each with the base (376e3f6b83, via git
archive) and this branch: roadmap.html 1,016,531 -> 1,345,689 bytes (+32%, the Lifecycle view
and each card's workstreams); building the initiatives and rendering 1.20-1.23 s before,
1.02-1.26 s after; the chart read 0.36-0.58 s either way. Counted a second way, the page (DOM in
Chrome) and the model agree: 75 cards and 75 Lifecycle rows; open initiatives by main stage
exploring 3, planned 37, building 1, in review 1, closed 1, and 32 completed; workstreams by
stage merged 200, planned 91, building 4, in review 1, verified 8, closed 19. Of the 227 closed
members, 104 have no linked merged pull request; 85 of those are found through their batch's
pull request, so 19 read Closed.

<!-- fr:journal kind=discovery scope=plan id=planted-verified-defect created=2027-01-02T10:39:05+00:00 phase=1 -->
### planted-verified-defect · discovery · Both scenarios fail on a planted closed-as-Verified defect and pass without it (phase 1)

With `_closed` returning Verified for an issue with no merged pull request, roadmap-lifecycle
failed ("closed work with no merged pull request reads Closed", widgets#12) and triage-roadmap
failed (widgets#21 of the shipped chart); restored, both pass (2 passed).

<!-- fr:journal kind=discovery scope=plan id=browser-walk created=2027-01-02T10:39:05+00:00 phase=1 -->
### browser-walk · discovery · The browser walk found two style gaps, fixed; every other check held (phase 1)

Chrome 159 (playwright, the installed Chrome) over the fixture page of roadmap-lifecycle.sh, an
all-completed page and the live copy, at 1440px and 390px, light and dark, mouse, keyboard
alone and scripts off. The Lifecycle expand control had the browser's default button look,
and a card's workstream lists were indented by `.init ul` while a row's were not; both now
take the pages' shared styles (commit 9cadc03ff6). No test pins a style, so neither has one.
Held: Priority by default, the switch, `#lifecycle`, one and all expanded (nothing stored),
a row's card link switches to Priority and shows the card, the counts the same after a switch
and an expansion, nothing scrolls sideways at 390px (fixture and live), scripts off shows both
views with no expand control and each list opening on its own, the empty view says so, the
keyboard selects Lifecycle with the arrow keys and expands all with Enter.

<!-- fr:journal kind=discovery scope=plan id=unread-list-no-workstream created=2027-01-02T10:39:05+00:00 phase=1 -->
### unread-list-no-workstream · discovery · A workstream list not read in full read "no workstream"; it now says the list was not read (phase 1)

Found while capturing triage-roadmap-completed-unknown: a chart that cannot be parsed (and an
epic whose child list was not read, with nothing listed) showed "no workstream" beside
"sub-features not collected": unread read as none. `roadmap_sections.breakdown` now says "its
list was not read in full" whenever the list is incomplete, whatever decided the main stage,
and "no workstream" only for a list read in full and empty. Test:
test_triage_roadmap_sections.py::test_a_list_not_read_in_full_is_never_no_workstream (red
first, then green); commit 3e88d3f5ef. Both scenarios still pass.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2027-01-02T10:39:05+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

pr_gate_labels was a straight extraction and merged_work one function reading it; the only duplication, the tripwire entry naming dependency_labels, moved with the read

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2027-01-02T10:39:05+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the task adds a scenario, a browser walk and docs; its two code fixes (the expand control and workstream lists taking the pages' shared button and list styles) were themselves the removal of a second style

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A repo name with capitals never finds its charts, so its sub-features with no issue read Unknown with a false cause (phase 1)

Raised by Phase1Review.

**p1-r1 · high · `lifecycle.py:301` · a repo whose name has capitals never has its charts found**
- **Wrong:** `_unissued` does `charts.get(ini.chart[0])`. `ini.chart[0]` is lowercased by `EpicRelationships`, but `read_charts` keys by the repo's own spelling.
- **Reproduced:** with `Team/Product`, an undelivered sub-feature and one delivered by an archived spec both read Unknown, "its chart was not read". With `team/product` they read Exploring and Closed.
- **Why it matters:** the page states a false cause, and Exploring disappears for every such scope.
- **Fix:** look up through a lowercased map, as `EpicRelationships` does, and add a mixed-case test.
- **In scope:** new lookup in this change.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A parent epic is Completed while its nested epic still owes a post-merge gate or is Unknown (phase 1)

Raised by Phase1Review.

**p1-r2 · high · `roadmap.py:409-414`, `:322` · a parent epic is Completed while its nested epic still owes a gate**
- **Wrong:** `owed` reads only the direct members' own merged work.
- **Reproduced:** closed Outer → closed Inner → closed issue whose PR holds `gate:tester`. Inner is `open`. Outer is `completed`, with main stage Merged (under way), under "Nothing of these is open or unknown" (`x-nested-completed.png`). If Inner's child list was not read, Outer is Completed with main stage Unknown.
- **Why it matters:** it breaks R8 and contradicts itself on one card.
- **Fix:** carry owed gates up through nested cards, loop-safe, before `_progress`. Name the gate and the nested work in `not_completed`. Decide the unread-nested case the same way.
- **In scope:** R8 and R6 meet here for the first time.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A merged PR in a repo outside the scope has unread labels yet reads as nothing asked, or Verified beside a pass (phase 1)

Raised by Phase1Review.

**p1-r3 · medium · `lifecycle.py:76-82` · a merged PR in a repo outside the scope reads "no post-merge check was asked for"**
- **Wrong:** with `labels=None`, `pr_gate_labels` returns `[]` because no unread marker exists for a repo that was never listed.
- **Reproduced:** a linked PR in `team/elsewhere` gives `unasked`. Beside a PR with a counted pass, the issue reads **Verified**.
- **Why it matters:** unread is read as none, which R2 forbids.
- **Fix:** in `_labels`, return `None` when the PR's own labels are unread and its repo is not in `facts.collected` (ignoring case).
- **In scope:** batch PRs are always in a scope repo; this change is the first to pass linked PRs in.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A closed issue missing from the facts reads as having no merged pull request though its PRs were never collected (phase 1)

Raised by Phase1Review.

**p1-r4 · medium · `roadmap.py:175-184` · a closed issue missing from the facts is treated as having no pull request**
- **Wrong:** `merged` invents an `Issue` with no PRs, so the page says "closed, and no merged pull request of it is on record".
- **Seen live:** super-fr#1949, #1950, #1951 and #2000. The open counterpart correctly says "its pull requests and labels were not collected".
- **Also:** with a batch pass, such an issue reads Verified although its linked PRs were never read.
- **Fix:** mark the linked PRs as not collected. Without a held gate, give Merged/not recorded if a batch PR merged, else Closed or Unknown with a note that says its PRs were not collected.
- **In scope:** the stand-in issue is new here.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · merged_work rescans all issues and PRs for each closed member, making initiatives quadratic (0.004 s to about 0.15 s live) (phase 1)

Raised by Phase1Review.

**p1-r5 · medium · `lifecycle.py:98-106`, `roadmap.py:409` · building the initiatives is now quadratic**
- **Wrong:** each closed member calls `batch_pr`, which rescans every issue and rebuilds the whole PR pool. `pr_gate_labels` also copies and scans the gated and passed lists per PR.
- **Measured, live copy:** `initiatives` takes 0.13–0.22 s, against 0.004 s with `merged_work` stubbed out.
- **Measured, synthetic:** 200/400/800/1600 closed issues, one batch each, take 0.03/0.15/0.60/2.2 s.
- **Fix:** build once per `_Builder` an index of PRs by (repo, head branch), a cache of batch → PR, and a dict of gate-listed PRs by (repo, number).
- **In scope:** the calls are new. The journal's "~1.2 s before and after" hides it behind render time.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Nested-epic loop detection is quadratic and build recurses, raising RecursionError on a deep chain (phase 1)

Raised by Phase1Review.

**p1-r6 · low · `lifecycle.py:320-334`, `:359` · loop detection is quadratic and `build` recurses**
- **Measured:** a chain of 100/200/400 nested epics takes 0.8/2.6/9.5 ms, and 800 raises `RecursionError`, which would stop the page being written. Realistic depth is far smaller.
- **Fix:** use the iterative Tarjan that already exists (`fr.epic.links._components`) plus self-edges, and build in its order.
- **In scope:** new algorithm, worse than the one the repo has.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · An open issue whose merged PR holds a known gate says only that its issue is open and never names the gate (phase 1)

Raised by Phase1Review.

**p1-r7 · medium · `lifecycle.py:279-280` · an open issue hides a gate its merged PR is known to hold**
- **Reproduced:** open issue, linked merged PR with `gate:tester`. The note says only "its issue is still open", and the gate appears nowhere on the card.
- **Why it matters:** R2 and R8 ask for the named gate.
- **Fix:** run `merged_work` for open issues at `merged` and name the held gates beside "its issue is still open".
- **In scope:** new note, incomplete.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · A gate held by the epic's own merged PR does not keep the epic out of Completed (phase 1)

Raised by Phase1Review.

**p1-r8 · low · `roadmap.py:409-414` · a gate held by the epic's own issue is ignored**
- **Reproduced:** closed epic whose own merged PR holds `gate:tester`, all children closed: `completed`, and the gate is not mentioned.
- **Fix:** include `draft.issue` in the owed check and name it in `not_completed`.
- **In scope:** R8 speaks of the initiative's merged work, not only its children's.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The parked mark on a nested epic ignores its card's parking and shows for a tracking-only judgement (phase 1)

Raised by Phase1Review.

**p1-r9 · low · `lifecycle.py:360-363` · the parked mark on a nested epic follows the wrong rule**
- **Reproduced:** Inner parked by its ranking shows no mark in Outer. Inner whose issue is judged parked for tracking only is marked parked there, though its own card says that never parks it.
- **Fix:** for a nested card use `by_anchor[card].parking is not None`.
- **In scope:** R7 on new markup.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · The Not completed line drops the repo of a pull request from another repo (phase 1)

Raised by Phase1Review.

**p1-r10 · low · `roadmap_render.py:311` · the "Not completed" line drops the PR's repo**
- **Reproduced:** a PR at `team/other#77` shows as `(#77)` there, while the workstream note says `team/other#77`.
- **Fix:** reuse `lifecycle._ref`.
- **In scope:** new line.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · The expand control's label goes stale, so Expand all can collapse and Collapse all can expand (phase 1)

Raised by Phase1Review.

**p1-r11 · medium · `roadmap_sections.py:45-57` · the expand control's label goes stale and the click does the opposite**
- **Reproduced:** open every list by hand, or reload with them remembered. The button says "Expand all workstreams" and the click **collapses** them. Collapse one after expanding all, and "Collapse all" expands.
- **Also:** with every initiative completed, the click changes only the label, because the rows sit in a closed section.
- **Fix:** derive the label from the lists' state at load and on `toggle`. Act on what the label says, and open the Completed section or leave its lists out.
- **In scope:** new control. The node test covers only the all-closed start.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · Opening #lifecycle scrolls the view switch under the sticky filter bar at both widths (phase 1)

Raised by Phase1Review.

**p1-r12 · medium · `components.py` `tab_set` / `FOLD_SCRIPT` anchor scroll · `#lifecycle` opens with the view switch hidden**
- **Measured at 1440px:** tab row at 37–72px, under the sticky filter bar at 44–91px. At 390px: 57–93px under 44–114px. The reader sees neither which view is open nor how to change it.
- **Fix:** when the anchor is a tab panel, scroll to its tab set.
- **In scope:** this is the address R5 introduces.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · Back from a card reached through Lifecycle leaves Priority shown under the #lifecycle address (phase 1)

Raised by Phase1Review.

**p1-r13 · low · `inspector.py:195-207` with `tab_set` · Back does not return to Lifecycle**
- **Reproduced:** from `#lifecycle`, follow a row's "card" link and press Back. The address says `#lifecycle` and Priority stays on screen.
- **Cause:** "history moves nothing" was decided for the inspector, before an address named a view.
- **Fix:** on a history step between a panel and an anchor in another panel, select the panel that entry showed.
- **In scope:** the view address and the row link are new.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · Every Lifecycle row link is named only "card", and card heads show two unlabelled counts side by side (phase 1)

Raised by Phase1Review.

**p1-r14 · low · `roadmap_render.py:250`, `:266` · unclear link names and count pairs**
- **Wrong:** every Lifecycle row's link is just "card", so a screen reader's link list is 15 (live: 75) identical names. Card heads show two unlabelled counts side by side, such as "1 closed  1 closed".
- **Fix:** name the initiative in the link (visible text or `aria-label`), and prefix the breakdown, for example "workstreams: 1 closed".
- **In scope:** new markup.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · Tests miss the inputs behind these defects, and the executor's walk has no shot for the two counts-same interactions (phase 1)

Raised by Phase1Review.

**p1-r15 · low · tests and evidence · the gaps that let the above through**
- No test has a mixed-case repo, a PR outside the scope, a closed member missing from the facts, a nested epic that owes a gate, or the expand control from a mixed start.
- `/tmp/p1lc/walk.py` checks `counts-same-after-expand` and `counts-same-after-switch` but saves no shot under either name.
- **Fix:** add one test for each fixed defect, and the two shots.
- **In scope:** the declared rows name both interactions.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · Closing the inspector switches the reader to the view the address names, undoing a tab change made since (phase 1)

Raised by Phase1FixCheck.

**p1-r16 · medium (P2) · confidence 0.97 · `packages/fr/src/fr/triage/inspector.py:209`, `components.py:341` · closing the inspector switches the view**
- **Wrong:** closing the inspector is a `history.back()`. That step now always emits `fr:view` for the entry's anchor. Clicking a tab does not change the address, so the anchor can name a view the reader has already left.
- **Reproduced at 1440px and 390px, with Esc and with the button:**
  - Open `#lifecycle`, click Priority, open an issue, close it: the page jumps to Lifecycle.
  - Open `#initiative-gate-held`, click Lifecycle, open an issue, close it: the page jumps to Priority.
  - The old code stayed put in both cases.
- **Also:** in the keyboard run of the first case, focus fell to `<body>`, because the link it should return to was hidden.
- **Fix:** store the shown panel's id in the history entry whenever a tab is selected. On a history step, show that panel, and use the anchor only when none is stored. This would also fix Back after opening Lifecycle by its tab, which still lands on Priority as before. Add a test that changes tab before opening the inspector.
- **In scope:** the `fr:view` step is new in this fix.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · A gate the epic's own merged work holds is named nowhere on the card while a child is open or the epic itself is open (phase 1)

Raised by Phase1FixCheck.

**p1-r17 · low (P3) · confidence 0.8 · `roadmap.py:467-468`, `roadmap_render.py:298` · the epic's own owed gate is sometimes named nowhere**
- **Reproduced:** a closed epic whose merged pull request holds `gate:tester`, with one child still open. `owed` has the gate, but `not_completed` returns early, and the epic's own issue is no workstream, so the card never shows it. An open epic in the same position never reads its own merged work at all.
- **Why it matters:** R8 says the card names the gate and the work. Completion itself is correct.
- **Fix:** show the epic's own held gate whether or not a child is open, and read its merged work when the epic is open too.
- **In scope:** this change introduced the epic's own gate reading.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · With a filter on, the expand control counts hidden lists, so it says Expand all and does nothing visible when every shown list is open (phase 1)

Raised by Phase1FixCheck.

**p1-r18 · low (P3) · confidence 0.85 · `roadmap_sections.py:54` · under a filter the expand control counts hidden lists**
- **Reproduced:** at `#lifecycle&stage=building`, open all five visible lists by hand. The label still says "Expand all workstreams", and a click changes nothing visible except the label.
- **Fix:** leave out lists whose row is hidden in `lists()`, and refresh the label on `fr:filtered`.
- **In scope:** `lists()` and the label rule are new here.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · Closing the inspector switches an outer tab set when a hidden panel of it holds a nested tab set, because the inner panel is recorded as shown (phase 1)

Raised by Phase1FixCheck2.

**New: p1-r19 · low (P3) · confidence 0.8 · `components.py:286-292`, `inspector.py:220-222` · in scope.**
- **Wrong:** closing the inspector switches an outer tab set when another set is nested in one of its hidden panels. `note()` records every panel without `hidden`, including an inner panel inside a hidden outer one. On a history step, `show` then selects the outer panel that contains that inner one.
- **Reproduced at both widths** with a nested set injected into Overview: the outer set showed `out-a`, I opened and closed an issue, and it showed `out-b`. The previous round's script kept `out-a`.
- **Reach:** no generated page nests tab sets today. Only an operator's authored fragment could, and the script's own comment says nesting is supported.
- **Fix:** on a history step, have each tab set select only its own panel whose id is stored, not one that merely contains a stored id. Keep the "contains" rule for anchors.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · With an issue open, Back or Forward across a card link no longer restores the view the entry was left in, because any step to or from the entry that opened the inspector keeps the view on screen (phase 1)

Raised by Phase1FixCheck3.

**New: p1-r20 · medium (P2) · confidence 0.95 · `packages/fr/src/fr/triage/inspector.py:219` · in scope.**
- **Wrong:** any step to or from an entry marked `opened` keeps the view on screen, even when the issue is open on both sides and nothing opens or closes.
- **Reproduced at 1440px, Back also on the live copy:**
  - **Back:** in Lifecycle, open an issue, click a "card" link (Priority shows), press Back. It stays on Priority. Closing the issue then also leaves the reader on Priority, because the wrong view was written into the older entries.
  - **Forward:** from there, click Lifecycle and press Forward to the card's entry. It stays on Lifecycle, although the address names the card.
- **Regression:** `fb0052e907` showed the right view in both directions. It also contradicts the new sentence in `fr-triage.md` that any other step shows the view the entry was left in.
- **Fix:** the same change as for p1-r16. Add tests for a card link followed while an issue is open (Back, Forward, then close) and for the same issue opened again on the card.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2027-01-02T13:44:43+00:00 phase=1 state=open review_scope=in -->
### p1-r21 · finding [open] (reviewer: in scope) · After Back or Forward restores a view, a reload or a return from another page shows the previous view again, because the entry's stored sections are written before the view is switched (phase 1)

Raised by Phase1FixCheck4.

**p1-r21 · low (P3) · confidence 0.95 · `packages/fr/src/fr/triage/inspector.py:237-240` · in scope**
- **Wrong:** a history step that restores a view leaves the entry's stored sections describing the previous view. A reload, or a return from another page, then shows that previous view.
- **Reproduced without an issue open at 1440px and 390px, and with one open at 1440px:**
  1. Go from Overview to Roadmap, click Lifecycle, then follow a card link (Priority shows).
  2. Press Back. Lifecycle shows, correctly.
  3. Reload, or go Back to Overview and then Forward again. Priority shows. The mirrored case, Forward to the card and then reload, shows Lifecycle.
- **Limit:** a click or scroll after the step corrects the entry, so it only happens when the reader does neither.
- **Cause:** `put(state, false)` stores the sections (`s`) before `fr:view` switches the panels. The switch then updates only `v`, and a load restores from `s`.
- **Scope:** the `fr:view` restore belongs to this branch. Without an issue open, the fault was already there at `1eb8609f20`. This fix makes it reachable with one open.
- **Fix:** call `remember()` at the end of `arrive()`, after the view or anchor is announced, in both branches. In a patched scratch page, every case above kept the right view. Add a test that steps Back across a card link, then reloads.

The checkout is clean and still at `b4b505d1a1`.

<!-- fr:journal kind=discovery scope=plan id=phase-1-round-four-answered-by-delegate created=2027-01-02T13:44:43+00:00 phase=1 -->
### phase-1-round-four-answered-by-delegate · discovery · The fourth fix check was allowed by the wave 40 orchestrator under the operator's delegation, not typed by the operator (phase 1)

The answer `One more round` to request review-rounds-feat-batch-roadmap-lifecycle-b11f64360eac was submitted by the wave 40 orchestrator session, which said so afterwards. The operator delegated these decisions to it on 2026-12-30 (`if session reviewers ask for a 3rd review, you decide based on the context and answer them so they can continue`); the delegation was read in that session's transcript. Its reason: p1-r20 was a regression of the last fix and the simpler rule had passed its trial. fr's own transition records the answer as the operator's.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2027-01-02T13:44:43+00:00 phase=1 -->
### review-phase-1 · review · Phase 1 review: 21 findings, 20 fixed and checked, p1-r21 left as a known defect (phase 1)

Phase1Review reviewed 376e3f6b83..3e88d3f5ef against the spec and plan and drove the page in Chrome at 1440px and 390px; it raised p1-r1 to p1-r15. Four fresh checkers followed: Phase1FixCheck confirmed p1-r1 to p1-r15 and raised p1-r16 to p1-r18; Phase1FixCheck2 confirmed p1-r17 and p1-r18 and raised p1-r19; Phase1FixCheck3 confirmed p1-r19 and raised p1-r20; Phase1FixCheck4 confirmed p1-r16 and p1-r20 at b4b505d1a1 and raised p1-r21 (low), which is open.

Decisions taken on the findings: a parent epic is completed only when every epic nested in it is, and an unknown one makes it unknown (p1-r2); a closed issue the facts do not hold reads Closed and says its pull requests were not collected (p1-r4).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A repo name with capitals never finds its charts, so its sub-features with no issue read Unknown with a false cause (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A parent epic is Completed while its nested epic still owes a post-merge gate or is Unknown (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A merged PR in a repo outside the scope has unread labels yet reads as nothing asked, or Verified beside a pass (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A closed issue missing from the facts reads as having no merged pull request though its PRs were never collected (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: merged_work rescans all issues and PRs for each closed member, making initiatives quadratic (0.004 s to about 0.15 s live) (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Nested-epic loop detection is quadratic and build recurses, raising RecursionError on a deep chain (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: An open issue whose merged PR holds a known gate says only that its issue is open and never names the gate (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: A gate held by the epic's own merged PR does not keep the epic out of Completed (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The parked mark on a nested epic ignores its card's parking and shows for a tracking-only judgement (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: The Not completed line drops the repo of a pull request from another repo (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: The expand control's label goes stale, so Expand all can collapse and Collapse all can expand (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: Opening #lifecycle scrolls the view switch under the sticky filter bar at both widths (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: Back from a card reached through Lifecycle leaves Priority shown under the #lifecycle address (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: Every Lifecycle row link is named only "card", and card heads show two unlabelled counts side by side (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: Tests miss the inputs behind these defects, and the executor's walk has no shot for the two counts-same interactions (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: Closing the inspector switches the reader to the view the address names, undoing a tab change made since (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck4.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: A gate the epic's own merged work holds is named nowhere on the card while a child is open or the epic itself is open (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck2.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: With a filter on, the expand control counts hidden lists, so it says Expand all and does nothing visible when every shown list is open (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck2.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: Closing the inspector switches an outer tab set when a hidden panel of it holds a nested tab set, because the inner panel is recorded as shown (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck3.

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2027-01-02T13:44:43+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: With an issue open, Back or Forward across a card link no longer restores the view the entry was left in, because any step to or from the entry that opened the inspector keeps the view on screen (phase 1)

Fixed on the branch with a test that failed first; confirmed by Phase1FixCheck4.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-roadmap-lifecycle-b11f64360eac created=2027-01-02T13:44:47+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-roadmap-lifecycle-b11f64360eac · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r21

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2027-01-02T13:44:47+00:00 phase=1 state=open resolves=p1-r21 out_of_scope=true answered_by=operator -->
### p1-r21-resolved · finding [out-of-scope] · resolves p1-r21: After Back or Forward restores a view, a reload or a return from another page shows the previous view again, because the entry's stored sections are written before the view is switched (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-roadmap-lifecycle-b11f64360eac.

<!-- fr:journal kind=decision scope=plan id=dependencies-takes-lifecycles created=2027-01-02T16:16:18+00:00 phase=2 -->
### dependencies-takes-lifecycles · decision · dependencies(found, facts, charts, lifecycles) takes the lifecycles; write_overview builds both once (phase 2)

The spec sketches `dependencies(found, facts, charts)`. Each end of a link shows its
workstream's stage (R9), and `lifecycle.workstreams` already decides it, so the links take
the lifecycles rather than compute them a second time. `write_overview` builds the
lifecycles once and hands them to `dependencies` and to `render_roadmap`, whose new
required keyword `links` follows phase 1's `lifecycles`. Phase 3 reads `Links.deps`,
`Links.graph` (`walk` takes any set of starting keys), `Links.ends` and `Links.own`; each
`Dep.id` is the address of its row on the dependent's card.

<!-- fr:journal kind=decision scope=plan id=one-view-of-every-link created=2027-01-02T16:16:18+00:00 phase=2 -->
### one-view-of-every-link · decision · Roadmap reads one view of every link per repo, closed charts included, and places each by fr.epic.links.group (phase 2)

Calling `view(charts, slug, ...)` for each chart walks every link for every chart, which
grows with charts times links. `view` now takes `closed=True` with no slug, giving every
link of a live or closed chart once, and `group(link, slug, overview)`, taken out of
`_groups` (which now calls it), places a link in the groups of its chart, so the grouping
rule stays in `fr.epic.links`. `Shown` carries its cause (`_state`'s). `delivery(sub,
specs, issues, unread_specs)`, taken out of `_prerequisite`, judges an index target that
has an issue and the lifecycle's sub-feature with no issue, so neither words the rule again.
`SUGGESTION` is the one state and cause of a suggestion.

<!-- fr:journal kind=decision scope=plan id=facts-issue-states created=2027-01-02T16:16:18+00:00 phase=2 -->
### facts-issue-states · decision · EpicRelationships.states is the one reading of an issue's state in the facts; FactStates is its IssueStates port (phase 2)

The reading `batch_warnings` held (each issue's state, then the native lists of a collected
repo over it, open winning between lists, and apart the issues only seen as unknown) is now
the cached `EpicRelationships.states`, which `batch_warnings` reads; its tests pass
unchanged. `FactStates(rel, repo)` answers `fr.epic.ready.IssueStates` for what a chart or an
index of *repo* names (`#<n>` in that repo), `None` for an issue the facts hold no known
state of. One `ReadOnce` of it per repo serves every link of that repo.

<!-- fr:journal kind=decision scope=plan id=link-ends-and-owners created=2027-01-02T16:16:18+00:00 phase=2 -->
### link-ends-and-owners · decision · An end is keyed as its workstream, and belongs to its chart's initiative, else the epic whose index lists it, else a group (phase 2)

A workstream's key is its issue, else `<repo>:<chart>#S<n>`; a row from a whole chart is keyed
by the chart, and a target the page cannot place by its link. An index's target with no
issue is keyed by the target epic's index slug when the facts hold it, so it meets the
workstream of that epic's card. The owner of an end is the initiative of its chart, else of
the epic whose index names it, else the first group that holds its issue; every card the end
is a workstream of lists the link, the dependent's first card holding the link's address and
each other one an id of its own. A row whose From is no child holds every child of its chart
in the walk, as `fr.epic.links.held` says.

<!-- fr:journal kind=discovery scope=plan id=phase-2-live-measurements created=2027-01-02T16:16:18+00:00 phase=2 -->
### phase-2-live-measurements · discovery · Live copy: 35 links, the 28 of fr epic links --json and 7 of a closed chart; page 1,611,691 -> 1,655,815 bytes, render 0.92 s either way (phase 2)

Rendered through the library from a scratch copy of the live scope's facts.json and
judgements.yaml (no repository of its own, pushes made impossible), the charts read from this
clone at its fetched tip, twice with the base (77b5d4cad9, via git archive) and twice with this
branch: roadmap.html 1,611,691 -> 1,655,815 bytes (+2.7%); render 0.92 s before and after;
building the initiatives, lifecycles and links 0.018-0.023 s; the chart read 0.34-0.41 s;
95 initiatives. The walks took 40 steps for the whole page. Roadmap reads 35 links, all from
charts and all Needs within a chart: the 28 `fr epic links --json --offline` prints for the
7 live charts, the same ids, and 7 more of the closed chart metadata-off-product-branch (that
command shows live charts only). States on the page: satisfied 15, blocking 14, unknown 6.
No live chart has a relationship row to another chart yet, and no card reads an index.

<!-- fr:journal kind=discovery scope=plan id=planted-unreadable-target-satisfied created=2027-01-02T16:16:18+00:00 phase=2 -->
### planted-unreadable-target-satisfied · discovery · The dependency scenario fails on a planted unreadable-target-as-satisfied defect and passes without it (phase 2)

With `_prerequisite` answering satisfied for a target in a chart that cannot be read,
roadmap-dependencies.sh failed ("a target in a chart that cannot be read is unknown, never
satisfied"); restored, it passed. Through tests/integration/test_scenarios.py the installed
candidate passes roadmap-dependencies, roadmap-lifecycle and triage-roadmap (3 passed).

<!-- fr:journal kind=discovery scope=plan id=phase-2-browser-walk created=2027-01-02T16:16:18+00:00 phase=2 -->
### phase-2-browser-walk · discovery · The browser walk found a card that read unread links as none, fixed with a test, and a tag that broke mid-word (phase 2)

Chrome (playwright, the installed Chrome) over the fixture page of roadmap-dependencies.sh,
its no-clone page and the live copy, at 1440px and 390px, light and dark, mouse, keyboard
alone and scripts off. A chart that cannot be read, which another chart's row names, said
"It waits on nothing that is recorded" beside the link that waits on it: unread read as
none. It now says "Not known: its links were not read" (test
test_a_card_whose_chart_cannot_be_read_never_says_it_waits_on_nothing, red then green, and a
scenario line; commit 1f7c78b19b). The `no initiative` tag broke across two lines; it no
longer wraps (a style: no test). Held: each state with its evidence, the satisfied ones
folded and opened by a click, by Enter and by the address of a row in them; a link to a card
in the closed Completed section opens it and shows the card; the dependency and stage filters
in Priority, kept in Lifecycle with the same count (`#dependency=waiting`); nothing matching
says so; nothing scrolls sideways at 390px (fixture and live); scripts off shows both views
and each fold opens on its own; the keyboard reaches and follows the other card's link.

<!-- fr:journal kind=discovery scope=plan id=phase-2-no-redaction-needed created=2027-01-02T16:16:18+00:00 phase=2 -->
### phase-2-no-redaction-needed · discovery · The kept shots name only fictional scope data and the operator's own repo (phase 2)

The fixture shots show example-org/widgets; the live shots show derio-net/super-fr issues and
the titles of its own initiatives, as phase 1's did. No third-party host, org, repo or person
is in them, so nothing was redacted.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2027-01-02T16:16:18+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the walk was written once, as roadmap_links.Graph over the one graph the page builds; it judges no link (the states come from fr.epic.links) and T1's refactor had already moved the delivery rule into fr.epic.links.delivery, so nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2027-01-02T16:16:18+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the card's parts went straight into roadmap_sections with one row renderer (link_row) for every group and one folded list (_state_list) for both satisfied lists; the render only adds the end of a link and the filter dimension, so nothing repeated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2027-01-02T16:16:18+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

the task adds a scenario, a browser walk and docs; its one code fix (a card whose chart was not read said it waited on nothing) and the tag style each went into the one place that words it

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r1 · finding [fixed] (reviewer: in scope) · A prerequisite the page cannot place is left out of the impact walk, so a card says no unfinished workstream waits on its work above an unknown link that does (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r10 · finding [fixed] (reviewer: in scope) · A related issue that is an epic with a card of its own is not linked to that card and does not show on it (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r11 · finding [fixed] (reviewer: in scope) · The impact names only one initiative for a waiting issue that two charts share (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · Tests do not pin the whole-chart expansion, the waited-on filter without unknown waiters, unplaced target keys, the parked tag, label escaping or the impact line of an unread chart (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · The new sentence on a card's own waiting workstreams counts finished ones, and counts links of unknown state as waiting (phase 2)

Returned by Phase2FixCheck to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · A chart's Overview and Related rows now show on every card that shares one of its issues and on the card of an epic nested in it (phase 2)

Returned by Phase2FixCheck to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · A card whose chart is ambiguous says it waits on nothing that is recorded although its unread index and the chart record a prerequisite (phase 2)

Returned by Phase2FixCheck to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r16 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r16 · finding [open] (reviewer: in scope) · When two charts list one issue, an end named by one chart is shown as the other initiative's and links to that card, against the spec (phase 2)

Returned by Phase2FixCheck to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r17 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r17 · finding [open] (reviewer: in scope) · A card that holds a finished workstream of a whole-chart row and also the work that row needs lists the link only as finished work that holds nothing, although it still holds another card's workstream (phase 2)

Returned by Phase2FixCheck2 to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · Cards state that nothing waits on them although other charts of the scope were not read (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2027-01-02T18:44:25+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · Links of finished workstreams count as waiting, so completed initiatives match the waiting and unknown-prerequisite filters (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r4 · finding [fixed] (reviewer: in scope) · The impact sentence says no unfinished workstream waits on its work while the card's own workstreams do, and neither page nor docs say own work is left out (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r5 · finding [fixed] (reviewer: in scope) · A suggestion whose To is malformed is shown and filtered as an unknown prerequisite, unlike held (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r6 · finding [fixed] (reviewer: in scope) · A row whose From is no child of its chart counts a workstream that does not exist, and a whole-chart row counts epic children the chart does not list (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r7 · finding [fixed] (reviewer: in scope) · A satisfied prerequisite does not say that a nested epic still owes a gate or that its gate labels were not read (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r8 · finding [fixed] (reviewer: in scope) · With two charts naming one issue, its card lists links from both chart and index and wrongly says its chart was not read (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2027-01-02T18:44:25+00:00 phase=2 state=fixed review_scope=in -->
### p2-r9 · finding [fixed] (reviewer: in scope) · The new fold ids -waiting, -satisfied and -waiting-satisfied can equal another card's anchor, so its link opens the wrong element (phase 2)

Returned by Phase2Review to a review that was abandoned (ticket d8987edaaef7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r18 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in same-as=p2-r7 -->
### p2-r18 · finding [open] (reviewer: in scope) (same as p2-r7) · A satisfied prerequisite does not say that verification is still owed when the nested epic's child is open (a held gate or a live walk) or when the index target is on no card (same as p2-r7) (phase 2)

Raised by Phase2WholeReview.

**p2-r18 · medium · `roadmap_links.py:575-608` (`owes`): a satisfied prerequisite hides verification that is still owed (same rule as p2-r7)**
- **Nested epic, open child:** `a#S1` needs `b#S1` (#20), a closed epic. Its chart lists #21, which is open, with merged PR #141 still holding `gate:tester`. The row says only "rests on: it is delivered".
- **Live walk:** the same happens when #21 carries `fr:awaiting-live`.
- **Published index:** an index gives `#20 S2 #22`, and #20 has no index or card. #22 is closed and its PR #122 holds `gate:tester`. The row is satisfied and says nothing about the gate.
- **Cause:** `take` reads only `merged == "owed"` or `"unrecorded"`. An open child's value is `open` or `walk`, and the gate is only in its note. An end with no workstream returns nothing.
- **Why it matters:** R11 says a satisfied prerequisite whose work still owes verification says so. The docs promise every held gate, nested epics included.
- **Fix:** in a nested card, report every workstream whose merged reason is still owing (`MERGED[...][0]`), with its note. For an end with no workstream, ask `merged_work` of its issue.
- **Scope:** `owes` is new here.

<!-- fr:journal kind=finding scope=plan id=p2-r19 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r19 · finding [open] (reviewer: in scope) · A card whose ranked entry names an ambiguous or unknown repo says nothing waits on it and it waits on nothing recorded, although its links are not known (phase 2)

Raised by Phase2WholeReview.

**p2-r19 · medium · `roadmap_links.py:821-829`, `roadmap_sections.py:352`: a card whose entry names nothing fr can identify says nothing is linked**
- **Reproduced:** two repos are both named `core`, and the ranking names `epic: core#10`, `chart: core:b` and `ids: [core#1]`. All three cards say "Nothing waits on it, and it waits on nothing that is recorded." Yet `one/core#1` is blocked by `b#S1`, as the other card shows. `epic: nowhere#5` gives the same sentence (`cus-unresolved-1440.png`).
- **Why it matters:** the page does not know which work is meant, so unknown reads as none, against R13. The docs say every such sentence names what was not read.
- **Fix:** give `Card.unread` the initiative's own problem when it has neither an issue nor a chart. Do the same for each member with no issue identity. Every claim then says "not known".
- **Scope:** the sentences are new here.

<!-- fr:journal kind=finding scope=plan id=p2-r20 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r20 · finding [open] (reviewer: in scope) · The card of a chart that joins no epic because the join is ambiguous does not hold its own sub-features, so it says nothing waits on it while work waits on an issue it lists (phase 2)

Raised by Phase2WholeReview.

**p2-r20 · low · `roadmap_links.py:362-367`, `:518-545`: a chart that joins no epic does not hold its own sub-features**
- **Reproduced:** charts `a` and `b` both name #10. `a#S1` is #5, and chart `c` also lists #5, which its S2 needs. Card `a` says "Nothing waits on it". With only `a` naming #10, the same card says one workstream waits.
- **Cause:** an ambiguous chart's card has no workstreams, and a key joins a card only when some link names it through that chart.
- **Why it matters:** the docs say one issue is counted on every card that holds it. 4,844 of the 131,723 random cards were affected.
- **Fix:** when the homes are built, register every child of a chart with the card that owns it, whether or not a link names it.
- **Scope:** the key ownership is new here.

<!-- fr:journal kind=finding scope=plan id=p2-r21 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r21 · finding [open] (reviewer: in scope) · Two published indexes that carry one slug share keys for sub-features with no issue, so each card shows and counts the other's links (phase 2)

Raised by Phase2WholeReview.

**p2-r21 · low · `roadmap_links.py:375`, `:422`, `:703`: two published indexes with one slug merge their sub-features**
- **Reproduced:** there is no clone, and the indexes on #10 and #20 both carry slug `same`, each with an S1 that has no issue. #31 needs S1 of #10, and #41 needs S1 of #20. Both cards say "2 more may" and list both rows. Each should say 1.
- **Cause:** both use the key `team/product:same#S1`. fr already treats such a slug as ambiguous elsewhere.
- **Fix:** when more than one index carries the slug, key its sub-features by the epic's issue.
- **Scope:** the keys are new here.

<!-- fr:journal kind=finding scope=plan id=p2-r22 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r22 · finding [open] (reviewer: in scope) · With facts older than schema 28 an epic read from its index says it waits on nothing recorded, although its index links were never collected (phase 2)

Raised by Phase2WholeReview.

**p2-r22 · low · `roadmap_links.py:890-909`: facts older than schema 28 hold no index links, and the card says there are none**
- **Reproduced:** facts at schema 27, chart `t` cannot be read, and its index is on #10. The card says "Nothing waits on it, and it waits on nothing that is recorded." At schema 29, with the index's link collected, it says blocking.
- **Why it matters:** `model.py` says a file below 28 reads the links as `[]` until the next collect, so this is unread shown as none. Phase 1 handles the same gap for gate labels (`PASSES_SCHEMA`).
- **Fix:** below schema 28, have a card read from an index say that its relationships were not collected, and make no claim of none. Keep the Needs it does hold.
- **Scope:** Roadmap first reads index links here.

<!-- fr:journal kind=finding scope=plan id=p2-r23 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r23 · finding [open] (reviewer: in scope) · Closed work listed by a chart that joins no epic because the join is ambiguous counts as unfinished: another card says an unfinished workstream waits on it, and the chart's own card shows the link as blocking (phase 2)

Raised by Phase2FixCheck3.

**p2-r23 · low · in · `roadmap_links.py:833`: closed work on an ambiguous chart's card counts as unfinished.**
- **Reproduced:** charts `a` and `b` both name #10. `a#S1` is #9, which is closed, and it needs open `c#S1`.
  - Card `c` says "1 unfinished workstream of another initiative waits on its work" and matches the waited-on filter.
  - Card `a` lists the link as blocking and matches the waiting filter.
  - When only `a` names #10, the link correctly stands under "Of finished work".
- **Cause:** `finished` is read from workstreams only, and an ambiguous chart's card has none.
- **Fix:** for a key with an issue but no workstream, decide whether it is finished from the issue's own state and merged work, as `_closed` does.
- **Scope:** it already happened at `184fe8919b`, but the branch's new code causes it.

<!-- fr:journal kind=finding scope=plan id=p2-r24 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r24 · finding [open] (reviewer: in scope) · On a card whose index relationships were not collected, the impact sentence ends "; 1 may, through a link of unknown state" with no subject, so a reader cannot tell what may wait (phase 2)

Raised by Phase2FixCheck3.

**p2-r24 · low · in · `roadmap_sections.py:299`: on old facts, the impact sentence loses its subject.**
- **Reproduced:** at schema 27, with chart `u` needing `t#S1`, card `t` reads "Not known: its index's relationships were not collected: … from schema 28; 1 may, through a link of unknown state." A reader cannot tell what the 1 is or what it may do.
- **Cause:** the "Not known" wording replaces the sentence that named the workstreams, but the ending still relies on it.
- **Fix:** when the card's links are not known, write a full sentence, such as "1 unfinished workstream of another initiative may wait on its work, through a link of unknown state."

<!-- fr:journal kind=finding scope=plan id=p2-r25 created=2027-01-02T19:55:18+00:00 phase=2 state=open review_scope=in -->
### p2-r25 · finding [open] (reviewer: in scope) · A closed epic that has its own card with open work, listed by a chart whose join is ambiguous, is called finished: its blocking link stands under Of finished work, and the card it needs says nothing waits on it (phase 2)

Raised by Phase2FixCheck4.

**p2-r25 · medium · in · `roadmap_links.py:616-623`: a closed epic with open work is called finished, which hides a real block.**
- **Case run:** charts `a` and `b` both name #10. `a#S1` is #9, a closed epic with its own card `n`, whose child #21 is open. `a#S1` needs open `c#S1`.
- **Wrong result:** cards `a` and `n` both say "its work is finished", although `n` lists #21 as Planned. Card `c` says "Nothing waits on it", and no card matches the waiting filters.
- **What is right:** when only `a` names #10, the same work is Exploring and the link blocks. Before this change it also showed as blocking here.
- **Cause:** `done` applies the rule for a plain closed issue. A workstream that is another card's epic takes that card's main stage instead (`lifecycle.workstreams`).
- **Fix:** in `done`, when `self.by_epic` has a card for the issue, return whether `self.lifecycles[card].phase` is `"finished"`, before looking at the issue's state.

I tried both fixes together in a scratch copy. Every card in the two cases above came out right, and no impact or filter mismatch was left over 1,500 random scopes.

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2027-01-02T19:55:18+00:00 phase=2 -->
### review-phase-2 · review · Phase 2 review: 25 findings, 23 fixed and checked, p2-r23 (in part) and p2-r25 left as known defects (phase 2)

Two reviews. The first (Phase2Review over 77b5d4cad9..f1ebc732e3, with the hand-made part of merge 77b5d4cad9, which it found correct) raised p2-r1 to p2-r12; Phase2FixCheck raised p2-r13 to p2-r16 and Phase2FixCheck2 p2-r17. It was abandoned because a speed-up of fr.epic.links that the orchestrator asked for belonged to no finding; the change was taken back.

Phase2WholeReview then reviewed 77b5d4cad9..184fe8919b whole, confirmed 16 of the 17 and raised p2-r18 to p2-r22. Phase2FixCheck3 confirmed p2-r19 to p2-r22 and raised p2-r23 and p2-r24. The limit question (request review-rounds-feat-batch-roadmap-lifecycle-3c5679ab080a) was answered `One more round`. Phase2FixCheck4 confirmed p2-r18 and p2-r24 at de7ae1de95, found p2-r23 fixed for the reported case but open where an issue's state is known only from a native child list, and raised p2-r25.

Both open findings need a chart whose join to its epic is ambiguous; no card of the live scope has one. The checker's two fixes, tried together in a scratch copy, left no mismatch over 1,500 random scopes: in `done`, a workstream that is another card's epic takes that card's phase, and the state comes from the relationships' states.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: Cards state that nothing waits on them although other charts of the scope were not read (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: Links of finished workstreams count as waiting, so completed initiatives match the waiting and unknown-prerequisite filters (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: Tests do not pin the whole-chart expansion, the waited-on filter without unknown waiters, unplaced target keys, the parked tag, label escaping or the impact line of an unread chart (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: The new sentence on a card's own waiting workstreams counts finished ones, and counts links of unknown state as waiting (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: A chart's Overview and Related rows now show on every card that shares one of its issues and on the card of an epic nested in it (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: A card whose chart is ambiguous says it waits on nothing that is recorded although its unread index and the chart record a prerequisite (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r16-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r16 -->
### p2-r16-resolved · finding [fixed] · resolves p2-r16: When two charts list one issue, an end named by one chart is shown as the other initiative's and links to that card, against the spec (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r17-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r17 -->
### p2-r17-resolved · finding [fixed] · resolves p2-r17: A card that holds a finished workstream of a whole-chart row and also the work that row needs lists the link only as finished work that holds nothing, although it still holds another card's workstream (phase 2)

Fixed on the branch with a test; confirmed by Phase2WholeReview.

<!-- fr:journal kind=finding scope=plan id=p2-r19-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r19 -->
### p2-r19-resolved · finding [fixed] · resolves p2-r19: A card whose ranked entry names an ambiguous or unknown repo says nothing waits on it and it waits on nothing recorded, although its links are not known (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck3.

<!-- fr:journal kind=finding scope=plan id=p2-r20-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r20 -->
### p2-r20-resolved · finding [fixed] · resolves p2-r20: The card of a chart that joins no epic because the join is ambiguous does not hold its own sub-features, so it says nothing waits on it while work waits on an issue it lists (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck3.

<!-- fr:journal kind=finding scope=plan id=p2-r21-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r21 -->
### p2-r21-resolved · finding [fixed] · resolves p2-r21: Two published indexes that carry one slug share keys for sub-features with no issue, so each card shows and counts the other's links (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck3.

<!-- fr:journal kind=finding scope=plan id=p2-r22-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r22 -->
### p2-r22-resolved · finding [fixed] · resolves p2-r22: With facts older than schema 28 an epic read from its index says it waits on nothing recorded, although its index links were never collected (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck3.

<!-- fr:journal kind=finding scope=plan id=p2-r18-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r18 -->
### p2-r18-resolved · finding [fixed] · resolves p2-r18: A satisfied prerequisite does not say that verification is still owed when the nested epic's child is open (a held gate or a live walk) or when the index target is on no card (same as p2-r7) (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck4.

<!-- fr:journal kind=finding scope=plan id=p2-r24-resolved created=2027-01-02T19:55:18+00:00 phase=2 state=fixed resolves=p2-r24 -->
### p2-r24-resolved · finding [fixed] · resolves p2-r24: On a card whose index relationships were not collected, the impact sentence ends "; 1 may, through a link of unknown state" with no subject, so a reader cannot tell what may wait (phase 2)

Fixed on the branch with a test; confirmed by Phase2FixCheck4.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-roadmap-lifecycle-3c5679ab080a created=2027-01-02T19:55:21+00:00 phase=2 decided_by=operator -->
### review-rounds-feat-batch-roadmap-lifecycle-3c5679ab080a · decision · the operator marks 2 open finding(s) as follow-ups (phase 2)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p2-r23
- p2-r25

<!-- fr:journal kind=finding scope=plan id=p2-r23-resolved created=2027-01-02T19:55:21+00:00 phase=2 state=open resolves=p2-r23 out_of_scope=true answered_by=operator -->
### p2-r23-resolved · finding [out-of-scope] · resolves p2-r23: Closed work listed by a chart that joins no epic because the join is ambiguous counts as unfinished: another card says an unfinished workstream waits on it, and the chart's own card shows the link as blocking (phase 2)

A known open defect: the operator's answer to review-rounds-feat-batch-roadmap-lifecycle-3c5679ab080a.

<!-- fr:journal kind=finding scope=plan id=p2-r25-resolved created=2027-01-02T19:55:21+00:00 phase=2 state=open resolves=p2-r25 out_of_scope=true answered_by=operator -->
### p2-r25-resolved · finding [out-of-scope] · resolves p2-r25: A closed epic that has its own card with open work, listed by a chart whose join is ambiguous, is called finished: its blocking link stands under Of finished work, and the card it needs says nothing waits on it (phase 2)

A known open defect: the operator's answer to review-rounds-feat-batch-roadmap-lifecycle-3c5679ab080a.
