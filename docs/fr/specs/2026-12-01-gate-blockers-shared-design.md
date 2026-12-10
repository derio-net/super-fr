---
fr_schema: 3
---
# One gate-blocker check, and the post-merge gate stages under quiet and stealth

Issues: derio-net/super-fr#1794, derio-net/super-fr#1779, derio-net/super-fr#1778,
derio-net/super-fr#1777, derio-net/super-fr#1780, derio-net/super-fr#1774,
derio-net/super-fr#1775 (triage batch `gate-blockers-shared`).

## Background

A post-merge gate (`gate:tester`, `gate:devops`, or an environment instance of either) can be
passed by three routes, and they do not apply the same rule.

1. **`fr gate pass --run`** (`commands/gate_cmd.py`, `_refuse_on_blockers`) refuses while
   `fr.ops.holds.gate_blockers` lists anything: an open op (devops), a Test Plan step the
   gate owns with no `ran`/`n/a` outcome, or a row that is not walked (ops-gate-truth R11).
2. **The wave driver's rows-walked pass** (`fr/triage/pr_gates.py::gate_actions`, reached from
   `batch_drive._gate_actions` and the loose route) passes a held gate when every row it gates
   reads walked. It never reads the Test Plan step outcomes. On 2026-11-28 it passed PR #1050's
   `gate:tester` while `fr gate pass --run` refused the same gate for an unrecorded step 1
   (#1794).
3. **The DevOps stage** (`fr/ops/gate.py`). `_passed` marks stage 6 done when the PR carries
   `gate:<devops instance>-passed` and no refresh reopened an op or forgot stage 6, so a label
   added by hand skips every check (#1779).

The DevOps stage judges evidence head-free (ops-gate-truth R12): walks and journal entries the
PR head carries never count inside the stage. `head_walks` and `head_entry_ids` read the PR head
in the product checkout. Under `quiet` or `stealth` placement fr's artifacts are not in the PR
at all, so that exclusion would be empty (#1778). Today this cannot leak, because `fr ops gate`
(`commands/ops_gate_cmd.py:350-357`) and `fr tester gate` (`commands/tester_cmd.py:75-77`)
refuse under quiet and stealth before reading anything. The operator decided that this batch
makes both stages work under quiet and stealth, with an evidence boundary that holds there.

That needs four things the code does not have:

- **Finding the run.** `find_run` (`commands/gate_cmd.py:65`) scans `run/cursors.py::all_cursors`
  under `artifact_root(root)`, which is one feature root. Under quiet, the base clone's feature
  is the default branch's, which holds no run. Under stealth there is no run-to-tracking-ref
  index: `placement/stealth.py::find_run` needs the ref passed in.
- **Acting for the feature.** The ops workspace is on `chore/ops-<slug>`. Under quiet,
  `quiet_space` (`placement/quiet.py:1030-1049`) resolves its artifact root to
  `features/chore__ops-<slug>`, which holds none of the run's spec, plan or journals, and
  `check_owner` would refuse a write into the feature's own folder. Stage 1 brings the ops
  workspace up without `--stealth` (`ops/gate.py:1011-1015`).
- **What the ops branch is.** `Gate.finish` commits `docs/` on the ops branch and, from stage
  3, pushes it. Stage 8 archives with `fr archive` and opens a housekeeping PR. Under quiet or
  stealth the ops branch carries no `docs/`, and `fr archive --branch` records `merged.yaml`
  on the placement branch instead of moving files (`commands/archive_cmd.py:260`).
- **Reading what the stage compares and trusts.** `ops/refresh.py` compares the workspace's ops
  and Test Plan against the product's `origin/<default>`, and the trust tree
  (`ops/trust.py::head_tree`) covers the product HEAD only, while under quiet the plan's ops
  definitions live in the `fr` worktree.

Four smaller defects sit in the same modules:

- `_say_done` (`ops/gate.py`) catches only `DodError` and `StageFailed`. Any other exception
  after every stage ran ends in a traceback, and so does one from `held_after_last_devops`
  just after it (#1777).
- `docs/ops.md`, the `fr-devops-gate` skill and the `fr-devops-gate` explainer say later updates
  merge and never rebase "because the ops branch is already pushed", while stage 3 rebases the
  ops branch. Stage 3 runs before the branch's first push, so the claim is true by timing only
  (#1780).
- The board's Tester hint (`fr/triage/lanes.py::gated_pr_lane`) says "walk its gated rows, or
  `fr gate pass`". Walking rows never passes a gated PR no fr run delivered, and after this
  change it does not pass any PR whose steps are open (#1774).
- `fr/triage/ledger.py::read_cursors` skips a run cursor whose YAML does not parse, so the loose
  route's "exactly one run names this branch" check (tester-gate-auto-pass R5) can miss a second
  run (#1775).

## Requirements

| ID | Requirement |
|---|---|
| R1 | When the wave driver reads a run's ledger (the batch route and the loose route), it also computes, from the same default-branch snapshot and one exit fold, the `gate_blockers` list of each tester or devops instance the run's exit holds (`Exit.gates`, scoped instances included). The snapshot adds only the run's spec- and plan-journal read candidates, live and archived. Other ledger readers (the close-out read, `fr release status`) do not compute blockers. An instance whose read raises one of `OpsLoadError`, `TestPlanHeadingError`, `TestPlanInstanceError`, `SectionError`, `AcceptanceError`, `SettingsError` or `OSError` is recorded as unknown, with the reason; a spec journal that does not parse reads as no recorded outcome, as it does for `fr gate pass`, which holds the gate. |
| R2 | The driver plans a `gate-pass` for a held instance only when today's conditions hold (rows gated, all walked, not promoted, not the bare run gate) and R1 lists that instance's blockers as known and empty. An instance with no R1 entry (a label naming an instance the exit does not hold) is unknown. Both routes read R1's result. |
| R3 | When R2's other conditions would pass an instance but its blockers are open or unknown, the driver plans a `gate-held` action. It writes nothing; its line names the PR, the instance, each open item (or the unknown reason) and the walker (`fr tester gate --run <run>` or `fr ops gate --run <run>`), and is printed once per repo, PR, instance and line. The board keeps listing the PR in the gate's lane from its labels, as today. |
| R4 | A run cursor at the read ref that does not parse as YAML, or parses to something other than a mapping, makes `read_cursors` raise `TriageError` naming its path. Every ledger read at that ref refuses: the batch route reports it once per batch and plans nothing for the batch's gate; the loose route reports it once per repo; a collected close-out of that repo cannot read its run and is reported; `fr release status` reads the owed rows of that ref as unknown. |
| R5 | The board's hint for a merged PR held by a tester gate never says that walking rows alone passes it. It names recording the gate's Test Plan steps and rows (`fr tester gate --run <run>` when an fr run delivered the PR) or `fr gate pass …`. The devops hint keeps its command. |
| R6 | The DevOps stage marks stage 6 done only when its host state records stage 6. A `gate:<devops instance>-passed` label alone never does: stage 6 runs, and on a labelled PR it re-checks what the gate owes, judged head-free. Anything open stops the stage (exit 1) with the owed items, saying the label is on the PR but this host has not recorded stage 6; nothing open records stage 6. |
| R7 | Under quiet or stealth, stage 1 first fetches the artifact branch (quiet: `fr`; stealth: the tracking ref), brings the artifact checkout to its fetched tip, refusing when the local branch has commits the remote lacks or cannot fast-forward, and records that commit in the host state as the artifact pin, before stage 1 reads any evidence. A rerun never moves a recorded pin. Inside both stages, walks in every feature's acceptance fragments and entries of the run's spec and plan journals, and `[manual]` phase ticks, that the pinned commit carries are excluded exactly as the PR head's are under repo placement. Under repo placement nothing changes. |
| R8 | Under quiet or stealth, a stage that reads evidence with no recorded pin, a pin that is not a commit of the artifact checkout or not an ancestor of its tip, or a fragment or journal at the pin that does not parse, refuses with exit 2; it never excludes nothing. The refusal names `fr ops gate --run <id> --artifact-pin <sha>`, which records a pin for a run whose stage 1 already ran (after the merge too). It touches host state only, judges against the artifact branch's fetched tip, and accepts exactly one sha: the parent of the commit that introduced the run's earliest `gate-stage-<n>` ledger entry, the record only the stage writes (the last commit before the stage began). Under quiet and stealth the artifact branch has no author separation: the boundary keeps a feature run's own evidence from counting inside the stage, but a writer of the artifact branch who forges a ledger entry is not stopped by it, and the docs say so. Any other sha is refused with that sha named; with no stage-written entry yet, it refuses and names stage 1, which records the pin itself. |
| R9 | Stage 3 never rewrites a pushed ops branch. When the host state records a push and the ops branch's HEAD is that pushed commit and already contains the merged PR head stage 1 verified (what the rebase guaranteed; the default branch may have moved since, and stage 4's refresh merges it), stage 3 skips the rebase and completes (the window between stage 3's push and its mark). Any other recorded push refuses with exit 2, rebasing nothing. `docs/ops.md`, the `fr-devops-gate` skill and the `fr-devops-gate` explainer say the stage-3 rebase is the one rewrite, made before the first push, and every later update merges. |
| R10 | After every stage ran, any exception while reading the Definition of Done, or while reading whether a tester instance still holds after the last devops instance, is reported as one line naming what could not be read and the command exits 2, never with a traceback. |
| R11 | Under quiet, `fr ops gate --run <id>` and `fr tester gate --run <id>` find the run among the cursors of every feature root of the `fr` worktree, live and archived. Exactly one feature must hold it: none or more than one refuses with exit 2, naming the features. The run's feature and the branch its `OWNER` names become the stage's feature. |
| R12 | Both commands take `--stealth <repo>@<branch>`. Under stealth (the flag, or a stealth marker in the current checkout, whose ref is then used) they find the run in that tracking repo's clone. A run id not found, with no stealth ref given, refuses naming `--stealth`. |
| R13 | `fr isolation up` takes `--acts-for <branch>`, recorded in the marker and the isolation state. A workspace's artifact reads and writes resolve to that branch's feature only when all hold: placement quiet or stealth, the workspace branch is `chore/ops-<slug>` (the DevOps stage) or `chore/archive-<slug>` (the tester walker) where `<slug>` is the plan slug of a run that feature holds, and that feature's `OWNER` names that branch. A reused workspace is checked the same way before a stage uses it. Otherwise `up` refuses, and a later command refuses rather than fall back to the workspace's own feature. Stage 1 of both stages passes it under quiet and stealth, and passes `--stealth` under stealth. The edit gate and the shell guards ignore the field. |
| R13a | Under quiet, a gate workspace acting for a feature may be a devcontainer. `fr isolation up --acts-for` then records the quiet `fr` worktree's absolute path in the marker and the isolation state, and bind-mounts it into the container at the same path. Inside the container (container evidence present) quiet path resolution uses the recorded path instead of deriving one from `$HOME`, only while R13's conditions hold and only when the recorded path is this repo's `fr` worktree, and never creates a worktree there; on the host the derived path is always used. A devcontainer workspace acting for a feature with no recorded path refuses inside the container. Under stealth a gate workspace acting for a feature is never a devcontainer: `up --acts-for` refuses, naming `FR_ISOLATION_TARGET=worktree`, because every stealth commit is pushed to the tracking repo at once, which inside a container would need that repo's credentials there. fr's worktree lock does not exclude host processes across a container VM boundary; git's own lock files still guard each git operation, and the docs say so. |
| R14 | Under quiet or stealth, the stages commit their evidence through the placement's own commit (the `fr` worktree, or the tracking clone, whose push failure is fatal). The product ops branch then holds no evidence, is never pushed, and stage 3 only resets it to `origin/<default>`. Stage 8 runs `fr archive --branch <feature>` (the `merged.yaml` record) and opens no housekeeping PR. The push lease between the two walkers applies to the placement's push only. |
| R15 | Under quiet or stealth, the stages' refresh compares the feature's ops and Test Plan as the stage last saw them (the pin, then each confirmed update) with the artifact branch's fetched tip; a confirmed update fast-forwards the artifact checkout and records that commit as the stage's new comparison point. The pin itself never moves. |
| R16 | Under quiet or stealth, the trust a stage asks for covers, beside the product tree, the run's plan directory and the configuration space's `.fr/ops.yaml` as the stage reads them, by path and blob; a change to either asks for trust again. |
| R17 | Every other command that refuses under quiet or stealth (`refuse_under_quiet`) still refuses; only `fr ops gate` and `fr tester gate` stop refusing. |

## Design

### The driver (R1–R5)

`fr/triage/ledger.py`:

- `read_cursors` raises `TriageError("run cursor <path> at <ref> cannot be read: <why>")` on a
  `yaml.YAMLError` or a non-mapping document (R4). Its callers already turn a `TriageError` into
  a reported read: `wave_driver_snapshot._ledgers` (once per batch, `_report_once`, rows None),
  `triage_drive_loose._repo_read` (once per repo), `closeout_read` (via `gated_rows_at`), and
  `commands/release_cmd.py`'s owed-rows reader.
- `gated_rows_at(..., blockers: bool = False)`. With `blockers=True` it adds the run's spec and
  plan journal candidates (`journal_read_candidates` for each scope, slug and archived twin) to
  the snapshot paths and, after `run_exit`, calls `gate_blockers(root, state, instance,
  exit_=exit_)` for each instance of `exit_.gates` whose gate is tester or devops (R1).
  `gate_items`/`gate_blockers` take an optional precomputed `exit_` so the fold runs once. The
  result goes on `LedgerRead.blockers: Mapping[str, tuple[str, ...]]` and
  `LedgerRead.blockers_unknown: Mapping[str, str]`. Only the snapshot's two ledger reads pass
  `blockers=True`.
- `GateLedger` gains the same two fields. They are copied from the `LedgerRead` in
  `wave_driver_snapshot._ledgers` (batch route) and `triage_drive_loose.loose_ledgers` (loose
  route).

`fr/triage/pr_gates.py::gate_actions` (R2, R3): before appending a `gate-pass`, it looks the
instance up. Known and empty: the pass as today. Otherwise:
`Action("gate-held", owner, "PR #<n>: gate:<instance> not passed: <items or reason>; record them
with <walker>", pr, gate, run, repo)`, the walker from `fr.verification.labels.walker_command`.
`gate-held` joins `ActionKind` and `kanban._ACTION_PHRASES`; the executor returns its line as a
report, keyed once-only on `(repo, pr, instance, detail)` as the gate-order refusal is.
`gate_cmd.py`'s docstring that says both routes do the same thing now holds.

`fr/triage/lanes.py::gated_pr_lane` (R5): the tester clause becomes `gate:<instance> (record its
Test Plan steps and rows: fr tester gate --run <run> when an fr run delivered it; or
<pass_command>)`.

### The DevOps stage at repo placement (R6, R9, R10)

- `_passed` returns `6 in recorded`. `stage_6` already routes a labelled PR to `_existing_pass`;
  its refusal and audit line are reworded to say the label is on the PR but this host has not
  recorded stage 6 (or that it predates a refresh, when one did).
- `stage_3`: before `rebase_onto`, read `gate.state.pushed()`. None: rebase as today. Equal to
  the tree head and the verified PR head an ancestor of HEAD: finish without a rebase. Otherwise `StageFailed(code=2)` naming the pushed sha.
- `_say_done` adds a final `except Exception` (noqa BLE001) reporting `<Type>: <msg>`;
  `run()`'s `held_after_last_devops` call gets the same catch-all, exit 2.

### Quiet and stealth (R7, R8, R11–R17)

New module `fr/ops/placement.py` holds the placement-specific pieces so `ops/gate.py` (held by
the module line budget) only calls into it:

- `locate_run(root, run_id, stealth_ref) -> Located` (R11, R12): repo placement keeps
  `gate_cmd.find_run`. Quiet: iterate `features/*` of `quiet.worktree_path(root)`, reading
  `RUNS_REL` and `IMPLEMENTED_RUNS_REL` under each; exactly one match. Stealth: `stealth.find_run(
  root, ref, run_id)`. `Located` carries the cursor path, the feature id, the feature branch
  (`owner_of`), the placement and, under stealth, the ref. `GateTarget` gains `placement`,
  `feature_branch` and `stealth_ref`.
- `artifact_checkout(gate) -> ArtifactCheckout | None`: the git toplevel of the artifact space
  (the `fr` worktree, or the tracking clone) and the feature root's path relative to it; None
  under repo. It offers `show(ref, rel)`, `list_files(ref, rel)`, `fetch_and_fast_forward()`,
  `head()` and `is_ancestor(a, b)`, all through `fr.git`.
- Pin (R7, R8): `HostGateState` gains `artifact_pin()`/`set_artifact_pin()` and
  `artifact_seen()`/`set_artifact_seen()` (the refresh's comparison point), with matching
  `GateState` protocol methods; tester state gains the same. `stage_1` records the pin before
  bringing anything up. `head_walks`, `head_entry_ids`, `head_manual_ticks` and `_excluded` take
  an `Exclusions` value built once per read by `exclusions(gate, tree)`: the PR head's sets, plus,
  under an artifact checkout, the pin's sets read from `features/*/<FRAGMENTS_DIR>` and the run's
  journal candidates under the feature root. `head_walks`' `return {}` when the fragments lie
  outside the product becomes this read. Every R8 refusal is raised in `exclusions`, which every
  caller goes through. `fr ops gate --artifact-pin <sha>` (and `fr tester gate --artifact-pin`)
  writes the pin after R8's checks and exits.
- Acting for the feature (R13): `IsolationState.acts_for` and the marker key `acts_for`, written
  by `fr isolation up --acts-for`. `quiet_space` and `stealth_space` take `branch = acts_for or
  branch_of(root)` after `acts_for_holds(root, marker)` checks the three conditions; a marker
  whose `acts_for` fails them is a `SettingsError`. Stage 1's `isolation up` call adds
  `--acts-for <feature_branch>` and, under stealth, `--stealth <ref>`.
- Publishing (R14): `Gate.finish` and the tester walker's publish skip the product commit and
  push when an artifact checkout exists; the evidence was committed by the `fr` commands the
  stage ran in the workspace. `stage_3` under an artifact checkout resets the ops branch to
  `origin/<default>` instead of rebasing. `archive_and_publish` under an artifact checkout runs
  `fr archive --branch <feature>` in the workspace and skips the housekeeping PR and the
  plan-directory check.
- Refresh (R15): `ops/refresh.py::drift` takes the two sides as roots. Under an artifact
  checkout the workspace side is a snapshot of `artifact_seen()` (initially the pin) and the
  default side the fetched tip; the confirmed update is `fetch_and_fast_forward()` plus
  `set_artifact_seen(tip)`, with no product merge. The runbook path comes from
  `fr.config.space.config_space`.
- Trust (R16): `ops/trust.py` gains `artifact_entries(checkout, plan_rel, runbook)`, appended to
  `head_tree`'s mapping under an `artifact:` prefix when the stage has an artifact checkout.
- `ops_gate_cmd.py` and `tester_cmd.py` drop their `refuse_under_quiet` call (R17), add
  `--stealth` and `--artifact-pin`, and build the target through `locate_run`.

### Docs

`docs/ops.md` and `docs/explainers/fr-devops-gate.md` (the stage-3 timing, R6's wording, quiet
and stealth: finding the run, `--stealth`, the pin and `--artifact-pin`, no housekeeping PR),
`plugins/super-fr/skills/fr-devops-gate/SKILL.md` (+ its two mirrors),
`docs/explainers/fr-exit-gates.md` and `docs/explainers/index.md` (the driver passes a gate
only when its Test Plan steps are recorded too), `docs/explainers/fr-wave-driver.md`
(`gate-held`), `docs/explainers/fr-triage.md` (R5's hint), the tester-gate page and
`docs/reference/cli.md` (regenerated) for the new options.

## Design shape

```
packages/fr/src/fr/triage/
  ledger.py               ~ read_cursors: malformed cursor -> TriageError        R4
                          ~ gated_rows_at(blockers=) + journal candidates,
                            LedgerRead.blockers / blockers_unknown              R1
  wave_driver_snapshot.py ~ _ledgers: blockers=True, copy the two fields         R1
  batch_drive_types.py    ~ GateLedger + two fields; ActionKind + "gate-held"   R1 R3
  pr_gates.py             ~ gate_actions: pass only when blockers known & empty R2
                          + gate-held action                                    R3
  wave_driver_execute.py  ~ gate-held: report once, write nothing                R3
  kanban.py               + "gate-held" phrase                                   R3
  lanes.py                ~ tester hint                                          R5
packages/fr/src/fr/commands/
  triage_drive_loose.py   ~ loose_ledgers: blockers=True, copy the two fields    R1
  ops_gate_cmd.py         ~ no quiet refusal; --stealth, --artifact-pin; locate_run   R11 R12 R8 R17
  tester_cmd.py           ~ same for fr tester gate                              R11 R12 R8 R17
  isolation_cmd.py        + --acts-for                                           R13
packages/fr/src/fr/ops/
  holds.py                ~ gate_items/gate_blockers(exit_=)                     R1
  placement.py            + locate_run, ArtifactCheckout, exclusions, pin checks R7 R8 R11 R12
  gate.py                 ~ _passed host-state only; _existing_pass wording       R6
                          ~ stage_3: pushed-window finish / refuse; reset under quiet  R9 R14
                          ~ _say_done + held_after_last_devops catch-all          R10
                          ~ stage_1 pin + --acts-for/--stealth; finish/publish/stage 8  R7 R13 R14
                          ~ head_* readers take Exclusions; HostGateState pin/seen     R7 R8
  refresh.py              ~ drift sides as roots; fast-forward under quiet        R15
  trust.py                + artifact_entries                                      R16
packages/fr/src/fr/tester/
  gate.py, state.py       ~ pin, exclusions, publish, archive as the ops stage    R7 R8 R14
packages/fr/src/fr/isolation/, placement/quiet.py, placement/stealth.py
                          + acts_for on state and marker; *_space honour it       R13
docs/ops.md, docs/explainers/{fr-devops-gate,fr-exit-gates,index,fr-wave-driver,fr-triage}.md,
plugins/super-fr/skills/fr-devops-gate/SKILL.md (+2 mirrors), docs/reference/cli.md

driver pass for one held instance (after R2):
  rows gated & all walked & not promoted & not bare run gate?
    no  -> nothing (as today)
    yes -> blockers[instance] known and empty? -> gate-pass
           else                                -> gate-held (open items | unknown reason)

stage evidence boundary:
  repo         exclude what the pinned PR head carries
  quiet/stealth exclude what the PR head carries  ∪  what the artifact pin carries
                (pin missing / unreadable / not an ancestor -> exit 2, fix with --artifact-pin)
```

## Verification

strategy: candidate
settle.conflicts: report — batch gate-blockers-shared: the wave driver owns this PR's mergeability
settle.ci: report — batch gate-blockers-shared: the wave driver owns this PR's CI

- driver-gate-pass-shares-blockers: none — (R1–R3) CI unit tests over `gated_rows_at` on a snapshot with an unrecorded step, `gate_actions` for both routes, and the `gate-held` report.
- driver-malformed-cursor-refuses: none — (R4) CI unit tests over `read_cursors` and the batch, loose and close-out reads with a malformed cursor at the ref.
- board-tester-hint-truthful: none — (R5) CI unit test over `gated_pr_lane`'s reason.
- devops-label-rechecked: none — (R6) CI unit tests over the stage loop with a hand-added pass label and an open item.
- devops-quiet-head-free: none — (R7, R8) CI unit tests over the exclusion reads with an artifact checkout, each refusal, and `--artifact-pin` after merge.
- devops-stage3-no-rewrite: none — (R9) CI unit tests over `stage_3` with a recorded push, in and out of the push window.
- devops-dod-unreadable-exits-2: none — (R10) CI unit tests over the final report with an unexpected exception.
- gate-stages-quiet-stealth: none — (R11–R17) CI unit tests over run lookup, `--acts-for`, publishing, stage 8, refresh and trust under quiet and stealth fixtures, and a scenario running the DevOps stage's preview under quiet.

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

None: every requirement is proven before merge by CI unit tests, a scenario and the candidate walk.

## Implementation Plans

| Plan | Repo | File | Depends on |
|---|---|---|---|
| 2026-12-01-gate-blockers-shared | `derio-net/super-fr` | `2026-12-01-gate-blockers-shared` | — |
