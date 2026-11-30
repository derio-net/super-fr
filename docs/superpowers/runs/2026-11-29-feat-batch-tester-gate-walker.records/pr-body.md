<!-- rendered by fr for run 2026-11-29-feat-batch-tester-gate-walker; edit above this line only -->

## Findings

- `s1` (spec) — The last walker's archive cannot see the other walker's outcomes on a second unmerged branch — **fixed**
- `s2` (spec) — The wave driver's automatic gate pass skips R6's order refusal — **fixed**
- `s3` (spec) — The order check needs the declared environments, which labels do not carry — **fixed**
- `s4` (spec) — The list of gate-ledger and gate-name readers is incomplete — **fixed**
- `s5` (spec) — Op promotion adds an unscoped devops instance even when every op is env-scoped — **fixed**
- `s6` (spec) — The untagged-step rule differed from the code and was undefined under an env-scoped run gate — **fixed**
- `s7` (spec) — Per-instance stages left label predicates and the queue barrier unspecified — **fixed**
- `s8` (spec) — A step the PR head recorded as ran needs --supersede — **fixed**
- `s9` (spec) — The probe trust fingerprint was weaker than ops trust and its store could collide — **fixed**
- `s10` (spec) — An unreadable walker state file was unspecified — **fixed**
- `s11` (spec) — A tester housekeeping PR that does not archive might never be admitted to the queue — **fixed**
- `s12` (spec) — The Design shape left out modules the Design requires — **fixed**
- `p1-env-named-passed-is-ambiguous` (plan, phase 1) — An environment whose name ends in -passed makes its gate label ambiguous — **fixed**
- `p1-brainstorming-skill-stamps-spec-two` (plan, phase 1) — fr-brainstorming still tells authors to stamp a new spec fr_schema 2 — **fixed**
- `p1-verification-set-refuses-instances` (plan, phase 1) — fr verification set still refuses a gate instance — **fixed**
- `p1-r1` (plan, phase 1) — ops stub append_ops hard-codes schema_version 2, writing stale files and lowering a stamp-3 file with env to 2 — **fixed**
- `p1-r2` (plan, phase 1) — load_probes lets yaml.YAMLError escape, so a malformed probes.yaml crashes plan self-review — **fixed**
- `p1-r3` (plan, phase 1) — the -passed rule lived only in is_env; a [tester@x-passed] tag raised a bare ValueError and an op env x-passed passed — **fixed**
- `p1-r4` (plan, phase 1) — validate_spec accepted the instance grammar under fr_schema 2 — **fixed**
- `p1-r5` (plan, phase 1) — Probe.since and timeout used lax coercion in a closed-world model — **fixed**
- `p2-collect-misses-env-only-gate-labels` (plan, phase 2) — triage collect finds gated PRs by exact label, so a PR labelled only gate:<g>@<env> is never collected — **fixed**
- `p2-unscoped-only-readers-left` (plan, phase 2) — Three readers still name only the unscoped devops/tester gate — **fixed**
- `p2-docs-pages-stale` (plan, phase 2) — fr docs check reports the gate-ledger pages stale for this branch — **refuted**
- `p2-r1` (plan, phase 2) — pass_gate treated unread labels (pr_view labels None) as none, so the driver's order check failed open — **fixed**
- `p2-r2` (plan, phase 2) — the driver returned did=True on GateOrderRefused, so a refused pass counted as progress every pass — **fixed**
- `p2-r3` (plan, phase 2) — gate_actions planned passes alphabetically, not in R3 order, and the refusal named --run <id> without the run — **fixed**
- `p2-r4` (plan, phase 2) — the board lane was tester-first, so with scoped labels it showed a pass command pass_gate refuses — **fixed**
- `p2-r5` (plan, phase 2) — ops_promoted was one bool, so a rows-only devops@env with no op of its own never auto-passed — **fixed**
- `p3-ops-gate-stages-unscoped` (plan, phase 3) — fr.ops.gate stages 4-7 still pass the unscoped devops/tester instances only (carried from p2-unscoped-only-readers-left) — **fixed**
- `p5-docs-pages-stale` (plan, phase 5) — the gate-ledger pages are stale for this branch (carried from p2-docs-pages-stale) — **fixed**
- `p3-r1` (plan, phase 3) — stage 8 recorded itself done when it only pushed, so a tester instance passed by hand was never archived and devops_brief claimed a housekeeping PR — **fixed**
- `p3-r2` (plan, phase 3) — spec R7 ("no environment walks exactly as today") contradicted the stage-8 hand-off for no-env runs — **fixed**
- `p3-r3` (plan, phase 3) — with an older host state file an unscoped mark(6) cleared the flat forgotten list scoped instances read, so a stale devops@<env>-passed label read passed — **fixed**
- `p3-r4` (plan, phase 3) — tester_held trusted a tester@<env>-passed label after a refresh forgot stage 7 and new tester work was owed — **fixed**
- `p4-evidence-workspace-not-refreshed` (plan, phase 4) — The walker does not bring the evidence workspace up to the default branch before recording (phase 4) — **fixed**
- `p4-r1` (plan, phase 4) — the merged-housekeeping-PR refusal tested p.get('merged'), a key no GhClient list_prs_by_head record carries, so it never fired — **fixed**
- `p4-r2` (plan, phase 4) — the devops case reused the ops workspace without stage 3, so it could record on and push an unrebased PR-head tree — **fixed**
- `p4-r3` (plan, phase 4) — host passed/finished never cleared, so an instance held again skipped its walk and pass and only published — **fixed**
- `p4-r4` (plan, phase 4) — the walker chose held instances by labels only, unlike Gate.tester_held, so it refused an ops-gate hand-off — **fixed**
- `p4-r5` (plan, phase 4) — TestPlanInstanceError and the exit readers' errors escaped _steps and preview as tracebacks — **fixed**
- `p4-r6` (plan, phase 4) — the preview judged outcomes with the PR head's own counted and from the base clone, and hid a passed-but-unpublished instance — **fixed**
- `p4-r7` (plan, phase 4) — the PR head sha was not fetched, so after the feature branch was deleted the walker refused with an opaque git error — **fixed**
- `p4-r8` (plan, phase 4) — a wrong-typed known section in the tester state file was read as empty and overwritten — **fixed**
- `p4-r9` (plan, phase 4) — the unreadable-state message named --reset-step, which refused on that file, and --reset-step wrote without --yes — **fixed**
- `p4-r10` (plan, phase 4) — missing tests: real forge merged shape, archive once across walkers, order refusal from pass, instance-rule error, pre-stage-3 reuse, reopened instance — **fixed**
- `p5-r1` (plan, phase 5) — still_granted and the post-done and pre-snapshot re-checks had no direct tests; only the retry path was pinned — **fixed**
- `p5-r2` (plan, phase 5) — probe output was printed raw, so a probe could forge the evidence line with control sequences — **fixed**
- `p5-r3` (plan, phase 5) — snapshot stdout was captured and saved unbounded — **fixed**
- `p5-r4` (plan, phase 5) — tester-gate.md omitted the confirm-when-done prompt, the silent standing grant and the per-instance re-ask — **fixed**
- `p5-r5` (plan, phase 5) — tgw-probe-trust and tgw-walker level refs missed the tests proving their clauses — **fixed**
- `p5-r6` (plan, phase 5) — an OSError while fingerprinting named files crashed the walk instead of declining — **fixed**
- `l-security-r1` (plan) — the probe trust prompt and step text printed PR-authored commands raw, so terminal escapes could show a harmless command while bash ran another — **fixed**
- `l-errors-r1` (plan) — the tester walker read an unread PR label set as none, forgetting host state and letting _publish archive while instances were held — **fixed**
- `l-errors-r2` (plan) — forge errors escaped fr tester gate's run() and preview() as tracebacks — **fixed**
- `l-errors-r3` (plan) — tester_cmd called devops_gated unguarded, so SettingsError or OpsLoadError crashed it — **fixed**
- `l-errors-r4` (plan) — an unreadable ops carrier promoted only the unscoped devops, so the driver could pass devops@<env> on walked rows with its ops unread — **fixed**
- `l-errors-r5` (plan) — a held fr archive in the tester walker still exited 0, marked the instance finished and opened a PR claiming the archive — **fixed**
- `l-errors-r6` (plan) — _ensure_head dropped each fetch's error from its refusal — **fixed**
- `l-errors-r7` (plan) — a failed snapshot hid its output and was silently re-taken on a later walk — **fixed**
- `l-errors-r8` (plan) — still_granted reported every cause as 'workspace or probe set changed' — **fixed**
- `l-errors-r9` (plan) — the ops gate preview swallowed a walk_instances failure and showed the default walk — **fixed**
- `l-simplicity-r1` (plan) — instance gate/env parsed by hand about ten times; GateInstance.base aliased .gate — **fixed**
- `l-simplicity-r2` (plan) — archive and housekeeping-PR opening written twice — **fixed**
- `l-simplicity-r3` (plan) — one-line lease wrappers and a copied TesterGate.publish — **fixed**
- `l-simplicity-r4` (plan) — TesterGate.instance_walked repeated Gate.instance — **fixed**
- `l-simplicity-r5` (plan) — handoff_command rebuilt walker_command — **fixed**
- `l-simplicity-r6` (plan) — the PR label read was open-coded in five places — **fixed**
- `l-simplicity-r7` (plan) — ops/gate.py run() could not be read in one pass — **fixed**
- `l-simplicity-r8` (plan) — three keys plus an in-place copy for the forgotten stages — **fixed**
- `l-simplicity-r9` (plan) — stage_7's pass note was two near-identical strings — **fixed**
- `l-docs-accuracy-r1` (plan) — fr-triage.md said an env-instance PR sits in the lane of its first instance in the pass order — **fixed**
- `l-docs-accuracy-r2` (plan) — tester-gate.md's exit table overstated exit 2 and understated exit 1 — **fixed**
- `l-docs-accuracy-r3` (plan) — tester-gate.md's walkthrough left out stage 7 before the hand-off — **fixed**
- `l-docs-accuracy-r4` (plan) — the shape file's sequence diagram called fr ops gate without --yes — **fixed**

## Out-of-scope findings

- `p5-r7` (plan, phase 5) — fr.ops.trust.referenced_files silently drops a symlinked probe file whose target leaves the workspace — **deferred** → https://github.com/derio-net/super-fr/issues/1828
- `p5-r8` (plan, phase 5) — plan_rel from the run cursor is not validated, so probes.yaml could be read from outside the workspace — **deferred** → https://github.com/derio-net/super-fr/issues/1829
- `l-security-r2` (plan) — the wave driver auto-passes a tester instance on rows walked at the default tip, counting walks the merged PR head carried and ignoring the instance's Test Plan steps — **deferred** → https://github.com/derio-net/super-fr/issues/1830
- `l-security-r3` (plan) — fr ops trust's describe prints op commands and probes without stripping control characters — **deferred** → https://github.com/derio-net/super-fr/issues/1832
- `l-errors-r10` (plan) — a malformed gate:<x>@<Env> label is silently not a gate label — **deferred** → https://github.com/derio-net/super-fr/issues/1833

## Shape of the change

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

## Review lenses

| Lens | Why | Files examined | Findings |
| --- | --- | --- | --- |
| docs-accuracy | rule `docs/explainers/*.md, docs/*.md, docs/reference/*.md` (docs/explainers/fr-brainstorming-and-plan.md) | 33 | l-docs-accuracy-r1 fixed, l-docs-accuracy-r2 fixed, l-docs-accuracy-r3 fixed, l-docs-accuracy-r4 fixed |
| errors | brainstorm: "two walkers hand off through forge labels and host state; every unreadable label, state file or probe must refuse, not pass" | 32 | l-errors-r1 fixed, l-errors-r2 fixed, l-errors-r3 fixed, l-errors-r4 fixed, l-errors-r5 fixed, l-errors-r6 fixed, l-errors-r7 fixed, l-errors-r8 fixed, l-errors-r9 fixed, l-errors-r10 out of scope (https://github.com/derio-net/super-fr/issues/1833) |
| security | brainstorm: "probes run PR-authored commands on the operator host under a trust grant, and outcomes must be judged without PR-carried evidence" | 25 | l-security-r1 fixed, l-security-r2 out of scope (https://github.com/derio-net/super-fr/issues/1830), l-security-r3 out of scope (https://github.com/derio-net/super-fr/issues/1832) |
| simplicity | spec-review: "environment-scoped instances touch about 25 readers and two walkers that hand off; check for a smaller cut that still meets q-environments" | 5 | l-simplicity-r1 fixed, l-simplicity-r2 fixed, l-simplicity-r3 fixed, l-simplicity-r4 fixed, l-simplicity-r5 fixed, l-simplicity-r6 fixed, l-simplicity-r7 fixed, l-simplicity-r8 fixed, l-simplicity-r9 fixed |

## Pre-merge verification owed

None.

## Post-merge verification owed

- `tgw-live-walk` — An operator walks a real merged run's tester steps with the released fr tester gate, probes included, through a stop and a resumed rerun to the gate pass, with the outcomes on the archive branch and none on main. — only an operator at a real terminal, on a released fr and a real run's Test Plan, shows the walk works end to end; the candidate scenario scripts the terminal.

## Manual operations

None.

## PR settle

- `git.settle.conflicts`: `fix` (default)
- `git.settle.ci`: `fix` (default)

The repo setting applies.

## Owed actions discharged

None.

## Tests

CI (`ci-ok`) green on `524cfef2beefff5a5f6135c91328d94bc11a2ebe` merged with `unknown`.

## Proportionality

```text
proportionality: merge-base ff4dd95756f9caec86f231142b77e2f9060caa07

## Unreferenced new files

- .changes/feat-batch-tester-gate-walker.yaml

## Out-of-plan touches

- .hermes/skills/fr/fr-brainstorming/SKILL.md
- .hermes/skills/fr/fr-devops-gate/SKILL.md
- .opencode/skills/fr-brainstorming/SKILL.md
- .opencode/skills/fr-devops-gate/SKILL.md
- docs/explainers/fr-brainstorming-and-plan.md
- docs/explainers/fr-devops-gate.md — justified by p5-docs-pages-stale-resolved
- docs/explainers/fr-exit-gates.md — justified by p2-docs-pages-stale, p5-docs-pages-stale
- docs/explainers/fr-triage.md
- docs/explainers/fr-wave-driver.md
- docs/explainers/index.md — justified by p5-docs-pages-stale-resolved
- docs/gate-backfill.md — justified by p2-docs-pages-stale, p5-docs-pages-stale, p5-docs-pages-stale-resolved
- docs/herdr-control-sessions.md — justified by p5-docs-pages-stale-resolved
- docs/reference/dispatch-lifecycle.md — justified by p5-docs-pages-stale-resolved
- docs/reference/workflow-shapes.md — justified by p5-docs-pages-stale-resolved
- docs/verification-strategies.md — justified by p2-docs-pages-stale, p5-docs-pages-stale, p5-docs-pages-stale-resolved
- packages/fr/src/fr/archive_preview.py
- packages/fr/src/fr/commands/ops_cmd.py
- packages/fr/src/fr/commands/triage_drive_loose.py
- packages/fr/src/fr/gh.py
- packages/fr/src/fr/ghclient.py
- packages/fr/src/fr/ops/answers.py
- packages/fr/src/fr/ops/gap.py
- packages/fr/src/fr/ops/load.py
- packages/fr/src/fr/ops/mask.py
- packages/fr/src/fr/ops/probe.py
- packages/fr/src/fr/ops/stub.py
- packages/fr/src/fr/plan_review/__init__.py
- packages/fr/src/fr/real_ghclient.py
- packages/fr/src/fr/real_ghrestclient.py
- packages/fr/src/fr/triage/batch_drive_types.py
- packages/fr/src/fr/verification/baseline.py
- packages/fr/src/fr/verification/rows.py
- plugins/super-fr/skills/fr-brainstorming/SKILL.md — justified by p1-brainstorming-skill-stamps-spec-two
- plugins/super-fr/skills/fr-devops-gate/SKILL.md
- tests/scenarios/fr-ops-gate-stage.sh
- tests/scenarios/repo-settings-policy-off.sh
- tests/scenarios/spec-requirements-table.sh
- tests/scenarios/test-plan-repair-covers-refused.sh
- tests/unit/fakes.py
- tests/unit/test_migration_ops_none.py
- tests/unit/test_migration_runner.py
- tests/unit/test_ops_artifacts.py
- tests/unit/test_ops_cli.py
- tests/unit/test_ops_gap.py
- tests/unit/test_ops_stub.py
- tests/unit/test_placement_move.py
- tests/unit/test_run_adopt.py
- tests/unit/test_run_cli.py
- tests/unit/test_spec_requirements_prose.py — justified by p1-brainstorming-skill-stamps-spec-two
- tests/unit/test_spec_requirements_table_migration.py
- tests/unit/test_validate_artifacts.py
- tests/unit/triage_fixtures.py

## Size

8313 lines changed (+7827 -486; fr artifacts excluded) against an estimate of 4300 (1.9×).

## Phases

5 agentic phases serve 22 of 26 requirements (R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15, R16, R17, R18, R19, R20, R21, R22).
```

## Cost

| step | turns | cost | main turns | main cache-read / output | main cost | subagent turns | subagent cache-read / output | subagent cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| brainstorm | 30 | — | 30 | 5.5M / 40k | — | — | — | — |
| spec-review | 45 | — | 10 | 2.5M / 14k | — | 35 | 4.5M / 29k | — |
| plan | 12 | — | 12 | 3.5M / 35k | — | — | — | — |
| plan-review | — | — | — | — | — | — | — | — |
| implement | 953 | — | 165 | 42.8M / 102k | — | 788 | 160.7M / 579k | — |
| journal-check | — | — | — | — | — | — | — | — |
| lens-review | — | — | — | — | — | — | — | — |
| deliver | 244 | — | 23 | 9.3M / 20k | — | 221 | 51.1M / 158k | — |
| (outside run) | 66 | — | 66 | 30.0M / 30k | — | — | — | — |
| **total** | | — | | | | | | |

| phase | tier | bound | ran | executor turns | executor cache-read / output | executor cost | reviewer turns | reviewer cache-read / output | reviewer cost | orchestrator turns | orchestrator cache-read / output | orchestrator cost |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | hard | claude-opus-5-5 | claude-opus-5-5 | 189 | 38.0M / 99k | — | 20 | 2.7M / 14k | — | 46 | 8.2M / 26k | — |
| 2 | hard | claude-opus-5-5 | claude-opus-5-5 | 140 | 28.6M / 76k | — | 25 | 3.4M / 15k | — | 61 | 15.1M / 35k | — |
| 3 | hard | claude-opus-5-5 | claude-opus-5-5 | 103 | 22.8M / 104k | — | 12 | 1.4M / 15k | — | 16 | 4.8M / 11k | — |
| 4 | standard | claude-sonnet-5 | claude-sonnet-5-5 ≠ | 83 | 17.4M / 97k | — | 30 | 4.3M / 23k | — | 12 | 3.9M / 12k | — |
| 5 | standard | claude-sonnet-5 | claude-sonnet-5-5 ≠ | 152 | 37.1M / 114k | — | 34 | 4.8M / 23k | — | 30 | 10.8M / 19k | — |

_`ran` is shown only for an attempt that recorded its bound model; `≠` marks a phase that ran on a different model family._

Sessions: 1 read, 0 unavailable.

_Dollars are `—`: no cost recorded yet. A harness may write a session's cost only when the session ends (Claude Code does). `fr run cost 2026-11-29-feat-batch-tester-gate-walker` reads it afterwards._
