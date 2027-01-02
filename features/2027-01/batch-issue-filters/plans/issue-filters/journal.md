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
