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
