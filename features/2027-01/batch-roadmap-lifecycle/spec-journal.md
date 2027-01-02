<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-lifecycle

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T08:49:05+00:00 input=true -->
### brief · discovery · Batch roadmap-lifecycle: super-fr#2316 (S7) and super-fr#2317 (S8)

Batch title: Roadmap: lifecycle, dependencies and downstream impact. Two issues, one pull request.

super-fr#2316, Triage experience: S7 roadmap-lifecycle. Body: Show stage-specific progress from exploration through verification and completion. Expand workstreams without inflating initiative counts. Preserve stage while parked and distinguish merged from verified.

super-fr#2317, Triage experience: S8 roadmap-dependencies. Body: Inspect prerequisites, downstream impact and affected workstreams. Distinguish satisfied, blocking, unknown and proposed links, with evidence. Neither a common wave nor a suggestion proves a dependency.

Note: Coordinate the graph contract with #2322 before implementing the view. Keep S6 as the published chart prerequisite.

Why these belong together: Both views inspect the same workstreams after S6. Check fr epic child for both #2316 (S7) and #2317 (S8) before work; require both ready. Follow the published triage-experience chart, cite both child anchors and cover both in the spec, acceptance and browser walk. Retain stages through parking, separate merge and verification, avoid double counting, and distinguish proposed, blocking, satisfied and unknown links with evidence. Coordinate the dependency contract with #2322. Verify each issue independently in the same run and PR; include both closing references. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=intake created=2027-01-02T08:49:05+00:00 -->
### intake · discovery · Both children are ready, and the contract of super-fr#2322 is in the branch

`fr epic child` names #2316 as triage-experience#S7 and #2317 as triage-experience#S8; `fr epic check --ready` passed for both. The branch holds e5d672b899 (roadmap-priority) and 210a47660f (epic-relationships). `fr run start --issue` and a spec's `epic:` key each take one child, so the run and the front matter name S7 and the spec text cites S8.

<!-- fr:journal kind=decision scope=spec id=two-views created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### two-views · decision · A Priority / Lifecycle switch on Roadmap, Priority the default

Round 1 question 1. Not taken: stages on today's cards with no second view; grouping Roadmap by stage instead of rank.

<!-- fr:journal kind=decision scope=spec id=six-stages created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### six-stages · decision · Exploring, Planned, Building, In review, Merged, Verified

Round 1 question 2. Not taken: a Specified stage read from specs; a shorter four-stage ladder.

<!-- fr:journal kind=decision scope=spec id=main-stage created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### main-stage · decision · The main stage is the least advanced workstream under way

Round 1 question 3; with none under way, the earliest unfinished stage. Not taken: the most advanced stage; the least advanced of all.

<!-- fr:journal kind=decision scope=spec id=verified-proof created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### verified-proof · decision · Only a recorded pass of a post-merge gate proves work verified

Round 1 question 4. Other merged work stays Merged and says why. Not taken: counting a merged pull request with no gate as verified; counting a closed issue as verified.

<!-- fr:journal kind=decision scope=spec id=held-gate-open created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### held-gate-open · decision · A known held gate keeps an initiative out of Completed

Round 1 question 5. This changes the merged rule of 2027-01-batch-roadmap-priority. Verification that is not recorded does not hold it. Not taken: requiring recorded verification; leaving the rule as it is.

<!-- fr:journal kind=decision scope=spec id=chart-links-only created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### chart-links-only · decision · Dependencies come from chart links, with direct and indirect impact

Round 1 question 6. Suggestions stand apart. Not taken: direct links alone; also listing batch order.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy, nothing owed after the merge

Round 1 question 7: scenarios over the installed build and a browser walk of both views, gate developer. Not taken: a tester walk after the merge; a live strategy.

<!-- fr:journal kind=decision scope=spec id=closed-and-unknown created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### closed-and-unknown · decision · Closed and Unknown are shown beside the six stages

456 of 689 closed issues of the live scope have no merged pull request in the facts. Calling them Merged or Verified would claim what nothing shows, so they read Closed and say why.

<!-- fr:journal kind=decision scope=spec id=one-rule-for-links created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### one-rule-for-links · decision · The page uses fr.epic.links in process, not its JSON

super-fr#2322 defined the contract with one engine behind the text and the JSON. Roadmap already holds the parsed charts, so it calls that engine and has the same states as `fr epic check --ready`. Where no chart was read, the links the published indexes disclose stand in.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2027-01-02T08:49:05+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Unread charts, labels, specs and issue states must read as unknown, never as satisfied, verified or absent

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-02T08:49:05+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Chart text and the names of unpublished charts reach new markup on a page

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-02T08:49:05+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The skill and two guides explain what proves each stage and each link state
