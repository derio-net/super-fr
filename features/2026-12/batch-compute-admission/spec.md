---
fr_schema: 4
---
# Compute admission for local tests and builds (S4-G)

A session slot (S4-C, `2026-12-batch-host-capacity`) says how many agents a host takes. It says
nothing about what each agent starts. On a host with 12 CPUs one session started 8 pytest
workers, another started 4 and a third ran more verification, while the session ledger counted
nobody. This feature adds a second count to the same service: CPUs, reserved for as long as one
command runs. A command asks for some, waits its turn, is told how many it got, and runs with that
many workers. The CPUs are free again when the kernel says that nothing of the command is left.

It is part G of #1656. It needs no router and no driver change (#2188, #2189), and it leaves
the driver's limits (#2352) and hosted CI (#2354) alone.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A host has one count of reserved CPUs for all local repos, worktrees, sessions and drivers. It is kept in `compute.json` beside `capacity.json`, in the same directory, changed only under the same verified lock and owned by the same package. The CPUs granted to commands that are not nested never add up to more than the budget, also when several callers ask for the last one at once. `capacity.json`, its version and every rule about sessions stay as they are, so an fr from before this feature keeps counting sessions on the same host. A compute file that cannot be read, is not one, or was written by a newer fr is an error that grants nothing, and is never replaced by an empty one. |
| R2 | The budget is `compute.budget` in `~/.config/fr/hosts.yaml`. Without it the budget is three quarters of the host's CPUs, rounded down, at least 1; the rest is headroom for everything fr does not manage. One command gets at most `compute.per_command`; without it that is half the budget, rounded up. Both are whole numbers of at least 1, `per_command` is at most the budget, and a wrong value is an error that grants nothing. The default budget applies when the host's file says nothing. |
| R3 | `fr hosts run [--cpus N or MIN-MAX] [--wait SECONDS] [--container] -- CMD ...` is how a command gets CPUs. It works with or without a reserved session. It asks, waits, says on stderr what it was granted and why, and then becomes the command: the same process, the same standard streams, signals and working directory, and the command's own exit status. |
| R4 | The number asked for is `--cpus`, else what the command line says, else 1. fr reads the worker count of `pytest` (`-n N`, `-n auto`, `-n logical`, `--numprocesses`), `make` and `gmake` (`-j`), `ninja` and `cargo` (`-j`, and every CPU when it is absent), also behind `uv run`, `python -m`, `env`, `nice` and `fr isolation exec --`. A count above the grant is lowered to the grant in the command line, and a count without a number (`auto`, a bare `-j`) becomes the grant. `{cpus}` in an argument becomes the grant. The command also gets the grant in `FR_COMPUTE_CPUS` and in the variables that stop pytest-xdist, cargo, uv and Go from taking every CPU, never above a lower value the caller had set. Nothing else on the command line changes. |
| R5 | A command whose count fr can lower waits until at least half of what it asked for is free, rounded up, and then gets what is free up to what it asked for. One whose count fr cannot lower, `--cpus N` on a command it does not know, gets exactly N or waits. With `--cpus MIN-MAX` the caller sets both. A request whose least number is above what a command can ever get is refused at once, naming the limit and the key that sets it; it never waits. |
| R6 | The longest waiter goes first, and no later one passes it. A waiter that only the container runtime holds back does not block one that needs no container. A waiter whose process is gone has left the queue at once. A caller waits at most `--wait` seconds, 30 minutes by default and not at all with 0, then exits 75 with the reason, having run nothing. While it waits it says on stderr why, when the reason changes and at least every minute. |
| R7 | A new command that is not nested waits while less than 15% of the host's memory is available and another reservation is held. With none held it runs. The load is shown and holds nothing back. A memory reading fr cannot take holds nothing back and is named. |
| R8 | A command started inside a granted one takes its CPUs from that grant and never from the host again: the commands running directly inside one grant never hold more than it together, at every depth. Its count is lowered to what is free there, at least 1. When the outer reservation is not in this host's file, the inner one reserves like any other but never above the CPUs the outer one was granted. |
| R9 | A reservation ends only when nothing of its command is left: no process holds the lock file it inherited, no process of the user carries its id in the environment it was started with, and no reservation nested in it remains. So a command that finished, failed, was cancelled or was killed frees its CPUs with no step of its own and without touching its session; a killed launcher whose workers live on frees nothing until they end; and a reused process id frees nothing. When fr cannot tell (the process list cannot be read, the lock file is missing), the reservation stays and says why. fr never ends a process. |
| R10 | `--container` is for a command that works in a container. It counts against the budget and also against the container runtime's own CPUs. fr stays beside such a command, because the kernel of the host does not see the processes in the container: its CPUs are freed when the command returns. When fr or its client was killed before that, the reservation stays, as unknown. A runtime fr cannot read adds no limit and is named. |
| R11 | `fr hosts capacity` also shows the CPU budget and where it comes from, what is granted and what is free, the most one command gets, every holder with its command, directory, asked and granted CPUs, age, state and parent, and every waiter in order with what holds it back. `--json` prints the same as data under `compute`, and every key it had before keeps its meaning. A wait names its cause: the CPU budget, the container runtime, memory, the outer grant, or an earlier waiter. The text says that this count is apart from the session slots, from a drive's limits and from open pull requests, and that a command started without it is not counted. |
| R12 | `fr hosts release <id>` also takes the id of a CPU reservation. It frees one fr cannot judge, with `--yes`; without it it only says what it would do. It refuses one whose processes still run, naming those it can, and one that holds reservations nested in it. fr proposes that command wherever it shows a reservation it cannot judge. |
| R13 | `fr verification walk` holds up to 2 CPUs, at least 1, while it installs and runs its scenarios, without a change to how it is called or witnessed. |
| R14 | super-fr's own suite reserves for itself: outside CI, a pytest run of this repo with workers, however it was started, reserves its count or `-n auto`'s before it starts them and starts only as many as it was granted. The tests that run and the evidence fr accepts do not change. A run in CI, one without workers and one that only collects reserve nothing. |
| R15 | The long-command rule in every brief tells the agent to start a parallel suite or a build with `fr hosts run --` and that the wait counts toward its call's limit. A repo opts its fast tier in by writing it that way in `.fr/ci.yaml`; fr rewrites no repo's command by itself. |
| R16 | The command is no way around fr's guards: the approval guard judges the command behind `fr hosts run --` as it judges the one behind `fr isolation exec --`, on every harness, and evidence that reads which program a command ran reads past it. |
| R17 | The operator pages explain the CPU budget, its keys, the command, how a repo opts in, what to do about a stuck reservation, and what is not covered: commands started without it, a command that ignores its grant, workers that both close inherited files and clear their environment, background processes a command leaves behind, and GitHub Actions. |

## Design

### Where the count lives

`fr/capacity/ledger.py` keeps its class and its rules. Its lock, strict read and atomic write
move to `store.py`, one small class over a file name and a model, which both ledgers use. The
compute file has its own name because the ledger model is closed (`extra="forbid"`): an older fr
would refuse a `capacity.json` with new keys and stop reserving sessions. The operator chose this
over a second version of `capacity.json`.

- `model.py` gains `Hold` (id, parent, command, directory, asked, least, granted, container,
  granted_at), `ComputeWaiter` (the same request with `since`) and `ComputeLedger`
  (`version: 1`). `command` is the program's name and its recognised tool, never the arguments,
  which can hold a secret.
- `compute.py` is pure: `ComputeLimits` (budget, per command, container CPUs, sources) and
  `decide_compute(ledger, request, limits, memory, now)`, sharing one walk with the queue shown by
  the command, as `admission.py` does. The pool of a request is the host's budget or its parent's
  grant, less what is held there.
- `parallel.py` is pure: `asked(argv)` reads a command's count, `fitted(argv, cpus)` lowers it, and
  `tool_env(env, cpus)` gives the variables. A program is recognised only as the command word
  behind the prefixes of R4, never anywhere in the line, so `grep pytest -n 4 file` is left alone.
- `alive.py` answers for one hold: `running` (with the processes it can name), `ended` or
  `unknown` with the reason.
- `host_compute.py` is the port `HostCompute` and its file adapter: `claim`, `settle`, `look`,
  `release`.
- `host.py` gains `host_compute_limits`, read through `load_host` like `slots:`.
  `fr.stations.model.HostFile` gains the optional `compute:` key.

### How a reservation ends

Each hold and each waiter has a file `compute/<id>.lock` in the ledger's directory, opened by
`open_lock_file`. The caller takes its `flock` under the ledger's lock before it writes itself
into the file, and makes the descriptor inheritable. `exec` keeps it, so the command holds it,
and so does every child that does not close inherited files. The kernel drops it when the last
of them is gone, whatever killed them. A process id is never stored as proof.

Python and Node close inherited files in their children, so a pytest controller that was killed
could leave workers without the lock. They still carry `FR_COMPUTE_HOLD=<id>` in the environment
they started with. When the lock is free, fr reads the user's processes once: `/proc/<pid>/environ`
on Linux, `ps -Eww -axo pid=,command=` on macOS, outside the ledger's lock. The reader itself runs
without the variable. macOS hides the environment of its own programs (`/bin`, `/usr/bin`); those
that a shell or make starts keep the lock instead. R17 names what is left.

A waiter needs only its lock: it has started nothing.

```text
claim(request)
  repeat until granted, refused or waited out:
    ledger lock:  drop waiters whose lock is free
                  note the holds whose lock is free
    no lock:      read the processes, only when a hold's lock is free
    ledger lock:  free those with no process and no nested hold; decide; write
fr hosts run      exec CMD with the lock's descriptor and FR_COMPUTE_HOLD
in-process        the walk and pytest keep the descriptor until they end
--container       run CMD as a child, then record that it returned
```

SIGPIPE is set back to its default before the `exec`, since Python ignores it and the command
would inherit that. A program that cannot be started exits 127 or 126 as in a shell.

### Nested commands

`FR_COMPUTE_HOLD` in the caller's environment names the outer hold. A nested request draws from
the outer grant, so an outer command that waits for an inner one never makes it wait for the host.
Requests in one grant queue among themselves. Memory is not asked about again.

fr's own tests run with a sandboxed ledger directory (`FR_HOST_CACHE_DIR`), in which the outer id
is unknown: R8's last sentence keeps a pytest that a test starts within the outer grant.

### fr's own runs

- `fr verification walk` claims in process around the install and the scenarios. Its command
  line stays bare, so its witness (`fr.run.observed.walks_run`) is unchanged. A wait that runs
  out is a `WalkError`.
- `tests/conftest.py` claims in a `pytest_cmdline_main` hook that runs before xdist's, only in the
  controller, when `numprocesses` is set, `CI` is not true and the run does more than collect.
  `auto_workers` still says what `-n auto` asks for, and `FR_PYTEST_WORKERS` still replaces it; both
  are now a request. A ledger that cannot be used stops the run with its reason. Under
  `fr hosts run` the claim is nested, so nothing is counted twice.
- `fr.harness.long_commands` gets one sentence, shared by every harness's rule.

A cli step of a workflow and a repo's own `fast_tier` stay as written: their author puts
`fr hosts run --` in front when the step is heavy.

### Guards and evidence

`plugins/super-fr/hooks/lib/fr-approval-command.sh`, `packages/fr-harness-core/src/approval.ts` and
`fr.run.telemetry._program` step over `fr isolation exec`. Each learns `fr hosts run [options] --`
beside it, and `tests/fixtures/approval-commands.json` holds the new cases for both matchers. The
base-clone guard already refuses `fr hosts`, so nothing changes there.

### Not in this feature

Ending or pausing a command that runs, moving CPUs between running commands, enforcing a grant
on a program that ignores it, a limit per repo or station, a router or driver that reserves, and
coordination with GitHub Actions.

## Design shape

```diff
  packages/fr/src/fr/
    capacity/
~     model.py            # Hold, ComputeWaiter, ComputeLedger beside the session shapes
+     store.py            # one JSON file under the host lock: strict read, atomic write
~     ledger.py           # FileHostCapacity, now over store.py
~     host.py             # the CPU budget and the most one command gets
+     compute.py          # pure: who gets how many CPUs now, and why the others wait
+     parallel.py         # pure: the count a command line asks for, and the line that fits
+     alive.py            # is anything of this reservation left: lock file, process list
+     host_compute.py     # HostCompute port and its file adapter
~   stations/model.py     # HostFile: compute: {budget, per_command}
+   commands/hosts_run_cmd.py       # fr hosts run
~   commands/hosts_capacity_cmd.py  # capacity and release also show and free CPUs
~   verification/walk.py            # holds CPUs for the install and the scenarios
~   harness/long_commands.py        # tells agents to use fr hosts run
~   run/telemetry.py                # reads the program behind fr hosts run
~ plugins/super-fr/hooks/lib/fr-approval-command.sh  # judges the command behind it
~ packages/fr-harness-core/src/approval.ts           # the same for OpenCode and omp
~ tests/conftest.py                 # this repo's parallel pytest reserves for itself
+ tests/scenarios/host-compute.sh   # with fixtures/host-compute.py
~ docs/host-capacity.md, docs/stations.md
```

```text
12 CPUs -> budget 9, one command at most 5

  pytest -n 8       asks 5 (8 lowered), least 3   -> granted 5   runs -n 5
  pytest -n 4       asks 4, least 2               -> granted 4   runs -n 4
  make -j4          asks 4, least 2               -> waits: 0 of 9 CPUs are free
  first one ends    5 free                        -> granted 4   runs -j4
    pytest inside it asks 8                       -> at most 4, from make's grant
```

## Verification

strategy: candidate
gate: developer
- host-compute-one-budget: candidate — R1, R2, R3, R5, R7: `tests/scenarios/host-compute.sh` runs the installed fr against a scratch ledger with a budget of 9, from two repos and two worktrees at once, with 8, 4 and more workers asked for, and samples what is granted and how many workers really run.
- host-compute-fits-command: candidate — R4, R8, R10: the same scenario runs a stand-in pytest, a real `make -j` build, a stub container command and a nested command, and counts the jobs each runs at once.
- host-compute-queue: candidate — R6: the same scenario queues several callers, frees CPUs, kills a waiter, asks for too much and lets a wait run out.
- host-compute-ends-with-its-processes: candidate — R9, R12: the same scenario ends a command well, badly and by a signal, kills a launcher whose workers live on, and releases what fr cannot judge.
- host-compute-shown: candidate — R11 and R1's second half: the same scenario reads `fr hosts capacity` with holders and waiters, with and without a reserved session, and checks that `capacity.json` is byte for byte what the session ledger wrote.
- host-compute-own-runs: none — R13, R14: CI runs the walk's own tests and a real parallel pytest of a small tree with this repo's conftest hook, against a scratch ledger; the walk that covers the other rows is itself one such run.
- host-compute-guards: none — R16: both matchers and the program reader are held to the same cases by tests in CI.

R15 and R17 have no row: a test holds the sentence in every harness's rule, and `fr docs check` with
the docs-accuracy review holds the pages.

## Test Plan

Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
