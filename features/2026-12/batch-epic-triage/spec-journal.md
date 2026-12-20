<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-triage

<!-- fr:journal kind=discovery scope=spec id=issue-2083 created=2026-12-20T15:31:27+00:00 input=true -->
### issue-2083 · discovery · Epics 3/4: collect trusted parent relationships, derive triage groups and warn on order

Part of #1658 under #1652. [Design H, plan 3 — R18, R20, R21](https://github.com/derio-net/super-fr/blob/fr/features/2026-11/epics-kind-and-verbs/spec.md). Depends on #2082. Reconcile this change with #1952 before choosing schema stamps: the spec's proposed numbers predate changes to facts and judgements. Use the next available versions, migrate compatibly and preserve driver history.

## Deliverable
- Collect parent and child refs/states and trusted epic index data. Bound forge reads to likely parents, honor intake trust and distinguish missing data from no children. Read older facts safely until recollection.
- Report closed parents with open children, parents whose children are all closed, and open epics not represented by a feature. An epic-backed feature derives membership from facts; reject mixed manual and derived membership, and explain unavailable epics.
- Warn when a scheduled child runs ahead of an unmet need not covered by an explicit batch dependency. Wave number is not a dependency. Do not silently schedule, close or relabel anything.

## Acceptance
Regression fixture: #1189 is **open again** after merged #1195. With a 200-PR window it was not settled; expanding to 1,000 made triage report it merged although #1191, #1192 and #1193 remained open. Parent status must survive either window. Test old data, untrusted indexes, request counts, derived groups and order warnings with both satisfied and unmet dependencies. Cover epic-triage. #1657 can then reuse grouping for other splits.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-20T15:31:27+00:00 decided_by=operator -->
### verification · decision · Retain the candidate strategy and developer gate

(Round 1 · question 1 of 1) How should #2083 be verified before merge?
Operator answer in omp ask: verification=candidate-developer. Extend tests/scenarios/epics.sh with offline fixture data, inspect the rendered board, run the bounded -n 2 tier and use tests: ci. This retains the existing epic-triage strategy; the preceding orchestration direction was not itself the answer.

<!-- fr:journal kind=discovery scope=spec id=current-stamps created=2026-12-20T15:31:27+00:00 -->
### current-stamps · discovery · Facts 25 and judgements 17 precede this work

Use 26 and 18, respectively, instead of reusing the design's historical stamps. No edits to live scope state.
