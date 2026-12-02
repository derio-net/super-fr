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
(`wave_driver_recovery.py:532-534`), and `_run_driver` execs `fr_argv(*sys.argv[1:])`
(`commands/triage_drive_loop.py:603-619`). With `post_merge: ./scripts/install.sh --version
main`, the code moves and the version does not (an editable install of the base clone stays
`9.1.0rc11`), so the driver keeps the code it imported. When #1825 raised
`JUDGEMENTS_SCHEMA` to 15 (`triage/model.py:131`), the `fr` on PATH wrote `judgements.yaml` at
schema 15, and every later pass of the stale driver failed in `_check_schema`
(`triage/model.py:1848`) with `unsupported schema 15`. The pass's collect wraps every
`TriageError` into `ForgeReadError` (`commands/triage_batch_cmd.py:2461-2464`, and
`save_queues` at `:519-520`), which the loop treats as a transient `forge-read` failure
(`triage_drive_loop.py:302-313`). It retried with backoff, every pass failing the same way,
with a log line as the only sign; current code stops after `MAX_FAILED_PASSES` (10) failures
in a row as a `forge-read` refusal (`triage_drive_loop.py:249, 357`), still without a restart
and naming the wrong cause.

Stopping it then failed to release the drive lease: `WaveDriver.release_lease`
(`triage/wave_driver_reach.py:298`) removes `lease.yaml` and calls `push_now`, whose
`push_state` (`triage/state_ref.py:337`) runs the privacy guard `guard_state`
(`triage/privacy.py:268`); for a public state repo, `state_keys` parses `judgements.yaml`
(`privacy.py:251`) and raises the same schema error.

**Cancelled CI read as red (super-fr#1837).** `ci.yml`'s aggregator `ci-ok` concludes
`failure` when a job it needs was cancelled (a job timeout, a lost runner). `fr.checkstate`
reads a cancelled check as pending, but the failing `ci-ok` is a plain failure, so
`checks_verdict` (`triage/batch_drive.py:595`) reads the head as `failing` and the driver hands
the PR back red: `red_actions` (`triage/handback_plan.py:61`) for a batch PR, the
`closeout-handback` action (`batch_drive.py:966-984`) for a collected close-out PR. The session
then spends a turn on a failure a re-run clears. The forge client already reads every check of
a commit with its Actions run (`GhClient.commit_checks`, `ghclient.py:384`: `run_id`,
`run_event`, `run_path`, `run_conclusion`, `run_attempt`, latest per workflow and name) and can
re-run a whole run (`rerun_workflow_run`). `fr.ci_request` already decides which runs fr may
re-run at all: only a `pull_request` run of `.github/workflows/ci.yml` (`_rerunnable`,
`ci_request.py:173`, review p3-r5), so a branch never chooses what fr re-runs. The client
cannot re-run only a run's failed jobs.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The host driver records the identity of the code it runs when it starts: the fr version, the package directory, and a content fingerprint of that directory (every file's relative path and bytes, `__pycache__` and `*.pyc` left out). A driver built without one (the cloud pass, `batch merge`) never restarts on a code change. |
| R2 | After a `post_merge` that ran, the host driver reads the identity of the fr a restart would run (this interpreter's `python -m fr --identity`, then the fingerprint of the directory it names) and ends its loop to restart on it when the version, the package directory or the fingerprint differs from R1's. A `post_merge` that changed none of the three restarts nothing. An identity that cannot be read (the child fails, times out after 30 seconds, or prints something unparseable) restarts nothing, and the driver says once why the identity could not be read; a newer-state refusal (R5) then names that reason too. |
| R3 | The restart line names its cause and what changed: `restart: post_merge installed <what>` after a `post_merge`, `restart: the state needs newer code, and <what> is installed` after R5, where `<what>` is `fr <version>` when the version moved, else `new code at fr <version>`. A restart that fails names the same `<what>`. |
| R4 | `facts.json` and `judgements.yaml` (the files `_check_schema` reads) stamped with an integer schema above every schema this fr reads raise a distinct error, `NewerStateSchema` (a `TriageError`), naming the file, the schema it found and the highest this fr reads. A missing, non-integer or older unsupported schema keeps today's error. |
| R5 | A `NewerStateSchema` is found wherever it ends a pass, also when a collect, a queue save or a `fail` call wrapped it (its `__cause__`/`__context__` chain, or a classified failure's `original`). When a looping host driver's pass ends with one, the loop does not retry: if the installed code differs from the running code (R2's comparison), it ends to restart on it; otherwise it stops as a refusal (exit 2) whose message names the file and the schema and says to install an fr that reads it, then start the driver again. |
| R6 | Every driver path that classifies failures (a single pass, a plan-only pass, the cloud pass) reads such a failure as a refusal with cause `state:newer-schema`, never as a transient failure. |
| R7 | Releasing the drive lease parses no state file but `lease.yaml` and `scope-durable.yaml` (which names the state repo). When `scope-durable.yaml` cannot be read, only the local lease is removed and the stop says the remote lease was left to expire. |
| R8 | The release pushes a commit whose parent is the base the state directory last fetched or pushed, and whose tree is that base's tree with only `lease.yaml` removed, and only when the base's `lease.yaml` names this holder. It is pushed only as a compare-and-swap onto that base, never by recreating a missing ref, so it carries no byte the ref did not already hold and is pushed without the privacy scan. With no base, a base whose lease is absent or another holder's, or a lost compare-and-swap, nothing is pushed. The stop says nothing for a scope with no state repo or a ref that holds no lease, says the lease is not this driver's for another holder's, and otherwise says the remote lease was left to expire, with the reason; a push that landed is never reported as not done. |
| R9 | On every stop of a driver run with `--yes` (a clean stop, a refusal, a driver holding no lease), when the state directory holds changes its last push did not carry, or when that cannot be told, the stop says so and names `fr triage state push`. |
| R10 | The forge client can re-run only the failed and cancelled jobs of an Actions run (`POST actions/runs/{id}/rerun-failed-jobs`); a forge that cannot raises `UnsupportedForgeOperation`. |
| R11 | A head is cancelled-only when: every failing check on it (latest per workflow and name) is a gate check (`.fr/ci.yaml`'s `gate_checks` at the base, else the base's required checks); each sits in a finished Actions run that fr may re-run (`fr.ci_request`'s rule: a `pull_request` run of `ci.yml`) at attempt 1; that run holds at least one check concluded `cancelled`; and no other check of that run concluded `failure`. |
| R12 | When a batch PR or a collected close-out PR is failing and its head is cancelled-only, the driver re-runs the failed jobs of each such run (R10) instead of handing the PR back, saying so once per run. |
| R13 | A head is re-run at most once: R11 admits only attempt 1, and the re-run makes it attempt 2. While a failing gate check's run is at an attempt above 1 and not finished, the head waits: no hand-back, one line said per head. A head whose re-run finished and failed again, or whose failing checks are not cancelled-only, is handed back red as today. No judgements event is added and the judgements schema does not change. |
| R14 | The re-run read happens only for an open batch or close-out PR that is failing and has not been handed back red at its head, and at most once per head and run attempt while that attempt is finished. A read or re-run the forge refuses, `UnsupportedForgeOperation` included, falls back to today's red hand-back for that head, said once, and never stops the driver. |
| R15 | Queue combination builds keep today's behaviour. |
| R16 | The wave-driver explainer says that the driver restarts on new code after a `post_merge`, stops or restarts on state written by a newer fr, and re-runs a cancelled-only CI run once before a red hand-back. |

## Design

### #1835 — the code identity (R1–R3)

Pure parts, `packages/fr/src/fr/triage/code_identity.py` (no process, so the declared-commands
tripwire, `tests/unit/test_tripwire_declared_commands.py:37`, holds):

```python
@dataclass(frozen=True)
class CodeIdentity:
    version: str
    package_dir: str
    fingerprint: str  # sha256 over sorted (relpath, bytes), no __pycache__ / *.pyc

def fingerprint(package_dir: Path) -> str: ...
def running() -> CodeIdentity:   # __version__, Path(fr.__file__).resolve().parent
def parse_identity(line: str) -> tuple[str, str] | None   # "<version> <dir>"
def changed(start: CodeIdentity | None, now: CodeIdentity | None) -> str | None:
    # None when either is None or all three are equal; else R3's `<what>`
```

The process that reads the installed identity lives in `fr.binary_identity`, beside
`current_identity`: `installed_identity(timeout=30) -> CodeIdentity | None` runs
`fr_argv("--identity")` with `safe_fr_env()` and the timeout, parses its one line, and
fingerprints the directory it names; a non-zero exit, a timeout, an `OSError` or unparseable
output gives None.

`WaveDriver.start_code: CodeIdentity | None = None`. `_run_driver`
(`commands/triage_drive_loop.py`) sets it to `code_identity.running()` before the first pass;
no other builder sets it (R1). A port `ports.installed_code` (default
`binary_identity.installed_identity`, wired in `command_ports` with one line) lets tests
replace it. In `_post_merge` the version comparison (`wave_driver_recovery.py:532-534`)
becomes `what = changed(self.start_code, self.ports.installed_code())`, and
`self.restart_to = RestartCause("post_merge", what)` when `what` is set. `restart_to` becomes
a small frozen `RestartCause(kind: Literal["post_merge", "newer-state"], what: str)`
(`wave_driver_ports.py` declares the field); `LoopEnd.restart_to` carries it, and
`_run_driver` prints R3's line for its kind and uses `what` in the failure text at `:617`.

### #1835 — newer state (R4–R6)

`NewerStateSchema(TriageError)` in `triage/errors.py`, with `path`, `found`, `reads_max`.
`_check_schema` raises it when `type(value) is int and value > max(accepted)` (R4).

`drive_errors.newer_schema(exc) -> NewerStateSchema | None` walks `exc`, a classified
failure's `original`, and the `__cause__`/`__context__` chain (bounded, cycle-safe).
`classify` calls it FIRST, before returning an already-classified failure unchanged, and
returns `DriverRefusal("state:newer-schema", message, resume, original=found)` (R6);
`DriverRefusal` gains an optional `original`. `resume` is "install an fr that reads schema N,
then run `fr triage batch drive --yes` again".

In `_loop`'s boundary, in the LOOPING branch only (after the `once or not driver.yes` return,
before `if isinstance(failure, DriverRefusal): _stop(...)`, `triage_drive_loop.py:365`):
when `failure.cause == "state:newer-schema"` and
`changed(driver.start_code, ports.installed_code())` names a change, return
`LoopEnd(0, RestartCause("newer-state", what))`; otherwise the refusal stops the loop as every
refusal does (R5).

### #1835 — lease release without the state (R7–R9)

`state_ref.release_lease_ref(state_dir, remote_repo, scope_id, holder, *, expected_old, repo)
-> Literal["pushed", "nothing", "lost"]`:

1. `expected_old` None, or not a commit in the clone → `"nothing"`.
2. Read `lease.yaml`'s blob from `expected_old`'s tree only (`gitseam.tree_files` +
   `blob_bytes`); absent, unparseable or naming another holder → `"nothing"`.
3. Build the commit: `gitseam.commit_tree_without(cwd, parent=expected_old, path="lease.yaml")`
   writes the parent's tree minus that one entry and a commit on it, and checks that the new
   tree's entries are exactly the parent's minus that path.
4. `gitseam.push_ref_cas(..., expected_old=expected_old)` once; no recreate fallback. Landed →
   `_write_base`, `"pushed"`; not landed or refused → `"lost"`.

`triage_cmd.release_now(scope, target) -> str` resolves the remote and the base as `push_now`
does (`load_durable` for the state repo, `read_base`); a `ConfigError`/`TriageError` there
means `"nothing"` with the reason. `WaveDriver.release_lease` keeps `lease.release` (reads only
the local `lease.yaml`), then calls `ports.release_lease_ref(scope, target)` (a new port wired
to `release_now`) instead of `push_now`. On anything but `"pushed"` it warns that the remote
lease was left to expire, with the reason. Then, when `gitseam` shows the state directory's
`REF_FILES` differ from the base's tree, it warns that local state was not pushed and names
`fr triage state push` (R9).

### #1837 — re-run cancelled-only CI once (R10–R15)

- **Client (R10).** `GhClient.rerun_failed_jobs(repo, run_id)`: `RealGhClient` posts
  `repos/{repo}/actions/runs/{id}/rerun-failed-jobs` through `gh api`; `RealGhRestClient` the
  same route; the base stub and glab/tea raise `UnsupportedForgeOperation`.
- **Decision (R11, R13), pure.** `fr/triage/ci_rerun.py`:
  `rerun_verdict(checks, gates) -> RerunVerdict` with `kind: Literal["rerun", "wait", "red"]`
  and `runs: tuple[int, ...]`, over `commit_checks` records. `rerun` by R11; `wait` when a
  failing gate check's run is at an attempt above 1 and unfinished; else `red`. It reuses
  `fr.ci_request`'s `_rerunnable` and `fr.checkstate`'s verdicts; `ci_request._gates` becomes
  public as `gate_names`.
- **Read (R14).** In the snapshot/reads layer, where a live PR's `checks`/`failing` are set
  (`wave_driver_snapshot.py`, `wave_driver_reads.py`), a failing open batch PR with no
  `red_handback` event at its head, and a failing collected close-out PR with no
  `closeout_handback` at its head, get one `commit_checks(repo, head)` read and the gates
  (`ci_request.gate_names` over the driver's checkout). A finished verdict is kept on the
  driver per `(repo, head, run_id, attempt)` for the process, so it is not read again. The
  result is a new `LivePr.rerun: RerunVerdict | None = None`. A forge failure,
  `UnsupportedForgeOperation` included, is caught there, said once per head, and leaves it
  None (red, as today).
- **Plan (R12, R13).** `red_actions` returns `[Action("ci-rerun", bid, ..., pr=, head=,
  runs=)]` for a `rerun` verdict and one `warn` per head ("waiting for the re-run of run
  <id>") for `wait`, before any hand-back. The close-out branch at `batch_drive.py:966` does
  the same for a failing, not conflicting, close-out PR. `ActionKind` gains `ci-rerun`,
  `Action` gains `runs: tuple[int, ...] = ()`, and kanban.py's action phrase map gains a
  phrase. A `ci-rerun` counts as pending work, so a pass is neither `done` nor `stalled` over
  it.
- **Execute (R12, R14).** `wave_driver_execute` dispatches `ci-rerun` to
  `ci_rerun.execute(client, repo, action, say)` (in `ci_rerun.py`, to keep the executor
  below its 1,000-line cap): `rerun_failed_jobs` per run, then `PR #n: re-ran the failed jobs
  of run <id> at <head12> (its gate failed only on cancelled jobs)`. A forge failure or
  `UnsupportedForgeOperation` is caught there and said once; the head's verdict is kept as
  `red`, so the next pass hands it back.

Queue combinations (`queue_exec`, `wave_queue.py:1004-1022`) are not touched (R15).

### Where the code goes (module budgets)

`triage_batch_cmd.py` (20 lines under its budget) gets only the two port lines;
implementations live in `binary_identity.py`, `triage_cmd.py`, `code_identity.py` and
`ci_rerun.py`. `wave_driver_execute.py` (943 of 1,000) gets only the dispatch line.
`batch_drive.py` (46 under) gets the close-out branch. No new `wave_driver_*` module.

### Docs (R16)

`docs/explainers/fr-wave-driver.md` gets a paragraph for each behaviour; every other page
whose `covers:` the change touches (`fr docs check` names them) gets its `reviewed` stamp, or
an edit where it describes the changed behaviour.

## Design shape

```text
packages/fr/src/fr/
  binary_identity.py           + installed_identity(timeout=30): python -m fr --identity + fingerprint
  triage/code_identity.py      + CodeIdentity, fingerprint, running, parse_identity, changed (pure)
  triage/errors.py             + NewerStateSchema(TriageError)
  triage/model.py              ~ _check_schema: newer int schema -> NewerStateSchema
  triage/drive_errors.py       + newer_schema(exc) chain walk; ~ classify first; DriverRefusal.original
  triage/wave_driver.py        ~ WaveDriver.start_code (None: never restart)
  triage/wave_driver_ports.py  + RestartCause; ports.installed_code, ports.release_lease_ref
  triage/wave_driver_recovery.py ~ _post_merge: restart_to = RestartCause("post_merge", what)
  triage/wave_driver_reach.py  ~ release_lease -> release_lease_ref; R8/R9 warnings
  triage/state_ref.py          + release_lease_ref (CAS onto base, our lease only, no recreate)
  triage/gitseam.py            + commit_tree_without
  commands/triage_cmd.py       + release_now
  commands/triage_drive_loop.py ~ _run_driver: start_code, R3 lines; _loop: newer-state restart|stop
  commands/triage_batch_cmd.py ~ two port lines
  ghclient.py / real_ghclient.py / real_ghrestclient.py + rerun_failed_jobs
  ci_request.py                ~ _gates -> gate_names (public)
  triage/ci_rerun.py           + RerunVerdict, rerun_verdict (pure), execute
  triage/batch_drive_types.py  ~ ActionKind "ci-rerun", Action.runs, LivePr.rerun
  triage/kanban.py             ~ phrase for ci-rerun
  triage/wave_driver_snapshot.py, wave_driver_reads.py ~ fill LivePr.rerun (memo per head+attempt)
  triage/handback_plan.py      ~ red_actions: ci-rerun | wait | red
  triage/batch_drive.py        ~ close-out failing branch: ci-rerun | wait | red
  triage/wave_driver_execute.py ~ dispatch ci-rerun -> ci_rerun.execute
docs/explainers/fr-wave-driver.md ~ R16 paragraphs (+ reviewed stamps fr docs check names)
```

```text
post_merge ran
  └─ changed(start_code, installed_code())
       ├─ None ............ go on
       └─ what ............ restart_to = RestartCause(post_merge, what) → exec python -m fr <argv>

pass ends with a failure whose chain holds NewerStateSchema
  └─ classify → DriverRefusal("state:newer-schema")
       ├─ looping, installed code differs → RestartCause(newer-state, what) → exec
       └─ else ........................... refusal, exit 2, "install an fr that reads schema N"

stop → release_lease
  └─ local lease ours? → release_lease_ref: base's lease ours? → base tree − lease.yaml → CAS once
       └─ not pushed → "remote lease left to expire"; local ≠ base → "run fr triage state push"

failing PR head, not yet handed back at head
  └─ rerun_verdict(commit_checks, gate_names)
       ├─ rerun (attempt 1, cancelled-only) → ci-rerun: rerun_failed_jobs   [attempt 1 → 2]
       ├─ wait  (attempt > 1, running) ...... warn once, no hand-back
       └─ red / forge refused ............... red hand-back, as today
```

## Verification

strategy: none
gate: developer
settle.conflicts: report — batch driver-resilience: the wave driver owns this PR's mergeability
settle.ci: report — batch driver-resilience: the wave driver owns this PR's CI

- driver-restarts-on-new-code: none — (R1-R3) CI unit tests over `code_identity` and `_post_merge` with a fake installed-code port, and the loop's restart line
- driver-newer-state-stops-or-restarts: none — (R4-R6) CI unit tests over `_check_schema`, `classify`, and the host loop with a pass whose collect raises `NewerStateSchema` (wrapped into `ForgeReadError`)
- driver-lease-release-without-state: none — (R7-R9) CI tests releasing against a local bare state repo whose `judgements.yaml` carries an unreadable schema, a base holding another holder's lease, and a moved ref
- driver-reruns-cancelled-ci-once: none — (R10-R15) CI unit tests over `rerun_verdict`, `red_actions`, the close-out branch and the executor with a fake client

Every requirement is a decision or a forge call that tests exercise with fakes; no live walk
is owed.

## Rollout

The fix reaches a running host driver only when it restarts on code that has it: an operator
running a pre-fix driver restarts it by hand once (SIGTERM, then start it again). No artifact
or judgements schema changes.

## Out of scope

- Queue combination builds whose `ci-ok` fails on cancelled jobs (R15).
- The cloud driver's self-update on a release (`drift.plan_self_update`), unchanged.
- Treating `timed_out` as cancelled: GitHub reports a job past `timeout-minutes` as
  `cancelled`, which R11 covers.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-batch-driver-resilience | `derio-net/super-fr` | `2026-11-30-batch-driver-resilience` | — |
