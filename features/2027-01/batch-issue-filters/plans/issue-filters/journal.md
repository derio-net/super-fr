<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-issue-filters--issue-filters

<!-- fr:journal kind=decision scope=plan id=p1-c1 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-c1 · decision · Each side is its own bar, directly before its wrapped section; the first switch button is the default side (phase 1)

The Issues page writes one filter bar per side (`filter_bar(side=, store=, groups=, start=)`),
each directly before a `<div data-side=…>` that wraps that side's sections, so both stay sticky
over the page. The Pull requests side keeps its memory under a `prs:` store suffix. The address
carries `show=prs` only for the non-first side and `group=` only when not the default. Every
issue is one row, built once in `fr.triage.issue_list`; a grouping moves rows (never copies)
between the tier list and hidden per-grouping containers, and `boxOf` is the one mapping.

<!-- fr:journal kind=decision scope=plan id=p1-c2 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-c2 · decision · Menu counts are a CSS attribute, heading counts a visible pair plus a spoken sentence (phase 1)

A menu value's count is written as `data-n` and shown through `::after content: attr(data-n)`,
so the button's text stays the value (the chips and the views compare by it), with an
aria-label "<value>, T in all, M with the other filters". A heading writes `T (M)` aria-hidden
and "T in all, M matching" for screen readers while filtering, the plain total otherwise.

<!-- fr:journal kind=decision scope=plan id=p1-c3 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-c3 · decision · Old memory and saved views whose filters are all PR-only move once to the Pull requests side (phase 1)

A remembered filter set or saved view of before whose every filter names a PR-only dimension
(CI, merge, delivery…) moves to the `prs:` keys once, its sort kept only when the PR side has
it; a mixed one stays on Issues. A derived PR side (no `show=`) reads an unknown sort as the
default, silently.

<!-- fr:journal kind=decision scope=plan id=p1-c4 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-c4 · decision · The pull requests list starts open, and a wave heading's count is a pill (phase 1)

The shots showed the Pull requests side opening on one closed "PRs" fold, its only list, so it
now starts open like the issue list. The Overview's "Wave 40 22 (9)" read as one number; the
wave h3 count now carries the fold count's pill style.

<!-- fr:journal kind=discovery scope=plan id=p1-d1 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-d1 · discovery · Headless Chrome on macOS does not change a native select with ArrowDown (phase 1)

The group-by keyboard evidence therefore goes through the Views menu (Tab to Views, Enter,
ArrowDown to "Group by: Theme", Enter), which the node tests also drive; the select itself
is the browser's own control.

<!-- fr:journal kind=discovery scope=plan id=p1-d2 created=2027-01-01T23:12:28+00:00 phase=1 -->
### p1-d2 · discovery · Page size and search speed on the live copy (phase 1)

issues.html of the live super-fr copy: 2,285,283 bytes before, 2,498,121 after (every issue
is now one row with its values). A search keystroke over 940 issues took 1.5–3.6 ms. At
390px the page never scrolls sideways (scrollWidth 390 on both sides). The capture script is
$TMPDIR/s4/shots-exec/capture.js (node over CDP, headless Chrome); the shots stay there and
are not committed.

<!-- fr:journal kind=finding scope=plan id=p1-f1 created=2027-01-01T23:12:28+00:00 phase=1 state=open review_scope=in -->
### p1-f1 · finding [open] (reviewer: in scope) · Two rows of earlier features say duplicates are listed under Parked (phase 1)

triage-dedupe-board (2026-10-06-triage-dedupe) and triage-severity-and-duplicates
(2026-10-05-triage-pages-goal) now read false: a judged duplicate is in the Duplicates group
of the issue list. The amendments (reword, and the renamed cited unit test of the second)
are in this phase's return for the orchestrator to write.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2027-01-01T23:12:28+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

T5 is the scenario, the browser evidence and the docs; it wrote no production code, so nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Pull requests grouped by repo show no pull request (phase 1)

- **Where:** `packages/fr/src/fr/triage/filters.py:216` (ids) and `:592-598` (`boxOf`).
- **Wrong:** Both sides have a `repo` grouping, and `group_boxes` names both sets of folds `group-repo-<repo>`. `boxOf` calls `document.getElementById`, which finds the Issues fold. It sees that fold is outside its container and returns null, so the rows stay in the hidden `none` list.
- **Seen:** In a scope of two repos, both groups read `0` while the bar says "2 of 2 pull requests" (`rev-01`). With a manifest that puts `prs` first, the Issues side should break instead [INFERENCE]. The duplicate ids also share one fold memory.
- **Why it matters:** An R3 grouping is completely broken in every scope of several repos. No test groups pull requests by repo; the grouping test only tries `ci`.
- **Fix:** Put the side in the id (for example `group-prs-repo-…`) and look the fold up inside `c.n`. Add a node test for this grouping and a check for duplicate ids.
- **Scope in:** this change creates the ids and the lookup.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A link to a tier, Parked or Awaiting live can leave its target hidden (phase 1)

- **Where:** `filters.py:1178` (`api.anchored`).
- **Wrong:** When the link turns the grouping back to tier, `arrange()` runs but `apply()` does not. The test for "hidden" then reads the tier folds' old `hidden` flags.
- **Seen, target stays hidden:** Group by theme, search `zeta`, follow `#parked`. Parked stays hidden, nothing is cleared and nothing is said (`rev-03`).
- **Seen, on a plain visit:** The same happens opening `issues.html#parked` with a remembered theme grouping and State: done (`rev-04`).
- **Seen, the reverse:** Filters are cleared for a target they did not hide (search `zeta` by tier, group by theme, search `core`, follow `#parked`).
- **Why it matters:** R13 says every such link shows its target. The existing test only groups by theme with no hiding filter.
- **Fix:** Call `apply()` right after `arrange()` in that branch, before computing `hid`. Test both directions and the load case.
- **Scope in:** groupings and this code are new here.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · An address with an inspected pull request opens the wrong side or carries the wrong state (phase 1)

- **Where:** `filters.py:706` (`out.show`), `:1262` (`addressed`), `:1326` (the `fr:state` listener).
- **Copied address flips side:** On Issues with filters cleared and a pull request still in the inspector, the address is `#filter=none&sort=priority&inspect=widgets%2321`. Opening that address shows Pull requests (`rev-05`, `rev-06`).
- **Search leaks across sides:** With an Issues search `alpha`, following `#inspect=widgets%2321` turns to Pull requests and applies `alpha` there, so the list is empty (`rev-07`).
- **Side does not open:** With any Issues filter in the address, the same link stays on Issues. From Pull requests, `#inspect=widgets%231` stays on Pull requests.
- **Why it matters:** This breaks R12 (a copied address shows the same list; inspecting a listed pull request opens its side) and R1 (nothing set on one side changes the other).
- **Fix:** Write `show=issues` whenever the derived side would differ. For a followed link that names only `inspect`, turn to the item's side and keep that side's own state.
- **Scope in:** side derivation is new here.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · An address with only a grouping drops the starting and remembered filters (phase 1)

- **Where:** `filters.py:1277` (`stated`).
- **Wrong:** `group` counts as a state, so `#group=theme` opens with no filter at all (fact: no chips).
- **Why it matters:** R12 and the docs page name only a filter, a search or a sort as replacing the starting filter. R5 keeps it while the address holds no choice.
- **Fix:** When only `group` is given, take the grouping from the address and the rest from memory or the start.
- **Scope in:** `group=` is introduced here.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A scope with no issues shows an empty card with no words (phase 1)

- **Where:** `filters.py:663`.
- **Wrong:** The starting filter hides the empty Unranked and tier groups, and the "nothing matches" line needs `total > 0`. The Issues card is blank under `0 (0)` (`rev-10-empty`, `rev-10-noissues`).
- **Why it matters:** It looks like a broken page. The Pull requests side says "No open pull requests."
- **Fix:** Say "No issues." when the total is 0.
- **Scope in:** caused by the new starting filter and hidden groups.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · A blank note hides the detail and reads as a reason (phase 1)

- **Where:** `packages/fr/src/fr/triage/issue_list.py:69`.
- **Wrong:** A note of only whitespace is truthy, so the row shows "Ranking's note:" followed by nothing (`rev-13`). The issue is filtered as "with a reason", and a real detail would be skipped.
- **Why it matters:** R6 wants the detail, or "No reason recorded", when there is no note.
- **Fix:** Test `judgement.note.strip()` and `judgement.detail.strip()`.
- **Scope in:** `parking_reason` is new.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · At 390px a count pill breaks across two lines (phase 1)

- **Where:** `packages/fr/src/fr/triage/components.py:155`.
- **Wrong:** `total (matching)` now holds a space and the pill may wrap. On the live copy, "75 (75)" and "147 (2)" split into two half-bordered pieces (`rev-20`). The fixture's short counts hide it.
- **Why it matters:** The counts are this feature's main signal, and R16 asks for 390px use.
- **Fix:** Add `white-space: nowrap` to the fold count and the wave count.
- **Scope in:** the two-number form is new.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · Issue rows lose their left border in every grouping but tier (phase 1)

- **Where:** `packages/fr/src/fr/triage/render.py:165`.
- **Wrong:** `border-left: 4px solid var(--sev)` has no value outside a `.sev-*` section, so the edge disappears (`list-04`, `list-05`, `rev-11`).
- **Why it matters:** Cards look cut off.
- **Fix:** `var(--sev, var(--line))`. This also repairs the pull request rows, which already had the fault.
- **Scope in:** moving issue rows out of their tier section is new.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The Debt link lands on closed groups (phase 1)

- **Where:** `render.py:1178` (`debt_href`).
- **Wrong:** "Show the 3 owed issues and debt reports in the list" opens the list with Awaiting live and Debt both collapsed, so none of the three is visible (`parked-09`).
- **Why it matters:** R8 says the link shows exactly those issues.
- **Fix:** Add `&group=none` to the address.
- **Scope in:** the link is new.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · A side chosen by a bare inspect address is not named in the address (phase 1)

- **Where:** `packages/fr/src/fr/triage/filters.py:1292-1304` (`addressed`) and the load block at `:1377-1393`.
- **Wrong:** Opening `#inspect=<pull request>` shows the Pull requests side, but the load never writes `show=prs`. If the reader then follows an issue link in that pull request's delivery note, the address becomes `#inspect=<issue>` alone while Pull requests still shows. Reloading or copying it opens Issues.
- **Seen:** In my probe the page showed `prs`, the address was `#inspect=widgets%231`, and reopening it gave `issues`.
- **Why it matters:** R12 says a copied address shows the same list. The new comment at `:1293-1294`, that a side's own address never derives the other, is untrue here.
- **Needs:** a bare address and a delivery note that links an issue, so it is rare. The load behaviour was there before this fix, but it belongs to this phase's change.
- **Fix:** On load, when the side came from the inspected item and is not the first, write its address with `at.address(true)` once the sides are applied.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · After a load at #prs the address does not name the side that shows (phase 1)

- **Where:** `packages/fr/src/fr/triage/filters.py:1399-1401`, the `chosen` condition.
- **Wrong:** A page loaded at `issues.html#prs` opens Pull requests because of its anchor, not an inspected item. `onlyItem()` is then false and `show=prs` is never written. `anchored` does not write it either, since nothing moved.
- **Seen:** I loaded `#prs`, opened pull request `widgets#21`, then followed an issue link in its record. The page still showed Pull requests, the address was `#inspect=widgets%231`, and reopening it gave Issues.
- **Why it matters:** `#prs` is a supported address, and an existing test asserts that it opens this side. Only the load is affected: following `#prs` within the page does write `show=prs`.
- **Scope:** This fix did not cause it; the load behaved this way before. It is rare, because I found no link to `#prs` in the triage page code, so it takes a typed or saved address.
- **Fix:** Also write the address when the anchor alone chose a side other than the first, for example `at !== first && (onlyItem() || !A.names().length)`. I have not tried this change.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2027-01-02T07:27:32+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · An old address with an Issues-only sort shows a false note after a reload (phase 1)

- **Where:** `packages/fr/src/fr/triage/filters.py:1343-1347` (`named`), which works against `quiet` at line 1315.
- **Wrong:** An address from before the two sides can carry a sort that only Issues has, such as `#conflicts=no&sort=priority`. `quiet()` drops that sort without a word, but only while the address has no `show`. `named()` now adds `show=prs` and leaves `sort=priority` in place, so the next load is no longer quiet.
- **Seen:** I loaded that address and it became `#conflicts=no&sort=priority&show=prs`, with no note. Loading the new address showed "Left out what this page does not have, from the address: sort priority." Following the old address within the page, and using `#ci=fail&sort=priority`, gave the same result. Before this fix, the address stayed as it was and no note appeared.
- **Why it matters:** Reloading, or sharing the copied address, shows a note about a sort the reader never chose. An existing test says such an address opens "with no word". The side, filters and order are still right, and the next filter change clears the stale sort.
- **Why the tests miss it:** The new test does cover `#conflicts=no&sort=priority`, but after the reload it compares only the side and the filter chips, not the note.
- **Fix:** When the address was read quietly, write the side's whole state instead of `show` alone. For example, work out `quiet(s) && stated()` before the state is taken, then call `s.address(true)` in that case, both on load and in the `fr:state` handler. That replaces the stale sort. I have not tried this change.

<!-- fr:journal kind=decision scope=plan id=inspect-address-side created=2027-01-02T07:27:32+00:00 phase=1 -->
### inspect-address-side · decision · An address that names only an inspected item opens its side; one that says more opens the side it was copied on (phase 1)

R12 asks both that a copied address shows the same list and that an address inspecting a listed pull request opens its side. An item can stay inspected after the reader turns to the other side, so the second rule holds for an address that names nothing else.

<!-- fr:journal kind=review scope=plan id=phase-1-review created=2027-01-02T07:27:32+00:00 phase=1 -->
### phase-1-review · review · Independent review of phase 1: 9 findings, three more from the fix checks, all fixed (phase 1)

PhaseOneReviewer raised p1-r1 to p1-r9 and drove the pages in a browser. FixCheckerOne checked those fixes and raised p1-r10. FixCheckerTwo passed that and raised p1-r11, FixCheckerThree passed that and raised p1-r12, and FixCheckerFour passed the last in the round the operator granted beyond the three, with nothing new. The reviewer suggested an accessibility lens, which this repo does not ship; R16 and its rows cover the keyboard and the spoken counts.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Pull requests grouped by repo show no pull request (phase 1)

bc963d209e: the Pull requests folds have ids of their own and a fold is looked up in its own container.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A link to a tier, Parked or Awaiting live can leave its target hidden (phase 1)

bc963d209e: the filters are applied again after a link turns the grouping, before judging what they hide.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: An address with an inspected pull request opens the wrong side or carries the wrong state (phase 1)

bc963d209e: a copied address opens the side it was copied on; a link that names only an item turns to its side, which keeps its own state.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: An address with only a grouping drops the starting and remembered filters (phase 1)

bc963d209e: with only a grouping in the address the filters come from memory or the start.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A scope with no issues shows an empty card with no words (phase 1)

bc963d209e: an empty list says "No issues."

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: A blank note hides the detail and reads as a reason (phase 1)

bc963d209e: note and detail are stripped before the choice.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: At 390px a count pill breaks across two lines (phase 1)

bc963d209e: a count never wraps.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: Issue rows lose their left border in every grouping but tier (phase 1)

bc963d209e: the edge falls back to the line colour.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The Debt link lands on closed groups (phase 1)

bc963d209e: the Debt link asks for no grouping.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: A side chosen by a bare inspect address is not named in the address (phase 1)

a675dc115d: the side an inspected item chose on load writes itself into the address.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: After a load at #prs the address does not name the side that shows (phase 1)

67a84d09b4: whenever Pull requests shows and the address names no side, show=prs is written, however the side was chosen.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: An old address with an Issues-only sort shows a false note after a reload (phase 1)

f5b89a775d: the same write drops a sort the side does not have.

<!-- fr:journal kind=finding scope=plan id=p1-f1-resolved created=2027-01-02T07:27:32+00:00 phase=1 state=fixed resolves=p1-f1 -->
### p1-f1-resolved · finding [fixed] · resolves p1-f1: Two rows of earlier features say duplicates are listed under Parked (phase 1)

Amendments written to this feature fragment: triage-dedupe-board (reword), triage-severity-and-duplicates (add-level, drop-level, reword), triage-filter-bar (reword).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md:155-157 says an issue's address brings it into view, but the new starting filter hides a done issue's row and the position reads "not in the list"

an issue's address does not bring a done issue into view (medium)**
- **Page:** `docs/explainers/fr-triage.md:155-157` says "Open that address and the page opens the issue and brings it into view."
- **Code:** An address that names only `inspect` is not a filter state (`packages/fr/src/fr/triage/filters.py`, `stated()`). With nothing remembered, the Issues side therefore applies its new starting filter (`issue_list.py:264`, `START`) and hides every Done row. `reveal()` (`inspector.py:640-646`) opens the sections around the row and calls `scrollIntoView`, but never clears a filter.
- **Seen:** Loading `#inspect=widgets%2311`, a closed issue, with empty storage opened the inspector. The row was `hidden: true`, the chip read "State: not done, awaiting live" and the position read "not in the list". An open issue, `widgets#1`, showed as "1 of 1".
- **Consequence:** This affects any link to a closed or merged issue on a first visit, including "Open on the Issues page" from the other pages. The spec counts 686 of 938 issues on the live scope as closed. Before this change there was no starting filter, so the sentence held for a first visit. Lines 221-223 say the side "keeps its own filters", but not that the row may then be hidden.
- **Fix:** Say that the inspector opens the issue, and that its row is brought into view only when the side's filters show it. Otherwise the position reads "not in the list". Name the starting filter as the usual reason for a done issue.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage.md:122-123 says Unranked and every tier are always there, but an empty one is hidden under any filter, the starting one included, and is not in the "no match" count

"Unranked and every tier are always there" is false under the starting filter (low)**
- **Page:** `docs/explainers/fr-triage.md:122-123` says "Unranked and every tier are always there". Lines 194-195 add "A group no issue matches is left out, and the list says how many were."
- **Code:** `apply()` in `filters.py` sets `g.n.hidden = filtering && !any`, so an empty tier or Unranked group is hidden whenever any filter or search is on. It adds to the "groups have no match" number only when `g.items.length` is above zero, so an empty group is never counted.
- **Seen:** With the fixture's only unranked issue removed, a plain first visit hid `backlog-tier-unranked` and the line under the list was empty.
- **Consequence:** The page starts filtered. A reader with nothing unranked, or with an empty tier, finds the group missing with no message, although the page says it is always there.
- **Fix:** Say that Unranked and every tier are listed even when empty while nothing filters. Under a filter or search, a group with no match is left out, and the list counts only the left-out groups that hold issues.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage.md:190-196 offers repo grouping on both sides and the Pull requests repo filter without saying they exist only in a scope of several repos

repo grouping, and the Pull requests repo filter, are described as always available (low)**
- **Page:** `docs/explainers/fr-triage.md:190-191` lists "kind, repo or not at all" as Issues groupings. Lines 195-196 say the Pull requests side filters "by CI, merge conflicts and repo" and groups by "CI, merge conflicts or repo".
- **Code:** All three exist only when the scope has more than one repo: `issue_list.py:211-212` (`pr_dims`), `:218` (`issue_groups`) and `:227` (`pr_groups`). The page gives that condition only for the Issues repo filter (line 188), which makes the other three read as unconditional. Requirements R3 and R7 of the spec state the condition each time.
- **Consequence:** The page's own worked example is a one-repo scope (`--repo example-org/example-repo`), where a reader will look for three controls that are not there.
- **Fix:** Add "in a scope of several repos" to the Issues grouping and to the Pull requests filter and grouping. One sentence covering both sides would do.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · Moving old pull request filters and saved views deletes them when the browser refuses the new storage write

Moving old saved views deletes them when the browser refuses the write
**P2, confidence 0.9, in scope**

- **Where:** `packages/fr/src/fr/triage/filters.py:1324-1325` and `:1336-1339`, in `move()`.
- **What goes wrong:** `keep()` returns `false` when `localStorage.setItem` throws, for example when the quota is full. `move()` ignores that result. It copies pull-request-only filters and views to the new `prs:` keys, then removes them from the old keys whether or not the copy succeeded. The copy needs extra space and the removal frees space, so near the quota the first write fails and the second succeeds.
- **Seen:** I ran the real script under node with storage that throws once 20 more characters are stored.
  - Before loading, storage held a remembered CI filter and the saved views `red` (CI failing) and `mine`.
  - After loading, no `prs:` key existed, the remembered filter was `null`, and only `mine` was left.
- **Consequence:** opening the upgraded page permanently deletes the reader's named pull request views, without a message. R12 says saved views and remembered filters from before this change keep working. It needs nearly full storage, so it is rare, but all pages on one origin share that quota.
- **Fix:** remove the old entry only after the new one is stored.
  - Filters: `if (keep(to.key("filters"), …)) { keep(first.key("filters"), null); }`.
  - Views: set `moved = true` only when `keep(s.key("views"), theirs)` returns true, otherwise `stay.push(v)`.
  - Add a node test with storage that refuses only the larger write.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · Leaving a side is cleaned up in both api.leave and display(false), and all four callers must pair leave with show

The leave-a-side step is written twice, and every caller must pair it with `show`**
- **Where:** `packages/fr/src/fr/triage/filters.py:1235` (`api.leave`), `:1173` (`api.display`), and the callers at `:1355`, `:1364`, `:1376` and `:1381`.
- **Wrong:** `api.leave` is `cancelTyping(); closeMenu(false);`. `api.display(false)` runs the same two calls, and `show(s)` calls it for every side that goes. All four side changes therefore run the cleanup twice.
- **Consequence:** The pairing only looks redundant. `show` displays sides in page order, so going from Pull requests to Issues displays Issues first. Without the earlier `leave()`, closing the old side's menu can run `dropEmpty`, `apply` and `fit`. That sets `--local` from the old bar after the new one has set it. A future caller that uses `show` alone gets that bug.
- **Fix:** Make `show` own it, with `if (showing && showing !== s) { showing.leave(); }` as its first line. Remove the cleanup from `display` and the four `leave()` calls.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · group_boxes(taken=) gives Pull requests folds two id patterns and ties them to the Issues side's groupings

`group_boxes(taken=)` makes Pull requests fold ids follow two patterns**
- **Where:** `filters.py:197-231`, and `packages/fr/src/fr/triage/render.py:600-606`.
- **Wrong:** A Pull requests fold is `group-ci-pass` but `group-prs-repo-…`. The side appears only when the other side happens to have a grouping of the same name. `_prs_section` must therefore compute the Issues side's groupings just to name its own folds.
- **Consequence:** If Issues later gains a `ci` grouping, the Pull requests ids change silently. Links to those folds break and their remembered open state is lost.
- **Fix:** Drop `taken`. When `side` is given, always write `group-<side>-<grouping>-<value>`. These ids are new, so nothing needs migrating. Update the expected ids in `test_triage_filters.py:1281` and `tests/scenarios/issue-filters.sh:101`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · issue_groups and pr_groups restate the filters' ids and names, and the several-repos test is written seven times

Groupings restate the filters, and "several repos" is worked out seven times**
- **Where:** `packages/fr/src/fr/triage/issue_list.py:199, 211, 216-228`, and `render.py:592, 1199, 1371`.
- **Wrong:** Apart from `none`, every entry of `issue_groups` and `pr_groups` repeats the id and name of a `Dimension` from `issue_dims` or `pr_dims`. `group_boxes` then looks the dimension up again by that id. `len(set(repos)) > 1` is written out in four functions here and three places in `render.py`.
- **Consequence:** Renaming a filter leaves the old name in "Group by". A grouping with no matching dimension raises `KeyError` in `group_boxes`.
- **Fix:** Keep one tuple of grouping ids per side and take names from the dimensions, skipping ids the side lacks. `repo` then follows from its dimension. Put the several-repos test in one helper.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · The distinct total and matching count is written three times in FILTER_SCRIPT

The same distinct-item count is written three times in the script**
- **Where:** `filters.py:657-665` (`apply`), `:690-694` (headings) and `:883-890` (`valueCounts`).
- **Wrong:** Each place builds two seen-id maps and two counters to get "total, matching, each item once".
- **Consequence:** R9's counting rule has three copies. A change to one makes the switch, the headings and the menus disagree about the same items.
- **Fix:** Add one helper, `tally(list, ok)`, that returns `{ total, match }`. Use it in all three places, with `it.ok` or the `matches(…, d)` test as `ok`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · _page uses the string "bar" as a flag and branches on the page twice

`_page` uses the string `"bar"` as a flag and branches on the page twice**
- **Where:** `render.py:1503-1533`.
- **Wrong:** On Overview, `bar` is the bar's HTML. On Issues it is the literal `"bar"`, set only so that `if bar` adds the script. The function splits on `overview`, then tests `key == "issues"` again further down for the records.
- **Consequence:** A reader must work out that `bar` is not markup on one branch. Anyone who places `bar` in the body prints the word "bar" on the Issues page.
- **Fix:** Use a boolean such as `filtered` for the script. Set `records` and `record_keys` in the existing Issues branch.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · The backlog builder and _group recognise tiers by parsing the backlog-tier- id prefix

The `backlog` builder finds tiers by parsing fold ids**
- **Where:** `render.py:1399-1402` and `:493`; the prefix belongs to `issue_list.py:28, 43`.
- **Wrong:** The roughly 65-line nested builder groups, sorts, skips and renders in one loop. It decides what is a tier with `group != UNRANKED and group.startswith("backlog-tier-")`. `_group` strips the same literal prefix.
- **Consequence:** `tier_list()` exists to own that id, yet two other places spell it out. Changing the id there silently turns off the ranking order inside tiers, and empty tiers vanish although R11 keeps them.
- **Fix:** Sort the members of each `tier_list(t.n)` when grouping. Add only the non-empty entries of `GROUPS` to `plan`. The loop then needs no test on the id, and the row building can become a small function.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · issue_group repeats classify's definition of unranked, which the masthead count still uses

"Unranked" now has two definitions on one page**
- **Where:** `issue_list.py:92`, against `packages/fr/src/fr/triage/check.py:568-572`.
- **Wrong:** `issue_group` repeats the test "open, no judgement, not set apart". `classify` already computes it, and the old list used its `result.unranked`. The masthead count still reads `result.unranked` (`render.py:630`).
- **Consequence:** They agree today. A later change to one makes the masthead's "unranked" differ from the Unranked group's count, with nothing to catch it.
- **Fix:** Put one `is_unranked(issue, judgement, facts)` predicate in `sets.py`, beside `is_set_apart`, and use it in both places.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · repo_value, ROWS_BOX, the count pill CSS, the ancestor walks and ORDERS.listed duplicate existing code

Small helpers and markup repeat what the package already has**
- **`repo_value`** (`issue_list.py:97`) gives the same result as `value_id` for a repository name; the probe confirmed it on two names. Use `value_id`.
- **`ROWS_BOX`** (`filters.py:234`) equals `render._rows([])`, also confirmed. The script finds lists by that exact markup, so one function should write both the empty and the filled list.
- **The count pill's CSS** is copied from `components.py:155-157` to `render.py:242-244`. The p1-r7 wrapping fix already had to be made in both. Share one rule across both selectors.
- **`sideOf`** (`filters.py:392`) and the first loop of `anchored` (`:1203`) walk ancestors by hand. `measure` already uses `closest` (`:619`), so use `closest("[data-side]")` and `closest("[data-group]")`.
- **`ORDERS.listed`** (`:420`) is a copy of `ORDERS.priority`. Point one at the other.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · The names fbar-group and named each mean two different things in the filter script

Two names in the filter script each mean two things**
- **`fbar-group`** was already the class of a heading inside a menu (`filters.py:310, 879`). The change also gives it to the "Group by" select (`:160, 352, 450`). An unscoped rule or `.fbar-group` query now hits both.
- **`named`** is the function that writes the showing side into the address (`:1344`). In `addressed` it is also a local variable holding a side (`:1295`), which hides the function there. The comment above `addressed` refers to the function.
- **Fix:** Call the select `fbar-grouper`, matching its script variable. Call the function `nameSide` and the local `asked`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test follows a link or view that changes the grouping and checks where the rows are, the Debt link included

(P2): no test follows a link that changes the grouping and checks the rows**
- **Where:** `tests/unit/test_triage_filters.py:1423` and `:1651`, `tests/unit/test_triage_issue_list.py:299`, code at `filters.py:1228` (`api.follow`).
- **Gap:** The Debt link (R8) is checked only as an `href` string. The `#group=size` link and the saved view at `:1415` check only the value of the "Group by" select.
- **What survives:** Removing `arrange()` from `api.follow`, `applyView` or the group-only link. The select then says "None" while the rows stay in closed tier folds, which is the p1-r9 symptom again.
- **Fix:**
  - Follow `#backlog-by-tier&debt=owed,report&repo=example-org%2Fwidgets&group=none` on load, from the Issues side and from the Pull requests side.
  - Assert that the shown keys are `widgets#5`, `#8` and `#14`, in the `none` box.
  - For the saved view and `#group=size`, assert which box holds the rows.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The menu-count test passes when a filter's counts wrongly include its own chosen values or drop the search

(P2): the menu-count test passes when a filter counts itself**
- **Where:** `tests/unit/test_triage_filters.py:1512-1534`, code at `filters.py:883`.
- **Gap:** R10 says the bracketed number uses the search and the *other* filters. The test opens State with nothing chosen. After choosing "not done" it checks only that same value, whose count is the same either way.
- **What survives:** `matches(it, on, n, d)` changed to `matches(it, on, n)`. On a first visit the State menu would then show "done 2 (0)" instead of "2 (2)". Dropping the search from the count also survives.
- **Fix:** Under the starting filter, open State and assert all three values: `11 (11)`, `1 (1)`, `2 (2)`. Add a case with a search.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The move of old pull request memory is not tested with the old default sort or with existing memory on that side

(P2): the move of old memory is tested only with a sort both sides have**
- **Where:** `tests/unit/test_triage_filters.py:1164`, code at `filters.py:1318` (`move`).
- **Gap:** The remembered entry uses `oldest`. The usual old entry has `priority`, the old default, which the Pull requests side lacks. R12 says it is read as "as listed" with no message.
- **What survives:**
  - Keeping the raw sort, which shows "Left out … sort priority" to exactly those readers.
  - Dropping the `to.read("filters") === null` guard, so the move overwrites filters already remembered for pull requests.
  - Dropping a moved view's valid sort.
- **Fix:** Seed `{f: {ci: ["fail"]}, sort: "priority"}` and assert no note and the sort `listed`. Add a case where the Pull requests memory already exists, and a moved view sorted by `oldest`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No test that an address whose only filter is the shared `repo` opens the Issues side

(P2): an address whose only filter is `repo` is not in the side table**
- **Where:** `tests/unit/test_triage_filters.py:1109-1113`, code at `filters.py:1272` (`onlyOf`).
- **Gap:** `repo` is the one filter both sides have, and an Issues address carries no `show`. Clearing State and filtering by repo gives `#sort=priority&repo=…`, which must open Issues.
- **What survives:** Removing `&& !first.has(n)` from `onlyOf`. That copied address then opens Pull requests.
- **Fix:** Add `["#repo=example-org%2Fwidgets&sort=priority", "issues"]` to the table.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · No test that switching away after arriving by `#prs` drops the anchor, so a reload could open the wrong side

(P2): leaving the Pull requests side after arriving by `#prs` is not tested**
- **Where:** `tests/unit/test_triage_filters.py:1744`, code at `filters.py:1357`.
- **Gap:** The reload test uses the switch only to go *to* Pull requests, from an address with no anchor.
- **What survives:** Changing `s.address()` to `s.address(true)` in the switch handler. The address keeps `#prs`, so a reload or a copy turns back to Pull requests although the reader had chosen Issues.
- **Fix:** Load `#prs`, switch to Issues, load the resulting address and assert the side is `issues`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The "most severe" and "newest" sort checks use data where a sort that ignores severity or date passes

(P2): the "most severe" and "newest" sorts are checked on data that cannot tell them apart**
- **Where:** `tests/unit/test_triage_filters.py:1299-1302`, code at `filters.py:424` and `:431`.
- **Gap:** In the `core` group the expected "severity" order equals the priority order, and "newest" equals the reversed numbers.
- **What survives:** "Most severe" ignoring severity, and "newest" ignoring the filing date. Both sorts are new in R4.
- **Fix:** Check them in the `none` grouping, where the current fixture already separates them, or give a late-ranked issue a high severity and a low-numbered one a late date.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · No test that the Issues side's other sections hide on the Pull requests side, or that authored ones stay on both

(P2): no test checks that the other Issues sections hide on the Pull requests side**
- **Where:** `tests/unit/test_triage_filters.py:1082-1086`, code at `filters.py:1172` (`api.display`).
- **Gap:** The side tests look at rows and bars only.
- **What survives:** Hiding only the sections that hold rows. Debt, for example, then stays visible on the Pull requests side, against R1.
- **Fix:** After the switch, assert that every `div[data-side="issues"]` is hidden and every `div[data-side="prs"]` shows, then the reverse. Include an authored section and assert it shows on both sides.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · "Group by" in the Views menu, the only way to group at 390px, has no test

(P2): "Group by" in the Views menu on a phone has no test**
- **Where:** `tests/unit/test_triage_filters.py:873`, code at `filters.py:1029` (`viewMenu`).
- **Gap:** At 390px the group select is hidden, so this menu is the only way to change the grouping (R16). The narrow-bar test covers only the sort.
- **What survives:** Disabling that block completely.
- **Fix:** On the sided page, make the group select report no client rects, open Views, pick "Theme", and assert the theme container shows, the select follows and the focus returns to Views.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · An unknown grouping in an address, and a side switch during a pending search, have no test

(P3): two failure paths of the new state have no test**
- **Where:** `filters.py:558` and `:1187`, and `filters.py:1172` with `api.leave`.
- **Unknown grouping:** Both places that name an unknown grouping can lose their note. An address with `group=repo` opened in a one-repo scope would then be ignored silently.
- **Search still being typed:** Removing `cancelTyping` from both `display` and `leave` leaves `test_triage_filters.py` green. The hidden side's delayed write then replaces the address of the side that shows.
- **Fix:** Load `#group=zzz` and `#filter=none&group=zzz` and assert the note and the tier grouping. Type a search, switch side before the delay ends, let it settle, and assert the address is still the Pull requests one.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · The test that claims empty groups come back has no empty group in its fixture

(P3): a test claims to cover empty groups, but its fixture has none**
- **Where:** `tests/unit/test_triage_filters.py:1346`, code at `filters.py:672`.
- **Gap:** The message says "back, the empty ones too", yet all eight groups of `scope()` hold an issue.
- **What survives:** Hiding an empty tier while nothing filters, against R11.
- **Fix:** Add an empty tier to the page. Assert that it shows unfiltered, hides under a filter and is not counted in "groups have no match".

<!-- fr:journal kind=finding scope=plan id=l-tests-r11 created=2027-01-02T08:21:23+00:00 state=open review_scope=in -->
### l-tests-r11 · finding [open] (reviewer: in scope) · Grouping pull requests by merge conflicts is untested and no fixture pull request conflicts

(P3): grouping pull requests by merge conflicts is not tested**
- **Where:** `tests/unit/test_triage_filters.py:1278-1283`, and `scope()` in `tests/unit/test_triage_issue_list.py:132`.
- **Gap:** Only CI and repo are exercised, and neither fixture pull request conflicts.
- **What survives:** Putting every pull request in the "no conflicts" fold.
- **Fix:** Make one fixture pull request conflict, group by `conflicts`, and assert each row's fold.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2027-01-02T08:21:23+00:00 -->
### lens-review-1 · review · Lens review: docs-accuracy, security, simplicity and tests; 24 findings, all fixed

One fresh reviewer per lens over the whole diff at f5b89a775d. The security lens found no security defect and one ordinary one. One fix-check round (f5b89a775d..9cd87c936c) by LensFixChecker found all 24 fixed and nothing new; it broke the code 23 ways and a test failed each time.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md:155-157 says an issue's address brings it into view, but the new starting filter hides a done issue's row and the position reads "not in the list"

9cd87c936c; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage.md:122-123 says Unranked and every tier are always there, but an empty one is hidden under any filter, the starting one included, and is not in the "no match" count

9cd87c936c; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-triage.md:190-196 offers repo grouping on both sides and the Pull requests repo filter without saying they exist only in a scope of several repos

9cd87c936c; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: Moving old pull request filters and saved views deletes them when the browser refuses the new storage write

2d0063d687; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: Leaving a side is cleaned up in both api.leave and display(false), and all four callers must pair leave with show

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: group_boxes(taken=) gives Pull requests folds two id patterns and ties them to the Issues side's groupings

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: issue_groups and pr_groups restate the filters' ids and names, and the several-repos test is written seven times

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: The distinct total and matching count is written three times in FILTER_SCRIPT

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: _page uses the string "bar" as a flag and branches on the page twice

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: The backlog builder and _group recognise tiers by parsing the backlog-tier- id prefix

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: issue_group repeats classify's definition of unranked, which the masthead count still uses

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: repo_value, ROWS_BOX, the count pill CSS, the ancestor walks and ORDERS.listed duplicate existing code

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: The names fbar-group and named each mean two different things in the filter script

19174e7b3a; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test follows a link or view that changes the grouping and checks where the rows are, the Debt link included

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The menu-count test passes when a filter's counts wrongly include its own chosen values or drop the search

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The move of old pull request memory is not tested with the old default sort or with existing memory on that side

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No test that an address whose only filter is the shared `repo` opens the Issues side

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: No test that switching away after arriving by `#prs` drops the anchor, so a reload could open the wrong side

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The "most severe" and "newest" sort checks use data where a sort that ignores severity or date passes

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: No test that the Issues side's other sections hide on the Pull requests side, or that authored ones stay on both

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: "Group by" in the Views menu, the only way to group at 390px, has no test

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: An unknown grouping in an address, and a side switch during a pending search, have no test

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: The test that claims empty groups come back has no empty group in its fixture

b97133b245; LensFixChecker found it fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r11-resolved created=2027-01-02T08:21:23+00:00 state=fixed resolves=l-tests-r11 -->
### l-tests-r11-resolved · finding [fixed] · resolves l-tests-r11: Grouping pull requests by merge conflicts is untested and no fixture pull request conflicts

b97133b245; LensFixChecker found it fixed.
