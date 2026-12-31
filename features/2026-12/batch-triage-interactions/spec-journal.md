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
