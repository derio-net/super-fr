---
fr_schema: 3
---
# Close-out across a release, from the base clone, and for a debug run

Issues: derio-net/super-fr#1711, derio-net/super-fr#1761, derio-net/super-fr#1753 (triage
batch `closeout-across-release`). There are three ways a close-out is refused or left half
done: a release's version bump reads as branch work that is missing from main, the
close-out brief's steps disagree about where they run, and a debug run's cursor is never
archived by `--branch`.

## Background

### #1711: a merge of the base read as the branch's own work

`fr isolation verify-merge`, `fr isolation down` and `fr archive --branch` all ask
`fr.isolation.landing.branch_changes_present` (`landing.py:500`). It diffs the branch from
its fork point (`_fork_point`, `landing.py:374`) and then checks each changed path's added
lines against the base.

`_fork_point` returns `merge-base(base, tip)` unless the tip is an ancestor of the base. In
that case `_landing_fork` walks the base's first-parent line. When that walk ends at the
tip, a recorded `start` (`IsolationState.base_sha`, the commit fr cut the branch from,
#757) becomes the fork.

This was reproduced against the real commits of the issue (run `2026-11-24-feat-ci-economy`):
the local branch tip `59ee50bf5` (a "merge origin/main into feat/ci-economy" commit,
pyproject `9.0.0rc7`), merged through PR #1669, with `origin/main` at `9.0.0` after the
release.

- With `start=None` (the reaped path, `verify_merge_reaped`, `local.py:650`), the fork is the
  tip. Nothing reads as changed, so the branch verifies.
- With `start=ec7d19829` (the live path, `verify_merge`, `local.py:611`, and
  `archive_cmd._require_landed`, `archive_cmd.py:174`), the fork is `start`. `start..tip`
  then holds 453 paths: everything the branch got by merging `main` after it was cut. The
  rc7 `version = …` line is one of them, it is not on `main` any more, and
  `pyproject.toml` reads as missing.

`start` is good evidence of where a fast-forwarded branch began. But a branch that merged
its base after `start` got those base commits by merge, and they are not its own changes.
The fork for such a branch is the newest base commit it merged in. Diffing from there keeps
every change the branch made itself, because that commit does not hold them, and drops
what came from the base.

"A base commit" needs a sound test. Under R1's precondition the tip is an ancestor of the
base, so every parent of every branch commit is an ancestor of the base, and an ancestry
test cannot tell a merge of the base from a merge of a side topic, or from a merge of a
base commit that already holds an earlier landing of this branch. Both of those carry the
branch's own work. The test that tells them apart has two parts. The merged commit lies on
the base's first-parent line. It also shares no history with the branch beyond the fork
reached so far: its merge-base with the merge's first parent is that fork or older. (spec
review s-r1)

### #1761: the close-out brief's steps disagree about where they run

`fr pickup --run <id>` prints the close-out brief (`fr/run/closeout.py`). Under placement
`repo` it says "run this from the base clone", and it lists, in order: verify-merge, the
spec's Test Plan with one `fr closeout outcome` command per step, `fr status`, then
`fr isolation up --branch <housekeeping>` and `fr archive` inside it.

1. `fr closeout outcome` writes the spec journal, then refuses to commit on the default
   branch (`closeout_cmd.py:215`). The base clone is left dirty, and `fr archive` holds the
   plan until the journal is committed. The brief sends the operator there every time.
2. `--owed` writes an `owed` entry whose `how` line, which is copied into the `fr:owed`
   issue, is `fr journal resolve … --state fixed` (`closeout_cmd.py:170`). Once the step
   has run, the operator records `--ran`, which appends a `discovery`. Nothing resolves the
   owed entry or closes its issue. `fr journal resolve` on the step's discovery id refuses:
   "only a finding has a state to resolve" (`journal_cmd.py:553`).
3. `--ran` records a passing walk on the acceptance rows a step names with `(rows: …)`
   (`_row_walks`, added in 9.1.0-rc.11). A step that names no rows moves nothing and says
   nothing, so a `walk-owed` row citing the spec still nags afterwards.
4. The stale-artifact refusal's `CARRY_LINE` (`fr/artifacts/trigger.py:868`) promises that
   "the next fr command there migrates and commits it alone". Read-only commands
   (`fr isolation status`, `fr migrate artifacts` without `--yes`) are exempt from the gate
   and never migrate, so the promise is broken for exactly the commands an operator runs first.

### #1753: `fr archive --branch` never moves a debug run's cursor

`archive_cmd._archive_follower` (`archive_cmd.py:561`) moves a run cursor or usage file only
when it follows a plan (`emitted_plan`). An fr-debugging run emits no plan, so `--branch`
holds both files as "follows no recorded plan". `fr archive --all` moves them through
`closeout._owed_orphan_runs` (`closeout.py:471`): a cursor that names no plan and whose
`deliver` is done (`archive.deliver_done`) is owed. `--branch` has already proved that the
branch landed (`_require_landed`), so the same rule applies there.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | When a branch's fork point would be the recorded `start` (the tip is an ancestor of the base and the landing walk ends at the tip), fr walks the merges on the branch's first-parent line from `start` to the tip, oldest first, starting with fork = `start`. A merge's non-first parent `p` moves the fork to `p` when `p` is on the base's first-parent line and every best common ancestor of `p` and `<merge>^1` (`git merge-base --all`) is the current fork or an ancestor of it. Changes that reached the branch only through such a merge of the base are not judged as the branch's own. |
| R2 | A merged parent that fails either test (a side topic, or a base commit that holds an earlier landing of this branch) is never a fork. The walk keeps the fork it has reached. A failed git call raises, as today. |
| R3 | `verify-merge` with the workspace up, `verify-merge` after the workspace is reaped, `fr isolation down` and `fr archive --branch` give the same verdict for a branch that merged its base and then landed, including across a release that rewrote a line the branch got by that merge. A change the branch made itself that is not on the base still reads as missing, including a change made in a merged side topic and a change from an earlier landing of the branch, each later reverted on the base. |
| R4 | `fr archive --branch <b>` archives a run cursor (and with it the run's usage file, PR body render and shape file) that names no plan, when the cursor's `branch` is `<b>` and its `deliver` step is done. Otherwise it stays held, with a reason saying which condition failed. |
| R5 | Under placement `repo`, the close-out brief brings up the housekeeping workspace (`fr isolation up --branch <housekeeping>`) directly after verify-merge, and puts the Test Plan and its `fr closeout outcome` commands after it, marked as run inside that workspace. Under quiet and stealth the brief is unchanged. |
| R6 | Under placement `repo`, `fr closeout outcome` refuses, exit 2, before it writes anything, when HEAD is on the repository's default branch or fr cannot tell whether it is. The refusal names the `fr isolation up --branch <housekeeping>` line to run: for `--run` the same housekeeping branch the run's close-out brief prints, for `--spec` `chore/closeout-<spec-slug>`. |
| R7 | `fr closeout outcome --ran` or `--na` with `--supersede`, on a step whose effective outcome is an `owed` entry, also resolves that owed entry `fixed` in the same commit, with the evidence or reason as the note. Its filed `fr:owed` issue is then closed, or its `Closes` line printed, exactly as `fr journal resolve` does for an owed entry. A call that passes `--pr-head` (the DevOps stage) is unchanged: it supersedes the owed entry without resolving it. |
| R8 | The `owed` entry `fr closeout outcome --owed` writes names, as its discharge command, `fr closeout outcome <selector> --step <n> --ran --evidence '<what it showed>' --supersede`, where the selector is the `--run`/`--spec` it was given. |
| R9 | `fr closeout outcome --ran` on steps that name no rows prints, for each row citing the spec whose status is `walk-owed`, one `fr acceptance set-status` command that records a passing walk on it (`--walk`, `--harness`, `--model`, `--strategy`, `--status walked`, `--feature`, `--notes`). It moves no row itself. Under `acceptance: off` it prints nothing. |
| R10 | The stale-artifact refusal's carry line no longer promises that any next command migrates. It names `fr migrate artifacts --yes` in the new workspace, or a command there that is not read-only. |

## Design

### R1–R3: the merge-aware fork (`fr/isolation/landing.py`)

`_fork_point` keeps its shape. Only the branch that returns `start` changes:

```python
if ancestor.returncode == 0:
    return _past_base_merges(run, repo_root, start, branch, base_ref)
```

`_past_base_merges(run, repo_root, start, branch, base_ref) -> str`:

1. `git rev-list --first-parent --merges --parents --reverse <start>..<branch>`: each line
   is a merge `M` and its parents, oldest first. `git rev-list --first-parent
   <start>..<base_ref>` gives the base's first-parent line after `start`, as a set. A
   failed call raises `IsolationError`.
2. `fork = start`. For each `M`, oldest first, and each non-first parent `p` of `M`: when `p`
   is in that set, and every line of `git merge-base --all <p> <M>^1` is `fork` or
   passes `git merge-base --is-ancestor <it> <fork>` (exit 0), then `fork = p`. Plain
   `merge-base` prints one of several bases on a criss-cross, chosen by date (review p1-r1). Exit 1 skips `p`.
   Any other exit, or a failed `merge-base`, raises.
3. Return `fork`.

A side topic's tip is not on the base's first-parent line, because it lands through this
branch's merge and not onto the base itself. A base commit that already holds an earlier
landing of this branch shares that landing with `M^1`, so their merge-base is newer than
the fork. Neither becomes the fork (R2). The final fork `P` is an ancestor of the tip. `diff P..tip` holds every
change the branch made itself, whether before or after that merge, because `P` does not
hold them. It does not hold the base's changes up to `P`. One fork function serves
`branch_changes_present`, `branch_changed_paths` and every caller, so verify-merge,
down and archive cannot disagree (R3). The reaped path, with `start=None`, is unchanged.

### R4: a planless run follows its branch (`commands/archive_cmd.py`)

`_archive_follower(repo_root, a, branch)` takes the `--branch` value. When
`emitted_plan(cursor)` is `None`:

- the cursor's `branch` (read with `_read_any_version`, any cursor version) is not `branch`:
  held, "names no plan and belongs to branch <x>";
- `deliver_done(cursor)` is false: held, "names no plan and its deliver is not done";
- otherwise `archive_run_cursor(repo_root, run_id)`. That is the same mover a plan move and
  `--all` use, so the usage file, the PR body render and the shape file go with it.

A small reader `archive.run_branch(cursor) -> str | None`, beside `deliver_done`, reads the
branch the same way.

### R5–R6: the brief and the outcome agree (`fr/run/closeout.py`, `commands/closeout_cmd.py`)

`branch_closeout_brief` (`closeout.py:261`, which `closeout_brief` delegates to) under
`placement is None` emits: the base-clone line, verify-merge, STOP,
then `fr isolation up --branch <housekeeping>` (the line moves up from below `fr status`),
then the Test Plan block with "inside the new <housekeeping> workspace" in its lead line,
then `awaiting_live`, out-of-scope, `fr status`, archive and the rest as before. The
quiet/stealth path keeps its current order.

`closeout outcome` resolves its root as today. Under placement `repo`
(`fr.artifacts.paths.outside_repo(root) is None`, the test the brief itself uses, for
`--run` and `--spec` alike), when `fr.git.default_branch_answer(root)` is `True` or `None`,
it refuses before reading the Test Plan. `None` counts as the default branch, as it does
for `fr archive` (super-fr#1486), because "off the default branch" here writes:

```
refusing to record on the default branch: the outcome must be committed with the close-out.
  fr isolation up --branch <housekeeping>   # then run this command again inside it
```

The housekeeping name for `--run` comes from a new function beside the brief's own helper,
`run.closeout.run_housekeeping_branch(root, run_id) -> str`. It reads the run's cursor at
`root` (live or archived, `archive._read_any_version`) and returns
`_housekeeping_branch(state.branch, extras)`, with `extras` holding the cursor's emitted plan.
That gives `chore/archive-<plan>` or `chore/closeout-<run-id>`, the same name the brief
prints. For `--spec` the name `chore/closeout-<spec-slug>` is new: no helper produces it
today.

### R7–R8: `--ran` discharges the owed entry

In `outcome`, for `kind in ("ran", "na")` and a step `n` whose effective outcome is `owed`:
the effective entry's id is the latest outcome id for `n`, and it is the one the fold read.
`fold_step_outcomes` (`fr/ops/holds.py:43`) gains a sibling,
`effective_step_entries(entries) -> dict[int, JournalEntry]`, which returns that entry, so
the fold and the discharge read the same entry. The record then carries a `Resolution(id=<owed id>,
state="fixed", body=<text>)` beside the new discovery, applied with
`RecordTarget(discharges_owed=True)` (`record/apply.py:190`) in the same single commit.

After the commit, each discharged entry's filed issue (`owed_filed_as`) goes through the same
choice `fr journal resolve` makes today (`journal_cmd.py:586`): on the default branch, or when
the discharge does not travel, `_close_owed_issue`, else `_close_at_merge`. That choice moves
out of `journal_resolve` into one function, `discharge_filed(root, entries, entry, note)`, in
`commands/journal_cmd.py`, and both commands call it.

The discharge is skipped when `pr_head` is given. The DevOps stage (`fr ops gate`, `ops/gate.py:1228`)
records outcomes from the ops workspace and captures `outcome`'s output, so a printed
`Closes` line would reach no PR body. Its behaviour stays as `docs/ops.md` describes it.

R8: the `how` line in the `--owed` branch becomes the `fr closeout outcome` command with the
caller's own selector (`--run <id>` or `--spec <path>`).

### R9: print the walk lines

After a `--ran` whose steps name no rows (`_row_walks` returned `None` for want of named
rows, acceptance on), load the spec's rows (`load_spec_matrix`, `rows_citing`, as
`_row_walks` does) and print, for each `walk-owed` row:

```
row <id> is walk-owed; if this step walked it, record it:
  fr acceptance set-status --id <id> --status walked --walk '<evidence>' --harness <harness> --model <model> --strategy <row's effective strategy> --walk-outcome pass --notes '<what the walk proved>' <feature flag>
```

`<feature flag>` is `fr.acceptance.amend.feature_flag(root, spec=<spec>)`, the same flag the
close-out brief's walk lines use (`closeout.py:529`), so the two agree for the same row.

`<evidence>`, `<harness>` and `<model>` are the values given to `outcome`. The strategy is
the row's effective strategy (`fr.verification.effective`). A row whose effective strategy
is `none` is skipped, as `_row_walks` refuses it.

### R10: the carry line

```python
CARRY_LINE = (
    "  carry it:  fr isolation up --branch <branch>, then `fr migrate artifacts --yes` "
    "there (or any fr command there that is not read-only migrates and commits it alone)"
)
```

## Design shape

```text
packages/fr/src/fr/
  isolation/landing.py
    _fork_point            ~ the `start` branch returns _past_base_merges(...)
    _past_base_merges      + newest merged-in base commit after `start`, else `start`   (R1, R2)
  archive.py
    run_branch             + a cursor's `branch`, any version                            (R4)
  commands/archive_cmd.py
    _archive_follower      ~ takes --branch; a planless, delivered run of it is archived (R4)
  run/closeout.py
    branch_closeout_brief  ~ repo placement: `isolation up <housekeeping>` before the Test Plan (R5)
    run_housekeeping_branch + the brief's housekeeping name for a run id, read from its cursor (R6)
  commands/closeout_cmd.py
    outcome                ~ refuses on the default branch under repo placement           (R6)
                           ~ --ran/--na --supersede over an owed step resolves it fixed,
                             except under --pr-head (the DevOps stage)                     (R7)
                           ~ --owed's `how` names the closeout command                    (R8)
                           ~ --ran with no named rows prints set-status lines             (R9)
  commands/journal_cmd.py
    discharge_filed        + close-or-print for a discharged owed entry, shared           (R7)
  ops/holds.py
    effective_step_entries + the entry fold_step_outcomes reads, per step                 (R7)
  artifacts/trigger.py
    CARRY_LINE             ~ names `fr migrate artifacts --yes`                           (R10)
```

```text
fork for a landed branch that merged its base (R1), the #1711 shape:

  base (first-parent):  S ── B1 ── B2 ─────────── L ── R (release: rc8 → 9.0.0)
                         \     \      \          /
  branch:                 A ── M1 ── T ── H ────╯      T = local tip (rc7), H = PR head (merged B2)
                              (merges B1)

  The first-parent walk from T finds no landing on the base's line (L reaches T only
  through its second parent), so today the fork falls back to `start` = S.
  before: fork = S  → S..T holds B1's lines (rc7)  → `version = rc7` missing on base after R
  after:  fork = B1 → B1..T holds A's changes only → present
  a side topic X merged by M1 instead of B1: X is not on the base's first-parent line → fork stays S
```

## Verification

gate: developer
settle.conflicts: report — batch closeout-across-release: the wave driver owns this PR's mergeability
settle.ci: report — batch closeout-across-release: the wave driver owns this PR's CI

- closeout-fork-ignores-base-merges: none — unit tests build real git repos with the merge-then-land topology of #1711 and drive branch_changes_present, verify-merge (live and reaped) and fr archive --branch
- archive-branch-planless-run: none — unit tests run fr archive --branch over a fixture repo holding a delivered debug run's cursor and usage file
- closeout-outcome-in-workspace: none — unit tests check the brief's order and the default-branch refusal in fixture repos
- closeout-ran-discharges-owed: none — unit tests drive fr closeout outcome over a journal holding an owed step with a fake forge client
- closeout-ran-prints-row-walks: none — unit tests check the printed set-status lines against a fixture spec's rows
- migration-carry-line: none — a unit test pins the refusal's carry line

Pages that cover the changed paths (`fr docs check`) are updated in this change, or their
`reviewed` stamp moves when they stay true.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-29-closeout-across-release | `derio-net/super-fr` | `2026-11-29-closeout-across-release` | — |
