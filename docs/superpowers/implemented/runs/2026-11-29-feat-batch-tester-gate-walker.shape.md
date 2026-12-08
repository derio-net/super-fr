The files the change adds (`+`) and the main ones it changes, one responsibility each:

```diff
  packages/fr/src/fr/
    gates.py                    # GateInstance, is_env, instance_order, ordered_instances
    labels.py                   # gate:<instance>[-passed] labels; held/passed read instances
    spec.py                     # [<gate>@<env>] Test Plan tags, (probe: …) pointers
    verification/spec_section.py # environments: line, instance gate: lines
    verification/exit.py        # per-env ops promotion (Exit.promoted, Exit.envs)
    verification/labels.py      # pass_gate: the R3 order check before any write
    commands/gate_cmd.py        # fr gate pass --gate <instance>
    ops/gate.py                 # DevOps stage per instance, hand-off, shared evidence branch
+   ops/answers.py              # the answer grammar both walkers read
+   tester/state.py             # HostTesterState, host-side, refuses when unreadable
+   tester/gate.py              # TesterGate: preview, workspace, steps, rows, pass, publish
+   tester/probes_model.py      # the probes artifact kind (born at 1)
+   tester/probes.py            # run, since window, snapshot/compare as evidence
+   tester/trust.py             # probe grant under FR_TESTER_TRUST_DIR, rechecked per run
+   commands/tester_cmd.py      # fr tester gate --run <id> [--yes] [--reset-step]
+   artifacts/spec_instances.py # spec 2 -> 3 hop; instance grammar needs stamp 3
+   artifacts/ops_env.py        # ops 2 -> 3 hop; env: needs stamp 3
    triage/{collect,pr_gates,lanes,ledger}.py # the driver and board read instances
+ tests/scenarios/tester-gate-walk.sh  # two environments through both walkers
+ docs/tester-gate.md                  # the operator guide
```

The walk across both walkers for a spec declaring `environments: staging, prod`:

```mermaid
sequenceDiagram
  participant O as operator
  participant D as fr ops gate
  participant T as fr tester gate
  participant F as forge (PR labels)
  O->>D: fr ops gate --run <id> --yes
  D->>F: devops@staging walked, passed (order check)
  D-->>O: next: fr tester gate --run <id>
  O->>T: fr tester gate --run <id> --yes
  T->>F: tester@staging passed, records pushed to the evidence branch
  O->>D: fr ops gate --run <id> --yes
  D->>F: devops@prod passed
  O->>T: fr tester gate --run <id> --yes
  T->>F: tester@prod passed (the last held instance)
  T-->>O: archive: housekeeping PR opened
```
