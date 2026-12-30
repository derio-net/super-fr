---
fr_schema: 4
---
# A dependent batch starts only from a checkout that holds its prerequisites

A batch's `after` orders it behind other batches. Today the driver takes that order as met from what
the forge says of the prerequisite: its stage and its `ops-post` gate (`fr.triage.batch.meets_dependency`).
Nothing looks at the code the dependent's worker starts from (super-fr#2351).

The worker makes that checkout itself, after the launch: the runner opens a session in the main clone,
and the session runs `fr isolation up` or `fr run start`. Three things can go wrong there:

- `_cold_start_base` in `fr.isolation.local` starts a new branch at the clone's local HEAD when origin
  or the fetch fails, with a warning.
- A branch or workspace that already exists is reused as it is, however old.
- `ensure_run_workspace` returns an existing workspace without calling `up` at all.

This is a risk found while scheduling, not a failure anyone saw.

In this spec a **landing** is the commit a prerequisite's merged pull request put on the default branch:
the forge's merge commit, never the PR's own head. The **start** of a batch is the commit its worker's
checkout is at when work begins. A **remote runner** is one whose sessions run on another host
(`claude-cloud`).

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A batch with prerequisites is dispatched only when each one, unless waived (R9), is merged, owes no `ops-post` operation (as today), and has a proven landing: the forge names the merge commit of its PR, and the freshly fetched default branch contains that commit. |
| R2 | On a local runner, the batch's start must also contain every landing before the launch. The start is the HEAD of the branch's workspace when it has one, else its local branch, else its branch on origin. When none exists, the driver makes the branch at the fetched default-branch commit it just checked. |
| R3 | On a remote runner the driver checks only the default branch on origin (R1). If a landing is missing there, the batch waits. |
| R4 | What cannot be read or proven holds the batch: a failed fetch, an unnamed merge commit, a commit that is not in the clone, a shallow history that cannot answer, a PR merged into another branch. fr never replaces a missing proof with the PR's head, a label, an issue's state or the local HEAD. |
| R5 | fr never changes a branch or workspace that already exists. One that lacks a landing holds the batch until someone recovers it. |
| R6 | A hold is checked again on every pass, takes no in-flight slot and stops no other batch. When the last landing arrives, the batch starts with nothing more from the operator. A later move of the default branch neither holds a proven batch nor asks for a merge. |
| R7 | The required landings are recorded for the branch in the clone before the launch, and the worker's brief names them. While a branch has such a record, `fr isolation up` and `fr run start` refuse a checkout that lacks one of them, whether it is new, reused or resumed. They also refuse to start a new branch from local HEAD because origin could not be reached. A refusal makes and switches no branch or worktree and changes no file in one. |
| R8 | `fr isolation up --requires <commit>`, repeatable, adds to the record and then checks it. The addition stays after a refusal, so a later `up` without the flag is refused too. The brief gives this command, so a session on another host makes the same check in its own clone. |
| R9 | `fr triage batch waive <batch> --after <prerequisite> --reason <text>` records that the batch may start without that prerequisite's landing. It is accepted only for a prerequisite the batch names and that is finished: merged, partial, obsolete, cancelled, abandoned or left-scope. It counts only while the prerequisite stays at the stage it was waived at. It never lifts an `ops-post` hold, on a merged or a partial prerequisite. |
| R10 | An obsolete prerequisite no longer meets an `after` by itself. It has no landing, so the dependent is blocked until the prerequisite is waived or removed with `fr triage batch edit`. |
| R11 | The same proof is required by `fr triage batch dispatch` run by hand. |
| R12 | A held or blocked dependent says, in the driver's output and on the Batches and Backlog pages, which prerequisite holds it, the expected landing, the start found or the evidence that is missing, and the command or step that recovers it. |
| R13 | A driver that stops at any point and starts again launches the batch exactly once: before the proof, after the branch was made, and after the launch. |
| R14 | `fr triage batch replace` and the driver do not replace, restart or start afresh a session whose branch has a record while the branch's start lacks a recorded landing. A restart the operator runs with `fr-herdr` itself is not checked. Adopting a session for a batch with prerequisites needs the proof of R1 and R2 first. |
| R15 | Batches already dispatched when this ships have no record and are left alone. A batch with no prerequisites, and `fr isolation up` on a branch with no record, behave exactly as before. |

## Design

### The record on the branch (R7, R8, R14, R15)

`fr.isolation.requires` keeps the required landings in the clone's git configuration, one value per
landing: `branch.<branch>.fr-requires = <full sha> <label>`, the label being the prerequisite's batch id.
Every worktree of the clone reads it, a devcontainer sees it through the mounted git directory, and git
drops it with the branch. `branch.<branch>.fr-start` holds the commit the driver made the branch at.

| Function | What it does |
|----------|--------------|
| `record(root, branch, landings, start=None)` | Adds the landings that are not there yet; a git failure raises |
| `required(root, branch)` | The recorded landings; a configuration git cannot read, or a value that is no full commit id, raises |
| `start_of(root, branch)` | The start of R2 with where it was found (workspace path, local branch, `origin/<branch>`), or None |
| `missing(root, commit, landings)` | For each landing not contained in *commit*: `absent` (not in the clone), `not contained`, or git's own words. Only exit 0 of `merge-base --is-ancestor` is a yes |

`fr isolation up` checks inside `_git_worktree_add`, which devcontainer and host-worktree mode share:

- an existing worktree is checked at its HEAD;
- a branch about to be checked out is checked at the commit `git worktree add` will use, before the
  worktree is made;
- a cold start whose base is None because origin failed is refused by name. `--base` is kept and its
  commit is checked.

The external target checks before `_ensure_branch` switches anything: at HEAD when HEAD is the branch or the
branch would be made from it, else at the local branch. `ensure_run_workspace` checks the workspace it
returns in each of its three cases. A refusal exits 2 and names the landing, the start and the recovery.

A local branch still at its `fr-start`, with no worktree, is the driver's new branch. `up` treats it as a
new one: `base_sha` is that commit, and records preserved for an old branch of the same name are pointed
at, not applied.

### The proof (R1 to R6, R10, R11)

`fr.triage.prerequisites` answers for one batch: `prove(batch, …) -> StartProof`, with the landings, the
waived prerequisites, the default-branch commit it used, the start, and the hold, None when proven. It writes
nothing. It takes the reads it needs as functions: the forge's `pr_view` of a merged PR, for its
`merge_commit`, `state` and `base_ref`, and a fetched checkout per repository. The driver keeps a merged PR's
answer for the process; `batch dispatch`, `batch adopt` and `read_board` pass their own client's `pr_view`.

A hold has a kind, the prerequisite it is about, what was expected, what was found, and the recovery:

| Kind | When | Recovery it prints |
|------|------|--------------------|
| `fetch-failed` | The repository or its default branch could not be fetched or named | git's words; the next pass tries again |
| `landing-unread` | The forge read failed, or names no merge commit | the next pass reads again; waive it if the forge never names one |
| `other-base` | The PR merged into a branch other than the default one | bring that branch to the default branch, then waive the prerequisite |
| `not-landed` | The default branch does not contain the merge commit, or the commit is not in the clone | the next pass checks again |
| `shallow` | The check says no in a shallow clone (`rev-parse --is-shallow-repository`) | `git fetch --unshallow` in the clone |
| `stale-start` | The start lacks a landing | in its workspace, merge `origin/<default>` into the branch; or delete the branch when it holds nothing to keep |
| `start-unread` | The workspace, the branch or its record cannot be read | git's words and the path |

A prerequisite in another repository of the scope has its landing proven on that repository's default
branch. The dependent's checkout cannot hold it, so it is not part of the record.

**One rule for stage and gate.** `dependency_state(batch, dep_id, …)` now takes the dependent, so it can read
its waivers, and is the only place that decides `satisfied`, `waiting`, `unsatisfiable` or `unknown`:

- `obsolete` joins the stages that can never be satisfied, unless the dependent was already dispatched (R15).
- An effective waiver satisfies any stage it is accepted for. On `merged` and `partial` the PR's `ops-post`
  hold still applies, so `dependency_why` and `merged_labels` cover `partial` too, as does the driver's read
  of typed obligations.

`drive_pass`, `placement_gate.blocked_dependencies`, `views.next_up`, the Kanban's column, hints and pills,
`batch list` and `replay` all ask it in place of `meets_dependency`, which goes.

The landing is a separate question. The proof is read only for a proposed batch whose prerequisites are all
satisfied, so a waiting batch costs no forge read.

- **The pass.** `Snapshot` gains the proofs and whether they were read. `drive_pass` turns an unproven one
  into a `held` action before the in-flight cap is counted, and one that is missing though proofs were read
  is held too. An unsatisfiable prerequisite, an obsolete one now included, is a `blocked` action as today.
- **The dispatch.** `dispatch_batch` proves again after its own fetch and before it renders the brief, so the
  brief names the landings and a run without `--yes` reports the hold instead of a brief. With `--yes`, just
  before the claims and on a local runner, it writes the record with `fr-start`, makes the branch when there is
  no start (`git branch --no-track <branch> <commit>`, which fails if the branch appeared meanwhile) and reads
  the start back. The record comes first, so a stop between the two leaves no branch without it. A failure is a
  hold for the driver, through an exception of its own that the executor catches, and a refusal for the command.
  A launch that fails leaves the branch and its record; the next attempt finds a start that holds every landing.
- **Restart.** Nothing new is remembered. Before the launch the branch and its record are found again;
  after it, `existing_dispatches` and the dispatch event already stop a second one.

### The brief (R7, R8)

A batch with a record gets one more delivery rule: the required commits and the batches they come from, the
command `fr isolation up --branch <branch> --requires <sha> …` as the way in, and what to do when it
refuses: implement nothing, change nothing, and end the turn reporting the refusal. The cloud preflight's
own `fr isolation up` line carries the same flags. A waived prerequisite is named as waived; its reason is
the operator's text and is not repeated there.

### Sessions that continue (R14)

`batch replace`, the driver's restart of idle sessions and its fresh start of a recovery session ask
`required` and `missing` for the batch's recorded branch. A branch with no record passes. Replace and the
fresh start refuse with the reason; the restart leaves that session out and says so once. Every runner that
can replace a session works in the same clone, so the record is there.

`batch adopt` proves the batch before its first write. Its start is the HEAD of the worktree the session works
in, or, for a session on the default branch, the start of the batch's branch as in a dispatch, made the same way
when there is none. The record is written on the batch's branch: after a rename, and before `up` enters the
workspace of a default-branch session.

### The waiver (R9)

A batch gains a list `waivers`, each with the prerequisite, its stage, the reason and the time. It is not an
event: the board, the lanes and the history read a batch with no events as never dispatched. A second waiver of
the same prerequisite replaces the first. The judgements schema goes from 20 to 21: 1 to 20 still load, and a
file below 21 that carries the list is refused. The verb writes only the triage state, as `batch edit` does.

### What is shown (R12)

The driver prints the hold. `read_board` asks the same `prove`, through its own clients and clones and with no
fetch of its own, and `BoardReads` carries the answers. The Kanban card's hint and `next_up`, which now takes
`BoardReads`, show the hold in place of "the driver starts it next" and of the in-flight cap. With no reads, or a
repository they could not read, a batch with prerequisites shows "its prerequisites' landings were not checked
here" and is never called ready. Text from the forge or git is cleaned as the board's other reads are.

### Room in the shared modules

super-fr#2337 (PR #2342) edits `batch_drive.py`, `wave_driver_snapshot.py`, `board_reads.py`, `views.py` and
`batch_dispatch.py` too. New logic goes into the new modules and the shared files get the calls. Four of them
are at a line limit (`test_tripwire_module_budget.py`, `test_triage_driver_layering.py`), and none is raised:

| Module | What moves out |
|--------|----------------|
| `batch_drive.py` | The dispatch section's prerequisite checks, to `prerequisites.py` |
| `batch_dispatch.py` | `_cloud_preflight`, to `cloud_brief.py`; this change's brief text is in `prerequisites.py` |
| `isolation/local.py` | `_cold_start_base`, to `branchrefs.py`; the checks are calls into `requires.py` |
| `commands/triage_batch_cmd.py` | `batch waive` is a module of its own, `commands/triage_waive_cmd.py` |

`prerequisites.py` joins the modules the layering test names. Its git writes go through `gitseam.Checkout`.

### The scenarios

`tests/scenarios/prerequisite-landings.sh` runs the driver with `--yes` over throwaway repositories, a fake forge
and a stub runner that enters isolation as a worker does. It covers:

- a chain, and a fan-in whose two prerequisites land in either order, with an unrelated batch that starts meanwhile;
- a squash merge, where the PR's head is not on the default branch;
- an outstanding `ops-post` gate, and a later unrelated move of the default branch;
- a failed fetch with a stale local HEAD, and a stale branch and workspace, each held, then started after recovery;
- an obsolete prerequisite, blocked, then waived;
- a driver stopped before the proof, after the record, after the branch and after the launch: one launch each time;
- a remote runner: held while origin's default branch lacks a landing, then launched with `--requires` in the brief.

`tests/scenarios/isolation-requires.sh` runs `fr isolation up` and `fr run start` on a new, reused and resumed
checkout, with and without a record, with origin unreachable, and with `--requires`. A branch with no record gives
the same result as before, the local-HEAD fallback included.

## Design shape

```diff
  packages/fr/src/fr/
    isolation/
+     requires.py             # the required landings of a branch: record, read, check
      local.py, external.py   # up: refuse a start that lacks one, or a local-HEAD fallback
    run/workspace.py          # fr run start: the check, in every case it returns a workspace
    triage/
+     prerequisites.py        # prove a batch's landings and its start; the words for a hold
+     cloud_brief.py          # the cloud preflight text, moved
      gitseam.py              # make a branch at a commit
      batch.py                # dependency_state: the one stage and gate rule, waivers included
      model.py                # Batch.waivers, judgements schema 21
      wave_driver_snapshot.py # reads the proofs of batches that could start
      batch_drive.py          # held or blocked instead of dispatch
      batch_dispatch.py       # prove, brief, record, make the branch, launch
      wave_driver_execute.py  # a dispatch that lost its proof is a hold; restart leaves one out
      wave_driver_recovery.py # a fresh start asks the record
      batch_adopt.py          # prove first, then record
      board_reads.py, views.py, kanban.py  # the same proof on the pages
    commands/
      isolation_cmd.py        # up --requires
+     triage_waive_cmd.py     # batch waive
```

```mermaid
sequenceDiagram
  participant D as driver
  participant O as origin
  participant C as clone
  participant W as worker
  D->>O: fetch, read each merge commit
  D->>C: default branch holds every landing?
  alt local runner
    D->>C: record the landings, make the branch if there is no start
    D->>C: the start holds every landing?
  end
  D->>W: launch with the brief
  W->>W: fr isolation up --requires, in its own clone
  Note over W: refused if its checkout lacks a landing
```

## Verification

strategy: candidate

- held-dependent-says-why: none — the driver's lines and the pages are rendered from fixed facts and throwaway repositories; the tests in CI verify it
- continued-sessions-keep-their-prerequisites: none — replace, restart, fresh start and adopt run against stub runners; the tests in CI verify it

gate: developer

## Test Plan

Nothing to walk: every behaviour runs before the merge against throwaway repositories and a stub runner.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-prerequisite-ancestry--prerequisite-ancestry | `derio-net/super-fr` | `2026-12-batch-prerequisite-ancestry--prerequisite-ancestry` | — |
