<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-triage-interactions--triage-interactions

<!-- fr:journal kind=discovery scope=plan id=p1-page-sizes created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-page-sizes · discovery · Page sizes on the live scope (909 issues), before and after the records (phase 1)

Rendered network-free from a copy of the live scope's state (scratch, never written to),
bytes before (d0e0552 base) -> after (phase 1 head):
overview 693,777 -> 1,870,838 (+1.18 MB); issues 1,589,699 -> 2,478,609 (+0.89 MB);
batches 1,544,372 -> 2,577,767 (+1.03 MB); origins 968,900 -> 2,016,270 (+1.05 MB);
architecture 216,118 -> 589,014 (+0.37 MB); history 1,342,355 -> 2,193,933 (+0.85 MB).
Issues grows more than the spec's "less than 0.5 MB": its backlog tiers hold the closed
judged issues as rows too, so its templates are few (28), but every row's record now
carries the values list, the source line and the heading the summary hides.

<!-- fr:journal kind=discovery scope=plan id=p1-chrome-closed-details created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-chrome-closed-details · discovery · Chrome keeps the boxes of what a closed details holds (phase 1)

In Chrome an element inside a closed `details` still returns a client rect (its slot is
only `content-visibility: hidden`); only `checkVisibility()` says it is not shown. The
inspector's "shown" test uses `checkVisibility`, and the node stub now behaves like Chrome
so the j/k test catches the difference.

<!-- fr:journal kind=decision scope=plan id=p1-scroll-restoration created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-scroll-restoration · decision · The address script owns scroll restoration (phase 1)

Closing an inspector the page opened goes back in the history, and Chrome restored the
scroll position of that entry, moving the page. `ADDRESS_SCRIPT` sets
`history.scrollRestoration = "manual"` and keeps the position in the entry's state on
`pagehide`, restoring it itself on a reload or a step back into the page (R8, R9).

<!-- fr:journal kind=decision scope=plan id=p1-no-pills-in-records created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-no-pills-in-records · decision · A record states stages as text (phase 1)

The issue- and batch-stage pills are styled only on Overview and Issues; on the other
pages a pill in the inspector showed unstyled. Records write the stage as text ("the
batch is merged"), which also keeps the batch's stage worded as the batch's (R4).

<!-- fr:journal kind=decision scope=plan id=p1-no-controls-without-records created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-no-controls-without-records · decision · A page with nothing to inspect gets no inspector controls (phase 1)

The published Batches copy carries the shell script but no template and no marker; the
inspector builds no panel, Keys button or key list there (R20, R22). Every rendered page
holds records, so every page of the scope still has the Keys button (R11).

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-bites created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-scenario-bites · discovery · The interactions scenario fails on a planted defect (phase 1)

tests/scenarios/triage-interactions.sh (test_triage_interactions) was run against two
planted defects while written, each reverted: a batch's stage worded without "the batch
is" failed "a batch's stage is the batch's", and a published copy left with its
templates failed "the published copy has no template and no marker". The filter bar's
checks are left to phase 2.

<!-- fr:journal kind=discovery scope=plan id=p1-link-row-browser-checks created=2026-12-31T09:38:33+00:00 phase=1 -->
### p1-link-row-browser-checks · discovery · triage-inspect-link, phase-1 part, seen in the browser (phase 1)

With no filter bar yet, the browser drove: an unknown key (message and the link to
Issues), an address opening an issue in a closed tier, browser Back closing and Forward
reopening, an anchor followed with the inspector open (it stays open, the address keeps
the inspected issue after the anchor), closing after that anchor (replaced, the page did
not move), a Batches reload keeping the issue and the scroll, a revealed card not saved,
an address opening a History wave row, and Next adding no history step. Shots in the
scratch directory below, names as these interactions.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-31T09:38:33+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a check-and-evidence task: every defect it found was fixed in the inspector with its own failing test first, so there was nothing left to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Reload and Back from another page lose the scroll position on every page but Batches; the pagehide state write does not survive (phase 1)

**p1-r1 · high · :85-91, :133 · in (regression, breaks R9)**
- **Problem:** a reload, or coming back from the forge, loses the scroll position on every page but Batches.
- **Sequence:** scroll Origins to y=6290 and reload; it lands at 0. Following a link to an http page and pressing Back also gives 0. Overview, Issues, Architecture and History do the same. The pre-change pages restore the exact position in all 12 cases.
- **Cause:** `scrollRestoration = "manual"` turns the browser's restore off. The replacement writes `y` with `replaceState` in `pagehide`. That write runs, but after the reload `history.state` is `{fr:1}` with no `y`. Batches survives only through its own localStorage copy.
- **Why tests pass:** the node stub keeps the `pagehide` write, so `test_the_browser_restores_no_position_and_a_reload_restores_the_one_left` is green while the feature is broken.
- **Fix:** save `y` while the page is alive (debounced on scroll), or keep `auto` and use `manual` only around fr's own step back. Make the stub drop `pagehide` writes and correct the module docstring.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · Back from another page is treated as a reload, so an anchor or inspected issue in a closed section is not shown again (phase 1)

**p1-r2 · medium · :76, :134, :641 · in (regression, breaks R8/R19)**
- **Problem:** Back from another page is treated as a reload, so an anchor or inspected issue inside a closed section is not shown again.
- **Sequence:** open `overview.html#batch-<x>` for a card in a closed fold, follow a link to the forge, press Back. The fold and card are closed and y is 0. Before the change the card was open at the same height.
- **Same for issues:** with `issues.html#inspect=<key>` in a closed tier, the inspector returns but says "not in the list".
- **Spec:** it exempts only a reload.
- **Fix:** keep `back_forward` apart from `reload`; open the sections around the target on it, then restore the saved position.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · j/k and Previous/Next loop where a key repeats in the list, and the position text is wrong there (phase 1)

**p1-r3 · high · :371-377, :443-444 · in (R10)**
- **Problem:** with the inspector open, `j`, `k`, Previous and Next find the current place by the first item with that key. A list that repeats a key loops.
- **Measured:** Issues with sections open returns to its start after 3 presses (1488 stops, 888 distinct issues). Overview loops between stops 6 and 8 of 66. Batches with all cards open loops from stop 110. Everything after the loop is unreachable, and the "N of M" text is wrong for a later occurrence.
- **Fix:** take the position from `now.item`, and use the key only when that item is gone. Add a node test with a key repeated non-adjacently (a, b, a, c); the current fixture has none.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Closing focuses and holds the first occurrence of the key instead of the item that was used (phase 1)

**p1-r4 · medium · :403 · in (R3, R12)**
- **Problem:** closing uses `firstOf(now.key, true)` before `now.item`, so focus goes to the first occurrence of the key, not the one used.
- **Measured on Overview:** opening a later occurrence with Enter and pressing `Esc` put the focus 983px above the window, and the used item moved from 467 to 235px. On Origins the used item moved 64px on close.
- **Fix:** prefer `now.item` while it is shown.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The used item drifts during a drag because each step's rounding error adds up (phase 1)

**p1-r5 · medium · :304-311, :604-606 · in (R3, "the drag does the same")**
- **Problem:** the item drifts while the edge is dragged. Each pointer move measures again and corrects by a rounded scroll, so the error adds up.
- **Measured:** on Issues the item went 356 → 289 → 214 → 139px over three 300-step drags. On Overview it went 363 → 292px.
- **Fix:** record the item and its height once at `pointerdown`, and correct every step against that. Do the same for a run of arrow keys.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Esc, j, k and ? do nothing while the width separator has focus (phase 1)

**p1-r6 · medium · :556 · in (R8, R11)**
- **Problem:** all page keys are dead while the width separator has focus. After setting the width with the arrow keys, `Esc`, `j` and `?` do nothing. R8 says `Esc` always closes, and a separator is neither a text field nor a menu.
- **Fix:** drop the `t === edge` exclusion. The edge's own handler already calls `preventDefault` on the keys it uses.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · On a phone a same-page link inside the inspector scrolls the covered page and its target stays hidden (phase 1)

**p1-r7 · medium · `ADDRESS_SCRIPT`/`INSPECT_SCRIPT`, no handling of `fr:anchor` in the covering view · in (R7, R19)**
- **Problem:** on a phone, a same-page link inside the inspector looks dead. On Overview at 390px, tapping a record's batch link scrolls the hidden page from 2506 to 44014 while the inspector still covers the target. The reader also loses their place for Back.
- **Also affected, by reading:** Origins' "duplicate of" links, and any such link in full width on a wide window.
- **Fix:** when an anchor is announced while the inspector covers the page, close it or leave full width. R19 says the inspector stays open, so record that choice for the covering view.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · In full width Tab and / move the focus to controls hidden behind the panel (phase 1)

**p1-r8 · medium · :595-601, :664 · in (R12)**
- **Problem:** in full width the page is covered but still focusable. After the top bar, each of the next 14 Tab stops I recorded was hidden behind the panel. `/` focuses the covered search field, so typing goes where nobody sees it.
- **Fix:** make `main` inert in full width, and have `/` leave full width first.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Enter on Next or Previous moves the focus off the button, so it works only once (phase 1)

**p1-r9 · low · :463 · in (R12)**
- **Problem:** Enter on Next works once, then focus jumps from the button to the record body, and a second Enter does nothing. Previous uses the same code.
- **Fix:** keep focus on the button when it started the step, unless it became disabled.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · A temporary window resize shrinks the inspector width for the rest of the visit (phase 1)

**p1-r10 · low · :632-635 · in (R6)**
- **Problem:** a temporary window resize loses the width. 1008px became 665 at a 950px window and stayed 665 back at 1440, while storage still held 1008.
- **Fix:** keep the wanted width apart from the clamped one.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · A closed original's record leaves out the duplicates the ranking holds (phase 1)

**p1-r11 · low · `records.py`:385 · in (R4)**
- **Problem:** an original's duplicates are listed only while the original is open. That rule came from the old row. The inspector now shows closed originals too and omits what the ranking holds: 5 of the 6 judged duplicates in the live copy have a closed original.
- **Fix:** list them for a closed original in the record.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · An inspected link looks the same with and without keyboard focus (phase 1)

**p1-r12 · low · :700 · in (R12)**
- **Problem:** the mark on an inspected link hides its focus. `.inspected` sets the same 2px outline whether or not the link has focus; the computed styles are identical. Rows are fine, because the focus ring is on the summary.
- **Fix:** give `a.inspected:focus-visible` a distinct ring.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · The live region sits in the hidden panel, so the first issue opened may not be announced (phase 1)

**p1-r13 · low · :238-243, `announce` · in (R12)**
- **Problem [INFERENCE, no screen reader run]:** the first issue opened may not be announced. The live region sits inside the panel, which is `hidden` until the same task that sets its text, and screen readers often miss that.
- **Fix:** append the live region to `body`, outside the panel.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · Issues grows 0.89 MB against the spec's 0.5 MB, mostly from headings, values and source lines repeated in rows (phase 1)

**p1-r14 · low · `records.py`:123-157 · in (cost against the spec's estimate)**
- **Problem:** Issues grew 0.89 MB where the spec says under 0.5 MB.
- **Where it goes, over 886 rows:** hidden headings 255 KB, value lists 225 KB, source lines 92 KB. The 28 templates take only 34 KB.
- **Fix:** do not write the heading and source line into rows; let the script build them from the summary and one page-level source. Otherwise correct the spec's figure.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · An Origins record shows a dash for a related PR the sources do not hold (phase 1)

**p1-r15 · low · `origins.py`:854 · in (R4)**
- **Problem:** an Origins record shows "Related PR —" when there is none. R4 says a value the sources do not hold is left out.
- **Fix:** add the row only when there is a related PR.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · Narrowing the window below 900px with an issue open drops the focus to the body (phase 1)

**p1-r16 · low · :632-635 · in (R12)**
- **Problem:** narrowing the window below 900px with an issue open drops the focus to `body`, because the list becomes inert and nothing moves the focus in.
- **Fix:** call `into()` when the layout switches to the covering view.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · After stepping with j/k or Next/Previous while the panel covers the page, closing or leaving full width leaves the used, focused item far outside the window (phase 1)

**p1-r17 · medium · `inspector.py`:562, with :507 and :703 · regression from this fix (R7, R12)**
- **Problem:** after stepping while the panel covers the page, closing puts the focus on an item far outside the window.
- **Cause:** `step` now scrolls the item into view only when the page is not covered. `close` then focuses it with `preventScroll`, and leaving full width doesn't bring it into view either.
- **Sequence:** on Overview at 390px with the sections open, open an issue, press `j` 25 times, then `Esc`.

| Case | Focused item, before the fix | Focused item, at HEAD |
|---|---|---|
| Overview, 390×844, then `Esc` | 758px | 3399px |
| Overview, full width, 900px high, then `Esc` or leaving full width | 720px | 2617px |
| Issues, 390×844, then `Esc` | 523px | 882px |

- **Impact:** the reader sees the old place in the list, with no mark or focus visible. Next and Previous go through the same `step`.
- **Fix:** when the covering view ends by a close or by leaving full width, and the used item is outside the window, call `scrollIntoView({ block: "nearest" })` on it. This also covers an item that moved away when the window was narrowed. Dropping the `!covered()` condition restores only the old stepping behaviour. Add a test that steps while covered and then closes.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · An issue reopened by Forward or Back takes the first occurrence of its key, so the position text and the focus on close are wrong for a later occurrence (phase 1)

**p1-r18 · low · `inspector.py`:764 · left over from p1-r3 and p1-r4 (R3, R8, R12)**
- **Problem:** an issue that Forward or Back opens again uses the first occurrence of its key, not the item it was opened from.
- **Sequence:** on Overview, open a later occurrence of a repeated issue, press `Esc`, go Forward, then press `Esc` again.
- **Measured:** the position text changes from "43 of 66" to "15 of 66". The second `Esc` puts the focus at -751px, above the window. Browser Back after an anchor followed on a phone uses the same line.
- **Fix:** remember the last used item after a close, and prefer it in the `fr:state` handler while it has the same key and is still shown.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · Back to an issue takes the first occurrence of its key once another issue has been used in between, because only one last-used item is remembered (phase 1)

**p1-r19 · low · `packages/fr/src/fr/triage/inspector.py`:779, with :320 · not a regression (R3, R8, R12)**
- **Problem:** only one last-used item is remembered, so Back to an issue takes the first occurrence of its key once another issue has been used.
- **Sequence:** on Overview at 1440px, click a later occurrence, follow an in-page link, press `j`, go Back, then press `Esc`.
- **Measured:** the position goes from "43 of 66" to "15 of 67", and the focus lands at -1217px, on another occurrence. It is the same before this fix. On a phone, following an anchor, opening and closing another issue and then going Back also ends on the wrong occurrence.
- **Fix:** keep the last-used item per key, for example in a `Map` set in `show`, and have `used(k)` read it while the item is still shown.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · Browser Back that closes the covering inspector now scrolls the page to the item even when the reader took no step, against R8 (phase 1)

**p1-r20 · low · `packages/fr/src/fr/triage/inspector.py`:515 · regression from this fix (R8)**
- **Problem:** browser Back now moves the page even when the reader took no step. R8 says Back and Forward do not move the page.
- **Sequence:** on Overview at 390×844, open an item further down, press `Esc`, scroll to the top, go Forward, then Back.
- **Measured:** `scrollY` goes from 0 to 5757. Before the fix it stayed at 0.
- **Fix:** for `close("history")`, call `bringIn` only when the used item changed or moved while the page was covered. That keeps the p1-r17 behaviour after a step.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r21 · finding [open] (reviewer: in scope) · A reload, the Batches page's own included, reopens a card the reader closed when the address names it or an issue in it, and the list below moves (phase 1)

**p1-r21 · low · `packages/fr/src/fr/triage/inspector.py`:158 and :807 · in (R9)**
- **Problem:** a reload reopens a card the reader has closed, when the address still names that card or an issue in it. Batches reloads itself every 30 seconds by default, so the card keeps coming back and pushes the list down.
- **Sequence:** on Batches at 1440px, open a card, click an issue in it, close the card, scroll just past it, and wait for the reload.
- **Measured:** the card is open again and `scrollY` is unchanged, but a card below it moved from 151 to 949px. Closing it again and reloading repeats this (694 to 1492px). With `#<card>` in the address, the shift is 283 to 1524px.
- **Origin:** without this fix the card stayed closed in both cases. The pages from before the feature did the same as now for an anchor, so only the inspected-issue case is new to the feature.
- **Fix:** see below.

<!-- fr:journal kind=finding scope=plan id=p1-r22 created=2026-12-31T13:42:33+00:00 phase=1 state=open review_scope=in -->
### p1-r22 · finding [open] (reviewer: in scope) · After Back or a move to another issue, a reload leaves the section an anchor had opened closed, and the scroll position is lost (phase 1)

**p1-r22 · low · `packages/fr/src/fr/triage/inspector.py`:148 and :158 · in (R9)**
- **Problem:** this is the case the author reported. When the address no longer names the anchor that opened a section, a reload leaves the section closed and the position is lost.
- **Sequence:** on Overview at 1440px, follow a batch link into a closed fold, press Back, then reload.
- **Measured:** `scrollY` goes from 14373 to 4613, the end of a page that shrank from 18560 to 5513px. Following an anchor and then opening an issue elsewhere loses it too (16764 to 6531).
- **Origin:** this fix neither causes nor changes it. I found it on Overview only; Batches had no closed fold with a visible card to try.

<!-- fr:journal kind=finding scope=plan id=p1-r23 created=2026-12-31T13:42:33+00:00 phase=2 state=open review_scope=in -->
### p1-r23 · finding [open] (reviewer: in scope) · On Origins, a reload or a return closes the leaderboard issue list (a details with no id) that holds the inspected issue, which then reads "not in the list", and the content below moves (phase 2)

**p1-r23 · medium · `packages/fr/src/fr/triage/inspector.py`:87 and :872, with `packages/fr/src/fr/triage/origins.py`:733 · in (R9)**

- **Problem:** the history entry records only `details` that have an id. The Origins leaderboards write their issue lists as plain `<details>` with no id. On a return the entry still counts as holding its sections, so nothing is revealed and the list stays closed. An inspected issue in such a list is then reported as "not in the list".
- **Sequence:** on Origins, open one of the per-PR issue lists, click an issue in it, then reload. Leaving for another page and pressing Back gives the same result, as does visiting `origins.html#inspect=<issue>` and reloading.
- **Measured at 1440px:** the list goes from open to closed, "8 of 8" becomes "not in the list", and the page shrinks from 16936 to 14227px. `scrollY` stays the same, so everything below the list moves up. At 390px the page shrinks from 20583 to 18021px.
- **Origin:** this fix introduces it. At `94838be11a` the same three sequences kept the list open and "8 of 8" at both widths, because a return revealed the issue again.
- **Reach:** 168 `details` on Origins have no id. The first occurrence of 332 issues is inside one, so those issues are affected. The only other `details` without an id in the rendered pages are the Issues rows, which open in the inspector instead of unfolding.
- **Fix:** give each list in `_naming` a stable, unique id built from the category and the PR reference. The entry then keeps it like any other section. Add a test that every `details` holding an inspectable link has an id.

<!-- fr:journal kind=decision scope=plan id=p1-extra-round-answered-by-delegate created=2026-12-31T13:42:33+00:00 phase=1 -->
### p1-extra-round-answered-by-delegate · decision · The extra check round was answered by the wave 40 orchestrator, not by the operator personally (phase 1)

The question about the review limit (request review-rounds-feat-batch-triage-interactions-e6a3614d44f6) was answered One more round by agent 9165, the wave orchestrator. The operator delegated it in his own session (turn 1609, 12-30 22:35): "if session reviewers ask for a 3rd review, you decide based on the context and answer them so they can continue." The delegation covers review-limit questions only.

<!-- fr:journal kind=decision scope=plan id=p1-return-restores-the-entry created=2026-12-31T13:42:33+00:00 phase=1 -->
### p1-return-restores-the-entry · decision · A return restores the sections and the position the history entry kept; only a visit reveals (phase 1)

Settles R9 for a reload and for a step back from another page. Following an anchor where the inspector covers the page gives way to the target: a phone closes the inspector and Back brings it back, full width goes back to its width (R19). The spec is corrected to say both.

<!-- fr:journal kind=discovery scope=plan id=p1-seen-at-head created=2026-12-31T13:42:33+00:00 phase=1 -->
### p1-seen-at-head · discovery · Two small things the reviewer saw on the final code (phase 1)

The inspector title is lighter (weight 500) for an issue with a row, because it wraps the summary title: phase 2 fixes it. A reload within about 150ms of the last scroll loses the position, because the position is saved by a 150ms timer: a known limit.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-31T13:42:33+00:00 phase=1 -->
### p1-review · review · Phase 1 review: 23 findings, 22 fixed and confirmed, one open for phase 2 (phase 1)

ReviewPhase1 read the whole phase and drove the UI itself: p1-r1 to p1-r16. Four fix checks by fresh agents confirmed them and raised p1-r17 to p1-r23. p1-r23 (Origins lists with no id) is filed against phase 2, which reworks Origins.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Reload and Back from another page lose the scroll position on every page but Batches; the pagehide state write does not survive (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: Back from another page is treated as a reload, so an anchor or inspected issue in a closed section is not shown again (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: j/k and Previous/Next loop where a key repeats in the list, and the position text is wrong there (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Closing focuses and holds the first occurrence of the key instead of the item that was used (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The used item drifts during a drag because each step's rounding error adds up (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Esc, j, k and ? do nothing while the width separator has focus (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: On a phone a same-page link inside the inspector scrolls the covered page and its target stays hidden (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: In full width Tab and / move the focus to controls hidden behind the panel (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Enter on Next or Previous moves the focus off the button, so it works only once (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: A temporary window resize shrinks the inspector width for the rest of the visit (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: A closed original's record leaves out the duplicates the ranking holds (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: An inspected link looks the same with and without keyboard focus (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: The live region sits in the hidden panel, so the first issue opened may not be announced (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: Issues grows 0.89 MB against the spec's 0.5 MB, mostly from headings, values and source lines repeated in rows (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: An Origins record shows a dash for a related PR the sources do not hold (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: Narrowing the window below 900px with an issue open drops the focus to the body (phase 1)

Fixed with a test that failed before; CheckPhase1 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: After stepping with j/k or Next/Previous while the panel covers the page, closing or leaving full width leaves the used, focused item far outside the window (phase 1)

Fixed with a test that failed before; CheckPhase1b confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: An issue reopened by Forward or Back takes the first occurrence of its key, so the position text and the focus on close are wrong for a later occurrence (phase 1)

Fixed with a test that failed before; CheckPhase1b confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: Back to an issue takes the first occurrence of its key once another issue has been used in between, because only one last-used item is remembered (phase 1)

Fixed with a test that failed before; CheckPhase1c confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: Browser Back that closes the covering inspector now scrolls the page to the item even when the reader took no step, against R8 (phase 1)

Fixed with a test that failed before; CheckPhase1c confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r21 -->
### p1-r21-resolved · finding [fixed] · resolves p1-r21: A reload, the Batches page's own included, reopens a card the reader closed when the address names it or an issue in it, and the list below moves (phase 1)

Fixed with a test that failed before; CheckPhase1d confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r22-resolved created=2026-12-31T13:42:33+00:00 phase=1 state=fixed resolves=p1-r22 -->
### p1-r22-resolved · finding [fixed] · resolves p1-r22: After Back or a move to another issue, a reload leaves the section an anchor had opened closed, and the scroll position is lost (phase 1)

Fixed with a test that failed before; CheckPhase1d confirmed it.
