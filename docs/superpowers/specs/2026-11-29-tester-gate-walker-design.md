---
fr_schema: 3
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
takes devops when the run's exit gates include devops, else tester (`effective_step_gate`,
`packages/fr/src/fr/ops/testplan.py:16-24`), and
`fr ops gate` applies every post-merge op at stage 4 before stage 5 walks any step. Nothing
models an environment. A change that deploys to staging and then to production has four
gates in order: devops at staging, tester at staging, devops at production, tester at
production. fr cannot say that today.

Readers of the gate ledger (each reads `held_gates`, `passed_gates`, `pre_merge_held` or
`gate_label`): `fr.release_status` (`release_status.py:196`), `fr.triage.batch_closeout`
(`:190`), `fr.triage.batch_drive` (`:181`), `fr.triage.collect` (`:1070`, `:1099`),
`fr.triage.lanes` (`:53`, `:78`), `fr.triage.pr_gates` (`:37`, and `:45-49`, which compares
gates for equality and tests `gate == "devops"`), `fr.triage.wave_driver_execute` (`:701-713`,
which passes a gate through `fr.verification.labels.pass_gate` without `fr gate pass`),
`fr.commands.triage_batch_cmd` (`:2015`, the gate-pass comment markers), `fr.triage.readiness`
(`:208`), `fr.triage.wave_driver_snapshot` (`:370`), `fr.triage.wave_queue` (`:926`),
`fr.verification.labels` (`:79`, `:193`), `fr gate pass` (`gate_cmd.py:379`, `:401`,
`:438`), `fr.gatebackfill.apply` (`:270`), `fr.gatebackfill.delivery` (`:230`),
`fr.gatebackfill.trackers` (`:25-26`, the `fr-gate:`/`fr-gate-passed:` marker regexes, which
reject `@`), `fr.gatebackfill.close` (`:357`, trackers keyed by gate) and `fr.ops.gate`
(`:1637` `run_gate == "tester"`, `:1647` `"tester" in held_gates`, `:1752` the literal
`gate:devops-passed`).
Readers of a row's or run's gate name: `fr.verification.exit` (`Exit`, `exit.py:47`),
`exit.py:63-64`, `:85`, which intersect with `POST_MERGE_GATES`, and `_promote`,
`exit.py:132-142`, which adds `devops` whenever the plan has an op), `fr.record.pr_body`
(`:468`, `:855`), `fr.ops.holds`, `fr.run.dod`, `fr.triage.ledger` (`:205`, `:212`,
`row_gates == run_gate`), `fr.gatebackfill.candidates` (`:130`, `:398`,
`spec_run_gate == "devops"`) and `fr.gatebackfill.model` (`:49`).

## Requirements

| ID | Requirement |
|---|---|
| R1 | A spec's `## Verification` section may declare its environments, in order, on one line: `environments: <env>[, <env>…]`. An environment name matches `[a-z][a-z0-9-]*` and has at most 31 characters, so `gate:devops@<env>-passed` fits GitHub's 50-character label limit, and does not end in `-passed`, so `gate:tester@<env>` never reads as another instance's passed label. A second `environments:` line, a repeated name, or a malformed one is refused with the line number. |
| R2 | A post-merge gate exists as one or more **gate instances**: the unscoped `<gate>` (as today) and `<gate>@<env>` for each declared environment. A run gate (`gate: tester@staging`), a row gate (`gate: <row>=devops@prod`), a Test Plan step tag (`[tester@staging]`) and a post-merge op (`env: staging`) may each name an instance. Every reader refuses an environment the spec does not declare, an environment on a gate that is not post-merge, and an environment on a pre-merge op, naming the line or op. In a spec that declares no environment, an untagged step takes the unscoped devops instance when the run's exit holds it, else the unscoped tester instance, as today. In a spec that declares environments, every Test Plan step names its instance in its tag, and an untagged step is refused. |
| R2a | A plan's ops promote the run's exit per instance: a post-merge op with `env: <e>` adds `devops@<e>`, and an op with no `env` adds the unscoped `devops`. A plan whose ops all name an environment adds no unscoped devops instance. |
| R3 | `fr.gates` owns the instance grammar (one parse and one format) and the one instance order: the unscoped devops instance, then the unscoped tester instance, then for each declared environment in declared order its devops instance and then its tester instance. Every reader that needs an order uses this one. |
| R4 | The gate ledger is per instance. The labels are `gate:<instance>` and `gate:<instance>-passed`. `held_gates` and `passed_gates` return instances. The labels of an unscoped instance do not change, so a PR labelled before this change reads the same. |
| R5 | Every reader of the gate ledger reads instances by their base gate. Release status holds a release to release candidates while any instance is held. The pre-merge hold (`PRE_MERGE_HOLD_GATES`) is held by any devops instance. The collected close-out, the wave driver, the board lanes, readiness and the wave queue treat any held instance as the gate held. Verification label sync writes one `gate:<instance>` label per instance the run's exit names. The PR body's owed sections, the run's Definition of Done, the triage ledger and gate backfill (its candidates, its tracker markers `fr-gate:<instance>` and `fr-gate-passed:<instance>`, and its tracker close) read a row's instance. A label whose remainder does not parse as an instance is not a gate label, as today. |
| R6 | `fr gate pass --gate <instance>` passes one instance. It checks only that instance's evidence: its steps and rows, and for a devops instance its ops. It refuses while an instance earlier in R3's order is still held, naming that instance and the command that walks it. The order check lives in the one pass path, `fr.verification.labels.pass_gate`, so the wave driver's automatic pass (`fr.triage.pr_gates.gate_actions`, `fr.triage.wave_driver_execute`) obeys it too. |
| R6a | The order check reads the environment order from the run's spec at the default ref. A PR carrying an environment-scoped gate label is refused (exit 2, naming the label) when no run resolves for it or its spec's `## Verification` cannot be read. A PR whose labels name only unscoped instances is checked as today. |
| R7 | `fr ops gate` walks the devops instances in R3's order. Stages 1-3 (pre-merge ops, release, verify-merge) run once. Stages 4-6 (the post-merge ops whose `env` is the instance's environment, that instance's devops steps, its gate pass) run once per devops instance, recorded per instance in the host-side state. When the next held instance in R3's order is a tester instance, the ops gate stops after the pass, exits 0, and names `fr tester gate --run <id>`. A rerun after that tester instance passed resumes at stage 4 of the next devops instance. Stage 6's done check reads `gate:<instance>-passed`. The `fr-queue:postmerge-done` label and marker are written once, after the first devops instance's stage 4, because the merge is then deployed. Stage 7's automatic pass of a tester instance that owns nothing applies to each tester instance. The hand-off is its own result (`GateResult.handoff`, the command it names), never the merge queue's `waiting`. A run with no environment walks its unscoped devops and tester instances as today, except that stage 8 archives only once no instance is held, per R8. |
| R8 | A run has one evidence branch, shared by both walkers, so one housekeeping PR carries every outcome and the archive sees them all. When the run's exit holds any devops instance, it is the DevOps stage's ops branch `chore/ops-<slug>`. Otherwise it is `chore/archive-<plan-slug>`. The walker that passes the run's last held instance runs `fr archive --branch <feature>` (with the close-out's filing flags) on that branch and opens or refreshes the housekeeping PR. A walker that is not last pushes its commits to the branch and opens no PR. So the ops gate's stage 8 archives only when no tester instance is held after its last devops instance. |
| R8a | Both walkers push the shared ops branch with one lease, the pushed sha kept in the DevOps stage's host-side state (`HostGateState.pushed`). The tester walker reads that lease before its push and writes the new sha after it, so the DevOps stage's next push still leases correctly. A push the lease refuses stops the walk, exit 2, naming the branch. |
| R9 | `fr tester gate --run <id>` is the tester gate's walker. It runs on the harness host, from the base clone. It refuses a context that is not an operator's terminal, as `fr ops gate` does. Without `--yes` it previews and changes nothing: the instances in R3's order with their state, the next tester instance's steps with their recorded outcome or none, and what `--yes` would do. With `--yes` it acts. |
| R10 | Before it walks a step, the walker verifies the feature PR merged (`fr isolation verify-merge`). It refuses a run whose PR holds no tester instance. It refuses while an earlier instance in R3's order is held, naming the walker that owns it (`fr ops gate --run <id>` for a devops instance). |
| R11 | The walker records only on the run's evidence branch (R8), never on the default branch. For a run with a devops instance it reuses the DevOps stage's ops workspace, and refuses, naming `fr ops gate --run <id>`, while that workspace does not exist. Otherwise it brings up or reuses `chore/archive-<plan-slug>`, cut from the default branch. It runs every `fr closeout outcome`, `fr acceptance set-status` and `fr gate pass` with that workspace as the checkout. It refuses to record when the workspace's HEAD is the default branch, and when the evidence branch's housekeeping PR has already merged (naming `fr closeout outcome` on a new branch as the manual way). |
| R12 | The walk resumes. A step whose effective outcome is ran or n/a is skipped. An owed step is walked again. Any step that has an effective outcome is recorded with `--supersede`, as the DevOps stage does. Outcome entries and row walks that the merged feature PR's head carried are not counted, as in the DevOps stage, so a step that the delivering run recorded is walked again. |
| R13 | For each step the walker shows the step, runs its snapshot probes (R18), waits until the operator says the step is done, runs its other probes, shows their results, and asks for one answer: `ran <evidence>`; `dev <deviation>` (ran, with the deviation recorded as the evidence); `fail <what>` (recorded as owed, why `FAILED: <what>`); `owed <why>`; `na <reason>`; `retry` (runs the step's probes again); or `stop` (records nothing and ends the walk, exit 1). An answer that does not match is echoed with the grammar and asked again. The third miss in a row ends the walk, as in the DevOps stage. |
| R14 | A ran step whose `(rows: …)` pointer names rows records their walks through `fr closeout outcome` (harness `operator`, model `human`). After the steps, each row gated by the instance that is not walked (judged without the PR head's walks) is asked `ran <evidence>` or `owed <why>`, as the DevOps stage asks about devops rows. |
| R15 | Once every step of the instance is ran or n/a and every row of the instance is walked, the walker shows the `fr gate pass --gate <instance> --run <id> --notes <notes>` it will run, asks for confirmation, and runs it with `--yes`. While anything of the instance is owed it runs no pass, prints each owed item, and exits 1. |
| R16 | After the pass, the walker commits in its workspace, pushes the branch, and opens or refreshes the housekeeping PR, archiving first when R8 says it is the last. When the next held instance is a devops instance, its last line is `fr ops gate --run <id>`. |
| R17 | The walker keeps its state outside every checkout, per operator and per run (`~/.local/state/fr/tester-gate/`, `FR_TESTER_GATE_DIR` overrides), as JSON written atomically with mode 0600: each step's start time, each step's snapshot files, and the instances it finished. `--reset-step <n>` forgets step n's start time and snapshots. An unreadable state file, or a step whose recorded snapshot file is missing, refuses the walk (exit 2), naming the file and `--reset-step <n>`; it is never read as empty. |
| R18 | A plan may declare **probes** in `probes.yaml` in its plan folder, a new artifact kind `probes` born at version 1 with a structure validator. A probe has an `id`, an optional `timeout`, an optional `since: true`, and either a `run` command, or a `snapshot` and `compare` pair, or all three. A Test Plan step names its probes with a `(probe: <id>[, <id>…])` pointer, parsed by `fr.spec` beside the op and rows pointers. `fr plan self-review` refuses a pointer that names no declared probe, and a probe pointer on a devops step. |
| R19 | A probe runs with the DevOps probes' minimal environment, timeout and output masking (`fr.ops.probe`, `fr.ops.mask`), in the walker's workspace. With `since: true` it gets `FR_STEP_SINCE`, the step's saved start time as an ISO-8601 UTC timestamp. That time is saved on the step's first walk and kept across reruns. A `snapshot` command runs when the step starts, before the operator acts, and its standard output is saved with mode 0600 in the host-side state. A `compare` command runs after the operator says the step is done, with `FR_SNAPSHOT` set to that saved file. |
| R20 | A probe never decides an outcome. Exit 0 reads "supports", and anything else "does not confirm", with its masked, clipped output. A probe that runs past its `timeout` (default the DevOps probes' timeout) is killed and reads "does not confirm: timed out after <n> s". The operator's answer is the outcome. The evidence that is recorded names each probe and its result. A `ran` or `dev` over a probe that did not confirm is recorded with that probe's result and the words "operator judged ran". |
| R21 | Before the first probe of a walk runs, the walker shows every probe command and the files they refer to, and asks for a trust grant over that exact set and the committed code tree, with the same fingerprint and the same refusal of uncommitted paths as `fr ops trust` for ops. The grant is stored outside the repo under its own root (`~/.local/state/fr/tester-trust/`, `FR_TESTER_TRUST_DIR` overrides), never inside the ops trust directory. A probe set that changed since its grant is shown as the change and asked again. When the operator declines, no probe runs and the steps are walked without probes. |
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
  the intersections with `POST_MERGE_GATES` (`exit.py:63-64`, `:85`) test the base gate, and
  `_promote` (`exit.py:132-142`) adds one devops instance per op environment (R2a).
  `fr.ops.testplan.effective_step_gate` returns an instance (R2's rule); `steps_gated`
  filters by instance.

`fr.labels.gate_label(instance)` formats `gate:<instance>[-passed]`. `held_gates` and
`passed_gates` read every `gate:` label whose remainder parses as an instance (a
`-passed` suffix stripped), so a label with an environment never needs the spec to read
it. `pre_merge_held` is held by any devops instance. The readers listed in the Background
change from `g in POST_MERGE_GATES` or `"devops" in held` to a test on the base gate; each
gets a unit test with an instance label.

`fr gate pass --gate <instance>`: `gate_cmd.py:379`'s check takes the base gate. Its
evidence check (`fr.ops.holds.gate_items`) is filtered to the instance. The order check is
`order_refusal(labels, envs, instance)`, called by `fr.verification.labels.pass_gate`, the
one path both `fr gate pass` and the wave driver take. `envs` comes from the run's spec at
the default ref (R6a): the command resolves the run as `_tester_evidence` does
(`gate_cmd.py:171-182`), and the driver from the batch's run. A PR with an
environment-scoped label and no readable spec is refused there, unlike today's tester path,
which passes with no checkout. Equality readers (`pr_gates.py:45-49`, `ledger.py:205`,
`:212`) compare instances; kind readers compare `GateInstance.base`.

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

`HostGateState` records stages 4-6 per scoped devops instance and stage 7 per scoped tester
instance (`stages_by_instance: {instance: [4, 5, 6]}`, `{tester@<e>: [7]}`), keeping the flat
`stages` list for 1-3, 8 and the stages of the unscoped instances. The stages a refresh
forgot are kept per instance the same way, and stage 4 settles only its own instance's
reopened ops, so one instance's walk never makes another's stale `-passed` label read as
passed. A state file written before this change has no per-instance key and reads as the
unscoped instance; its flat forgotten list holds for every instance. `fr.ops.gate.run` walks
1-3, then for each devops instance in R3's order that is held: 4-6 for that instance. After
an instance's stage 6, when the next held instance in R3's order is a tester instance, it
returns a `GateResult(ok=True, handoff="fr tester gate --run <id>")`, whose last line names
it. `waiting` keeps its one meaning, the merge queue (`gate.py:1849`). `_passed`
(`gate.py:1740-1752`) reads `gate:<instance>-passed`. Stage 4 writes
`fr-queue:postmerge-done` and its marker only on the first devops instance
(`gate.py:1103-1114`).
`apply_phase` for stage 4 selects the post-merge ops whose `env` equals the instance's
(`None` for the unscoped instance). Stage 7 is unchanged for a run with no environment. In
general it hands off every held tester instance. Stage 8 archives and opens the housekeeping PR
only when no held instance follows the last devops instance; otherwise it only pushes the
ops branch (R8), and the tester walker that passes the last instance archives on that same
branch and opens the PR. An ops-branch PR is already housekeeping the queue admits
(`fr.triage.operator_entries`, `:83`); a tester-only run's `chore/archive-<slug>` PR always
archives (its walker is the only walker, so it is last), so it changes the run file and the
plan journal, which is what the queue's attribution reads (`batch_drive.py:1028-1036`).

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
2. **workspace**: the run's evidence branch (R8, R11): the DevOps stage's ops workspace,
   or `fr isolation up --branch chore/archive-<slug>` from the base clone, or its reuse.
3. **trust**: only when a step of the instance names a probe (R21).
4. **steps**: each step of the instance in Test Plan order, skipped when recorded
   (R12), walked as R13 says, recorded with `fr closeout outcome` in the workspace (with
   `--supersede` whenever the step has any outcome, `--pr-head <head>` on ran).
5. **rows**: R14's questions.
6. **pass**: R15.
7. **publish**: commit, push with the shared lease (R8a); archive and open the PR when
   last (R8, R16).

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
`FR_STEP_SINCE`/`FR_SNAPSHOT`) and `fr.ops.mask`. The trust fingerprint is
`fr.ops.trust`'s own: the probe texts, the files they name (`referenced_files`) and the
committed code tree's digest (`CODE_KEY`, `trust.py:44-49`, `:135-152`), because a probe
script can reach code no token names; uncommitted paths refuse the grant as `dirty_paths`
does (`trust.py:250-261`). It is stored under its own root (R21), so a repo key can never
collide with the ops store. A grant for ops never grants probes, and the reverse.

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
  cli.py                      ~ registers the `tester` group                   (R9)
  plan_review/checks.py       ~ probe pointers name declared probes; none on devops steps (R18)
  verification/
    spec_section.py           ~ environments: line; gate: <instance>          (R1, R2)
    exit.py                   ~ Exit holds instances; _promote per op env      (R2a, R5)
    labels.py                 ~ one gate:<instance> per exit instance;
                                pass_gate holds the order check                (R5, R6, R6a)
  ops/
    model.py                  ~ env: on a post-merge op                        (R2)
    testplan.py               ~ effective_step_gate -> instance               (R2)
    holds.py                  ~ gate_items/gated_steps/gated_rows per instance (R6)
    gate.py                   ~ stages 4-6 per devops instance; handoff result;
                                7/8 hand-off; shared ops-branch lease          (R7, R8, R8a, R22)
  tester/                     + the walker                                     (R9-R21)
    gate.py  state.py  probes.py  trust.py
  commands/
    tester_cmd.py             + fr tester gate                                 (R9)
    gate_cmd.py               ~ --gate <instance>, order refusal               (R6)
  run/closeout.py             ~ brief names fr tester gate                     (R22)
  release_status.py, triage/{batch_closeout,batch_drive,collect,lanes,ledger,pr_gates,
    readiness,wave_driver_execute,wave_driver_snapshot,wave_queue}.py,
    commands/triage_batch_cmd.py, record/pr_body.py, run/dod.py,
    gatebackfill/{apply,candidates,close,delivery,model,trackers}.py
                              ~ read instances: by base gate, or equal instances (R5, R6)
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
gate: tgw-gate-instances=tester
gate: tgw-ledger-instances=tester
gate: tgw-gate-pass-order=tester
gate: tgw-ops-gate-per-env=tester
gate: tgw-walker=tester
gate: tgw-answers=tester
gate: tgw-handoffs=tester
gate: tgw-probes=tester
gate: tgw-probe-trust=tester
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

| Plan | Repo | File | Depends on |
|---|---|---|---|
| 2026-11-29-tester-gate-walker | `derio-net/super-fr` | `2026-11-29-tester-gate-walker` | — |
