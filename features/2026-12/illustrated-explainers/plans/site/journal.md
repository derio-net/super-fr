<!-- fr:journal-schema=6 -->
# Journal: 2026-12-illustrated-explainers--site

<!-- fr:journal kind=discovery scope=plan id=mixed-section-sidebar-regression created=2026-12-18T12:40:29+00:00 phase=1 -->
### mixed-section-sidebar-regression · discovery · The mixed-section regression detects missing and misrouted sibling navigation (phase 1)

Ran the new regression with the pre-preview build-site.py and site files extracted from HEAD to scratch. It failed because guides/b.html had no sibling navigation. The approved preview passed: guide and reference sidebars list exactly their own relative sibling links in order, and mark the active page even when both sections have a page with the same basename. All 227 builder tests passed on the ended transition side.

<!-- fr:journal kind=discovery scope=plan id=illustrated-site-browser-walk created=2026-12-18T12:40:29+00:00 phase=1 -->
### illustrated-site-browser-walk · discovery · The pinned site build and browser walk passed (phase 1)

Built 36 pages using the pinned renderer and opened all seven screenshots. Separately verified that the portrait is static under reduced motion, a fresh phone viewport makes no portrait requests, keyboard input scrolls the wide table without moving the document, and rendering the illustrated omp guide directly preserves the Install heading and article content without site artwork.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-18T12:40:29+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

The approved builder already shares section grouping between the directory and sidebars and resolves the requested artwork before output; the new regression reuses the existing build fixture.

<!-- fr:journal kind=review scope=plan id=reading-review created=2026-12-18T12:44:54+00:00 phase=1 -->
### reading-review · review · Independent source and browser review found no defects (phase 1)

ReadingReview reviewed commit 2aea26970673 against the plan, checked the section routes, local assets, artwork selection and regression tests, and raised no findings. Its shell did not support fresh captures. BrowserReview separately ran the capture on the generated site and opened all seven fresh screenshots, including the sidebar destination, scrolling handoff and independent phone-table scroll. It found no issues and verified motion preferences, narrow requests and standalone content.

<!-- fr:journal kind=review scope=plan id=published-guidance created=2026-12-18T12:48:43+00:00 -->
### published-guidance · review · Published guidance agrees with the site builder

DocsAccuracy checked the touched guides and explainers, author guidance, shape and representative assets against the builder, templates and CSS. No findings.
