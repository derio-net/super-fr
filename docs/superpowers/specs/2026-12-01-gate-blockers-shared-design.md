---
fr_schema: 3
---
# One gate-blocker check: the driver's auto-pass, a hand-added devops label and quiet/stealth walks

Issues: derio-net/super-fr#1794, derio-net/super-fr#1779, derio-net/super-fr#1778,
derio-net/super-fr#1777, derio-net/super-fr#1780, derio-net/super-fr#1774,
derio-net/super-fr#1775 (triage batch `gate-blockers-shared`).

## Background

A post-merge gate (`gate:tester`, `gate:devops`, or an environment instance of either) can be
passed by three routes. They do not apply the same rule.

1. **`fr gate pass --run`** (`commands/gate_cmd.py`, `_refuse_on_blockers`) refuses while
   `fr.ops.holds.gate_blockers` lists anything: an open op (devops), a Test Plan step the
   gate owns with no `ran`/`n/a` outcome, or a row that is not walked
   (ops-gate-truth R11).
2. **The wave driver's rows-walked pass** (`fr/triage/pr_gates.py::gate_actions`, from
   `batch_drive._gate_actions` and the loose route) passes a held gate when every row it
   gates reads walked. It never reads the Test Plan step outcomes. On 2026-11-28 it passed
   PR #1050's `gate:tester` while `fr gate pass --run` refused the same gate for an
   unrecorded step 1 (#1794).
3. **The DevOps stage** (`fr/ops/gate.py`). `_passed` marks stage 6 done when the PR carries
   `gate:<devops instance>-passed` and no refresh reopened an op or forgot stage 6, so a
   label added by hand skips every check (#1779). The stage judges evidence head-free (R12
   of ops-gate-truth: walks and journal entries the PR head carries never count inside the
   stage), but `head_walks` and `head_entry_ids` read the PR head only. Under `quiet` or
   `stealth` placement fr's artifacts live on the artifact branch or the tracking repo, not
   in the PR, so nothing is excluded and the feature run's own pre-merge walks and outcomes
   count (#1778).

Four smaller defects sit in the same modules:

- `_say_done` (`ops/gate.py`) catches only `DodError` and `StageFailed`; any other exception
  after every stage ran ends in a traceback (#1777).
- `docs/ops.md`, the `fr-devops-gate` skill and the `fr-devops-gate` explainer say later
  updates merge and never rebase "because the ops branch is already pushed", while stage 3
  rebases the ops branch. Stage 3 runs before the branch's first push (pre-merge stages commit
  locally only), so the claim is true, but only by timing; nothing enforces it (#1780).
- The board's Tester hint (`fr/triage/lanes.py::gated_pr_lane`) says "walk its gated rows, or
  `fr gate pass`". Walking rows never passes a gated PR no fr run delivered, and after this
  change it does not pass any PR whose steps are open (#1774).
- `fr/triage/ledger.py::read_cursors` skips a run cursor whose YAML does not parse. The loose
  route's "exactly one run names this branch" check (tester-gate-auto-pass R5) can then miss a
  second run (#1775).

## Requirements

| ID | Requirement |
|---|---|
| R1 | The driver's ledger read of a run (`gated_rows_at`) also computes, from the same default-branch snapshot, the `gate_blockers` list of every post-merge gate instance the run's exit can hold: each of `tester` and `devops` in the exit's gates, unscoped and scoped to each declared environment. It is the function `fr gate pass --run` calls, over the run's spec, its spec journal (live or archived), its plan and ops, and its rows. An instance whose blockers cannot be read (an unreadable ops file, Test Plan or journal) is recorded as unknown, with the reason. |
| R2 | The driver plans a `gate-pass` for a held instance only when today's conditions hold (rows gated, all walked, not promoted, not the bare run gate) AND that instance's blockers are known and empty. The batch route and the loose route both read R1's result; neither passes on rows alone. |
| R3 | When R2's other conditions would pass an instance but its blockers are open or unknown, the driver plans a `gate-held` action: it writes nothing, names the PR, the instance and each open item (or the unknown reason), and names `fr tester gate --run <run>` for a tester instance or `fr ops gate --run <run>` for a devops one. It is said once per PR, instance and item set, and the board lists it under Needs you in the gate's lane. |
| R4 | A run cursor at the read ref that does not parse as YAML, or parses to something other than a mapping, makes `read_cursors` raise `TriageError` naming its path. Every ledger read at that ref then refuses: a batch's ledger reads unread, the loose route reports it once per repo, and no `fr:awaiting-live` label and no gate pass is planned from that ref. |
| R5 | The board's hint for a merged PR held by a tester gate never says that walking rows alone passes it. It names recording the gate's Test Plan steps and rows (`fr tester gate --run <run>` when an fr run delivered the PR) or `fr gate pass …`. The devops hint keeps its command. |
| R6 | The DevOps stage marks stage 6 done only when its host state records stage 6. A `gate:<devops instance>-passed` label alone never does: stage 6 runs, and on a labelled PR it re-checks what the gate owes, judged head-free (`_existing_pass`), refusing with the owed items when anything is open and recording stage 6 when nothing is. |
| R7 | Under `quiet` or `stealth` placement (the acceptance fragments resolve outside the product checkout), stage 1 records in the host state the HEAD commit of the checkout that holds fr's artifacts, beside the PR head. Inside the stage, the walks in the acceptance fragments and the entries of the run's spec and plan journals that this commit carries are excluded exactly as the PR head's are under `repo` placement. Under `repo` placement nothing changes. |
| R8 | Under `quiet` or `stealth`, a host state with no recorded artifact commit (written by an older fr), or a recorded commit whose fragments or journals cannot be read, is a refusal with exit 2 that names how to redo stage 1. It is never an empty exclusion. |
| R9 | Stage 3 refuses with exit 2, rebasing nothing, when the host state records a push of the ops branch. `docs/ops.md`, the `fr-devops-gate` skill and the `fr-devops-gate` explainer say that the stage-3 rebase is the one rewrite of the ops branch, made before its first push, and that every later update merges. |
| R10 | After every stage ran, any exception raised while reading the Definition of Done is reported as "every stage ran; the Definition of Done cannot be read: <reason>" and the command exits 2, never with a traceback. |

## Design

### The driver (R1–R5)

`fr/triage/ledger.py`:

- `read_cursors` raises `TriageError("run cursor <path> at <ref> cannot be read: <why>")` on a
  `yaml.YAMLError` or a non-mapping document (R4). Its callers already turn a `TriageError`
  into a reported, unplanned read: `_repo_read` in `commands/triage_drive_loose.py` per repo,
  and the batch route's ledger read (`ledger-unread`).
- `gated_rows_at` adds the spec journal directories (`KIND_DIRS["journal"]` and the archived
  journal directory) to the snapshot paths. After `run_exit`, for each gate `g` in
  `exit_.gates & {"tester", "devops"}` and each instance `g`, `g@<env>` for the exit's
  declared environments, it calls `fr.ops.holds.gate_blockers(root, state, instance)` (R1).
  The result goes on `LedgerRead.blockers: Mapping[str, tuple[str, ...]]`; an instance whose
  read raises (`OpsLoadError`, `TestPlanHeadingError`, `TestPlanInstanceError`,
  `JournalParseError`, `OSError`) goes on `LedgerRead.blockers_unknown: Mapping[str, str]`
  with the reason. Neither raises out of the ledger read: the rows stay readable.
- `GateLedger` (`batch_drive_types.py`) carries the same two fields; the snapshot copies them
  from the `LedgerRead` as it copies `promoted`.

`fr/triage/pr_gates.py::gate_actions` (R2, R3): where it now appends a `gate-pass`, it first
looks up the instance. With blockers known and empty it plans the pass as today. Otherwise it
plans `Action("gate-held", owner, detail, pr=…, gate=…, run=…, repo=…)`, the detail being
`PR #<n>: gate:<instance> not passed: <items or unknown reason>; record them with <walker>`.
`gate-held` joins `ActionKind`; the executor treats it as a report (it writes nothing), keyed
for once-only printing on `(repo, pr, instance, detail)` as the gate-order refusal is. The
board's Needs-you lane (`kanban.py`, `views.needs_you`) lists it in the tester or devops lane
of the instance.

`gate_cmd.py`'s module docstring, which says both routes do the same thing, now does.

`fr/triage/lanes.py::gated_pr_lane` (R5): the tester clause becomes
`gate:<instance> (record its Test Plan steps and rows: fr tester gate --run <run> when an fr
run delivered it; or <pass_command>)`. The board reads no checkout, so it names `<run>` as a
placeholder.

### The DevOps stage (R6–R10)

`fr/ops/gate.py`:

- `_passed` returns `6 in recorded`; the label check moves wholly into `stage_6`, which
  already routes a labelled PR to `_existing_pass` after its refresh (R6). Stage 6 is then
  run on every resume of a labelled run whose host state lacks it, and costs one refresh
  comparison.
- R7: a new `artifact_checkout(tree) -> Path | None` returns the git toplevel of
  `artifact_root(tree.path)` when that root is outside `tree.path` (quiet, stealth), else
  None. Stage 1, after recording the head, records `artifact_head` (that checkout's
  `git rev-parse HEAD`) in the host state when the checkout exists. `head_walks` and
  `head_entry_ids` take the excluded evidence from two sources: the PR head in the product
  checkout (today), and, when an artifact checkout exists, the recorded `artifact_head` in
  it, reading the same relative paths (fragments under the artifact root's
  `FRAGMENTS_DIR`, each candidate journal path of `journal_read_candidates` relative to the
  artifact root). The two sets are unioned.
- R8: under an artifact checkout, `_head_exclusions` and `head_walks` refuse with
  `StageFailed(code=2)` when `artifact_head` is unrecorded (naming `gate.redo_stage_1()`), or
  when a fragment or journal at that commit does not parse.
- R9: `stage_3` checks `gate.state.pushed()` before `rebase_onto`; when a push is recorded it
  raises `StageFailed("<ops branch> was already pushed (<sha>); stage 3 never rewrites a
  pushed branch", code=2)`.
- R10: `_say_done` keeps its two named handlers and adds a final `except Exception` (noqa
  BLE001) that reports `f"{type(exc).__name__}: {exc}"` the same way.

Docs (R9): `docs/ops.md` ("The stage uses a merge, not a rebase…"), the stage-3 row, and the
matching lines of `plugins/super-fr/skills/fr-devops-gate/SKILL.md` and
`docs/explainers/fr-devops-gate.md` say the stage-3 rebase is made before the first push and
that stage 3 refuses once a push is recorded. The skill's two mirrors are regenerated.

## Design shape

```
packages/fr/src/fr/triage/
  ledger.py               ~ read_cursors: malformed cursor -> TriageError        R4
                          ~ gated_rows_at: + journals in snapshot,
                            + blockers / blockers_unknown per instance           R1
  batch_drive_types.py    ~ GateLedger + blockers, blockers_unknown              R1
                          ~ ActionKind + "gate-held"                             R3
  batch_drive.py          ~ snapshot ledger copies the two fields                R1
  pr_gates.py             ~ gate_actions: pass only when blockers known & empty  R2
                          + gate-held action naming the open items + walker      R3
  wave_driver_execute.py  ~ gate-held: report once, write nothing                R3
  kanban.py / views.py    ~ gate-held under Needs you · Tester|DevOps            R3
  lanes.py                ~ tester hint: steps and rows, never rows alone        R5
packages/fr/src/fr/commands/
  triage_drive_loose.py   (unchanged: a TriageError is already reported per repo)  R4
packages/fr/src/fr/ops/
  gate.py                 ~ _passed: host state only                             R6
                          + artifact_checkout(); stage 1 records artifact_head   R7
                          ~ head_walks / head_entry_ids: union PR head + artifact_head  R7
                          ~ refuse on missing/unreadable artifact_head           R8
                          ~ stage_3: refuse when a push is recorded              R9
                          ~ _say_done: catch-all -> exit 2                       R10
docs/ops.md, docs/explainers/fr-devops-gate.md,
plugins/super-fr/skills/fr-devops-gate/SKILL.md (+ 2 mirrors)   ~ rebase timing  R9

driver pass for one held instance (after R2):
  rows gated & all walked & not promoted & not bare run gate?
    no  -> nothing (as today)
    yes -> blockers[instance] known and empty? -> gate-pass
           else                                -> gate-held (open items | unknown reason)
```

## Verification

strategy: candidate
settle.conflicts: report — batch gate-blockers-shared: the wave driver owns this PR's mergeability
settle.ci: report — batch gate-blockers-shared: the wave driver owns this PR's CI

- driver-gate-pass-shares-blockers: none — (R1–R3) CI unit tests over `gated_rows_at` on a snapshot with an unrecorded step, `gate_actions` for both routes, and the `gate-held` report.
- driver-malformed-cursor-refuses: none — (R4) CI unit tests over `read_cursors` and both routes with a malformed cursor at the ref.
- board-tester-hint-truthful: none — (R5) CI unit test over `gated_pr_lane`'s reason.
- devops-label-rechecked: none — (R6) CI unit tests over the stage loop with a hand-added pass label and an open item.
- devops-quiet-head-free: none — (R7, R8) CI unit tests over `head_walks` and `head_entry_ids` with an artifact checkout outside the product, and the two refusals.
- devops-stage3-no-rewrite: none — (R9) CI unit test over `stage_3` with a recorded push.
- devops-dod-unreadable-exits-2: none — (R10) CI unit test over the final report with an unexpected exception.

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

None: every requirement is proven before merge by CI unit tests and the candidate walk.

## Implementation Plans
