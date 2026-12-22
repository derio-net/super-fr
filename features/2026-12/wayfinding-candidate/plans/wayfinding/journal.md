<!-- fr:journal-schema=6 -->
# Journal: 2026-12-wayfinding-candidate--wayfinding

<!-- fr:journal kind=discovery scope=plan id=wayfinding-candidate-checkpoint created=2026-12-20T15:35:30+00:00 phase=1 -->
### wayfinding-candidate-checkpoint · discovery · Installed scenario and scoped checks passed; real proof remains separate (phase 1)

Disposable installed CLI scenario and registration passed (2). Scoped discovery,
installer, sync, README, neutrality, journal, readiness and captured question-reader
checks passed (140). Ruff passed; docs checker found no findings for 37 pages and
the 24 candidate paths, including new files. No fresh operator proof: the captured
reader tests do not attest a question in this run. No active installation, live
publication, integration or delivery. Single-writer handoff required before use.

Product files for the canonical candidate and its packaging:
- `plugins/super-fr/skills/fr-wayfinding/SKILL.md`
- `packages/fr/src/fr/commands/skills_cmd.py`
- `tests/scenarios/wayfinding.sh` (executable)
- `tests/integration/test_scenarios.py`
- `scripts/readme-skill-summaries.yaml`
- `.opencode/skills/fr-wayfinding/SKILL.md`
- `.opencode/commands/fr-wayfinding.md`
- `.hermes/skills/fr/fr-wayfinding/SKILL.md`
- `README.md`
- `docs/epics.md`
- `docs/explainers/fr-brainstorming-and-plan.md`
- `docs/reference/cli.md`

Separate R4 files for the shared handoff:
- `plugins/super-fr/skills/fr-goal/SKILL.md`
- `plugins/super-fr/skills/fr-brainstorming/SKILL.md`
- `plugins/super-fr/skills/fr-plan/SKILL.md`
- `.opencode/skills/fr-goal/SKILL.md`
- `.opencode/skills/fr-brainstorming/SKILL.md`
- `.opencode/skills/fr-plan/SKILL.md`
- `.hermes/skills/fr/fr-goal/SKILL.md`
- `.hermes/skills/fr/fr-brainstorming/SKILL.md`
- `.hermes/skills/fr/fr-plan/SKILL.md`
- `docs/explainers/01-fr-goal.md`
- `docs/explainers/index.md`
- `docs/explainers/why-fr.md`

Quiet artifact files under `features/2026-12/wayfinding-candidate/`:
- `change.yaml`
- `runs/wayfinding-candidate/records/implement-phase__phase-1.yaml`

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-20T15:35:30+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

The canonical skill and synthetic conversion use the existing epic and journal verbs; there is no second parser or provenance implementation to refactor.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-20T15:35:30+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

The shared handoffs reference one authoring protocol, and installer discovery and all generators already support adding the skill without another install path.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-20T15:43:05+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Publication preview lists actions but a changed draft can fail index drift checks (phase 1)

A quiet save or unmerged repo chart may leave neither accepted version matching the published block. See epic/index.py and epic/publish.py.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-20T15:43:05+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · First-action rule conflicts with epic intake before starting a feature (phase 1)

The unconditional start instruction could create a duplicate run before checking the child.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-20T15:43:05+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Stealth readiness with a parent requires offline checking (phase 1)

The online parent check refuses stealth even when the child and its prerequisites can be judged locally.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-20T15:43:05+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Check input before journal delimiters or normalization can change its meaning (phase 1)

A quoted shell argument alone does not preserve entry boundaries or leading and trailing blank lines in journal/model.py.

<!-- fr:journal kind=review scope=plan id=wayfinding-phase-review created=2026-12-20T15:43:05+00:00 phase=1 -->
### wayfinding-phase-review · review · ChartPhase reviewed the candidate against the spec and phase, raising four in-scope findings (phase 1)

Reviewed 416008050b9f8ce937477e536841f79383cbfb99 after correcting four skill line limits without changing validation.
Applied offline fixes in 000ee3743938aa8ccfab5bf20fed96b83908ed1c and shared fixes in 32f658a7a20803e4ce5e1951f9b811e4e132dbff.
Full candidate pin: 750 passed, 120 skipped in focused devcontainer checks including the installed fictional scenario, captured question reader, readiness, journal and publication checks. Ruff check and format, mirror and README checks, docs (37 pages, 26 paths) passed. All four skills matched the disposable marketplace, OpenCode and Hermes installations. Offline acceptance: 1039 rows OK, debt warnings retained. No live operator proof, real publication, integration or delivery.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-20T15:43:05+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Publication preview lists actions but a changed draft can fail index drift checks (phase 1)

Require rendering before confirmation. Explain the two accepted sources, stop and reconcile unexpected drift with the operator before a new preview. Exercised drift and authoritative refresh tests.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-20T15:43:05+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: First-action rule conflicts with epic intake before starting a feature (phase 1)

Make epic intake an explicit exception; enter or resume isolation and check the target before starting a new child. Shared skill validation and mirrors passed.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-20T15:43:05+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Stealth readiness with a parent requires offline checking (phase 1)

All four skills specify offline readiness for stealth with a parent, requiring local proof and refusing unknown delivery. Offline readiness and stealth refusal tests passed.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-20T15:43:05+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Check input before journal delimiters or normalization can change its meaning (phase 1)

Require preflight before appends. Ran the guide's checker against 12 fictional inputs including multi-line text, embedded headers, boundary blanks, NUL and non-LF separators; expected acceptances and refusals passed.

<!-- fr:journal kind=finding scope=plan id=batch-l-docs-accuracy-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### batch-l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The authoring protocol overstated automatic journal commit durability

ChartDocs found that a repo journal append can succeed without its commit, leaving review without the backing entry.

<!-- fr:journal kind=finding scope=plan id=batch-l-docs-accuracy-r2 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### batch-l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · The goal guide omitted the workspace exception for child readiness

ChartDocs found that a child may already have a workspace before run start resolves the shape.

<!-- fr:journal kind=finding scope=plan id=batch-l-errors-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### batch-l-errors-r1 · finding [open] (reviewer: in scope) · A journal commit failure can warn while the append exits zero

ChartErrors independently identified the need to check stderr and recover the existing entry rather than repeat a successful append.

<!-- fr:journal kind=finding scope=plan id=batch-l-tests-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### batch-l-tests-r1 · finding [open] (reviewer: in scope) · Exercise frozen children that predate the chart and rely on issue delivery

ChartTests found that linked archived specs alone did not exercise the historical conversion or unknown issue state.

<!-- fr:journal kind=finding scope=plan id=batch-l-tests-r2 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### batch-l-tests-r2 · finding [open] (reviewer: in scope) · Prove the original decision and provenance survive supersession

ChartTests found that a supersedes token does not establish that the prior entry survives intact.

<!-- fr:journal kind=discovery scope=plan id=wayfinding-batch-history created=2026-12-20T15:59:12+00:00 -->
### wayfinding-batch-history · discovery · ChartDocs, ChartErrors and ChartTests raised five findings in a batch fr could not attribute

Batch review covered 32f658a7a20803e4ce5e1951f9b811e4e132dbff. Resolve refused ChartDocs attribution and applied nothing. The five batch- notes retain each reported id after that prefix, not as findings by the subsequent reviewers.
Fixed the authoring protocol and installed scenario in d0d9bf92045e0bdabdd565999cec3a52f5066f47; separately fixed the shared goal explainer in 0b1acdbf2bda92727bff3d018198a08e6d31a77f.
Final combined candidate: 771 passed, 120 skipped in focused devcontainer checks including the installed scenario, journal failure, readiness, installer and skill validation. Ruff check and format, generated copies, README and docs (37 pages / 26 paths) passed. 12 guide preflight cases passed; four disposable installed skills matched at all three locations. Canonical skill SHA256 b9093dddd621ca81190e1ffbf82520f0e30284f24a2423ada5fcf0795ed8b829.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### unfenced-l-tests-r1 · finding [open] (reviewer: in scope) · FinalChartTests found three issue identities in the wrong column

S3–S5 looked issue-free and S5 exercised the wrong reason to stop.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r2 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### unfenced-l-tests-r2 · finding [open] (reviewer: in scope) · FinalChartTests found the fixture did not independently verify each mapping

Comparing rows copied from the same input would not catch swapped journal pointers.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r3 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### unfenced-l-tests-r3 · finding [open] (reviewer: in scope) · FinalChartTests found the working tree could conceal an incomplete commit

The chart and decision trail needed to survive a clean checkout.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-docs-accuracy-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### unfenced-l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · FinalChartDocs found unconditional workspace creation in the overview and diagram

The intake exception needs to carry through all descriptions of startup.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-docs-accuracy-r2 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### unfenced-l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · FinalChartDocs found the shape selection source citation stale

The skill front matter reflow moved the invocation and default.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · An empty run cell does not rule out pending child work

FinalChartErrors identified existing child cursors with no emitted spec, which status cannot join.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · Do not start a child using stale placement evidence

FinalChartErrors noted that a divergent local worktree can miss newly landed blocking questions.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-20T15:59:12+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Refuse journal commit warnings in the installed scenario

FinalChartErrors independently identified the zero-exit failure path on all appends including discoveries and source entries.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-20T15:59:12+00:00 state=open review_scope=out -->
### l-docs-accuracy-r1 · finding [open] (reviewer: out of scope) · The existing goal setup paragraph overstates the devcontainer requirement

ChartDocsReceipt identified docs/explainers/01-fr-goal.md:149–152. A host-worktree or prepared external workspace needs no devcontainer interview, per plugins/super-fr/skills/fr-brainstorming/SKILL.md:33–38.

<!-- fr:journal kind=review scope=plan id=wayfinding-lens-review created=2026-12-20T15:59:12+00:00 -->
### wayfinding-lens-review · review · Individual native lens reviews of the wayfinding candidate

FinalChartErrors reviewed 0b1acdbf2bda92727bff3d018198a08e6d31a77f. On that same pin FinalChartTests and FinalChartDocs returned plain text, not fenced receipts. The five unfenced- notes preserve their original ids after that prefix, separately from the fresh reviews.
Corrected in 8a9d09676892b9b80ad747ebf0e675bdff72f99e and d95583a42d3193abf08d1f1d7f7d79a62f6911de (combined pin, reviewed by ChartTestReceipt and ChartDocsReceipt).
FinalChartErrors raised l-errors-r1 through r3, fixed. ChartTestReceipt raised none. ChartDocsReceipt raised l-docs-accuracy-r1 only, pre-existing and outside this change.
Canonical SHA256 f2c6ca46193d2b6c871d23f5132ff6a57d9535a44c3c11552650bb8174ca359e. 771 focused passes, 120 skips, including an installed clean-clone read and an exit-zero journal commit failure. Ruff, sync, docs, 12 preflights and 4 skills in 3 install locations passed. No live operator proof, real publication, integration or delivery.

<!-- fr:journal kind=finding scope=plan id=batch-l-docs-accuracy-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=batch-l-docs-accuracy-r1 -->
### batch-l-docs-accuracy-r1-resolved · finding [fixed] · resolves batch-l-docs-accuracy-r1: The authoring protocol overstated automatic journal commit durability

The skill now distinguishes a successful journal write from commit success and requires verifying the commit before continuing.

<!-- fr:journal kind=finding scope=plan id=batch-l-docs-accuracy-r2-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=batch-l-docs-accuracy-r2 -->
### batch-l-docs-accuracy-r2-resolved · finding [fixed] · resolves batch-l-docs-accuracy-r2: The goal guide omitted the workspace exception for child readiness

The intake and startup sections distinguish an existing child workspace from provisioning by run start, matching run_cmd.py and the shared skill.

<!-- fr:journal kind=finding scope=plan id=batch-l-errors-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=batch-l-errors-r1 -->
### batch-l-errors-r1-resolved · finding [fixed] · resolves batch-l-errors-r1: A journal commit failure can warn while the append exits zero

Require checking for the not-committed warning, reporting the cause and committing the existing change without re-appending. Commit failure tests passed.

<!-- fr:journal kind=finding scope=plan id=batch-l-tests-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=batch-l-tests-r1 -->
### batch-l-tests-r1-resolved · finding [fixed] · resolves batch-l-tests-r1: Exercise frozen children that predate the chart and rely on issue delivery

S1 and S2 now predate the chart, have no retroactive keys and rely on unreadable fictional issues. Both dependent checks refused offline. S6 and S7 separately demonstrate the archived fallback and a ready new child.

<!-- fr:journal kind=finding scope=plan id=batch-l-tests-r2-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=batch-l-tests-r2 -->
### batch-l-tests-r2-resolved · finding [fixed] · resolves batch-l-tests-r2: Prove the original decision and provenance survive supersession

The installed scenario isolates the original imported-zero entry after replacement and checks its exact source and original body, not the new entry alone.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=unfenced-l-tests-r1 -->
### unfenced-l-tests-r1-resolved · finding [fixed] · resolves unfenced-l-tests-r1: FinalChartTests found three issue identities in the wrong column

The five child issues are parsed and checked in order. S5 waits on unreadable

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r2-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=unfenced-l-tests-r2 -->
### unfenced-l-tests-r2-resolved · finding [fixed] · resolves unfenced-l-tests-r2: FinalChartTests found the fixture did not independently verify each mapping

The installed parsers resolve all 17 ids and pointers to independent expected source bodies, including Split and D0 and its predecessor.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-tests-r3-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=unfenced-l-tests-r3 -->
### unfenced-l-tests-r3-resolved · finding [fixed] · resolves unfenced-l-tests-r3: FinalChartTests found the working tree could conceal an incomplete commit

Require append commit receipts, commit the chart alone and repeat the offline check and provenance assertions in a fresh disposable clone.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-docs-accuracy-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=unfenced-l-docs-accuracy-r1 -->
### unfenced-l-docs-accuracy-r1-resolved · finding [fixed] · resolves unfenced-l-docs-accuracy-r1: FinalChartDocs found unconditional workspace creation in the overview and diagram

Overview, startup and diagram now allow reuse of the child workspace before start.

<!-- fr:journal kind=finding scope=plan id=unfenced-l-docs-accuracy-r2-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=unfenced-l-docs-accuracy-r2 -->
### unfenced-l-docs-accuracy-r2-resolved · finding [fixed] · resolves unfenced-l-docs-accuracy-r2: FinalChartDocs found the shape selection source citation stale

Updated the shape selection reference to the invocation and default.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: An empty run cell does not rule out pending child work

Check active workspaces and pre-spec cursors across branches by issue and slug before starting, resuming existing work and stopping on uncertainty.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: Do not start a child using stale placement evidence

Before each handoff compare chart and delivery evidence against the fetched landed default or placement tip and stop to reconcile if stale or unclear.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-20T15:59:12+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Refuse journal commit warnings in the installed scenario

All successful appends require commit receipts without a warning. A real failure with empty author in the clone leaves a pending entry while returning zero and the guard rejects it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-20T15:59:12+00:00 state=open resolves=l-docs-accuracy-r1 out_of_scope=true -->
### l-docs-accuracy-r1-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r1: The existing goal setup paragraph overstates the devcontainer requirement

The generic setup paragraph predates the epic intake. Its blanket host claim is inaccurate independently of wayfinding; retain for separate follow-up.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r4 created=2026-12-22T13:18:59+00:00 state=open review_scope=in -->
### integrated-l-errors-r4 · finding [open] (reviewer: in scope) · An unverified answer blocks the chart, and naming it in a D row would clear the block

IntegratedErrors: an unreadable answer is still stored with decided_by=operator; epic/check.py reports a decision-orphan until superseded, and a D row silences it. IntegratedDocs raised the same as l-docs-accuracy-r3.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r4-resolved created=2026-12-22T13:19:10+00:00 state=fixed resolves=integrated-l-errors-r4 -->
### integrated-l-errors-r4-resolved · finding [fixed] · resolves integrated-l-errors-r4: An unverified answer blocks the chart, and naming it in a D row would clear the block

The skill and guide name the block, forbid the row and say how to clear it; Hermes records a discovery instead. The scenario checks the orphan refusal and the blocked child.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r5 created=2026-12-22T13:19:22+00:00 state=open review_scope=in -->
### integrated-l-errors-r5 · finding [open] (reviewer: in scope) · A resumed session cannot tell an unverified entry from a verified one

IntegratedErrors: the advisory is printed once and the stored entry is identical to a verified one.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r5-resolved created=2026-12-22T13:19:35+00:00 state=fixed resolves=integrated-l-errors-r5 -->
### integrated-l-errors-r5-resolved · finding [fixed] · resolves integrated-l-errors-r5: A resumed session cannot tell an unverified entry from a verified one

Append a discovery with the entry id and the notice; on resume treat an operator entry no row names as unverified.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r6 created=2026-12-22T13:19:50+00:00 state=open review_scope=in -->
### integrated-l-errors-r6 · finding [open] (reviewer: in scope) · The import steps did not check who decided the source entry

IntegratedErrors: fr accepts any existing entry as an import source.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r6-resolved created=2026-12-22T13:20:01+00:00 state=fixed resolves=integrated-l-errors-r6 -->
### integrated-l-errors-r6-resolved · finding [fixed] · resolves integrated-l-errors-r6: The import steps did not check who decided the source entry

Check decided_by, state who decided it or that the source does not say, flag other choices for chart review, never import from the epic itself.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r7 created=2026-12-22T13:20:16+00:00 state=open review_scope=in -->
### integrated-l-errors-r7 · finding [open] (reviewer: in scope) · The journal preflight refusal did not say what is wrong

IntegratedErrors: one message covered six rules, a plain final newline included.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r7-resolved created=2026-12-22T13:20:28+00:00 state=fixed resolves=integrated-l-errors-r7 -->
### integrated-l-errors-r7-resolved · finding [fixed] · resolves integrated-l-errors-r7: The journal preflight refusal did not say what is wrong

It names the line and the rule, never the text; tested in tests/unit/test_epic_guide_preflight.py.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r8 created=2026-12-22T13:20:39+00:00 state=open review_scope=out -->
### integrated-l-errors-r8 · finding [open] (reviewer: out of scope) · fr epic status shows an unreadable run cursor as no run

IntegratedErrors: epic/status.py _run_specs skips a cursor that does not parse.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r8-resolved created=2026-12-22T13:20:50+00:00 state=open resolves=integrated-l-errors-r8 out_of_scope=true -->
### integrated-l-errors-r8-resolved · finding [out-of-scope] · resolves integrated-l-errors-r8: fr epic status shows an unreadable run cursor as no run

The code predates this change; the skill already tells the reader not to trust an empty Run cell.

<!-- fr:journal kind=finding scope=plan id=integrated-l-docs-accuracy-r2 created=2026-12-22T13:21:01+00:00 state=open review_scope=in -->
### integrated-l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · An untrusted index does not mean epic not collected

IntegratedDocs: triage/epics.py decides that from the native parent and child read alone.

<!-- fr:journal kind=finding scope=plan id=integrated-l-docs-accuracy-r2-resolved created=2026-12-22T13:21:13+00:00 state=fixed resolves=integrated-l-docs-accuracy-r2 -->
### integrated-l-docs-accuracy-r2-resolved · finding [fixed] · resolves integrated-l-docs-accuracy-r2: An untrusted index does not mean epic not collected

An unavailable parent or child list reads not collected; a missing or untrusted index means unknown order.

<!-- fr:journal kind=finding scope=plan id=integrated-l-docs-accuracy-r3 created=2026-12-22T13:21:24+00:00 state=open review_scope=in -->
### integrated-l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The recovery text omitted that an unverified entry fails every check

IntegratedDocs: independent of l-errors-r4, same defect.

<!-- fr:journal kind=finding scope=plan id=integrated-l-docs-accuracy-r3-resolved created=2026-12-22T13:21:40+00:00 state=fixed resolves=integrated-l-docs-accuracy-r3 -->
### integrated-l-docs-accuracy-r3-resolved · finding [fixed] · resolves integrated-l-docs-accuracy-r3: The recovery text omitted that an unverified entry fails every check

Fixed with l-errors-r4 in the skill and docs/epics.md.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r1 created=2026-12-22T13:21:57+00:00 state=open review_scope=in -->
### integrated-l-tests-r1 · finding [open] (reviewer: in scope) · No test held the epic intake gate in the three shared skills

IntegratedTests: the redirect and the --ready stop could be deleted with tests green.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r1-resolved created=2026-12-22T13:22:17+00:00 state=fixed resolves=integrated-l-tests-r1 -->
### integrated-l-tests-r1-resolved · finding [fixed] · resolves integrated-l-tests-r1: No test held the epic intake gate in the three shared skills

tests/unit/test_skill_validation.py pins both and the stop in each intake paragraph.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r2 created=2026-12-22T13:23:09+00:00 state=open review_scope=in -->
### integrated-l-tests-r2 · finding [open] (reviewer: in scope) · The verbatim-input guard was never run

IntegratedTests: the scenario records only a clean two-line brief.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r2-resolved created=2026-12-22T13:23:26+00:00 state=fixed resolves=integrated-l-tests-r2 -->
### integrated-l-tests-r2-resolved · finding [fixed] · resolves integrated-l-tests-r2: The verbatim-input guard was never run

tests/unit/test_epic_guide_preflight.py runs the guide script; accepted text round-trips through the real journal parser, eight refusals name their line.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r3 created=2026-12-22T13:23:47+00:00 state=open review_scope=in -->
### integrated-l-tests-r3 · finding [open] (reviewer: in scope) · The preserved-ids comparison compared awk output with itself

IntegratedTests: it could not catch a product fault.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r3-resolved created=2026-12-22T13:24:40+00:00 state=fixed resolves=integrated-l-tests-r3 -->
### integrated-l-tests-r3-resolved · finding [fixed] · resolves integrated-l-tests-r3: The preserved-ids comparison compared awk output with itself

Removed; the clean clone read through the installed parsers is the evidence.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r4 created=2026-12-22T13:25:00+00:00 state=open review_scope=out -->
### integrated-l-tests-r4 · finding [open] (reviewer: out of scope) · The OpenCode install test reads install.sh and the real install test checks only fr-goal

IntegratedTests: a skipped skill would pass both.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r4-resolved created=2026-12-22T13:25:18+00:00 state=open resolves=integrated-l-tests-r4 out_of_scope=true -->
### integrated-l-tests-r4-resolved · finding [out-of-scope] · resolves integrated-l-tests-r4: The OpenCode install test reads install.sh and the real install test checks only fr-goal

The test predates this change; the copy loop takes every skill, and all four changed skills were checked byte for byte in a disposable install.

<!-- fr:journal kind=review scope=plan id=wayfinding-integrated-review created=2026-12-22T13:25:35+00:00 -->
### wayfinding-integrated-review · review · IntegratedDocs, IntegratedErrors and IntegratedTests reviewed the v11.0.0 integration

Three separate anthropic/claude-opus-5-6 dispatches, each over 3332f956..21229ca290 (the feature after merging released v11.0.0, #2140, #2141 and #2145). Nine findings in scope, fixed in 05b41d5b99, fc9c629118 and c1729a401b; two out of scope. The author, not a reviewer, found that S3 and S4 did not match the child order of #1652 (21229ca290) and that the commit-failure check passed for the wrong reason. Recorded with prefixed ids: the lens step had closed before the integration.

<!-- fr:journal kind=discovery scope=plan id=wayfinding-candidate-walk created=2026-12-22T13:25:53+00:00 -->
### wayfinding-candidate-walk · discovery · Operator proof of one question on the candidate, omp only

Pin c1729a401b through .fr/candidate-install in a throwaway prefix, omp with anthropic/claude-opus-5-6, on a fictional epic in a disposable repo with a local origin. The chart was scaffolded, then the input recorded, then Q1 saved as blocking S2. The operator answered Q1 in the session; the next write journaled that exchange, stored decided_by=operator without an advisory. D1 then named it and Q1 was removed. A second operator claim with no new question was refused with exit 2 and nothing written. A fresh clone passed the check. Limits: a disposable checkout stood in for fr isolation, one harness, no child handoff, no publication, and not the released skill. wayfinding-live-answer, epic-wayfinding-skill and epic-forge-live stay owed. Separately, the public #1652 journal was converted offline in a throwaway home: 17 labels imported, none claimed as an operator answer, no real epic written.

<!-- fr:journal kind=discovery scope=plan id=wayfinding-reworded-pins created=2026-12-22T13:28:07+00:00 -->
### wayfinding-reworded-pins · discovery · Commit ids changed when unpushed subjects were reworded for the push policy

Five never-pushed subjects lacked (#2084). Only messages changed; every tree, author, date and merge is the same (final tree equal before and after). Old to new: 42b0a31eec ddbf63211d, 7b5e08e318 ea06103723, 8ace72dd54 6f4fa385cd, 416008050b c52343f4eb, 000ee37439 b9d1dae456, 32f658a7a2 8e07072697, d0d9bf9204 cdf5859adb, 0b1acdbf2b 5243ee8fec, 8a9d096768 1fc5286ca3, d95583a42d d5b3b8f725, 12578ff280 e258af4341, 4d611db717 976d8b0da9, 93205517b5 c81c6fd664, 21229ca290 23fdbf25d4, 05b41d5b99 e61d1f7890, fc9c629118 ee39ab80ed, c1729a401b f80b55daf1. Earlier entries name the old ids.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r8-reopen-1 created=2026-12-22T14:03:55+00:00 state=open resolves=integrated-l-errors-r8 -->
### integrated-l-errors-r8-reopen-1 · finding [open] · reopen integrated-l-errors-r8: a leftover is this change's

The operator chose to fix it in this PR.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r4-reopen-1 created=2026-12-22T14:04:13+00:00 state=open resolves=integrated-l-tests-r4 -->
### integrated-l-tests-r4-reopen-1 · finding [open] · reopen integrated-l-tests-r4: a leftover is this change's

The operator chose to fix it in this PR.

<!-- fr:journal kind=finding scope=plan id=integrated-l-errors-r8-resolved-2 created=2026-12-22T14:06:06+00:00 state=fixed resolves=integrated-l-errors-r8 -->
### integrated-l-errors-r8-resolved-2 · finding [fixed] · resolves integrated-l-errors-r8: fr epic status shows an unreadable run cursor as no run

aa9b72ce5f: fr epic status names each run file it cannot read and why, on stderr. tests/unit/test_epic_cmd.py covers bad YAML, bad bytes, an empty file and one without steps.

<!-- fr:journal kind=finding scope=plan id=integrated-l-tests-r4-resolved-2 created=2026-12-22T14:06:24+00:00 state=fixed resolves=integrated-l-tests-r4 -->
### integrated-l-tests-r4-resolved-2 · finding [fixed] · resolves integrated-l-tests-r4: The OpenCode install test reads install.sh and the real install test checks only fr-goal

9aa286cb44: test_every_shipped_skill_reaches_every_harness runs the installer and compares every skill byte for byte in the marketplace, OpenCode and Hermes trees.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved-2 created=2026-12-22T14:09:05+00:00 state=open resolves=l-docs-accuracy-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2168 -->
### l-docs-accuracy-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2168] · resolves l-docs-accuracy-r1: The existing goal setup paragraph overstates the devcontainer requirement

Filed at deliver as https://github.com/derio-net/super-fr/issues/2168.
