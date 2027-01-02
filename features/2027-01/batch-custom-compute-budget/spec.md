---
fr_schema: 4
---
# Custom parallel work and sustained CPU overuse (S4-H)

S4-G (`2026-12-batch-compute-admission`) gives a local command its share of the host's CPUs. It
reads the worker count of four tools. Any other program is granted 1 CPU without a word, also when
it is a browser sweep that starts six workers. After the grant fr becomes the command, so nothing
of fr is left to see that.

This feature closes both gaps in the same service. A program fr does not know is told how to
declare its workers, and the briefs tell agents to do it before they start one. A small helper
beside each granted command measures the CPU time of what the command started, and says so once
when it stays above the grant. fr still only asks and warns: it ends no command, changes no grant,
frees no reservation and sets no limit in the kernel.

It is part H of #1656 (issue #2395). There is no second scheduler, and the rules of S4-G about who
gets CPUs, in which order, and when they are free again stay as they are.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A command whose program fr does not know, started with `fr hosts run` without `--cpus`, runs on 1 CPU as before, and waits for it like any other. fr then prints one line on stderr: 1 CPU is reserved, and parallel work is declared with `--cpus MIN-MAX` and `{cpus}` where the command takes its worker count. fr does not read any number on such a line as a worker count, asks no question and refuses nothing. With `--cpus`, or for a tool fr knows, the line is not printed. |
| R2 | When `--cpus MIN-MAX` gives a program fr does not know less than MAX and no argument holds `{cpus}`, fr prints one line: nothing on the command line follows the grant, so the command must take its worker count from `FR_COMPUTE_CPUS` or from `{cpus}`. It runs all the same. |
| R3 | The rule that fr puts in every brief about long commands also covers custom parallel work: a browser sweep, a script with its own worker pool or a custom build or test tool is started as `fr hosts run --cpus MIN-MAX -- <command with '{cpus}'>`, and one whose count is fixed as `--cpus N`, which waits or is refused. A serial script needs neither. |
| R4 | A repo's `fast_tier` may hold `{cpus}` behind a `fr hosts run` that has `--cpus`; fr leaves it in the brief as it is, and `fr hosts run` fills it in. Anywhere else in `fast_tier`, and for every placeholder other than `{base}`, fr refuses as before. |
| R5 | One helper process of fr measures each command that `fr hosts run` started without `--container`, unless a reservation around it is being measured already. The helper reads the process list every 10 seconds, or less often, so that it never spends more than one twentieth of its time on readings. It reads once more as soon as the command's own process ended, and then, while nothing of the command is left, as soon as that share allows, so that it does not outlive the command by long. It never opens the reservation's lock file and carries no reservation's id in its environment or its arguments, so it neither keeps a reservation alive nor makes one look alive. When it does not start, fr says so in one line with the reason. When it does not start or cannot read, the command runs all the same. |
| R6 | What belongs to the command is the process it runs in, every process that carries the reservation's id in its environment, and every process below one of these, whoever it runs as and whether or not its environment can be read, browser processes included. A process that belongs stays so when its parent ends. The ids a process carries are read each time and come first: one that carries only other reservations does not belong, nor does what is below it, also when it belonged before. Each process counts once, so a reservation nested in a measured one is measured there. Processes outside the tree, the load of the host and the number of processes are never evidence. |
| R7 | The measure is CPU time used between two readings, divided by the time between them, and never a count of processes. The first reading, taken as the command starts, is only the base line. A process is the same one only when its id and its start time are the same. One that is new in the tree counts with all its CPU time only when it started after the last reading, which means that the last reading did not list it; otherwise that reading is its base line. On Linux the time of children that ended and were collected counts too, without what was counted of them before; macOS does not tell it. |
| R8 | Use is over the grant when, over the last 60 seconds, the average is above the limit and at least three quarters of that time was above it too. The limit is the grant plus a quarter of it, and at least half a CPU above it. Use that is over ends when it was at or under the limit for 60 seconds without a break. So a short peak is no overuse, and neither are many idle processes. |
| R9 | fr says `unknown`, with the reason, and never that use is within the grant, when it cannot measure: a reading failed, the time between two is longer than six times the usual one, the helper is gone, failed (fr then says why) or recorded no reading for that long, the command was started with `--container`, a client of a container runtime (`docker`, `podman`, `nerdctl`) runs in it, a reservation with `--container` is nested in it, or nothing measures it. Use that is over although a container takes part is still over; the time between two readings counts as unseen when either one saw the client, and the state is `unknown` while any of the 60 seconds are unseen. After a failed reading or a long gap the 60 seconds start again, and the state stays `unknown` until they are full. A command younger than 60 seconds is `measuring`, unless one of these reasons holds. |
| R10 | The first time use is over, the helper writes one line to the command's stderr: the reservation's id, the program and its recognised tool, the CPUs granted, the CPUs used, for how long, and what to do. When that use ends it writes one more line that says so. A later overuse of the same command gets a line only once 10 minutes have passed since the last warning and while the last 60 seconds still show it, and its end gets one only when it had one. `unknown` writes nothing and ends nothing: use that was over before it and after it is one overuse. No line holds an argument, a directory or a variable of the command. |
| R11 | The helper writes only while the command's own process runs, and only when that can neither block the helper for more than a second nor change how the command's own writes behave; a line it cannot write is dropped. Once that process has ended, the helper lets go of stderr at once, so a caller that reads the output to its end does not wait for it. It goes on measuring without a voice while other processes of the reservation live, and ends when the reservation is gone when two readings in a row show none of them, or when three in a row failed after the command's own process ended. No helper outlives both. |
| R12 | `fr hosts capacity` shows for each holder what it uses: the CPUs used against the CPUs granted, over which time, and when it is over, since when and what to do. A holder that is measured in an outer one names that one; one that nothing measures is `unknown`. `--json` has the same under `use` in each hold, and every key it had keeps its meaning. |
| R13 | The measures of a reservation are in a file of their own beside its lock file, private to the user, which only its helper writes. `compute.json` and its version do not change, so an older fr on the host keeps counting CPUs. A file fr cannot read, or one a newer fr wrote, is `unknown`. The file goes when its reservation does. |
| R14 | The operator page explains how to declare custom parallel work, with a range and with a fixed number, for commands that run side by side and for one inside another; what the warning means, its limit and its times; and what to do. It names what fr cannot see: a command started without `fr hosts run`, which is neither counted nor measured; work in a container; programs that reserve for themselves (`fr verification walk` and this repo's own pytest), which are not measured themselves while a command that reserves inside them is; and processes that start and end between two readings, whose use is lost on macOS, and on Linux only when nobody in the command collects them. It says that the measure is a lowest value and that fr only warns. |

## Design

### Before the command starts

`fr.capacity.parallel.asked` already tells a tool it knows from any other program. `hosts_run_cmd`
adds one pure function in the same module, `undeclared(argv, said, cpus, granted)`, which gives the
line of R1, the line of R2 or none, and prints it after the line of the grant. A line whose command
word is behind another `fr hosts run` gets none: the inner one speaks for its own command.

```text
$ fr hosts run -- node sweep.cjs pages 6
fr hosts run: cpu-b0e1536c65ea6480: asked 1, least 1: granted 1 of 9 CPUs
fr hosts run: 1 CPU is reserved for node. If it works in parallel, stop it and declare that: `fr hosts run --cpus MIN-MAX -- …`, with `{cpus}` where it takes its worker count
$ fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'
fr hosts run: cpu-4c03aeff88bf5c9d: asked 6, least 1: granted 5 of 9 CPUs; lowered: {cpus} -> 5
```

`RESERVE` in `fr.harness.long_commands` gains two sentences for R3; every harness's rule holds it.
`declared_fast_tier` (`fr.run.ci_evidence`) accepts `{cpus}` when a `fr hosts run` with `--cpus`
stands before it, and `fr.run.brief` keeps it when it fills in `{base}`. `{cpus}` in a workflow's
cli step or in a scenario's script reaches `fr hosts run` already.

### The helper

`fr hosts run` starts it after the grant and just before it becomes the command, when the command
has no `--container` and no reservation in its chain has a live helper. It is a fresh
`sys.executable -P -m fr.capacity.watch`, because a fork of a process that goes on as another
program would leave fr's memory and descriptors in it. Its arguments are the ledger's
directory, the pid, the grant, the command's name and the window. The reservation's id comes through
its input, as every user of the host can read arguments. Its environment has no `FR_COMPUTE_*`; its
output and stderr are `/dev/null`; it closes every other descriptor but the
command's stderr and the pipe below; and it runs in a session of its own, so a signal to the command's group does not
end it.

The start is a handshake. The helper first forks and the parent ends, and fr collects that parent,
so the command never has a child it did not start. The helper then registers for the end of the pid,
with `pidfd_open` on Linux (by its system call where Python was built without it, as uv's is) and
`kqueue` on macOS, where both see a process that ended but was not collected yet. Only then does it write one byte to the pipe. fr is still that pid while it waits for
the byte, so the helper can never watch a stranger. fr waits at most 5 seconds and then goes on
without one. A helper that cannot register writes the reason to the pipe instead and ends; one that
finds the pipe closed ends at once. fr then prints `its CPU use is not measured: <reason>`, and the
use is `unknown`. This takes a command about 0.2 s, once.

The helper's own stderr is `/dev/null`, so no error of its own reaches the command. The command's
stderr is a second descriptor, which nothing the helper starts inherits. A thread does nothing but
wait for the end of the pid, and points that descriptor at `/dev/null` at once, also during a
reading. An `exec` that fails ends
the pid too, and its grant is freed as before.

```text
fr hosts run                         helper
  claim: granted 1
  start the helper ----------------> fork, the parent ends; register for the end of <pid>
  <------------ ready --------------
  exec node sweep.cjs                 base line: pid, parent, start, CPU time, ids
  |                                   every 10 s: who belongs, CPU time since the last reading
  |<--- one line on stderr ---------  over for 60 s
  |                                   write compute/<id>.use.json
  ends ---------------------------->  let go of stderr; end when nothing of the hold is left
```

stderr is shared with the command, so the helper never changes its flags: `O_NONBLOCK` there would
make the command's own writes fail. It writes a line of at most 512 bytes in one write, after `poll`
said that there is room, and a timer interrupts a write that blocks all the same, a second after the poll began at the
latest.

It reads `compute.json` without the ledger's lock, as every write replaces the file whole, and
never tests the reservation's lock, since even a test holds it for a moment. So it also ends when a
lock file is missing. When `compute.json` cannot be read the use is `unknown`, and the helper ends
when its tree is gone. It frees nothing: that stays with S4-G's rules.

One helper costs about 25 MB of memory and 3% of one CPU at 1000 processes, where a reading takes
about 0.3 s (measured on macOS 27). A host has at most as many helpers as
commands that hold its budget: 9 on 12 CPUs, and 2 with two suites side by side.

### What is read, and who belongs

`capacity/cpu_time.py` reads one list of all processes: on Linux `stat` and `environ` in
`/proc/<pid>`, on macOS one `ps -Eww -axo pid=,ppid=,uid=,lstart=,time=,command=` in the C locale and
UTC, with the same bounded runner as S4-G. Every entry has the pid, the parent's pid, the start
time, the CPU time, the program's name and the chain of ids, if it can be read. It takes processes
of every user, as a sandboxed browser process on Linux has its files in `/proc` owned by root. macOS
hides the environment of its own programs (`/bin`, `/usr/bin`). Both belong by their parent. An id on the line of
another user's process is not believed. On
Linux an entry also has the time of its collected children. macOS has no such number: `ps -S` gave
the same time without them (measured on macOS 27).

`capacity/use.py` is pure. `Tree` keeps who belongs from one reading to the next (R6, R7) and gives
the CPU time used between them. From the growth of a process's collected time it takes off what
was last seen of every process below it that is gone, at any depth, whether it belonged or not. No
clock decides what is new, so a change of the host's time breaks nothing. `Usage` holds the readings of
the last 60 seconds and gives the state and the lines of R8 to R10. Both take the time as an
argument and never read a clock.

`FR_COMPUTE_OVERUSE_SECONDS` shortens the 60 seconds, for tests and the scenario only: a whole
number from 6 to 60, any other is ignored. `fr hosts run` reads it and gives it to the helper.
Readings are a sixth of it apart unless the rule of one twentieth makes them rarer, and the other
times follow the interval that was used. It cannot make them longer, so it cannot silence a warning.

### What is shown

`capacity/use_file.py` holds the model of `compute/<id>.use.json` (closed-world, `version: 1`), its
atomic write and its strict read. It records the interval of the readings, so that another process
knows when it is too old. The helper holds a lock of its own, `compute/<id>.use.lock`, while it
lives, so one that was killed reads as `unknown` at once; it opens it as S4-G opens its lock files.
The name ends in `.lock`, and an older fr removes such a file only when nobody holds it. The states are `measuring`, `within`, `over` and `unknown`.
`host_compute` adds the use of each hold to `ComputeSnapshot`, and its sweep removes the use
files of a hold that is gone, as it does with its lock file, and leaves those of a live one. `hosts_compute_cmd` prints one line more per holder:

```text
  cpu-b0e1536c65ea6480  node  /home/me/app  asked 1, granted 1  4m  running: a process holds its lock
      over its grant: uses 4.2 CPUs of 1 granted, for 3m; start it again with `--cpus 1-5` and `{cpus}` where it takes its worker count, or make it run fewer workers
  cpu-4c03aeff88bf5c9d  pytest  /home/me/web  asked 5, granted 5  2m  running: a process holds its lock
      uses at least 4.6 CPUs of 5 granted (last 60s)
```

The remedy is one text for the warning and the command. Its range ends at the most one command gets.

### Not in this feature

Ending, pausing or slowing a command, a limit in the kernel, a grant that grows, a guess about
commands that reserved nothing, a message to the wave orchestrator, a limit in a repo's
configuration, and measuring inside a container.

## Design shape

```diff
  packages/fr/src/fr/
    capacity/
~     parallel.py         # also the line for a program whose workers fr does not know
+     cpu_time.py         # one reading: pid, parent, start, CPU time, reservation ids
+     use.py              # pure: who belongs, CPUs used, over / within / unknown
+     use_file.py         # compute/<id>.use.json: strict read, atomic write
+     watch.py            # the helper: starts, reads, warns once, ends with the hold
~     host_compute.py     # the use of each hold in the snapshot; sweeps use files
~   commands/hosts_run_cmd.py       # prints the line, starts the helper, then execs
~   commands/hosts_compute_cmd.py   # shows the use of each holder, text and --json
~   harness/long_commands.py        # the briefs' rule covers custom parallel work
~   run/ci_evidence.py              # {cpus} allowed behind fr hosts run --cpus
~   run/brief.py                    # and left as it is in the brief
~ docs/host-capacity.md             # the operator page
+ tests/scenarios/host-overuse.sh   # with fixtures/host-overuse.py
~ tests/integration/test_scenarios.py  # runs the scenario in CI
~ tests/conftest.py                 # drops FR_COMPUTE_OVERUSE_SECONDS for every test
```

```text
budget 9, one command at most 5

  sweep A  --cpus 1-6 … '{cpus}'   asks 5 (6 cut)   -> granted 5   starts 5 workers
  sweep B  --cpus 1-6 … '{cpus}'   asks 5, least 1  -> granted 4   starts 4 workers
  sweep C  --cpus 4  … 4           fixed            -> waits for 4 free
  sweep D  … pages 6               undeclared       -> granted 1 when one is free, told how to
                                                       declare; over after 60 s above 1.5 CPUs
```

## Verification

strategy: candidate
gate: developer
- custom-work-declared: candidate — R1, R2: `tests/scenarios/host-overuse.sh` runs the installed fr against a scratch ledger with a budget of 9. Two sweeps of a stand-in script start side by side with `--cpus 1-6` and `{cpus}`, and the scenario counts the workers each really starts. It also runs a fixed one that waits, a fixed one that is refused, an undeclared one, a serial one, one inside another, and one without `fr hosts run`, which the count does not show.
- custom-work-briefed: none — R3, R4: tests in CI hold the text in every harness's rule and the `fast_tier` a brief carries.
- overuse-measured: candidate — R5, R6, R7, R8: the same scenario, with the time shortened to 6 seconds, runs a job granted 1 CPU whose grandchildren keep 3 processes busy, one job at a time so that they get the CPUs of a small runner. It checks the warning, compares the use shown with the CPU time the workers report themselves, lets them go idle and sees it clear. Then it runs a job with many idle children while a process that reserved nothing is busy; it is not flagged. It checks that no helper is left at the end. The limits, a short peak, reused ids, lost parents, a process seen late, another reservation in the tree, collected children and the rule of one twentieth are proven by tests with made-up readings and a made-up clock.
- overuse-unknown: candidate — R9, R13: the same scenario kills a helper and reads `unknown` at once, and shows a `--container` reservation and a command that runs a stub `docker`. Tests with made-up readings prove a failed reading, a long gap, a broken file, a newer one, and that `compute.json` keeps its shape.
- overuse-warned: candidate — R10, R11: the same scenario counts the lines on the command's stderr and checks that a secret argument and a directory are in none of them. It reads a piped command to its end while a process it left behind, with its own input and output closed, still runs. Tests prove a full pipe, a closed one and a helper that is not ready in time.
- overuse-shown: candidate — R12: the same scenario reads `fr hosts capacity`, as text and as `--json`, for a holder that is over, one that is not, one nested in a measured one, and one nested in a program that reserved for itself.

R14 has no row: `fr docs check` and the docs-accuracy review hold the page.

## Test Plan

Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-batch-custom-compute-budget--custom-compute-budget | `derio-net/super-fr` | `2027-01-batch-custom-compute-budget--custom-compute-budget` | — |
