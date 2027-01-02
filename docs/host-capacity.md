---
title: "Host capacity: one count of agent sessions and one of CPUs per host"
tldr: |
  One ledger per host counts the agent sessions that reserved a slot in it, so that two drivers cannot each fill the host. No driver reserves yet.
  `fr hosts capacity` shows who holds a slot, who waits and why; `fr hosts release` frees a stuck one.
  A second count shares the host's CPUs between tests and builds. `fr hosts run -- <command>` waits for its CPUs and runs with as many workers as it was granted.
  A helper beside each such command measures the CPU time it really uses, and warns once on its stderr when that stays above the grant. fr only warns.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/capacity/**
  - packages/fr/src/fr/commands/hosts_capacity_cmd.py
  - packages/fr/src/fr/commands/hosts_cmd.py
  - packages/fr/src/fr/commands/hosts_compute_cmd.py
  - packages/fr/src/fr/commands/hosts_run_cmd.py
  - packages/fr/src/fr/harness/long_commands.py
  - packages/fr/src/fr/triage/drive_limits.py
---

# Host capacity

A host has one ledger of agent sessions, `~/.cache/fr/host/capacity.json`. A caller reserves
a slot there before it starts a session. The slot stays taken until the session's runner
says the session is gone.

The caller that has waited longest gets the next free slot it can use. A caller that only the
container limit holds back is passed over until a container place is free. A caller that has not
asked again for 15 minutes has left the queue. It joins at the back when it returns.

No session reserves in it yet: the Local Router (S4-D) and the wave driver (S4-E) will. Until then
`fr hosts capacity` shows no session, and sessions started any other way are not counted.

The wave driver has two limits of its own ([Why are there two
limits?](explainers/fr-wave-driver.md#why-are-there-two-limits)). `--max-inflight` counts the
batches one drive has dispatched and not landed. `--max-workers` counts the active workers of
one scope. Both are counts of one driver, not of the host: two drivers on one host each keep
their own. The ledger is the one count for the whole host. Until the driver reserves in it, set
`--max-workers` so that the drivers you run together fit the host.

CPUs have a count of their own, which does work today: see
[CPUs for tests and builds](#cpus-for-tests-and-builds).

## The four limits

A new session starts only when all four allow it. A session that already runs is never touched.

| Limit | Rule |
|-------|------|
| Slots | `slots:` in `hosts.yaml`; without it, half the host's CPUs, at least 1 |
| Load | the 5-minute load average is at most 1.5 per CPU |
| Memory | at least 15% of the memory is available, as the system reports it |
| Containers | a session that works in a container also needs a place in the container runtime: one per CPU and per GiB of the runtime, whichever is fewer, at least 1 |

When fr cannot read the load, the memory or the container runtime, that reading limits nothing.
Every answer and the command then say which one is missing and why.

## Setting the number of slots

Put a whole number of at least 1 in `~/.config/fr/hosts.yaml` (`$XDG_CONFIG_HOME/fr/hosts.yaml`
when that is set):

```yaml
schema_version: 1
slots: 4
```

A file fr cannot read, or a wrong value (`0`, `"4"`, `2.5`, `true`), stops every reservation.
The command then exits 2 until the file is fixed. The file also holds the host's bindings
([Stations](stations.md)), and a mistake in any key stops the same way.

## Reading `fr hosts capacity`

The command first asks each runner about its holders and frees the slots of sessions that are
gone. Then it shows:

- the slots and where their number comes from;
- the load, the memory and the container runtime, with their limits;
- every holder, with its runner, state and age;
- every waiter in order, with its age and what holds it back.

`--json` prints the same as data.

A holder's state is one of these. Where `--json` uses another word, it follows in brackets:

- `present`: the runner lists the session.
- `absent, kept until its launch is over` (`absent`): the caller has not said its launch ended.
  Absent then means "not started yet". After 15 minutes absent ends the slot anyway.
- `silent`: the runner failed to answer or does not know, or fr could not check whether its
  terminal server still runs. A runner that has no terminal server and is not installed in this
  fr is silent too. Ask with an fr that has it before you release anything.
- `cannot be asked here` (`elsewhere`): the session belongs to another terminal server, or this
  fr lacks the runner of a server that runs. The line says where to ask, or that an fr with the
  runner is needed.
- `server gone` (`server-gone`): the terminal server the slot was reserved from no longer runs.
- `changed while its runner was asked` (`changed`): run the command again.

A warning shows when container sessions hold more slots than the container runtime takes.

## A stuck slot

fr frees a slot only when the runner says the session is absent. When the
runner has a terminal server, that answer counts only from the server the slot was reserved in.

When a runner cannot say, the command proposes
`fr hosts release <item> --yes`. It does so at once when the terminal server is gone, and after an
hour of silence otherwise. A caller kept waiting by such a slot is told at once why, or where to
ask. It gets the command once it is proposed. A slot that is only
`cannot be asked here` is not stuck: ask where its line says.

`fr hosts release <item>` asks the runner again and, without `--yes`, only says what it would do.
It refuses, with exit 1:

- a session that is present;
- a session that cannot be asked here;
- a session that changed while it was asked;
- an item that holds no slot.

Add `--runner <name>` when two runners hold the same item.

## When the ledger cannot be used

fr then reserves nothing and exits 2, so that a broken file never reads as an empty host.
`fr hosts capacity` still shows the count that it can read, sessions or CPUs, then the error of
the other one. In `--json` that error is `unreadable`: at the top for the sessions, under
`compute` for the CPUs.

- **`capacity.json` is broken.** Repair it, or move it aside once the sessions it counts have
  ended. The next reservation starts an empty ledger, so a session that still runs is no longer
  counted and the host can take one too many.
- **The lock cannot be used.** Its network filesystem does not enforce it, or its directory is
  another user's or shared with other users, such as `/tmp`. Set `FR_HOST_CACHE_DIR` to a local
  directory you own that is not shared. Use the same one for every fr you run on the host: two
  directories are two counts. When the message says that `capacity.lock` is a link or another
  user's file, remove that file.

## CPUs for tests and builds

A session slot says how many agents a host takes. It does not say what each agent starts. Two
agents that each run a test suite with 8 workers can fill a host with 12 CPUs. So the host has a
second count, of CPUs, in `~/.cache/fr/host/compute.json`. All repos, worktrees and sessions of
the host share it. You do not need a reserved session to use it.

Put `fr hosts run --` in front of a command:

```console
$ fr hosts run -- pytest -n 8
fr hosts run: cpu-b0e1536c65ea6480: asked 8, least 3: granted 5 of 9 CPUs; lowered: -n 8 -> -n 5
```

fr asks for CPUs, waits until enough are free, and then becomes the command. The command keeps
its input, output, directory and exit code. Its CPUs are free again when nothing of it runs any
more, also after a crash or a kill. You normally do not give them back yourself. The exception is
[a stuck reservation](#a-stuck-reservation).

A second suite and a build on the same host then look like this:

```console
$ fr hosts run -- pytest -n 4
fr hosts run: cpu-b1c0257d839a0234: asked 4, least 2: granted 4 of 9 CPUs
```

```console
$ fr hosts run -- make -j4
fr hosts run: waiting: 0 of 9 CPUs are free, and it needs 2
fr hosts run: cpu-4c03aeff88bf5c9d: asked 4, least 2: granted 4 of 9 CPUs
```

### Setting the budget

Without a file the budget is three quarters of the host's CPUs, rounded down, and at least 1. One
command gets at most half of the budget, rounded up. To set your own numbers, write
`~/.config/fr/compute.yaml` (`$XDG_CONFIG_HOME/fr/compute.yaml` when that is set):

```yaml
schema_version: 1
budget: 8
per_command: 4
```

Both are whole numbers of at least 1, and `per_command` is not above `budget`. You can leave out
either one. With a wrong value fr grants nothing and exits 2 until the file is fixed. The rest of
the CPUs is room for everything that fr does not count.

### How many CPUs a command gets

fr reads the number of workers from the command:

| Command | What fr reads |
|---------|---------------|
| `pytest` | `-n 8`, `-n auto`, `-n logical`, `--numprocesses` |
| `make`, `gmake` | `-j`, `--jobs`, also in `MAKEFLAGS` |
| `ninja` | `-j`; without it, every CPU |
| `cargo` | `-j`, `--jobs`; without it, every CPU |

It also finds them behind `uv run`, `python -m`, `env`, `nice` and `fr isolation exec --`. Any
other command asks for 1 CPU. Use `--cpus` to ask for another number:

- `--cpus 3` asks for 3. When fr does not know the command, it gets all 3 or waits.
- `--cpus 2-6` takes from 2 to 6, but never more than one command can get.
- `{cpus}` in the command becomes the number it was granted, as in
  `fr hosts run --cpus 2-6 -- ./build.sh --jobs {cpus}`. fr can then lower a single number too.

A program that starts workers of its own needs this: see
[Custom parallel work](#custom-parallel-work).

One command gets at most `per_command`. fr refuses at once, with exit 2, what can never be granted:
a single number above that limit for a command it does not know, or a lower number of a range
(`2` in `2-6`) above it.

When fr can lower the number, it first cuts it to the most one command gets. The command starts
once half of that is free, rounded up, with as many workers as it was granted. With a limit of 5,
`pytest -n 8` is cut to 5 and starts when 3 are free. The command also finds the number in
`FR_COMPUTE_CPUS`, and in the variables that pytest-xdist, cargo, uv and Go read.

A command that is started inside another one takes its CPUs from the outer one. The host counts
them once. There 1 free CPU is enough for a command whose number fr can lower.

One limit is known: in a workspace without a container, `{cpus}` behind
`fr hosts run -- fr isolation exec -- fr hosts run --cpus N --` is filled in by the outer
`fr hosts run`, so a command that fr does not know is refused when `N` is above the outer grant.

### Custom parallel work

A browser sweep, a script with its own worker pool, or a build or test tool that fr does not know
asks for 1 CPU, whatever it starts. fr cannot see its workers, so declare them when you start it.
The examples have a budget of 9, and one command gets at most 5.

**A range.** Give the least and the most it can use, and put `{cpus}` where the command takes its
worker count. fr grants a number in the range and puts it in place of `{cpus}`:

```console
$ fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'
fr hosts run: cpu-edd59b3af5497579: asked 6, least 1: granted 5 of 9 CPUs; lowered: {cpus} -> 5
```

**A fixed number.** When the command always starts the same number of workers, give that number:
`fr hosts run --cpus 4 -- node sweep.cjs pages 4`. It waits until 4 CPUs are free. As above,
`--cpus 6` is refused at once with exit 2, since one command gets at most 5.

**A serial script** does one thing at a time and needs no `--cpus`.

**Side by side.** Two sweeps with a range share what is free. While the first holds 5, a second
one gets the 4 that are left:

```console
$ fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'
fr hosts run: cpu-c532bd19be8bdef2: asked 6, least 1: granted 4 of 9 CPUs; lowered: {cpus} -> 4
```

A third one with `--cpus 4` then waits until one of them ends.

**One inside another.** A sweep that a command started with `fr hosts run` starts in its turn
takes its CPUs from that command's grant, and the host counts them once. In
`fr hosts run --cpus 4 -- fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'` the sweep
gets at most 4. The outer command may start with 2 or 3 when no more is free, and the sweep then
gets that. The outer `fr hosts run` leaves `{cpus}` behind the inner one as it is: the inner one
fills it in.

#### When fr tells you to declare

A program that fr does not know, started without `--cpus`, runs on 1 CPU as before. fr then
prints one more line after the grant:

```console
$ fr hosts run -- node sweep.cjs pages 6
fr hosts run: cpu-365c2fe4ad51b942: asked 1, least 1: granted 1 of 9 CPUs
fr hosts run: 1 CPU is reserved for node. If it works in parallel, stop it and declare that: `fr hosts run --cpus MIN-MAX -- …`, with `{cpus}` where it takes its worker count
```

The command runs all the same. fr does not take a number on the line (`6` here) for a worker
count, asks nothing and refuses nothing. When the command works in parallel, stop it and start it
again with a range and `{cpus}`.

When a range is granted in part and no argument holds `{cpus}`, nothing on the command line
follows the grant, and fr says so:

```console
$ fr hosts run --cpus 1-6 -- node sweep.cjs pages 6
fr hosts run: cpu-65da477807540e4b: asked 6, least 1: granted 5 of 9 CPUs
fr hosts run: node was granted 5 of the 6 CPUs asked, and nothing on its command line follows the grant: it must take its worker count from FR_COMPUTE_CPUS, or from `{cpus}` in an argument
```

That command runs too. It must then read its number from `FR_COMPUTE_CPUS`.

fr prints neither line for `pytest`, `make`, `ninja` and `cargo`, for one number with `--cpus`,
for a range granted whole, or for a command behind another `fr hosts run`, which speaks for its
own command. The line names the program only, never an argument or a directory.

### Waiting

The command that has waited longest goes first. A command waits at most 30 minutes. Change that
with `--wait <seconds>` or the variable `FR_COMPUTE_WAIT`; 0 means not at all. fr says why it
waits, when the reason changes and at least once a minute. When a reservation in the way is
[stuck](#a-stuck-reservation), it names that one and the command that releases it. A new command
also waits while less than 15% of the memory is available and another command holds CPUs.

When your tool stops a call after some time, the wait counts toward that time. Run the command in
the background, or give the call more time. When a waiting command was killed, start the same
command again from the same directory within 10 minutes: it gets its old place in the queue back.
A command that you stop with Ctrl-C, or whose wait ran out, gives its place up.

| Exit code | Meaning |
|-----------|---------|
| 2 | The request is wrong or can never be granted, or fr cannot use its files. Nothing ran. |
| 75 | The wait ran out. Nothing ran. Try again later. |
| 126, 127 | The program cannot be run, or was not found. |
| 130 | You pressed Ctrl-C before the command started. Nothing ran. |
| any other | The command's own exit code. The command can also exit with one of the codes above itself: a line from fr says when it was fr. |

### Commands in a container

Processes in a container do not carry the marks by which fr sees that a command still runs. So
say it with `--container`:

```console
$ fr hosts run --container -- fr isolation exec -- pytest -n 4
```

fr then stays until the command returns, and frees the CPUs at that moment. The command counts
against the budget and also against the CPUs of the container runtime. Run `fr hosts run` on the
host, not in the container: an fr in a container does not see the host's count.

### What reserves by itself

- `fr verification walk` takes 2 CPUs, or 1 when no more is free. Start it as it is, without
  `fr hosts run`. It waits like any other command, so give its call the longest time your tool
  allows. When the wait runs out it exits 2, and nothing ran. When the code or the rows to walk
  changed while it waited, it stops too: start it again.
- In the super-fr repo, a `pytest` run with `-n` reserves for itself, except in CI. A run that
  starts its workers with `--tx` and without `-n` does not. It exits 75 when the wait ran out.
  `FR_PYTEST_WORKERS` sets how many workers `-n auto` asks for. Behind `fr hosts run` it changes
  nothing, because fr has already put a number in place of `auto`: use `--cpus` there.

fr tells every agent to start a parallel suite or a build with `fr hosts run --`. It never changes
a command of your repo.

### Let the fast tests of your repo reserve

A repo that proves its suite in CI can name a command for its fast tests, which an agent runs at
the end of each phase. Put `fr hosts run --` in front of it in the file `ci.yaml` of the repo's fr
configuration. All three keys are needed: without the first two, fr does not use `fast_tier`.

```yaml
gate_checks: [ci-ok]   # the CI checks that must pass
tests: ci              # CI is the proof of the full suite
fast_tier: "fr hosts run -- uv run pytest -n 4 -q tests/unit"
```

`{cpus}` can stand in `fast_tier` behind a `fr hosts run` that has `--cpus`, as in
`fast_tier: "fr hosts run --cpus 2-6 -- npx playwright test --workers='{cpus}'"`. fr leaves it in
the brief as it is, and `fr hosts run` fills it in when the agent runs the command. fr refuses a
`{cpus}` that stands anywhere else: with no `fr hosts run` before it, in another command of the
line, or when the nearest one before it has no `--cpus`. It refuses every placeholder
but `{base}` and `{cpus}` too. You do not need `{cpus}` for a command that fr knows, because fr
lowers the `-n 4` itself.

Where the file is depends on the placement of the repo:

- `repo`: `.fr/ci.yaml` in the repo, committed like any other file.
- `quiet`: `.fr/ci.yaml` on the branch `fr-config`.
- `stealth`: `<target-dir>/.fr/ci.yaml` in the tracking repo, on the branch whose name is your
  tracking branch and `-config`.

Under `quiet` and `stealth` fr ignores these keys until the forge protects that branch: a change
needs a pull request with an approving review that a later push cannot keep, and force-pushes and
deletion are blocked. Under `quiet` an
[owner grant](merge-protection.md#trust-one-quiet-configuration-commit) for the commit is enough
too.

This is right only when the fast tests run on the host, in a workspace without a container. An
agent starts them through `fr isolation exec --`. In a workspace with a devcontainer that puts
`fr hosts run` in the container, where it reserves from a count of its own. Leave it out of
`fast_tier` there. Whoever starts the tests from the host wraps the whole command instead:

```console
$ fr hosts run --container -- fr isolation exec -- uv run pytest -n 4 -q tests/unit
```

### Who holds the CPUs

`fr hosts capacity` shows the budget, every command that holds CPUs and every one that waits:

```console
CPUs: 9 of 9 granted, 0 free (budget: three quarters of the host's 12 CPUs (no /tmp/demo-config/fr/compute.yaml))
one command gets at most 5 CPUs (half the budget, rounded up (no /tmp/demo-config/fr/compute.yaml))

CPU holders:
  cpu-b0e1536c65ea6480  pytest  /private/tmp/app  asked 8, granted 5  14s  running: a process holds its lock (processes 8116, 8312, 8322, 8332, 8340, 8349)
  cpu-b1c0257d839a0234  pytest  /private/tmp/web  asked 4, granted 4  9s  running: a process holds its lock (processes 9050, 9301, 9319, 9334, 9343)

CPU waiters, oldest first:
  1. cpu-4c03aeff88bf5c9d  make  /private/tmp/web  asks 4  4s  the CPU budget: 0 of 9 CPUs are free, and it needs 2
```

(Lines are left out here: one says that this count is apart from the session slots, and one below
each holder says what it uses, as the next section shows.) `--json` has the same under `compute`,
and each hold there has `use`.

### What a command really uses

fr cannot see how many workers a program starts. So when `fr hosts run` starts a command without
`--container`, it also starts a small helper beside it. The helper reads the processes of the
host every 10 seconds, or less often when a reading is slow, and adds up the CPU time that those
of the command used. When the command's own process ends, the helper reads once more at once, and
soon again when it saw nothing left. It starts in about 0.2 seconds and uses about 25 MB of memory
(measured on macOS 27). A command inside another one that is measured already gets no helper of
its own: the outer one counts its processes. When the helper cannot start, fr says so in one line,
`its CPU use is not measured:` and the reason, and the command runs all the same.

What belongs to the command: its own process, every process that carries its reservation in its
environment, and every process below one of these, whoever it runs as. A process whose parent
ended stays part of it. A process that carries only another reservation is not part of it, nor is
what is below that one. Other processes of the host, the load of the host and the number of
processes never count.

**When it is over.** The limit is the grant plus a quarter, and at least half a CPU more: 1.5
for a grant of 1, 10 for a grant of 8. Use is over when, over the last 60 seconds, the average is
above the limit and it was above the limit for at least three quarters of that time. So a short
peak is not over, and neither are many processes that wait. Use is over since the start of the
first time between two readings, in those 60 seconds, in which it was above the limit. Use that is
over ends after 60 seconds at or under the limit without a break.

The first time use is over, the helper writes one line to the command's stderr, and one more when
it ends. The CPUs it names are the least the command used over the time named, as the measure is
a lowest value. This real output comes from a `node` sweep that starts 3 busy workers on a grant
of 1; the 60 seconds were shortened to 10 for it:

```console
$ fr hosts run -- node sweep.cjs pages 3
fr hosts run: cpu-69c8032c01462b67: asked 1, least 1: granted 1 of 9 CPUs
fr hosts run: 1 CPU is reserved for node. If it works in parallel, stop it and declare that: `fr hosts run --cpus MIN-MAX -- …`, with `{cpus}` where it takes its worker count
fr hosts run: cpu-69c8032c01462b67: node is over its grant for 12s: uses at least 2.2 CPUs of 1 granted (last 12s); start it again with `--cpus 1-5` and `{cpus}` where it takes its worker count, or make it run fewer workers
fr hosts run: cpu-69c8032c01462b67: node is back within its grant: uses at least 0.4 CPUs of 1 granted (last 10s)
```

While it was over, `fr hosts capacity` showed:

```console
CPU holders:
  cpu-69c8032c01462b67  node  /private/tmp/app  asked 1, granted 1  21s  running: a process holds its lock (processes 95785, 96102, 96104, 96105)
      over its grant for 21s: uses at least 2.0 CPUs of 1 granted (last 15s); start it again with `--cpus 1-5` and `{cpus}` where it takes its worker count, or make it run fewer workers
```

Use that is over but no longer meets both conditions counts as over until its 60 seconds at or
under the limit are full. Meanwhile `fr hosts capacity` says so, as in `was over its grant for
5m, and now uses at least 0.8 CPUs of 1 granted (last 1m)`, and `--json` keeps the state `over`
with `ending` set.

When a container client or a `--container` reservation ran in the command during those 60
seconds, fr cannot say that use is back within the grant. The last line then says that use is no
longer seen over the grant, and why fr cannot see all of it.

A later overuse of the same command gets a line once 10 minutes have passed since the last
warning, also when it began before that, as long as the last 60 seconds still show it. No line
holds an argument, a directory or a variable of the command. The helper writes only while the
command's own process runs. A warning it cannot write within a second, because the pipe is full,
is tried again at the next reading while the last 60 seconds still show the overuse, and the end
of a warning that was never written gets no line. When the command's own process ends, the
helper lets go of stderr at once, so `fr hosts run -- … 2>&1 | cat` ends with the command. The
helper ends once nothing of the command is left, or its reservation is gone. It also ends when the
command's own process has ended and three readings in a row fail. A process that ended and was not
collected (a zombie) does not count as left.

**What to do.** Start the command again with a range and `{cpus}` where it takes its worker count,
as in [Custom parallel work](#custom-parallel-work). The range ends at the most one command gets.
Or make it run fewer workers. fr only warns: it ends no command, changes no grant, frees no CPUs
and sets no limit.

**`unknown`.** fr says `unknown`, with the reason, when it cannot measure: a reading failed, no
reading was recorded for six times the usual time (as when the disk is full), the helper failed or
is gone, the command was started with `--container`, a client of a container runtime (`docker`,
`podman`, `nerdctl`) runs in it, a `--container` reservation is inside it, or nothing measures it.
It stays `unknown` while any of the last 60 seconds had a container client or a `--container`
reservation in it, but use that is over stays over. After a failed reading or a long gap the 60
seconds start again, and the state is `unknown` until they are full, also for use that was over.
In every other case a command younger than 60 seconds is `measuring`. A command inside another one
is shown as measured in that one only while that one's helper runs; when that helper is gone, the
inner one is `unknown` too.

The measures of a reservation are in `compute/<id>.use.json` beside its lock file, private to you.
Only its helper writes that file, and it goes when its reservation does. `compute.json` does not
change, so an older fr on the host keeps counting CPUs.

`FR_COMPUTE_OVERUSE_SECONDS` shortens the 60 seconds to a whole number from 6 to 60, for tests.
Readings then come a sixth of it apart, or less often when a reading is slow: while something of
the command runs, readings take at most about a twentieth of the helper's time.

**The measure is a lowest value.** fr does not see:

- a command started without `fr hosts run`: it is neither counted nor measured;
- work in a container;
- a program that reserves for itself (`fr verification walk`, and this repo's own `pytest`): it is
  not measured itself, but a command that it starts with `fr hosts run` is;
- processes that start and end between two readings. Their CPU time is lost on macOS. On Linux it
  is lost only when no process of the command collects them, because Linux adds the time of a
  collected child to its parent.

### A stuck reservation

A reservation stays in two cases.

**Something of the command still runs.** The state is `running`. A command can leave a process
behind, such as a build daemon, and that process keeps the CPUs until it ends. `fr hosts capacity`
names the processes it can see. Most others hold the lock file of the reservation, and `lsof`
names those:

```bash
lsof ~/.cache/fr/host/compute/cpu-b0e1536c65ea6480.lock
```

When `FR_HOST_CACHE_DIR` is set, the file is in `compute/` in that directory. `fr hosts release`
prints the right path. A process that closed its files can still have the id in its environment:

```bash
ps -Eww -axo pid=,command= | grep '[c]pu-b0e1536c65ea6480'    # macOS
grep -ls cpu-b0e1536c65ea6480 /proc/[0-9]*/environ            # Linux
```

The brackets keep `grep` from finding itself.

End the process when you do not need it. fr never ends one, and `fr hosts release` refuses while
one runs.

**fr cannot tell.** The state is `unknown`, for example when the fr of a `--container` command was
killed. Check that the command is over, then release it:

```console
$ fr hosts release cpu-cf3647872656ef66 --yes
released the 2 CPUs of cpu-cf3647872656ef66 (sleep)
```

Without `--yes` it only says what it would do. When other reservations are inside this one,
release those first; the message names them.

When `compute.json` itself is broken, fr grants no CPUs and exits 2. Repair the file, or move it
aside once the commands it counts have ended.

### What is not counted

- A command that was started without `fr hosts run`, except those that reserve by themselves. fr
  does not see it at all: it is in no holder's line of `fr hosts capacity`, and its workers use
  CPUs beside the budget.
- A command that ignores its number and starts more workers. This is also so for a program that
  fr does not know, started without `--cpus`: fr tells how to declare its workers, but does not
  see how many it starts.
- A worker that closed the files it inherited and whose environment fr cannot read. That is so
  when the worker cleared its environment, when it is one of macOS's own programs (in `/bin` or
  `/usr/bin`), or when Linux protects the process. Its CPUs can be freed while it still runs.
- A container that a command starts and leaves running, as `docker run -d` does.
- GitHub Actions. Its jobs run on other machines.
