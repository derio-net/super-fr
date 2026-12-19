<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-report-links--quiet-report-links

<!-- fr:journal kind=repro scope=debug id=report-links created=2026-12-19T16:49:36+00:00 -->
### report-links · repro · Quiet reports send moved artifacts to the product ref (#2116)

Reported for detached CI: render acceptance report with --link-mode github using a matrix with spec, journal and code references after a quiet move. The report succeeds but the product tree no longer contains the spec or journal. Check both HTML and Markdown destinations against synthetic git trees.

<!-- fr:journal kind=root-cause scope=debug id=product-only created=2026-12-19T16:50:00+00:00 -->
### product-only · root-cause · Both report formats discard the placement before linking

Logical.path_view returns repo-shaped IDs so checkers can compare refs. LinkBuilder treats those IDs and historic path refs as product files and selects the requested product ref for every own-repo URL. Archive probing below the product checkout cannot locate the moved files. Resolve these paths through the reader layout, retaining the product and sibling paths for code.

<!-- fr:journal kind=finding scope=debug id=current-links created=2026-12-19T16:54:05+00:00 state=fixed -->
### current-links · finding [fixed] · Resolve moved artifacts before building GitHub URLs

The mixed-reference regression in test_acceptance_report_quiet.py expects both formats to address the actual product, sibling and fr trees, including anchors and a plan directory. The old builder sent every own link to the product. LinkBuilder now uses the same reader layout as the logical view, following former IDs, paths, the old root and archived names. Ruff and 143 focused tests passed in isolation.

<!-- fr:journal kind=review scope=debug id=report-review created=2026-12-19T17:15:12+00:00 -->
### report-review · review · Rechecked published destinations and fixed both remaining pre-conversion references

ReportReview identified three defects on 365bd9930c3b but its preset could not return a fenced block. The three original findings are recorded separately by name. Replacement native review DebugReportRecheck examined b908be425492, confirmed the original corrections and found two additional in-scope physical-path defects. The synthetic regression now checks the same row before and after publishing a conversion.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T17:15:12+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Former physical feature paths fall back to the product branch after conversion even when the moved artifact has a known alias.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T17:15:12+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Raw published ledger references are excluded from the old-branch lookup and incorrectly linked to the product branch.

<!-- fr:journal kind=finding scope=debug id=physical-spec created=2026-12-19T17:15:12+00:00 state=fixed -->
### physical-spec · finding [fixed] · Follow former feature paths to the published spec, journal and shared evidence.

Independent probes on b6ad3bf5 exposed product links for these physical names. The layout now resolves former spec and journal ids and shared paths. An existing product file still wins a collision. Twelve independent cases passed on b908be425492.

<!-- fr:journal kind=finding scope=debug id=published-tree created=2026-12-19T17:15:12+00:00 state=open review_scope=in -->
### published-tree · finding [open] (reviewer: in scope) · Resolve GitHub destinations against the published fr tree rather than a temporary conversion or unpushed checkout.

<!-- fr:journal kind=finding scope=debug id=directory-separators created=2026-12-19T17:15:12+00:00 state=open review_scope=in -->
### directory-separators · finding [open] (reviewer: in scope) · Normalize trailing slashes on archived and live plan directory references before layout lookup.

<!-- fr:journal kind=finding scope=debug id=renamed-plan created=2026-12-19T17:15:12+00:00 state=open review_scope=in -->
### renamed-plan · finding [open] (reviewer: in scope) · Follow formerly.plans when a row cites a renamed plan by its former clean placement path.

<!-- fr:journal kind=finding scope=debug id=moved-python created=2026-12-19T17:15:12+00:00 state=fixed -->
### moved-python · finding [fixed] · Resolve test names in the moved Python file for both level chips and evidence.

The independent regression linked a Python test name rather than its definition. The anchor resolver now reads the target of the link. A published definition at line 3 is tested against an unpushed edit placing it at line 1.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T17:15:12+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Former physical feature paths fall back to the product branch after conversion even when the moved artifact has a known alias.

Resolve the path below the historical directory through the layout before selecting its published spelling. Both formats now follow a raw feature path into shared evidence on the converted branch.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T17:15:12+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Raw published ledger references are excluded from the old-branch lookup and incorrectly linked to the product branch.

Ask the layout for the after-merge record, distinct from its original journal. The test verifies both files in the old tree and checks the linked journal contents following conversion.

<!-- fr:journal kind=finding scope=debug id=published-tree-resolved created=2026-12-19T17:15:12+00:00 state=fixed resolves=published-tree -->
### published-tree-resolved · finding [fixed] · resolves published-tree: Resolve GitHub destinations against the published fr tree rather than a temporary conversion or unpushed checkout.

Use the fetched placement view for logical and physical lookup. For unconverted branches index published names by the files the reader layout finds. Assert the resulting destinations against actual Git objects, including an unpublished checkout change.

<!-- fr:journal kind=finding scope=debug id=directory-separators-resolved created=2026-12-19T17:15:12+00:00 state=fixed resolves=directory-separators -->
### directory-separators-resolved · finding [fixed] · resolves directory-separators: Normalize trailing slashes on archived and live plan directory references before layout lookup.

Strip the final directory separators before layout lookup. The mixed row tests both roots, archived and live, with and without a slash.

<!-- fr:journal kind=finding scope=debug id=renamed-plan-resolved created=2026-12-19T17:15:12+00:00 state=fixed resolves=renamed-plan -->
### renamed-plan-resolved · finding [fixed] · resolves renamed-plan: Follow formerly.plans when a row cites a renamed plan by its former clean placement path.

Re-resolve the physical plan's id through the layout and keep the path within the plan. A renamed phase file and its logical plan are verified against the fetched tree.
