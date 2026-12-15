# omp (oh-my-pi) as a fully supported fr harness — implementation plan

Spec: `2026-12-15-omp-harness-design.md`. Six agentic phases, no manual phase: the three
client-live walks (`omp-live-gates`, `omp-live-subagents`, `herdr-omp-live`) are pre-merge
verification rows the operator walks, not phases.

## Order and why

1. **Skeleton (standard).** Measure omp and herdr first (spec §H) and capture every fixture
   later phases test against, so no adapter is written against a guess. Then the vocabulary
   change that everything else keys on: `omp` in `HARNESSES`, an `omp` parity column whose
   cells are `absent` with a "pending" scope note (the observer finds no markers yet, so
   `fr harness parity --check` stays green), detection, the session-id env, and R22's
   stamp-only migrations, because the first cursor that records `omp` must already carry the
   new stamp. A measurement that sinks one of R2's five enforced surfaces stops the run here.
2. **Core and pinned build (hard).** The OpenCode plugin's decisions move to
   `fr-harness-core` and OpenCode delivery switches from copying to building, with the
   OpenCode live-load test as the before/after proof. Riskiest refactor, so it lands before
   the omp adapter depends on it.
3. **omp extension (hard).** Every gate over the core against the captured fixtures, the
   bundle committed into `plugins/super-fr/hooks/pre/`, its drift checks, and the omp parity
   cells raised to what was measured.
4. **Readers (standard).** `fr run dispatch-model`, the omp session store behind every
   evidence gate, usage, model bindings. Depends only on phase 1's fixtures.
5. **herdr (hard).** Dispatch on the managed path with a recorded session uuid, then restart,
   replacement and recovery by `--restore`, and `fr triage batch replace` accepting omp.
6. **Install, prose, docs (standard).** install.sh's omp block, `SUPPORTED_HARNESSES` with
   every harness clause in the same phase (spec §A), the agents re-render and mirrors, and
   `docs/omp.md`.

Phases 4 and 5 depend only on phase 1; they run after 3 in dependency order but do not read
its code.

## Conventions

- Fixtures are captured from the real omp 19.6.x and herdr on the host, never composed, and
  redacted per `.claude/rules/third-party-privacy.md`; `tests/fixtures/omp/README.md` names how
  each was captured.
- Each phase ends with ruff, mypy, the pages `fr docs check` names, and the repo's `fast_tier`
  (`.fr/ci.yaml`); CI is the full-suite evidence (`tests: ci`).
