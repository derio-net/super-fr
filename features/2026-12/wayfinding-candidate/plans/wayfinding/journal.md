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
