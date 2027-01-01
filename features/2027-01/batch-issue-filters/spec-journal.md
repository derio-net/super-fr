<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-issue-filters

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:23:59+00:00 input=true -->
### brief · discovery · Issue super-fr#2313: Triage experience S4 issue-filters

Title: Triage experience: S4 issue-filters

Body: Separate issue and PR searches. Expose Not done, Awaiting live, parking reasons, duplicates and debt. Support grouping, sorting, OR within a filter and AND across filters, with total (matching) counts.

Batch brief: S4: separate issue and PR searches, show parking and debt, and make filter counts explicit. Deliver #2313 as the published triage-experience child S4 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Cover parking, awaiting live, debt, duplicates and the chart's filter and grouping semantics. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=earlier-words created=2027-01-01T21:23:59+00:00 -->
### earlier-words · discovery · What the operator asked for in the fr-operations exploration

From the fr-operations epic journal: the filters must be an OR within one filter; "I would like to easily see e.g. all issues that are NOT done", with counts such as "147 (33)", that is all (filtered); "The ones that are parked, why are they parked?"; and the search under Backlog by tier should not also act on Awaiting live and PRs. The ranked features list is S6's.

<!-- fr:journal kind=decision scope=spec id=two-sides created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### two-sides · decision · A switch between Issues and Pull requests, each with its own search, filters, sort and views

Operator, round 1 question 1. Old links to the PRs section or a CI filter open the pull request side. Not taken: two bars on one page; a separate page.

<!-- fr:journal kind=decision scope=spec id=one-list created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### one-list · decision · One list holds every issue once, with Group by; tier is the default grouping

Operator, round 1 question 2. Parked, Awaiting live, Duplicates and Owed are groups after the tiers, so a parked issue leaves its tier. Group by state, stage, theme, severity, size, kind, repo or nothing. Old section links still work. Not taken: separate sections with grouping of the backlog alone.

<!-- fr:journal kind=decision scope=spec id=not-done created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### not-done · decision · Three states, and a first visit hides only Done

Operator, round 1 question 3: Not done, Awaiting live, Done; the start shows the first two. Not taken: Not done alone at the start; everything at the start.

<!-- fr:journal kind=decision scope=spec id=parking-reason created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### parking-reason · decision · The parking reason is the ranking's note, else its detail, with no change to the ranking file

Operator, round 1 question 4. "No reason recorded" when both are empty. Filter by parked with or without a reason. Not taken: a new reason field with fixed values.

<!-- fr:journal kind=decision scope=spec id=debt-rows created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### debt-rows · decision · Owed issues and the debt report are rows with a Debt filter, and the Debt figures link to it

Operator, round 1 question 5. Not taken: figures only.

<!-- fr:journal kind=decision scope=spec id=counts-everywhere created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### counts-everywhere · decision · total (matching) on headings, groups and filter values, on Issues, Overview and Origins

Operator, round 1 question 6. The total alone while no filter is in use. Not taken: Issues only; headings only.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy and browser evidence, no gate

Operator, round 1 question 7.

<!-- fr:journal kind=decision scope=spec id=light-path created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### light-path · decision · One agentic phase, so the light path

The list, the sides and the counts share one script and the same rows, so none is reviewable apart.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2027-01-01T21:23:59+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · Which side and grouping an old address, view or anchor opens can only be caught by script tests

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:23:59+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Outside authors' issues and free ranking text reach new rows, and the address and storage steer more state

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2027-01-01T21:23:59+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · One bar becomes two and sections become groups; no second convention may remain
