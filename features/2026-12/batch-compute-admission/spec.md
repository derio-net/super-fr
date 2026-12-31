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
| R2 | The budget is `budget` in `~/.config/fr/compute.yaml` (`$XDG_CONFIG_HOME` honoured as for `hosts.yaml`). Without the file or the key it is three quarters of the host's CPUs, rounded down, at least 1; the rest is headroom for everything fr does not manage. One command gets at most `per_command`; without it that is half the budget, rounded up. Both are whole numbers of at least 1, `per_command` is at most the budget, and a wrong value is an error that grants nothing. The file is its own because an fr from before this feature refuses a `hosts.yaml` with a key it does not know, and would then lose `slots:` too. |
| R3 | `fr hosts run [--cpus N or MIN-MAX] [--wait SECONDS] [--container] -- CMD ...` is how a command gets CPUs. It works with or without a reserved session. It asks, waits, says on stderr what it was granted and why, and then becomes the command: the same process, the same standard streams, signals and working directory, and the command's own exit status. Only with `--container` does fr stay as the parent (R10). |
| R4 | The number asked for is `--cpus`, else what the command line says, else 1. fr reads the worker count of `pytest` (`-n N`, `-n auto`, `-n logical`, `--numprocesses`), `make` and `gmake` (`-j`, also from `MAKEFLAGS`), `ninja` and `cargo` (`-j`, and every CPU when it is absent), also behind `uv run`, `python -m`, `env`, `nice` and `fr isolation exec --`. A count above the grant is lowered to the grant, one without a number (`auto`, a bare `-j`) becomes the grant, and `ninja` without a count gets `-j` with the grant. `{cpus}` in an argument becomes the grant. The command also gets the grant in `FR_COMPUTE_CPUS` and in the variables that stop pytest-xdist, cargo, uv and Go from taking every CPU, never above a lower value the caller had set. Nothing else on the command line changes. |
| R5 | A command whose count fr can lower waits until at least half of what it asked for is free, rounded up, and then gets what is free up to what it asked for. One whose count fr cannot lower, `--cpus N` on a command it does not know, gets exactly N or waits. With `--cpus MIN-MAX` the caller sets both. MAX and a count fr can lower are first cut to the most one command gets; a MIN the caller set is kept. A request whose least number is above what a command can ever get is refused at once, naming the limit and the key that sets it; it never waits. |
| R6 | The longest waiter goes first, and no later one passes it. A waiter that only the container runtime holds back does not block one that needs no container. A waiter whose process is gone blocks nobody from that moment, but its place is remembered for 10 minutes: the same command asked for again from the same directory takes it back, so a caller whose tool call was cut off does not start over at the end. A caller waits at most `--wait` seconds (else `FR_COMPUTE_WAIT`, else 30 minutes; 0 is not at all), then exits 75 with the reason, having run nothing. While it waits it says on stderr why, when the reason changes and at least every minute. |
| R7 | A new command that is not nested waits while less than 15% of the host's memory is available and another reservation is held. With none held it runs. The load is shown and holds nothing back. A memory reading fr cannot take holds nothing back and is named. |
| R8 | A command started inside a granted one takes its CPUs from that grant and never from the host again: the commands running directly inside one grant never hold more than it together, at every depth. When nothing is free there it waits, in that grant's own queue. The outer command's own workers count: where fr knows that the outer command runs J of them, one inner command gets at most the grant less J, plus the 1 of the worker it runs in. Inside a grant a count fr can lower needs only 1 free, a count it cannot lower is given whole or waits, and one above what the grant can ever give is refused at once. When no outer reservation is in this host's file, the inner one reserves like any other but never above the CPUs the outer one was granted. |
| R9 | A reservation ends only when nothing of its command is left: no process holds the lock file it inherited, no process of the user is seen to carry its id in the environment it was started with, twice in a row, and no reservation nested in it remains. So a command that finished, failed, was cancelled or was killed frees its CPUs with no step of its own and without touching its session; a killed launcher whose workers live on frees nothing until they end; and a reused process id frees nothing, as none is ever compared. When fr cannot tell (the process list cannot be read, the lock file is missing), the reservation stays and says why. A single process that hides its environment does not make the others unknown (R17). fr never ends a process. |
| R10 | `--container` is for a command that works in a container. It counts against the budget and also against the container runtime's own CPUs, inside another command too unless that one is itself such a command. fr stays as the parent of such a command, because its processes in the container carry neither the lock nor the id: SIGINT, SIGTERM and SIGHUP are passed on to it, fr exits with its status, 128 plus the number for a signal, and its CPUs are freed when it returns. When fr was killed before that, the reservation stays, as unknown. A runtime fr cannot read adds no limit and is named. |
| R11 | `fr hosts capacity` also shows the CPU budget and where it comes from, what is granted and what is free, the most one command gets, every holder with its id, command, directory, asked and granted CPUs, age, state, parent and the processes of it that fr can name, and every waiter in order with what holds it back. `--json` prints the same as data under `compute`, and every key it had before keeps its meaning. A wait names its cause: the CPU budget, the container runtime, memory, the outer grant, or an earlier waiter. The text says that this count is apart from the session slots, from a drive's limits and from open pull requests, and that a command started without it is not counted. |
| R12 | `fr hosts release <id>` also takes the id of a CPU reservation. Such an id starts with `cpu-` and holds no `/`, which every work item id does, so the two never meet. It frees a reservation fr cannot judge, with `--yes`; without it it only says what it would do. It refuses one whose processes still run, naming those it can and how to find the others, and one that holds reservations nested in it, naming the ones to release first. fr proposes that command wherever it shows a reservation it cannot judge. |
| R13 | `fr verification walk` holds up to 2 CPUs, at least 1, while it installs and runs its scenarios, without a change to how it is called or witnessed. It waits as R6 says, with the same limit and the same lines on stderr. |
| R14 | super-fr's own suite reserves for itself: outside CI, a pytest run of this repo with `-n`, however it was started, reserves its count or `-n auto`'s before it starts workers and starts only as many as it was granted. An omp shell on the operator's host sets `CI` too, and that alone is not CI. It waits as R6 says and then exits 75. The tests that run and the evidence fr accepts do not change. A run in CI, one without `-n` (`--tx` alone included) and one that only collects or prints reserve nothing. |
| R15 | The long-command rule in every brief tells the agent to start a parallel suite or a build with `fr hosts run --`, in the detached or background form when its harness limits a call, since the wait counts toward that limit, and to leave `fr verification walk` bare. A repo opts its fast tier in by writing it that way in `.fr/ci.yaml`; fr rewrites no repo's command by itself. |
| R16 | The command is no way around fr's guards: the approval guard judges the command behind `fr hosts run --` as it judges the one behind `fr isolation exec --`, on every harness, and evidence that reads which program a command ran reads past it. |
| R17 | The operator pages explain the CPU budget, its file, the command, how a repo opts in and what to do about a stuck reservation. They name what is not covered: commands started without it; a command that ignores its grant; a worker that closed the files it inherited and whose environment fr cannot read, because it cleared it, because macOS hides that of its own programs (`/bin`, `/usr/bin`), or because Linux hides that of a protected process; containers that a command starts and leaves running (`docker run -d`); and GitHub Actions. They also say that a background process a command leaves behind (a build daemon) keeps the reservation until it ends, and how to find it. |

## Design

### Where the count lives

`fr/capacity/ledger.py` keeps its class and its rules. Its lock, strict read and atomic write
move to `store.py`, one small class over a file name and a model, which both ledgers use. The
compute file has its own name because the ledger model is closed (`extra="forbid"`): an older fr
would refuse a `capacity.json` with new keys and stop reserving sessions. The operator chose this
over a second version of `capacity.json`. `compute.yaml` is apart from `hosts.yaml` for the same
reason.

- `model.py` gains `Hold` (id, parent, command, directory, asked, least, granted, jobs, container,
  granted_at), `ComputeWaiter` (the same request with `since`), `LeftWaiter` (a remembered place)
  and `ComputeLedger` (`version: 1`). `command` is the program's name and its recognised tool,
  never the arguments, which can hold a secret; a remembered place is matched by a hash of
  directory and command line. `jobs` is the outer command's own count of R8, 1 when fr knows none.
- `compute.py` is pure: `ComputeLimits` (budget, per command, container CPUs, sources) and
  `decide_compute(ledger, request, limits, memory, now)`, sharing one walk with the queue shown by
  the command, as `admission.py` does. The pool of a request is the host's budget or its parent's
  grant, less what is held there.
- `parallel.py` is pure: `asked(argv, env, cpus)` reads a command's count, `fit(argv, env, cpus)`
  gives the line and the environment that fit a grant, and `tool_env(env, cpus)` the variables. The
  options of the prefixes are in `fr/command_prefix.py`, which `fr.run.telemetry` reads too. A `MAKEFLAGS` that carries a make jobserver is left
  alone. A program is recognised only as the command word behind the prefixes of R4, never anywhere
  in the line, so `grep pytest -n 4 file` is left alone.
- `alive.py` answers for one hold: `running` (with the processes it can name), `ended` or
  `unknown` with the reason.
- `host_compute.py` is the port `HostCompute` and its file adapter: `claim`, `settle`, `look`,
  `release`.
- `compute_config.py` reads `compute.yaml` (closed-world, strict YAML, `schema_version: 1`) and gives
  the two limits with their sources, through the strict reader of versioned host files that
  `fr.stations.model` has. What `hosts.yaml` may hold does not change.

### How a reservation ends

Each hold and each waiter has a file `compute/<id>.lock` in the ledger's directory. The caller
creates it with `open_lock_file`, takes its `flock` under the ledger's lock before it writes itself
into the file, and makes the descriptor inheritable. A checker opens it without creating it, by the
same rules (this user's own regular file, no link): a missing file is unknown, never free. `exec`
keeps the descriptor, so the command holds it, and so does every child that does not close inherited
files. The kernel drops the lock when the last of them is gone, whatever killed them. A process id is
never stored as proof.

Python and Node close inherited files in their children, so a pytest controller that was killed
could leave workers without the lock. They still carry `FR_COMPUTE_HOLD` in the environment they
started with. It holds the chain of ids, outermost first, so a worker of an inner reservation also
speaks for the outer ones, also when the two are in different files. When the lock is free, fr reads
the user's processes: `/proc/<pid>/environ` on Linux, `ps -Eww -axo pid=,command=` on macOS, outside
the ledger's lock. One reading is no snapshot, so a hold is freed only when two in a row show no
process with its id. The reader itself runs without the variable. A process whose environment cannot
be read is passed over: `ssh-agent` on Linux or any `/bin` program on macOS would otherwise keep
every reservation for ever. Those that a shell or make starts keep the lock instead, and R17 names
what is left.

A waiter needs only its lock: it has started nothing.

```text
claim(request)
  repeat until granted, refused or waited out:
    ledger lock:  drop waiters whose lock is free; decide; write
                  but when a hold's lock is not held, before deciding:
    no lock:      read the processes, twice
    ledger lock:  free those holds with no process and no nested hold; decide; write
fr hosts run      exec CMD with the lock's descriptor and the variables
in-process        the walk and pytest keep the descriptor until they end
--container       run CMD as a child, then record that it returned
```

A hold that may have ended is judged before anything is decided, so that a command is not given
less because of one that is over. Only a hold whose lock was free before the processes were read can
end on that reading.

Every claim gives its variables (`FR_COMPUTE_HOLD`, `FR_COMPUTE_CPUS` and R4's) to what it starts:
`fr hosts run` in the `exec`, the walk in the environment it builds for each step, pytest in its own
environment before xdist starts a worker.

A waiter asks again after 3 seconds, and less often the longer it waits, up to every 10, each time
with a random part. A round takes the ledger's lock once, and again only when a hold may have ended.
A waiter that finds the lock busy, or cannot confirm it, says so and tries again in its next round
instead of failing, so waiting commands leave the lock to a session that reserves. A wait names each
reservation in its way that fr cannot judge, why, and the command that releases it.

Python ignores SIGPIPE and SIGXFSZ, and the command would inherit that: both are set back to their
defaults before the `exec`, as `subprocess` does for its children. A program that cannot be started
exits 127 or 126 as in a shell.

### Nested commands

The last id of `FR_COMPUTE_HOLD` that is in this host's file is the outer hold. A nested request
draws from the outer grant, so an outer command that waits for an inner one never makes it wait for
the host. Requests in one grant queue among themselves. Memory is not asked about again.

A pytest that fr started with 5 workers and whose conftest then claims is one command, not two. Its
claim says so (`own`): the first live one inside a hold whose recognised tool is pytest takes that
hold's workers as its own and may have the whole grant. A pytest that one of its tests starts is
nested in that claim, whose 5 workers are counted, so it gets 1.

A test or scenario that builds its own ledger (`FR_HOST_CACHE_DIR`) first removes `FR_COMPUTE_HOLD`,
`FR_COMPUTE_CPUS` and R4's variables: an autouse fixture in `tests/conftest.py`, and `unset` at the
top of the scenario. Otherwise the suite's or the walk's own grant would cap what it asks for. Tests
of that cap set the variables themselves.

### fr's own runs

- `fr verification walk` claims in process around the install and the scenarios. Its command
  line stays bare, so its witness (`fr.run.observed.walks_run`) is unchanged. A wait that runs
  out is a `WalkError`. What the walk read before the wait (strategy, rows, a clean checkout, the
  code tree) it reads again after it, and a difference ends it with nothing run: its log must never
  vouch for other code than it ran.
- `tests/conftest.py` claims in a `pytest_cmdline_main` hook. xdist's own is `tryfirst` and turns
  `numprocesses` into its worker list, so this one is `tryfirst` too, which pluggy calls earlier
  because a conftest registers later, and it returns None, as the first other value would end the
  run. It claims only in the controller, when `numprocesses` is set, the run is not a CI job's
  (`fr.ci_env.on_ci_runner`: in an omp shell only a provider's own variable says so) and does more
  than collect or print. It resolves `auto` as xdist does: none under `--pdb`, at most
  `--maxprocesses`, and `auto_workers` with `FR_PYTEST_WORKERS` still says how many are asked for.
  It then sets `numprocesses` to the grant, and xdist does the rest. `tests/` is in `testpaths`, so
  a run of this suite loads it in time. A ledger that cannot be used stops the run with its reason.
- `fr.harness.long_commands` gets one text, shared by every harness's rule.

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
+     compute_config.py   # compute.yaml: the CPU budget and the most one command gets
+     compute.py          # pure: who gets how many CPUs now, and why the others wait
+     parallel.py         # pure: the count a command line asks for, and the line that fits
+     alive.py            # is anything of this reservation left: lock file, process list
+     host_compute.py     # HostCompute port and its file adapter
+   commands/hosts_run_cmd.py       # fr hosts run
~   commands/hosts_cmd.py           # registers it in the group
~   commands/hosts_capacity_cmd.py  # capacity and release also show and free CPUs
~   verification/walk.py            # holds CPUs for the install and the scenarios
~   harness/long_commands.py        # tells agents to use fr hosts run
~   run/telemetry.py                # reads the program behind fr hosts run
~ plugins/super-fr/hooks/lib/fr-approval-command.sh  # judges the command behind it
~ packages/fr-harness-core/src/approval.ts           # the same for OpenCode and omp
~ tests/fixtures/approval-commands.json              # the cases both matchers share
~ tests/conftest.py                 # this repo's parallel pytest reserves for itself
+ tests/scenarios/host-compute.sh   # with fixtures/host-compute.py
~ docs/host-capacity.md             # the operator page
```

```text
12 CPUs -> budget 9, one command at most 5

  pytest -n 8       asks 5 (8 lowered), least 3   -> granted 5   runs -n 5
  pytest -n 4       asks 4, least 2               -> granted 4   runs -n 4
  make -j4          asks 4, least 2               -> waits: 0 of 9 CPUs are free
  first one ends    5 free                        -> granted 4   runs -j4
    pytest inside it asks 8                       -> granted 1: make's own 4 jobs fill the grant
```

## Verification

strategy: candidate
gate: developer
- host-compute-one-budget: candidate — R1, R2, R3, R5, R7: `tests/scenarios/host-compute.sh` runs the installed fr against a scratch ledger with a budget of 9, from two repos and two worktrees at once, with 8, 4 and more workers asked for, races several callers for the last CPU, and samples what is granted and how many workers really run. R7 needs little memory: on macOS the scenario puts a stub `sysctl` on the PATH, and unit tests with an injected reading prove it everywhere.
- host-compute-fits-command: candidate — R4, R8, R10: the same scenario runs a stand-in pytest with `-n 8` and `-n auto`, a real `make -j` build, a stub container command that is ended by a signal, and nested commands, and counts the jobs each runs at once.
- host-compute-queue: candidate — R6: the same scenario queues several callers, frees CPUs, kills a waiter and asks again in its place, asks for too much and lets a wait run out.
- host-compute-ends-with-its-processes: candidate — R9, R12: the same scenario ends a command well, badly and by a signal, kills a launcher whose workers live on, one of them with its inherited files closed, reads the count again with a new fr as after a restart, deletes the lock file of a live hold, and releases what fr cannot judge. The scenario runs on Linux in CI and on macOS in the walk, so both readers of the process list meet real processes.
- host-compute-shown: candidate — R11 and R1's second half: the same scenario reads `fr hosts capacity` with holders and waiters, with and without a reserved session, and checks that `capacity.json` is byte for byte what the session ledger wrote.
- host-compute-own-runs: none — R13, R14: a test in CI runs a real parallel pytest of a small tree with this repo's conftest hook, `CI` removed from its environment and a scratch ledger, and a second one with `CI=true` that must reserve nothing; the walk's own tests prove its claim.
- host-compute-guards: none — R16: both matchers and the program reader are held to the same cases by tests in CI.

R15 and R17 have no row: a test holds the text in every harness's rule, and `fr docs check` with
the docs-accuracy review holds the pages.

## Test Plan

Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-compute-admission--batch-compute-admission | `derio-net/super-fr` | `2026-12-batch-compute-admission--batch-compute-admission` | — |
