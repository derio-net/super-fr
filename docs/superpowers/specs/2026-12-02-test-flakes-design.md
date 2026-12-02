---
fr_schema: 3
---
# Test flakes: the background gc takes no index lock; bash by path; a clock that moves

## Background

Batch `test-flakes` (super-fr#1719, #1636, #1791) collects three tests that pass or fail by
circumstance rather than by the code they test.

**The placement-move scenario finds an uncommitted fragment (#1719).** A release shard failed
`tests/integration/test_scenarios.py::test_placement_move_and_drift` once (passed on re-run):
`fr placement move` refused under R27 because the `feat/live` fixture workspace held an
uncommitted `docs/acceptance/features/2026-11-13-live.yaml`. The scenario
(`tests/scenarios/placement-move-and-drift.sh`) writes that fragment with `fr acceptance add`
right after `fr isolation up --branch feat/live`. Two facts in the code make a race:

- `fr isolation up` fires a detached `fr isolation gc` after its own work
  (`fr/isolation/runner.py`'s `_detached_gc_spawn`, wired in `commands/isolation_cmd.py`). The
  sweep visits every workspace of the repo, and its clean-worktree check runs `git status
  --porcelain` there (`fr/isolation/gc.py`, the merged-and-clean test). `git status` takes the
  worktree's `index.lock` for its whole scan, to write back refreshed stat data.
- `fr acceptance add` commits through `fr.records_commit.commit_records` →
  `fr.artifacts.commit.commit_paths(..., lock_wait=2.0)`. The wait covers a lock already held
  when it looks; a lock taken between that look and its own `git add`/`git commit` fails git
  at once. `commit_records` never raises: it prints `fr: not committed (…)` on stderr, and the
  command exits 0 with the file written. The scenario's `run_fr` swallows that stderr.

So a sweep started by the second `isolation up` can leave `feat/live`'s fragment written and
uncommitted, which is exactly the refusal the shard printed. The gc's `git status` is a read:
it needs no lock. Git has a switch for that, `--no-optional-locks` (`GIT_OPTIONAL_LOCKS=0`),
meant for background readers such as this one. The same race reaches an operator who runs
any fr writer just after `fr isolation up` or `down`.

**A bare `bash` under a one-directory PATH (#1636).**
`tests/unit/test_isolation_decision_core.py::test_a_relative_path_entry_holding_a_git_is_never_run`
sets `PATH` to a relative entry plus git's own directory, then runs `["bash", "-c", …]` with
that environment. `subprocess` looks `bash` up in the child's `PATH`, so the test fails on any
host where bash does not live beside git (bash in `/usr/local/bin`, git in `/usr/bin`).

**A tick test that cannot see a re-stamp (#1791).** `tests/unit/test_v2_plan_ops.py::test_tick_idempotent`
ticks a step twice and compares `ticked_at`. `fr.plan_ops._now_iso` has one-second
resolution, and the record engine (`fr/record/apply.py`) imports it at call time, so an engine
that re-stamped a same-state tick still passes whenever both ticks fall in the same second.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every `git status` the isolation gc sweep runs in a workspace passes `--no-optional-locks`: the merged-and-clean check (`fr/isolation/gc.py`), the reap's uncommitted-work hazard check (`LocalTarget._reap_hazard`, `fr/isolation/local.py`) and the reap's preservation listing (`preserve._porcelain`, `fr/isolation/preserve.py`). A sweep therefore never takes a workspace's index lock and never makes a concurrent fr commit there fail. The two reap calls also run in an interactive `fr isolation down`, where the flag changes nothing but the skipped index write-back. |
| R2 | The `placement-move-and-drift` scenario checks, after each `fr acceptance add`, that the workspace's `git status --porcelain` is empty, and fails there with the add's output when it is not. |
| R3 | `test_a_relative_path_entry_holding_a_git_is_never_run` runs bash by its absolute path, resolved from the caller's `PATH` before the test narrows it. |
| R4 | `test_tick_idempotent` gives the two ticks different clock readings (it replaces `fr.plan_ops._now_iso`), so an engine that re-stamped a same-state tick fails it. |

## Design

**R1.** One argument in each of the three status calls the sweep reaches:
`GcSweeper`'s merged-and-clean check (`fr/isolation/gc.py`), `LocalTarget._reap_hazard`
(`fr/isolation/local.py`) and `preserve._porcelain` (`fr/isolation/preserve.py`), each
becoming `["git", "--no-optional-locks", "status", …]`. The answers are the same; only the
opportunistic index write-back goes. Proven by unit tests with a recording runner, one per
call, asserting the status argv carries `--no-optional-locks`, and by one real-git test of
the merged-and-clean check, run through `GcSweeper`'s own call: in a linked worktree, the
index is the file `git rev-parse --git-path index` names (not `.git`, which is a file there).
The test first proves its setup — after a tracked file's stat data changes (same content), a
plain `git status` rewrites that index (its bytes or mtime change) — then makes the stat
change again and asserts the sweep's call leaves the index unchanged. A patch change fragment ships it.

**R2.** A small helper in the scenario, `require_clean <what> <output>`: `git status
--porcelain` in the current directory must be empty, else `fail` with the add's captured
output. Called after both `acceptance add` calls (`feat/old`, `feat/live`). With R1 in place
the race is gone; this check makes any other cause fail at the step that caused it rather
than three commands later inside the move.

**R3.** Resolve `bash = shutil.which("bash")` before building the narrowed environment,
assert it is found, and run `[bash, "-c", script]`. The planted git keeps its `#!/bin/bash`
shebang: it must never run, and the test asserts it did not.

**R4.** Monkeypatch `fr.plan_ops._now_iso` with a function that returns a later ISO stamp on
each call (`2026-01-01T00:00:0<n>+00:00`). The first tick records the first stamp; the second,
same-state tick must leave it, so `first_ts == second_ts` now fails for an engine that
re-stamps. The test also asserts the first stamp is the patched one, which proves the patch
reaches the engine.

## Design shape

```text
packages/fr/src/fr/isolation/
  gc.py                          ~ merged-and-clean check: git --no-optional-locks status   (R1)
  local.py                       ~ _reap_hazard: git --no-optional-locks status              (R1)
  preserve.py                    ~ _porcelain: git --no-optional-locks status                (R1)
tests/unit/
  test_isolation_gc*.py          + each status argv carries --no-optional-locks; the sweep's
                                   status leaves a stat-stale index unwritten (with control)(R1)
  test_isolation_decision_core.py ~ bash by absolute path                                   (R3)
  test_v2_plan_ops.py            ~ tick_idempotent: moving clock                             (R4)
tests/scenarios/
  placement-move-and-drift.sh    ~ require_clean after each acceptance add                  (R2)
.changes/feat-batch-test-flakes.yaml + patch                                                 (R1)
```

```text
before                                   after
isolation up ─► detached gc              isolation up ─► detached gc
  gc: git status (takes index.lock) ┐      gc: git --no-optional-locks status (no lock)
  acceptance add: git add/commit  ──┤      acceptance add: git add/commit ─► committed
     └─ "not committed", exit 0 ◄───┘      scenario: require_clean ─► move sees a clean tree
```

## Verification

strategy: none
settle.conflicts: report — batch test-flakes: the wave driver owns this PR's mergeability
settle.ci: report — batch test-flakes: the wave driver owns this PR's CI

- isolation-gc-takes-no-index-lock: none — (R1) CI unit tests: the gc's status call carries `--no-optional-locks`, and so do the reap's hazard check and preservation listing; on a stat-stale workspace the sweep's status leaves the index unwritten where a plain status rewrites it; the `placement-move-and-drift` scenario (R2) runs in CI's scenario tier.

## Test Plan

None: every requirement is proven by CI tests before merge; no row needs a released build.

## Out of scope

- `commit_records` reporting a missed commit on stderr with exit 0. That is a deliberate
  contract (losing the commit must not lose the write); changing it is its own decision.
- Other background or status-line `git status` readers outside the gc sweep.
- The scenario's other background overlap: the sweep that `feat/live`'s `up` starts also reaps
  `feat/old`, fetching `origin main` while the scenario pulls and moves. It is not the
  observed failure and has not been reproduced; a scenario-wide fix (wait for the sweep, or
  switch the spawn off) is its own decision.
- The other `["bash", …]` calls in the same test file: they pass `/usr/bin:/bin`, so they need
  a host with `/bin/bash` or `/usr/bin/bash`; #1636 names only the call whose PATH holds git's
  directory alone.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-02-test-flakes | `derio-net/super-fr` | `2026-12-02-test-flakes` | — |
