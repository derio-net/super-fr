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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-20T15:37:31+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Define reconciliation of refreshed and carried cross-repository relationship evidence

A carried parent's complete list can contradict a newly reopened child or a changed parent. See triage/collect.py:815-821,955-962 and ghclient.py:300-306.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-20T15:37:31+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Define reopened-parent stage precedence when exhaustive child states are unavailable

A positive child hint and failed child read leave historical settlement unspecified in triage/stage.py:54-64 and triage/check.py:556.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-20T15:37:31+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Include epic-only judgement keys in the state visibility guard

triage/privacy.py:270-286 state_keys does not include features. An uncollected private epic could evade the public-state visibility check.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-20T15:37:31+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Add the enabled Test Plan section with an explicit nothing-to-walk declaration

The developer gate needs no post-merge action. spec.py:733-749 and run/deliver.py:1010-1035 recognize the explicit untagged declaration.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-20T15:37:31+00:00 -->
### spec-review · review · Independent spec review of relationship collection, state and board behavior

EpicSpec checked the operator verification decision, forge and trust boundaries, schemas, group and schedule consumers, design shape, candidate fixture and CI. Four in-scope findings s1 through s4.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-20T15:37:31+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · Check author-only index trust, cross-repository visibility and escaping of relationship data

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-20T15:37:31+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Check partial refresh conflicts, unavailable relationships and both PR-history windows

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-20T15:37:31+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Define reconciliation of refreshed and carried cross-repository relationship evidence

Specify fresh-over-carried precedence in both directions, conflicting links, failed refresh and partial refresh tests.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-20T15:37:31+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Define reopened-parent stage precedence when exhaustive child states are unavailable

Positive parent evidence with unknown children prevents historical settlement. Retain active PR stages and ordinary issue behavior.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-20T15:37:31+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Include epic-only judgement keys in the state visibility guard

Include epic-only keys in the privacy guard and test public state with private and unreadable references.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-20T15:37:31+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Add the enabled Test Plan section with an explicit nothing-to-walk declaration

Add an untagged Nothing to walk Test Plan step with the pre-merge evidence rationale.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-20T15:38:07+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-reopened-parent: developer
row_kinds:
  triage-reopened-parent: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-20T17:49:35+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk after merge: the installed offline candidate, rendered board inspection and CI cover this read-only change before merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
