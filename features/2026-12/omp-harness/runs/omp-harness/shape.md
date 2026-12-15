# Shape of the change — omp harness (as delivered)

```
packages/
├── fr-harness-core/          + NEW  shared TS core extracted from fr-opencode-plugin
│   └── src/  guard edit marker sentinel bind idle nag pin push rules segment spawn tools …
├── fr-opencode-plugin/       ~ now imports the core; dist/index.js + dist/tui/* committed
│                               (sha256 header, tripwire + CI byte-diff; delivery copies, never runs bun)
├── fr-omp-extension/         + NEW  omp extension (bun-bundled)
│   └── src/  index.ts (hooks: tool_call gate, before_agent_start rules,
│             before_subagent_spawn, session bind/unbind, idle, status)
│             scope.ts (nested-tool placement allowlist, 20 s / 20k-entry budget)
│             spawn-model.ts (model from `fr run dispatch-model`)
├── fr/src/fr/
│   ├── harness/   ~ omp in HARNESSES, SUPPORTED_HARNESSES, parity.yaml column, observer
│   ├── run/       + omp_store.py (session JSONL, children, job statuses)
│   │              + dispatch_model.py (`fr run dispatch-model`)  ~ observed.py OmpSession
│   ├── usage/     + readers/omp.py (exact only when every call priced)
│   ├── bindings/  ~ probe.py OmpProber, classify_omp (dead only on 404/not_found)
│   └── artifacts/ + run_omp_harness.py (run 12→13)  ~ agents kind 10→11
└── fr-herdr/src/fr_herdr/
    + omp.py   integration gate (`current` only), --session-id/--restore, HOLD brief
    ~ runner/restart/replacement/recovery/managed: omp lifecycle;
      driver restart skips omp; --omp-discard-drafts / --discard-omp-draft
plugins/super-fr/
  + hooks/pre/fr-omp.js        committed bundle of fr-omp-extension (drift tripwire)
  ~ skills/agents/rules        omp sentence in every per-harness clause
scripts/
  + build-ts.sh, ts_bundle_digest.py      ~ install.sh: omp marketplace + plugin,
  ~ version_surfaces.py, check-change-fragment.py (new TS surfaces; base read tolerant)
docs/  + omp.md   ~ herdr-control-sessions.md, install.md, explainers' stamps
tests/ + fixtures/omp, fixtures/herdr/omp (captured live, phase 1); scenarios omp-*.sh, herdr-omp.sh
```

```
omp session ──tool_call──▶ fr-omp.js ──▶ fr-harness-core decision ──▶ allow | block(reason)
            ──task───────▶ before_subagent_spawn ──▶ fr run dispatch-model ──▶ model
fr run resolve ──▶ omp_store (JSONL, children) ──▶ reviewer / executor evidence
fr_herdr ──▶ herdr integration status (omp: current?) ──▶ omp --session-id <uuid> | --restore
```
