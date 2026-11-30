---
fr_schema: 3
---
# Driver resilience: restart on new code, stop on newer state, re-run cancelled CI once

## Background

Two ways the host wave driver (`fr triage batch drive --yes`) does the wrong thing over time.

**Stale code after `post_merge` (super-fr#1835).** After a merge the driver runs the repo's
`post_merge` (`WaveDriver._post_merge`, `packages/fr/src/fr/triage/wave_driver_recovery.py:485`).
When that installed a newer fr, the driver ends its loop and re-executes itself on it (gh#998):
`_post_merge` sets `restart_to` when `ports.installed_version()` (`importlib.metadata.version`,
`commands/triage_batch_cmd.py:2538`) differs from `__version__`
(`wave_driver_recovery.py:532-534`), and `batch_drive_command` execs `fr_argv(*sys.argv[1:])`
(`commands/triage_drive_loop.py:603-619`). With `post_merge: ./scripts/install.sh --version
main`, the code moves and the version does not (an editable install of the base clone stays
`9.1.0rc11`), so the driver keeps the code it imported. When #1825 raised
`JUDGEMENTS_SCHEMA` to 15 (`triage/model.py:131`), the `fr` on PATH wrote `judgements.yaml` at
schema 15, and every later pass of the stale driver failed in `_check_schema`
(`triage/model.py:1847`) with `unsupported schema 15`. `drive_errors.classify` reads that
`TriageError` as a transient failure (`triage/drive_errors.py:161`), so the loop retried every
interval, for ever, with one log line as the only sign.

Stopping it then failed to release the drive lease: `WaveDriver.release_lease`
(`triage/wave_driver_reach.py:298`) removes `lease.yaml` and calls `push_now`, whose
`push_state` (`triage/state_ref.py:337`) runs the privacy guard `guard_state`
(`triage/privacy.py:268`); for a public state repo, `state_keys` parses `judgements.yaml`
(`privacy.py:251`) and raises the same schema error.

**Cancelled CI read as red (super-fr#1837).** `ci.yml`'s aggregator `ci-ok` concludes
`failure` when a job it needs was cancelled (a job timeout, a lost runner). `fr.checkstate`
reads a cancelled check as pending, but the failing `ci-ok` is a plain failure, so
`checks_verdict` (`triage/batch_drive.py:593`) reads the head as `failing` and the driver hands
the PR back red: `red_actions` (`triage/handback_plan.py:61`) for a batch PR, the
`closeout-handback` action (`batch_drive.py:966`) for a collected close-out PR. The session then
spends a turn on a failure a re-run clears. The forge client already reads every check of a
commit with its Actions run (`GhClient.commit_checks`, `ghclient.py:384`: `run_id`,
`run_event`, `run_conclusion`, `run_attempt`) and can re-run a whole run
(`rerun_workflow_run`, used by `fr.ci_request` for deferred drafts); it cannot re-run only a
run's failed jobs.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The host driver records the identity of the code it runs when it starts: the fr version, the package directory, and a content fingerprint of that directory (every file's relative path and bytes, `__pycache__` and `*.pyc` left out). |
| R2 | After a `post_merge` that ran, the driver reads the identity of the fr a restart would run (this interpreter's `python -m fr`) and ends its loop to restart on it when the version, the package directory or the fingerprint differs from R1's. A `post_merge` that changed none of the three restarts nothing. |
| R3 | The restart line names what changed: the new version when the version moved, else "new code at <version>". |
| R4 | A triage state file stamped with an integer schema above every schema this fr reads raises a distinct error, `NewerStateSchema` (a `TriageError`), naming the file, the schema it found and the highest this fr reads. A missing, non-integer or older unsupported schema keeps today's error. |
| R5 | When a host driver pass fails with `NewerStateSchema`, the loop does not retry. If the installed code differs from the running code (R2's comparison), it ends to restart on the installed fr. Otherwise it stops as a refusal (exit 2) whose message names the file and schema and says to install an fr that reads it, then start the driver again. |
| R6 | Every other driver that classifies failures (the cloud pass, a single pass) reads `NewerStateSchema` as a refusal, never as a transient failure. |
| R7 | Releasing the drive lease never parses `judgements.yaml` or any other state file but the lease. The release pushes a commit whose tree is the state ref's last-pushed tree with only `lease.yaml` removed, as the same compare-and-swap. |
| R8 | That release commit carries no file the ref did not already hold, so it is pushed without the privacy scan; it is built so that it can only remove `lease.yaml`. State the stopped driver had not pushed stays in the local directory. With no pushed base, release only removes the local lease. |
| R9 | The forge client can re-run only the failed and cancelled jobs of an Actions run (`POST actions/runs/{id}/rerun-failed-jobs`); a forge that cannot says so (`UnsupportedForgeOperation`). |
| R10 | A head is cancelled-only when: every failing check on it (latest per workflow and name) is a gate check (`.fr/ci.yaml`'s `gate_checks` at the default branch, else the base's required checks); each sits in a finished Actions run of event `pull_request` at attempt 1; that run holds at least one check concluded `cancelled`; and no other check of that run concluded `failure`. |
| R11 | When a batch PR or a collected close-out PR is failing and its head is cancelled-only, the driver re-runs the failed jobs of each such run (R9) instead of handing the PR back, and says so once per run. |
| R12 | A head is re-run at most once: R10 admits only attempt 1, and the re-run makes it attempt 2. A head that fails again, or whose failing checks are not cancelled-only, is handed back red as today. No judgements event is added, and the judgements schema does not change. |
| R13 | The forge read R10 needs happens only for an open batch or close-out PR that is failing and has not yet been handed back red at its head. A read or re-run the forge refuses falls back to today's red hand-back for that head, said once. |
| R14 | Queue combination builds keep today's behaviour. |

## Design

### #1835 — the code identity (R1–R3)

A new module `packages/fr/src/fr/triage/code_identity.py`:

```python
@dataclass(frozen=True)
class CodeIdentity:
    version: str
    package_dir: str
    fingerprint: str  # sha256 over sorted (relpath, bytes), no __pycache__ / *.pyc

def fingerprint(package_dir: Path) -> str: ...
def running() -> CodeIdentity:           # __version__, Path(fr.__file__).resolve().parent
def installed(run=subprocess.run) -> CodeIdentity | None:
    # `fr_argv("--identity")`: "<version> <package dir>" from the fr a restart would run,
    # then fingerprint(that dir); None when it cannot be read (never a restart then)
def changed(start: CodeIdentity, now: CodeIdentity | None) -> str | None:
    # None when equal or unknown; else the R3 restart label
```

`running()` is read once, at driver start, in `batch_drive_command` before the first pass (the
editable tree changes on disk under a running driver, so a later read would see the new files).
It is stored on the `WaveDriver` (`start_code`). A new port, `ports.installed_code`, returns
`code_identity.installed()`; tests replace it. In `_post_merge` the version comparison at
`wave_driver_recovery.py:532-534` becomes `label = changed(self.start_code,
self.ports.installed_code())`, and `restart_to = label`. `restart_to` stays a string, now a
label; `batch_drive_command`'s line becomes `restart: post_merge installed <label> (this driver
runs <version>); restarting on it`. `--identity` already exists (`fr.binary_identity`).

### #1835 — newer state (R4–R6)

`_check_schema` (`triage/model.py:1847`) raises `NewerStateSchema(path, found, reads_max)`
when `type(value) is int and value > max(accepted)`. `NewerStateSchema` lives in
`triage/errors.py` beside `TriageError`. `drive_errors.classify` maps it to
`DriverRefusal("state:newer-schema", message)` ahead of the generic `TriageError` branch (R6).

In `_loop` (`commands/triage_drive_loop.py`), the boundary checks the failure before the
refusal stop: when the classified failure's original is a `NewerStateSchema` and
`changed(driver.start_code, ports.installed_code())` names a change, it returns
`LoopEnd(0, <label>)` (restart); otherwise the refusal stops the loop as every refusal does
(R5). The refusal's message adds the remedy: "install an fr that reads schema N, then start
`fr triage batch drive` again".

### #1835 — lease release without the state (R7, R8)

`state_ref.release_lease_ref(state_dir, remote_repo, scope_id, *, expected_old, repo)`:

1. `expected_old` None, or not a commit in the clone → nothing to push (the local lease is
   already removed by `lease.release`).
2. Build the tree: `gitseam` lists `expected_old`'s tree, drops `lease.yaml`, writes the tree
   and a commit on `expected_old` (`gitseam.commit_tree_without(cwd, parent, path)`), and
   asserts the new tree's entries are the parent's minus that one path (R8: a removal only).
3. `push_ref_cas` exactly as `push_state` does, the same `StateRefConflict` /
   `StateRefPushRefused` errors, then `_write_base`.

`WaveDriver.release_lease` calls `lease.release` (unchanged: reads only `lease.yaml`) and, when
it removed the lease, `ports.release_lease_ref(scope, target)` instead of `push_now`. A
`triage_cmd.release_now` mirrors `push_now`'s resolution of the remote and the base. The cloud
pass's release (if any) takes the same path.

### #1837 — re-run cancelled-only CI once (R9–R14)

- **Client (R9).** `GhClient.rerun_failed_jobs(repo, run_id)`: `RealGhClient` posts
  `repos/{repo}/actions/runs/{id}/rerun-failed-jobs` through `gh api`; `RealGhRestClient` the
  same route; the base stub and glab/tea raise `UnsupportedForgeOperation`.
- **Decision (R10, R12), pure.** `fr/triage/ci_rerun.py`:
  `cancelled_only_runs(checks, gates) -> tuple[int, ...]` over `commit_checks` records, by
  R10's rule; empty when any condition fails. It reuses `fr.checkstate`'s verdict for
  "failing" and reads `run_attempt == 1` as the once-per-head rule.
- **Read (R13).** In the snapshot/reads layer, where a live PR's `checks`/`failing` are set
  (`wave_driver_snapshot.py`, `wave_driver_reads.py`), a failing open batch PR with no
  `red_handback` event at its head, and a failing collected close-out PR with no
  `closeout_handback` at its head, get one `commit_checks(repo, head)` read and the gates
  (`ci_request._gates` over the driver's checkout of the repo). The result is a new
  `LivePr.rerun: tuple[int, ...] = ()`. A forge failure leaves it empty and is said once.
- **Plan (R11).** `red_actions` returns `[Action("ci-rerun", bid, ..., pr=, head=,
  runs=pr.rerun)]` when `pr.rerun` is non-empty, before any hand-back. The close-out branch at
  `batch_drive.py:966` does the same for a failing (not conflicting) close-out PR. The action
  counts as pending work, so a pass is neither `done` nor `stalled` over it.
- **Execute.** `wave_driver_execute` runs `client.rerun_failed_jobs(repo, run)` per run and
  says `PR #n: re-ran the failed jobs of run <id> at <head12> (ci-ok failed only on cancelled
  jobs)`. An `UnsupportedForgeOperation` or forge error is said once, and the next pass hands
  the head back (the head is then remembered in `warned` so R10 is not re-read for it).

Queue combinations (`queue_exec`) are not touched (R14).

## Design shape

```text
packages/fr/src/fr/
  triage/code_identity.py      + CodeIdentity, fingerprint, running, installed, changed
  triage/errors.py             + NewerStateSchema(TriageError)
  triage/model.py              ~ _check_schema: newer int schema -> NewerStateSchema
  triage/drive_errors.py       ~ classify: NewerStateSchema -> DriverRefusal("state:newer-schema")
  triage/wave_driver.py        ~ WaveDriver.start_code
  triage/wave_driver_ports.py  + ports.installed_code, ports.release_lease_ref
  triage/wave_driver_recovery.py ~ _post_merge: restart_to = changed(start, installed)
  triage/wave_driver_reach.py  ~ release_lease -> release_lease_ref (no state parse)
  triage/state_ref.py          + release_lease_ref (parent tree minus lease.yaml, CAS)
  triage/gitseam.py            + commit_tree_without
  commands/triage_drive_loop.py ~ _loop: NewerStateSchema -> restart | refusal; restart line
  commands/triage_batch_cmd.py ~ start_code at driver start; port wiring
  ghclient.py / real_ghclient.py / real_ghrestclient.py + rerun_failed_jobs
  triage/ci_rerun.py           + cancelled_only_runs (pure)
  triage/batch_drive_types.py  ~ LivePr.rerun
  triage/wave_driver_snapshot.py, wave_driver_reads.py ~ fill LivePr.rerun for failing heads
  triage/handback_plan.py      ~ red_actions -> ci-rerun first
  triage/batch_drive.py        ~ close-out failing branch -> ci-rerun first
  triage/wave_driver_execute.py ~ execute ci-rerun
```

```text
post_merge ran
  └─ changed(start_code, installed_code())
       ├─ None ............ go on
       └─ "<label>" ....... restart_to = label → loop ends → exec python -m fr <same argv>

pass raises NewerStateSchema
  ├─ installed code differs → restart (as above)
  └─ else ................. refusal, exit 2, "install an fr that reads schema N"

failing PR head, not yet handed back at head
  └─ cancelled_only_runs(commit_checks, gates)
       ├─ (run, …) → ci-rerun: rerun_failed_jobs(run)   [attempt 1 → 2]
       └─ ()       → red hand-back, as today
```

## Verification

strategy: none
gate: developer
settle.conflicts: report — batch driver-resilience: the wave driver owns this PR's mergeability
settle.ci: report — batch driver-resilience: the wave driver owns this PR's CI

- driver-restarts-on-new-code: none — (R1-R3) CI unit tests over `code_identity` and `_post_merge` with a fake installed-code port, and the loop's restart line
- driver-newer-state-stops-or-restarts: none — (R4-R6) CI unit tests over `_check_schema`, `classify`, and the host loop with a pass raising `NewerStateSchema`
- driver-lease-release-without-state: none — (R7, R8) CI tests releasing against a local bare state repo whose `judgements.yaml` carries an unreadable schema
- driver-reruns-cancelled-ci-once: none — (R9-R14) CI unit tests over `cancelled_only_runs`, `red_actions`, the close-out branch and the executor with a fake client

Every requirement is a decision or a forge call that tests exercise with fakes; no live walk
is owed.

## Rollout

The fix reaches a running host driver only when it restarts on code that has it: an operator
running a pre-fix driver restarts it by hand once (SIGTERM, then start it again). No artifact
or judgements schema changes.

## Out of scope

- Queue combination builds whose `ci-ok` fails on cancelled jobs (R14).
- The cloud driver's self-update on a release (`drift.plan_self_update`), unchanged.
- Treating `timed_out` as cancelled: GitHub reports a job past `timeout-minutes` as
  `cancelled`, which R10 covers.
