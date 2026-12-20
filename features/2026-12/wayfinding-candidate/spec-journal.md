<!-- fr:journal-schema=6 -->
# Journal: 2026-12-wayfinding-candidate

<!-- fr:journal kind=decision scope=spec id=w2-scope created=2026-12-20T15:02:32+00:00 -->
### w2-scope · decision · Use the approved candidate strategy and keep real verification separate

Design H plan 4 and the W2 mandate bound this run to the existing CLI and synthetic rehearsal. No integration before #2083 lands. Hold deliver and PR creation for explicit t150 clearance. Native reviews only. The offline pin precedes use and is independent of S3's reserved handoff hunks. No new answer or publication authority claimed.

<!-- fr:journal kind=decision scope=spec id=w2-interface created=2026-12-20T15:02:32+00:00 -->
### w2-interface · decision · Preserve the architecture handoff as data, not a scheduler

With t1d7: use the repo-name#N key instead of ids, operator rank/title/why/start, no derived scheduling. Source labels D0 and Split require explicit new positive anchors; D1–15 unchanged. Both early specs frozen. These are engineering constraints, not forwarded operator decisions.

<!-- fr:journal kind=discovery scope=spec id=w2-brief created=2026-12-20T15:02:32+00:00 input=true -->
### w2-brief · discovery · W2 expedited fr-wayfinding authoring candidate

Use the `fr-goal` skill to handle this request.

W2 expedited fr-wayfinding authoring candidate, Part of derio-net/super-fr#2084. Operator authorized parallel development alongside #2083, not integration before #2083 lands. Coordinate via hc send t150 (super-fr) and t1d7 (architecture). Start in a fresh fr-isolation workspace feat/wayfinding-candidate from fetched origin/main; confirm HEAD, base, paths. Use the already approved design H R22–R25 on fr: features/2026-11/epics-kind-and-verbs/spec.md and existing epic CLI. Build the actual neutral fr-wayfinding authoring skill and operator decision workflow, handoffs, installer/mirrors/docs/acceptance tests in isolation. Establish the candidate offline loop first. Validate attribution and real question provenance against fictional inputs. Exercise only disposable repos for epic data. Keep triage collection and scheduling with #2083; agree interfaces with t1d7. #1652 conversion design and rehearsal can be synthetic only; no live publication, installation into active harnesses, private incoming brief, consumer mutation, permission change, issue filing, notice, approval, ready, merge or ops. Use only own fr-mediated workflow artifacts and ordinary feature branch; no live triage writes. Send t150 a reviewable pinned candidate before using it or integrating #2083. Hold deliver and PR creation until explicit clearance from t150. Do not invent operator answers. Use approved fr-goal native review/executor steps, bounded local checks and CI, no additional workers. Keep #1658/#2084 open; separate the released-build live proof. Send reservations to t150 before any shared file edit.

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-20T15:03:31+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

Design H R22–R25 already specifies candidate verification plus a separate tester live walk. The W2 mandate settles offline scope, ordering and holds; no new operator decision is needed for implementation. This is not a question-provenance claim.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The prescribed documentation placement cannot produce the required README link

check: codebase
target: spec
evidence: R5, scripts/sync-readme.py:127-149 and tests/unit/test_tripwire_readme_sync.py:204-206
scope: README discovery requires a covering explainer, not only docs/epics.md.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The shipping phase omits the explicit CLI skill registry

check: plan
target: plan
evidence: packages/fr/src/fr/commands/skills_cmd.py:18,117-130; tests/unit/test_skills_cmd.py:39-43; scripts/sync-opencode.py:214-225; docs/reference/cli.md:6-10
scope: The manually maintained SKILLS registry and generated surfaces must include this new skill.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Define the redirect when brainstorming has already opened a feature run

check: consistency
target: spec
evidence: fr-brainstorming/SKILL.md:45-65 and fr-goal/SKILL.md:17-26,56-59
scope: A late redirect must neither advance a fictitious spec nor use chart answers for the feature gate.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Readiness alone does not establish that a child needs a new brainstorm

check: codebase
target: spec
evidence: epic/ready.py:35-41,65-83; epic/check.py:226-259; epic/status.py:79-98
scope: Starting a new spec for a delivered or active child duplicates work.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The Test Plan omits the candidate and pre-merge evidence promised by the design

check: consistency
target: spec
evidence: R1–R6, Verification and Test Plan
scope: Disposable rehearsal and packaging must stay distinct from live evidence.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-20T15:11:53+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The authoring red step exercises the existing CLI rather than the missing skill

check: plan
target: plan
evidence: P1.T1.S1–S3; tests/scenarios/epics.sh:2-7; tests/integration/test_scenarios.py:59-85; journal/model.py:248-251
scope: Include a consumer-visible discovery failure and a conflicting-attribution case.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-20T15:11:53+00:00 -->
### spec-review · review · Independent spec and plan review: 6 findings

verified:
- spec-journal.md:4-13,21-24 and plans/wayfinding/01.yaml:1-13 — W2 constraints, no-question provenance, one phase.
- commands/epic_cmd.py:96-176,216-229; epic/model.py:31-33; artifacts/structure.py:826-842 — verbs and anchors.
- commands/journal_cmd.py:223-224,263-264,287-294,382-390 and record/apply.py:483-519,1868,1952-1987 — input and decision attribution window.
- journal/operator.py:71-108; epic/check.py:180-219; epic/root.py:411-441,506-542,572 — advisory, orphan checks and stale protection.
- epic/publish.py:114,182-198,547-562; commands/pr_cmd.py:192-204 — preview and draft without a run.
- scripts/install.sh:1163-1169,1250-1278,1308-1311; scripts/sync-opencode.py:132-133,214-225; scripts/sync-hermes.py:62-63; scripts/sync-readme.py:107 — delivery.
- tests/integration/test_scenarios.py:244,284-285,482-487 and spec.py:476,579-599 — scenario and tester pointers.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-20T15:11:53+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · Distinguish installed CLI behavior and discovery from interactive provenance

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-20T15:11:53+00:00 lens=errors step=spec-plan-review -->
### lens-errors-1 · lens · Check interrupted journal appends and stale copies without duplicate decisions or children

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The prescribed documentation placement cannot produce the required README link

Design now requires explainer coverage linking to the guide.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The shipping phase omits the explicit CLI skill registry

Added registry and its test plus summary source and generated surfaces to the phase.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Define the redirect when brainstorming has already opened a feature run

Park an existing gate and use a separate chart workspace and session.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Readiness alone does not establish that a child needs a new brainstorm

Check target delivery and work in flight separately from prerequisites and exercise a delivered child.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The Test Plan omits the candidate and pre-merge evidence promised by the design

Test Plan explicitly separates both pre-merge checks and the authorized post-pin attempt from released proof.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-20T15:11:53+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The authoring red step exercises the existing CLI rather than the missing skill

Installed discovery now supplies the red case; independent CLI exercise includes conflicting provenance.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-20T15:12:12+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  wayfinding-decision-trail: developer
  wayfinding-live-answer: tester
row_kinds:
  wayfinding-decision-trail: candidate
  wayfinding-live-answer: live
run_gate: developer
run_kind: candidate
```
