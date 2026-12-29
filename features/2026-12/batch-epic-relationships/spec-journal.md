<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-relationships

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-29T22:49:46+00:00 input=true -->
### brief · discovery · Batch epic-relationships, issues 2322 and 2325

Batch `epic-relationships` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: Epic discovery: initiative links and optional parent-only publication

super-fr#2322. Epics: preserve cross-epic relationships and the initiative overview across sessions
Make the initiative overview and cross-epic dependencies discoverable from a child in a fresh session. Distinguish membership, related work and prerequisites.
Note: First priority after wave 39 alongside #2310. Agree the relationship contract with #2317; keep independent local views eligible. Check partial dependencies, unknowns, cycles and private charts.

super-fr#2325. fr-wayfinding: offer parent-only publication before an epic is split into children
fr-wayfinding explains how to publish a chart but does not offer a tracking parent when a validated chart has no children. Publication must stay optional, separate from rank and readiness, and unavailable under stealth.
Note: Open wave 40 alongside #2310, #2322 and #2307. Coordinate the publication section of fr-wayfinding with #2322. Verify decline, explicit approval, collection and later reuse of the same parent without publishing unintended children.

Why these belong together: One coherent wayfinding and discovery flow for #2322 and #2325. Preserve cross-epic relationships and the initiative overview from a child, distinguish membership, related work and prerequisites, and verify partial dependencies, unknowns, cycles and private charts. Coordinate with #2317 on the contract, not its UI. Offer parent-only publication for validated charts with no children or parent; cover decline, explicit consent, collection, reuse and stealth. Publication never implies rank or readiness. Keep #2307 separate. Verify each issue independently in the same run and PR; include both closing references. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=decision scope=spec id=q1-binding created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q1-binding · decision · A needs row binds when it names a decision of its chart

Question 1. Operator chose the recommended option: a row with no decision is a suggestion, shown and never blocking.

<!-- fr:journal kind=decision scope=spec id=q2-child-to-child created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q2-child-to-child · decision · A binding prerequisite is child to child

Question 2. A link to or from a whole epic is only a suggestion.

<!-- fr:journal kind=decision scope=spec id=q3-one-overview created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q3-one-overview · decision · At most one overview per chart

Question 3. Siblings are derived; nothing is written in the overview chart.

<!-- fr:journal kind=decision scope=spec id=q4-published-only created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q4-published-only · decision · The public index names only charts with a published parent

Question 4. Links to unpublished charts are counted, with no name and no reason.

<!-- fr:journal kind=decision scope=spec id=q5-index-line created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q5-index-line · decision · The contract is the local JSON and also the index's machine line

Question 5. The operator chose to add cross-epic needs to the hidden data line too, over the recommendation of local JSON alone. Accepted cost: an older fr reads those indexes as invalid. fr writes the new key only for charts that have relationships, so other indexes keep their bytes.

<!-- fr:journal kind=decision scope=spec id=q6-remember-decline created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q6-remember-decline · decision · A declined parent is remembered

Question 6. Recorded as a journal discovery; offered again only when the operator asks or the chart gains children.

<!-- fr:journal kind=decision scope=spec id=q7-real-charts-later created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q7-real-charts-later · decision · The real fr-operations charts are edited in a later session

Question 7. This run changes no real chart.

<!-- fr:journal kind=decision scope=spec id=q8-candidate created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q8-candidate · decision · Verified by the candidate strategy, no post-merge gate

Question 8.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-29T22:49:46+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The published index must not disclose unpublished charts

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T22:49:46+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The skill and the epic guide are half of the deliverable
