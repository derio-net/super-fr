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
