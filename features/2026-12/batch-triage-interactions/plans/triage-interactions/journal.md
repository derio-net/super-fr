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
