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
| R1 | The isolation gc's clean-worktree check runs `git --no-optional-locks status --porcelain`, so a sweep never takes a workspace's index lock and never makes a concurrent fr commit there fail. |
| R2 | The `placement-move-and-drift` scenario checks, after each `fr acceptance add`, that the workspace's `git status --porcelain` is empty, and fails there with the add's output when it is not. |
| R3 | `test_a_relative_path_entry_holding_a_git_is_never_run` runs bash by its absolute path, resolved from the caller's `PATH` before the test narrows it. |
| R4 | `test_tick_idempotent` gives the two ticks different clock readings (it replaces `fr.plan_ops._now_iso`), so an engine that re-stamped a same-state tick fails it. |

## Design

**R1.** One argument in `GcSweeper`'s merged-and-clean check (`fr/isolation/gc.py`):
`["git", "--no-optional-locks", "status", "--porcelain"]`. The answer is the same; only the
opportunistic index write-back goes. Proven by a unit test with a recording runner that
asserts the status call carries `--no-optional-locks`, and by a real-git test: after a
tracked file's stat data changes (same content), the sweep's status call leaves the
workspace's `.git` index file byte- and mtime-identical, where a plain `git status` rewrites
it under the lock. A patch change fragment ships it.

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
  gc.py                          ~ status check: git --no-optional-locks status --porcelain  (R1)
tests/unit/
  test_isolation_gc*.py          + status argv carries --no-optional-locks; the sweep's
                                   status leaves a stat-stale index unwritten               (R1)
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

- isolation-gc-takes-no-index-lock: none — (R1) CI unit tests: the gc's status call carries `--no-optional-locks`, and on a stat-stale workspace the sweep's status leaves the index file unwritten; the `placement-move-and-drift` scenario (R2) runs in CI's scenario tier.

## Test Plan

None: every requirement is proven by CI tests before merge; no row needs a released build.

## Out of scope

- `commit_records` reporting a missed commit on stderr with exit 0. That is a deliberate
  contract (losing the commit must not lose the write); changing it is its own decision.
- Other background or status-line `git status` readers outside the gc sweep.
- The other `["bash", …]` calls in the same test file: they pass `/usr/bin:/bin`, which holds
  bash on every supported host.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-02-test-flakes | `derio-net/super-fr` | `2026-12-02-test-flakes` | — |
