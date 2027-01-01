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
| R1 | A command whose program fr does not know, started with `fr hosts run` without `--cpus`, still runs at once on 1 CPU. fr then prints one line on stderr: 1 CPU is reserved, and parallel work is declared with `--cpus MIN-MAX` and `{cpus}` where the command takes its worker count. fr does not read any number on such a line as a worker count, asks no question and refuses nothing. With `--cpus`, or for a tool fr knows, the line is not printed. |
| R2 | When `--cpus MIN-MAX` gives a program fr does not know less than MAX and no argument holds `{cpus}`, fr prints one line: nothing on the command line follows the grant, so the command must take its worker count from `FR_COMPUTE_CPUS` or from `{cpus}`. It runs all the same. |
| R3 | The rule that fr puts in every brief about long commands also covers custom parallel work: a browser sweep, a script with its own worker pool or a custom build or test tool is started as `fr hosts run --cpus MIN-MAX -- <command with '{cpus}'>`, and one whose count is fixed as `--cpus N`, which waits or is refused. A serial script needs neither. |
| R4 | A repo's `fast_tier` may hold `{cpus}` behind a `fr hosts run` that has `--cpus`; fr leaves it in the brief as it is, and `fr hosts run` fills it in. Anywhere else in `fast_tier`, and for every placeholder other than `{base}`, fr refuses as before. |
| R5 | While a command that `fr hosts run` started holds CPUs of the host's own budget, one helper process of fr measures it. The helper reads the process list every 10 seconds, never again before the last reading is over, and spends at most one twentieth of its time on readings. It holds neither the lock nor the id of the reservation, so it never keeps a reservation alive. Its failure to start or to read changes nothing about the command. |
| R6 | What belongs to the command is the process it runs in, every process that carries the reservation's id in its environment, and every process below one of these, browser processes included. A process once seen to belong stays so when its parent ends. One that carries only other reservations, and everything below it, does not belong. Each process counts once, so a reservation nested in another is measured in the outer one and has no helper. Processes outside the tree, the load of the host and the number of processes are never evidence. |
| R7 | The measure is CPU time used between two readings, divided by the time between them, and never a count of processes. A process is the same one only when its id and its start time are the same, so a reused id starts from zero and the command's own id is trusted only when its process started before the grant. |
| R8 | Use is over the grant when, over the last 60 seconds, the average is above the limit and at least three quarters of that time was above it too. The limit is the grant plus a quarter of it, and at least half a CPU above it. It is no longer over when the average of the last 60 seconds is back at or under the limit. So a short peak is no overuse, and neither are many idle processes. |
| R9 | fr says `unknown`, with the reason, and never "no overuse", when it cannot measure: a reading failed or is missing, the last one is older than 45 seconds, the time between two is longer than 60 seconds, the command works in a container or started one that reserved with `--container`, or nothing measures the reservation. After a failed reading or a long gap the 60 seconds start again. Before the first 60 seconds are over the state is `measuring`. |
| R10 | The first time use is over, the helper writes one line to the command's stderr: the reservation's id, the program and its recognised tool, the CPUs granted, the CPUs used, for how long, and what to do. When that use ends it writes one more line that says so. A later overuse of the same command is said again only 10 minutes after the last warning. No line holds an argument, a directory or a variable of the command. |
| R11 | The helper writes only while the command's own process runs, and only when that can neither block the helper nor fail the command. Once that process has ended, the helper lets go of stderr at once, so a caller that reads the output to its end does not wait for it. It goes on measuring without a voice while other processes of the reservation live, and ends when none is left or the reservation is gone. |
| R12 | `fr hosts capacity` shows for each holder what it uses: the CPUs used against the CPUs granted, over which time, and when it is over, since when and what to do. A nested holder names the outer one it is measured in. `--json` has the same under `use` in each hold, and every key it had keeps its meaning. |
| R13 | The measures of a reservation are in a file of their own beside its lock file, private to the user, which only its helper writes. `compute.json` and its version do not change, so an older fr on the host keeps counting CPUs. A file fr cannot read, or one a newer fr wrote, is `unknown`. The file goes when its reservation does. |
| R14 | The operator page explains how to declare custom parallel work, with a range and with a fixed number, for commands that run side by side and for one inside another; what the warning means, its limit and its times; and what to do. It names what fr cannot see: a command started without `fr hosts run`, which is neither counted nor measured; work in a container; programs that reserve for themselves (`fr verification walk` and this repo's own pytest), which are shown as not measured; and processes that start and end between two readings, which make the measure too low, never too high. It says that fr only warns. |

## Design

### Before the command starts

`fr.capacity.parallel.asked` already tells a tool it knows from any other program. `hosts_run_cmd`
adds one pure function in the same module, `undeclared(argv, said, cpus, granted)`, which gives the
line of R1, the line of R2 or none, and prints it after the line of the grant. A line whose command
word is behind another `fr hosts run` gets none: the inner one speaks for its own command.

```text
$ fr hosts run -- node sweep.cjs pages 6
fr hosts run: cpu-b0e1536c65ea6480: asked 1: granted 1 of 9 CPUs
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
has no `--container` and the hold draws from the host's budget. It is a fresh
`sys.executable -P -m fr.capacity.watch`, because a fork of a process that goes on as another
program would leave fr's memory and descriptors in it. It gets the hold's id, the ledger's
directory, the pid, the grant, the time of the grant and the command's name; its environment has no
`FR_COMPUTE_*`; its input and output are `/dev/null`; it closes every other descriptor but stderr;
and it runs in a session of its own, so a signal to the command's group does not end it. Its first
act is a fork whose parent ends, and fr waits for that parent. So the command never has a child it
did not start.

The pid is the command's own, since `exec` keeps it. The helper waits for its end with `pidfd_open`
on Linux and `kqueue` on macOS, where both see a process that ended but was not collected yet. When
that event comes it points its stderr at `/dev/null` at once. A command that ends within its first
10 seconds is never read.

```text
fr hosts run                         helper
  claim: granted 1
  start the helper ----------------> fork, the parent ends
  exec node sweep.cjs                 wait for the end of <pid>, at most 10 s
  |                                   read the process list: pid, parent, start, CPU time, id
  |                                   belongs? -> CPU time used since the last reading
  |<--- one line on stderr ---------  over for 60 s
  |                                   write compute/<id>.use.json
  ends ---------------------------->  let go of stderr; end when nothing of the hold is left
```

It ends when its reservation is no longer in `compute.json`, or when the lock is free and no process
of the reservation is left. It frees nothing: that stays with S4-G's rules. It reads `compute.json`
without the ledger's lock, as every write replaces the file whole.

One helper costs about 40 to 50 MB of memory, as fr's package loads its models, and under 1% of one
CPU at 1000 processes, where a reading takes up to 0.1 s. A host has as many helpers as commands
that hold its budget: 9 at most on 12 CPUs, and 2 with two suites side by side.

### What is read, and who belongs

`capacity/cpu_time.py` reads one list of the processes: on Linux `/proc/<pid>/stat` and
`environ`, on macOS one `ps -Eww -axo pid=,ppid=,lstart=,time=,command=` in the C locale and UTC,
with the same bounded runner as S4-G. Every entry has the pid, the parent's pid, the start time, the
CPU time and the chain of ids, if it can be read. macOS hides the environment of its own programs
(`/bin`, `/usr/bin`); these belong by their parent. The reader runs without the variables, so it
never finds itself.

`capacity/use.py` is pure. `Tree` keeps who belongs from one reading to the next (R6, R7) and gives
the CPU time used between them. A process that is new in the tree counts with all its CPU time,
since it started after the last reading. `Usage` holds the readings of the last 60 seconds and gives
the state of R8 and R9. Both take the time as an argument and never read a clock.

The first reading of the command's own process is the base line: what fr itself used before the
`exec` is not the command's.

`FR_COMPUTE_OVERUSE_SECONDS` shortens the 60 seconds, for tests and the scenario only: a whole
number from 6 to 60, any other is ignored. Readings are then a sixth of it apart. It cannot make
them longer, so it cannot silence a warning. The times of R9 shrink with it.

### What is shown

`capacity/use_file.py` holds the model of `compute/<id>.use.json` (closed-world, `version: 1`), its
atomic write and its strict read. The states are `measuring`, `within`, `over` and `unknown`.
`host_compute` adds the use of each hold to `ComputeSnapshot`, and its sweep removes a use file whose
hold is gone, as it does with lock files. `hosts_compute_cmd` prints one line more per holder:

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
- overuse-measured: candidate — R5, R6, R7, R8: the same scenario, with the time shortened to 6 seconds, runs a job granted 1 CPU whose grandchildren keep 2 to 3 CPUs busy for some seconds, sees the warning, lets them go idle and sees it clear. Beside it run a job with a short peak, one with many idle children, and a busy process that reserved nothing; none is flagged. Reused ids, lost parents and the times are proven by tests with made-up readings.
- overuse-unknown: candidate — R9, R13: the same scenario ends a helper and reads the state again, and shows a `--container` reservation; tests with made-up readings prove a failed reading, a long gap, a broken file and a newer one.
- overuse-warned: candidate — R10, R11: the same scenario counts the lines on the command's stderr, checks that a secret argument and a directory are in none of them, and reads a piped command to its end while a process it left behind still runs.
- overuse-shown: candidate — R12: the same scenario reads `fr hosts capacity`, as text and as `--json`, for a holder that is over, one that is not and one nested in another.

R14 has no row: `fr docs check` and the docs-accuracy review hold the page.

## Test Plan

Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.
