---
fr_schema: 2
---
# fr tester gate: an interactive, idempotent walker for the tester gate, with environment-scoped gates

Issue: derio-net/super-fr#1310 (triage batch `tester-gate-walker`). Sibling of the DevOps
stage, `fr ops gate` (#1220).

## Background

A run whose spec declares `gate: tester` ends at a Test Plan the operator walks by hand.
The close-out brief (`fr pickup --run`, `fr.run.closeout`, `packages/fr/src/fr/run/closeout.py:322-340`)
prints each step and the three `fr closeout outcome --step N --ran|--owed|--na …` lines.
Then the operator must:

- check by hand whatever part of a step a machine could check;
- remember which steps are recorded: a second `--ran` is refused, and an owed one needs
  `--supersede` (`packages/fr/src/fr/commands/closeout_cmd.py`, `outcome`);
- know that `fr closeout outcome` commits its journal entry where it runs. Run from the
  base clone, as the brief says, it commits to `main` (the command's own warning says
  "commit it on a branch, not the default branch");
- find `fr gate pass --pr <n> --gate tester --notes …` on their own
  (`pass_command`, `packages/fr/src/fr/commands/gate_cmd.py:335`).

The devops gate has all of this in one command. `fr ops gate --run <id>`
(`packages/fr/src/fr/ops/gate.py`, wired by `packages/fr/src/fr/commands/ops_gate_cmd.py`)
is a sequencer of eight stages (`STAGES`, `gate.py:1755-1773`). It is terminal-only,
previews by default and acts with `--yes`. It keeps per-run state outside every checkout
(`HostGateState`, `gate.py:306`). It records each devops Test Plan step through `fr closeout
outcome` in the ops workspace (stage 5, `gate.py:1236`), with the PR head's own outcomes
excluded (R12 of `2026-11-27-ops-gate-truth`). It asks with a fixed answer grammar
(`_ask_outcome`, `gate.py:1129`), asks about unwalked rows (`_ask_rows`, `gate.py:1359`),
passes the gate (stage 6) and archives (stage 8, `gate.py:1667`). Probes run with a
minimal environment and a timeout (`fr.ops.probe`, `MINIMAL_ENV` at `probe.py:19`), and
only under a host-side trust grant (`fr.ops.trust`, `trust_dir` at `trust.py:298`,
`grant_trust` at `trust.py:349`).

The reporting run (a label-printer app, six steps on a real printer) used an ad-hoc script
that showed what the tester gate needs: a check that the deployed build is the merged
one; "was the right thing printed since this step began", so an old print cannot satisfy a
step; a before/after snapshot pair across a restart; and a human verdict that a probe can
support but never replace, including "ran, with this deviation" (a substitute label stock
of the same size).

**Gates are per kind today.** A post-merge gate is a closed vocabulary, `tester | devops`
(`PostMergeGate`, `packages/fr/src/fr/gates.py:18`). A PR carries one `gate:<g>` label and
one `gate:<g>-passed` label per gate (`gate_label`, `packages/fr/src/fr/labels.py:234`;
`held_gates`, `labels.py:245`; `passed_gates`, `labels.py:282`). A Test Plan step's tag is
`[tester]` or `[devops]` (`_TAG_RE`, `packages/fr/src/fr/spec.py:566`), an untagged step
takes the run's gate (`effective_step_gate`, `packages/fr/src/fr/ops/testplan.py`), and
`fr ops gate` applies every post-merge op at stage 4 before stage 5 walks any step. Nothing
models an environment. A change that deploys to staging and then to production has four
gates in order: devops at staging, tester at staging, devops at production, tester at
production. fr cannot say that today.

Readers of the gate ledger (each reads `held_gates`, `passed_gates`, `pre_merge_held` or
`gate_label`): `fr.release_status` (`release_status.py:196`), `fr.triage.batch_closeout`
(`:190`), `fr.triage.batch_drive` (`:181`), `fr.triage.collect` (`:1070`, `:1099`),
`fr.triage.lanes` (`:53`, `:78`), `fr.triage.pr_gates` (`:37`), `fr.triage.readiness`
(`:208`), `fr.triage.wave_driver_snapshot` (`:370`), `fr.triage.wave_queue` (`:926`),
`fr.verification.labels` (`:79`, `:193`), `fr gate pass` (`gate_cmd.py:379`, `:401`,
`:438`), `fr.gatebackfill.apply` (`:270`) and `fr.gatebackfill.delivery` (`:230`).
Readers of a row's or run's gate name: `fr.verification.exit` (`Exit`, `exit.py:47`),
`fr.record.pr_body` (`:468`, `:855`), `fr.ops.holds`, `fr.run.dod` and
`fr.gatebackfill.model` (`:49`).

## Requirements

| ID | Requirement |
|---|---|
| R1 | A spec's `## Verification` section may declare its environments, in order, on one line: `environments: <env>[, <env>…]`. An environment name matches `[a-z][a-z0-9-]*` and has at most 31 characters, so `gate:devops@<env>-passed` fits GitHub's 50-character label limit. A second `environments:` line, a repeated name, or a malformed one is refused with the line number. |
| R2 | A post-merge gate exists as one or more **gate instances**: the unscoped `<gate>` (as today) and `<gate>@<env>` for each declared environment. A run gate (`gate: tester@staging`), a row gate (`gate: <row>=devops@prod`), a Test Plan step tag (`[tester@staging]`) and a post-merge op (`env: staging`) may each name an instance. Every reader refuses an environment the spec does not declare, an environment on a gate that is not post-merge, and an environment on a pre-merge op, naming the line or op. An untagged step still takes the unscoped instance of the run's gate. |
| R3 | `fr.gates` owns the instance grammar (one parse and one format) and the one instance order: the unscoped devops instance, then the unscoped tester instance, then for each declared environment in declared order its devops instance and then its tester instance. Every reader that needs an order uses this one. |
| R4 | The gate ledger is per instance. The labels are `gate:<instance>` and `gate:<instance>-passed`. `held_gates` and `passed_gates` return instances. The labels of an unscoped instance do not change, so a PR labelled before this change reads the same. |
| R5 | Every reader of the gate ledger reads instances by their base gate. Release status holds a release to release candidates while any instance is held. The pre-merge hold (`PRE_MERGE_HOLD_GATES`) is held by any devops instance. The collected close-out, the wave driver, the board lanes, readiness and the wave queue treat any held instance as the gate held. Verification label sync writes one `gate:<instance>` label per instance the run's exit names. The PR body's owed sections, the run's Definition of Done and gate backfill read a row's instance. |
| R6 | `fr gate pass --gate <instance>` passes one instance. It checks only that instance's evidence: its steps and rows, and for a devops instance its ops. It refuses while an instance earlier in R3's order is still held, naming that instance and the command that walks it. |
| R7 | `fr ops gate` walks the devops instances in R3's order. Stages 1-3 (pre-merge ops, release, verify-merge) run once. Stages 4-6 (the post-merge ops whose `env` is the instance's environment, that instance's devops steps, its gate pass) run once per devops instance, recorded per instance in the host-side state. When the next held instance in R3's order is a tester instance, the ops gate stops after the pass, exits 0, and names `fr tester gate --run <id>`. A rerun after that tester instance passed resumes at stage 4 of the next devops instance. A run with no environment walks exactly as today. |
| R8 | The walker that passes the run's last held instance archives the run (`fr archive --branch <feature>` with the close-out's filing flags) in its own workspace, then opens or refreshes its housekeeping PR. The other walker publishes its evidence branch as a housekeeping PR without archiving. So the ops gate's stage 8 archives only when no tester instance is held after its last devops instance. |
| R9 | `fr tester gate --run <id>` is the tester gate's walker. It runs on the harness host, from the base clone. It refuses a context that is not an operator's terminal, as `fr ops gate` does. Without `--yes` it previews and changes nothing: the instances in R3's order with their state, the next tester instance's steps with their recorded outcome or none, and what `--yes` would do. With `--yes` it acts. |
| R10 | Before it walks a step, the walker verifies the feature PR merged (`fr isolation verify-merge`). It refuses a run whose PR holds no tester instance. It refuses while an earlier instance in R3's order is held, naming the walker that owns it (`fr ops gate --run <id>` for a devops instance). |
| R11 | The walker records only on a non-default branch. It brings up or reuses `chore/archive-<plan-slug>` (cut from the default branch), and runs every `fr closeout outcome`, `fr acceptance set-status` and `fr gate pass` with that workspace as the checkout. When that branch's housekeeping PR has already merged, a later walk brings up `chore/archive-<plan-slug>-<k>`, the next free `k`. It refuses to record when the workspace's HEAD is the default branch. |
| R12 | The walk resumes. A step whose effective outcome is ran or n/a is skipped. An owed step is walked again and recorded with `--supersede`. Outcome entries and row walks that the merged feature PR's head carried are not counted, as in the DevOps stage, so a step that the delivering run recorded is walked again. |
| R13 | For each step the walker shows the step, runs its snapshot probes (R18), waits until the operator says the step is done, runs its other probes, shows their results, and asks for one answer: `ran <evidence>`; `dev <deviation>` (ran, with the deviation recorded as the evidence); `fail <what>` (recorded as owed, why `FAILED: <what>`); `owed <why>`; `na <reason>`; `retry` (runs the step's probes again); or `stop` (records nothing and ends the walk, exit 1). An answer that does not match is echoed with the grammar and asked again. The third miss in a row ends the walk, as in the DevOps stage. |
| R14 | A ran step whose `(rows: …)` pointer names rows records their walks through `fr closeout outcome` (harness `operator`, model `human`). After the steps, each row gated by the instance that is not walked (judged without the PR head's walks) is asked `ran <evidence>` or `owed <why>`, as the DevOps stage asks about devops rows. |
| R15 | Once every step of the instance is ran or n/a and every row of the instance is walked, the walker shows the `fr gate pass --gate <instance> --run <id> --notes <notes>` it will run, asks for confirmation, and runs it with `--yes`. While anything of the instance is owed it runs no pass, prints each owed item, and exits 1. |
| R16 | After the pass, the walker commits in its workspace, pushes the branch, and opens or refreshes the housekeeping PR, archiving first when R8 says it is the last. When the next held instance is a devops instance, its last line is `fr ops gate --run <id>`. |
| R17 | The walker keeps its state outside every checkout, per operator and per run (`~/.local/state/fr/tester-gate/`, `FR_TESTER_GATE_DIR` overrides), as JSON written atomically with mode 0600: each step's start time, each step's snapshot files, and the instances it finished. `--reset-step <n>` forgets step n's start time and snapshots. |
| R18 | A plan may declare **probes** in `probes.yaml` in its plan folder, a new artifact kind `probes` born at version 1 with a structure validator. A probe has an `id`, an optional `timeout`, an optional `since: true`, and either a `run` command, or a `snapshot` and `compare` pair, or all three. A Test Plan step names its probes with a `(probe: <id>[, <id>…])` pointer, parsed by `fr.spec` beside the op and rows pointers. `fr plan self-review` refuses a pointer that names no declared probe, and a probe pointer on a devops step. |
| R19 | A probe runs with the DevOps probes' minimal environment, timeout and output masking (`fr.ops.probe`, `fr.ops.mask`), in the walker's workspace. With `since: true` it gets `FR_STEP_SINCE`, the step's saved start time as an ISO-8601 UTC timestamp. That time is saved on the step's first walk and kept across reruns. A `snapshot` command runs when the step starts, before the operator acts, and its standard output is saved with mode 0600 in the host-side state. A `compare` command runs after the operator says the step is done, with `FR_SNAPSHOT` set to that saved file. |
| R20 | A probe never decides an outcome. Exit 0 reads "supports", and anything else "does not confirm", with its masked, clipped output. The operator's answer is the outcome. The evidence that is recorded names each probe and its result. A `ran` or `dev` over a probe that did not confirm is recorded with that probe's result and the words "operator judged ran". |
| R21 | Before the first probe of a walk runs, the walker shows every probe command and the files they refer to, and asks for a trust grant over that exact set, stored outside the repo, as `fr ops trust` does for ops. A probe set that changed since its grant is shown as the change and asked again. When the operator declines, no probe runs and the steps are walked without probes. |
| R22 | The close-out brief (`fr pickup --run`) of a run with a tester instance names `fr tester gate --run <id>` as the way to walk its tester steps, and keeps the per-step `fr closeout outcome` lines as the manual way. The DevOps stage's tester hand-off (stage 7) names the same command. |
| R23 | An operator guide, `docs/tester-gate.md`, describes the walker, probes, environments and the gate order. `docs/ops.md` describes the per-instance DevOps stage. |

## Design

### Gate instances (R1-R6)

`fr.gates` gains `GateInstance(gate: PostMergeGate, env: str | None)` with `parse`
(`"tester@staging"`), `__str__`, `base`, and `instance_order(envs) -> tuple[GateInstance,
…]`. `ENV_RE = r"[a-z][a-z0-9-]{0,30}"`. Every grammar that names a gate accepts an
instance where a post-merge gate is allowed:

- `fr.verification.spec_section`: an `environments:` line, kept on `SpecVerification.envs`
  (a tuple in declared order); the `gate:` line regex (`spec_section.py:52`) takes an
  optional `@<env>` after a post-merge gate. The check against the declared envs happens in
  the section parser, so every reader of the section sees the same refusal.
- `fr.spec`: `_TAG_RE` takes `[tester@<env>]`/`[devops@<env>]`; `Step.gate` becomes the
  instance string; `Step.probes` holds the `(probe: …)` ids. `StepGate` stays the base
  vocabulary for code that only needs the kind (`GateInstance.base`).
- `fr.ops.model`: `env: StrictStr | None` on an op. A pre-merge op with `env` is refused
  in the validator.
- `fr.verification.exit.Exit.gates`, `.run_gate` and `.row_gates` hold instance strings;
  `fr.ops.testplan.effective_step_gate` returns an instance; `steps_gated` filters by
  instance.

`fr.labels.gate_label(instance)` formats `gate:<instance>[-passed]`. `held_gates` and
`passed_gates` read every `gate:` label whose remainder parses as an instance (a
`-passed` suffix stripped), so a label with an environment never needs the spec to read
it. `pre_merge_held` is held by any devops instance. The readers listed in the Background
change from `g in POST_MERGE_GATES` or `"devops" in held` to a test on the base gate; each
gets a unit test with an instance label.

`fr gate pass --gate <instance>`: `gate_cmd.py:379`'s check takes the base gate. Its
evidence check (`fr.ops.holds.gate_items`) is filtered to the instance. A new check reads
the PR's labels and refuses while an earlier instance (R3) is held.

### Artifact versions

Three kinds change shape, each with its stamp bump, a registered migration and its
validator, in the same PR (`.claude/rules/artifact-versioning.md`):

- `spec` 2 → 3: an older fr refuses `gate: tester@staging` (its regex has no `@`), so a
  spec that uses the new grammar must not be read by one. The migration is stamp-only.
- `ops` 2 → 3: `env:` is a new key on an `extra="forbid"` model. The migration is
  stamp-only.
- `probes` is born at 1: registry entry, `repo_glob("plan", "*/probes.yaml")`, validator.
  Being born at 1, it needs no migration.

The PR runs `fr migrate artifacts --yes` and commits the result.

### The DevOps stage per instance (R7, R8)

`HostGateState` records stages 4-6 per instance (`stages_by_instance: {instance: [4, 5,
6]}`), keeping the flat `stages` list for 1-3, 7 and 8. A state file written before this
change has no per-instance key and reads as the unscoped instance. `fr.ops.gate.run` walks
1-3, then for each devops instance in R3's order that is held: 4-6 for that instance. After
an instance's stage 6, when the next held instance in R3's order is a tester instance, it
returns a `GateResult(waiting=True)` whose last line names `fr tester gate --run <id>`.
`apply_phase` for stage 4 selects the post-merge ops whose `env` equals the instance's
(`None` for the unscoped instance). Stage 7 is unchanged for a run with no environment. In
general it hands off every held tester instance. Stage 8 archives only when no held
instance follows the last devops instance; otherwise it publishes the ops branch as a
housekeeping PR without `fr archive`.

### The walker (R9-R17)

A new package `fr/tester/` mirrors `fr/ops/gate.py`'s split. The sequencer decides and
runs nothing; its ports run everything:

```
fr/tester/
  gate.py     — TesterGate, the stages, preview(), run() -> GateResult
  state.py    — HostTesterState: step start times, snapshot files, instances done (R17)
  probes.py   — ProbesFile model, load, run_probe_step (snapshot / run / compare) (R18-R20)
  trust.py    — the probe trust grant, built on fr.ops.trust's fingerprint and store (R21)
fr/commands/tester_cmd.py — `fr tester gate`, the real ports (git seam, forge, TtyPrompt)
```

Stages, for the next held tester instance:

1. **merged**: `fr isolation verify-merge --branch <feature>`; read the PR's labels;
   refuse with no tester instance held, or with an earlier instance held (R10).
2. **workspace**: `fr isolation up --branch chore/archive-<slug>[-<k>]` from the base
   clone, or reuse it (R11).
3. **trust**: only when a step of the instance names a probe (R21).
4. **steps**: each step of the instance in Test Plan order, skipped when recorded
   (R12), walked as R13 says, recorded with `fr closeout outcome` in the workspace (with
   `--supersede` over an owed outcome, `--pr-head <head>` on ran).
5. **rows**: R14's questions.
6. **pass**: R15.
7. **publish**: commit, push, PR, archive when last (R8, R16).

Completion of each stage is kept per instance in `HostTesterState`. As in the DevOps stage,
outcomes in the workspace are judged head-free (`head_entry_ids`, `head_walks` of the
pinned PR head), so a PR-controlled entry never counts.

The answer grammar extends `_ask_outcome` (`gate.py:1129`) with `dev`, `fail` and `stop`,
shared by both walkers through one grammar table. The DevOps stage does not offer the new
keywords.

### Probes (R18-R21)

```yaml
# docs/superpowers/plans/<slug>/probes.yaml
schema_version: 1
probes:
  - id: deployed
    run: curl -fsS http://print-server.example:5000/v2/health
  - id: printed
    since: true
    run: ./scripts/check-printed --since "$FR_STEP_SINCE" --size 30252 --orientation landscape
  - id: history
    snapshot: curl -fsS http://print-server.example:5000/labels
    compare: ./scripts/check-history --before "$FR_SNAPSHOT"
```

`run_probe_step` uses `fr.ops.probe.run_probe_full` with `probe_env` (`MINIMAL_ENV` plus
`FR_STEP_SINCE`/`FR_SNAPSHOT`) and `fr.ops.mask`. The trust fingerprint is the probe
texts plus the files they name (`fr.ops.trust.referenced_files`), stored under
`trust_dir()/tester/`. A grant for ops never grants probes, and the reverse.

### Environments end to end

```
## Verification
strategy: live
environments: staging, prod
gate: tester@prod

## Test Plan
1. [devops@staging] (op: deploy-staging) the staging deploy is live
2. [tester@staging] (probe: deployed, printed) print a 30252 label, landscape
3. [devops@prod] (op: deploy-prod) the production deploy is live
4. [tester@prod] (probe: printed) print the same label on production
```

The operator runs `fr ops gate --run <id> --yes` (stages 1-3, then 4-6 for
`devops@staging`, stop: "next: fr tester gate"), `fr tester gate --run <id> --yes` (step 2,
pass `tester@staging`, stop: "next: fr ops gate"), `fr ops gate` again (4-6 for
`devops@prod`, stop), and `fr tester gate` again (step 4, pass `tester@prod`, the last
held instance: archive and housekeeping PR).

## Design shape

```
packages/fr/src/fr/
  gates.py                    ~ GateInstance, ENV_RE, instance_order          (R2, R3)
  labels.py                   ~ gate_label/held_gates/passed_gates/pre_merge_held take instances (R4, R5)
  spec.py                     ~ [gate@env] tags, (probe: …) pointer          (R2, R18)
  verification/
    spec_section.py           ~ environments: line; gate: <instance>          (R1, R2)
    exit.py                   ~ Exit holds instances                           (R5)
    labels.py                 ~ one gate:<instance> per exit instance          (R5)
  ops/
    model.py                  ~ env: on a post-merge op                        (R2)
    testplan.py               ~ effective_step_gate -> instance               (R2)
    holds.py                  ~ gate_items/gated_steps/gated_rows per instance (R6)
    gate.py                   ~ stages 4-6 per devops instance; 7/8 hand-off   (R7, R8, R22)
  tester/                     + the walker                                     (R9-R21)
    gate.py  state.py  probes.py  trust.py
  commands/
    tester_cmd.py             + fr tester gate                                 (R9)
    gate_cmd.py               ~ --gate <instance>, order refusal               (R6)
  run/closeout.py             ~ brief names fr tester gate                     (R22)
  release_status.py, triage/{batch_closeout,batch_drive,collect,lanes,pr_gates,
    readiness,wave_driver_snapshot,wave_queue}.py, record/pr_body.py, run/dod.py,
    gatebackfill/{apply,delivery,model}.py
                              ~ read instances by base gate                    (R5)
  artifacts/registry.py       ~ spec 3, ops 3, probes 1 (+ migrations, validator)
docs/tester-gate.md           + operator guide                                 (R23)
docs/ops.md                   ~ per-instance DevOps stage                      (R23)
```

```mermaid
stateDiagram-v2
  [*] --> devops: unscoped devops held
  [*] --> tester: unscoped tester held
  devops --> tester: next held is tester (fr ops gate stops, names fr tester gate)
  tester --> devops: next held is devops (fr tester gate stops, names fr ops gate)
  devops --> archive: last held instance passed
  tester --> archive: last held instance passed
  archive --> [*]
```

## Verification

strategy: candidate
gate: tester
- tgw-live-walk: live — only an operator at a real terminal, on a released fr and a real run's Test Plan, shows the walk works end to end; the candidate scenario scripts the terminal.

The candidate walk installs this branch's fr through `.fr/candidate-install` and runs the
scenario `tests/scenarios/tester-gate-walk.sh`. It follows `fr-ops-gate-stage.sh`'s
pattern: a local bare origin, a fake forge inside a small in-process driver, the
operator's terminal replaced by scripted answers, and every other fr process the real
candidate. It walks a two-environment run through both walkers in R3's order.

## Test Plan

1. [tester] (rows: tgw-live-walk) After the release, an operator walks a real merged run with a tester gate and
   at least one probe using the released `fr tester gate --run <id>`: preview, then `--yes`
   to the gate pass, with one deliberate `stop` and a rerun that resumes at the stopped
   step. Probe trust is granted once, and the outcomes land on `chore/archive-<slug>`, not
   on `main`.

## Implementation Plans

To be written by fr-plan.
