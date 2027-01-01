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
