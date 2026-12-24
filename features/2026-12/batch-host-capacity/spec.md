---
fr_schema: 4
---
# One capacity ledger per host (S4-C)

Every wave driver counts its own sessions, so two drivers on one host can each fill it. On
2026-12-22 five workers shared a container VM of 2 CPUs and 2 GiB on a host with 12 CPUs and
64 GB, and nothing reported it. This feature adds one count per host: a caller takes a slot in
a shared ledger before it starts a session, the slot stays taken until the session is gone, and
the caller that has waited longest goes first.

It is part C of #1656 (S4), whose operator decisions of 2026-12-22 hold here, with decision D10
of #1652. Nothing calls the ledger yet: the Local Router (S4-D) and the wave driver (S4-E) do.
`fr/triage` and `fr/isolation` are not edited.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A host has one ledger of agent sessions, `~/.cache/fr/host/capacity.json`, changed only under the verified file lock (`fr.file_lock`). When two callers ask for the last slot at once, exactly one gets it. A lock that stays held, is not enforced or cannot be confirmed, and a ledger file that cannot be read or was written by a newer fr, is an error that grants nothing. A broken ledger is never replaced by an empty one. |
| R2 | A caller reserves before it launches, naming the session: its runner, its work item id, whether it works in a container, and who asks. The answer is `reserved`, `held` (this session already has a slot, so the caller must not launch it again) or `wait`, with the reason. Before it answers `held`, or `wait` for want of a slot, fr asks the runners and frees the slots of absent sessions, so a session that ended or never started can be reserved again at once. |
| R3 | A reservation ends only when the runner says the session is absent. A runner that is not installed, refuses, fails, does not know the state, or is asked from another terminal server than the one the slot was reserved from (or from an unknown one) has not said so, and the slot stays taken. Until the caller reports that its launch attempt is over, successful or not, "absent" means "not started yet" and ends nothing. An "absent" asked for more than 15 minutes after the reservation ends it without that report. A caller that reports later than that gets its slot back, even above the limit, and is told so, because its session may be running. |
| R4 | The longest waiter goes first. A free slot is given to a caller only when no older waiter could take it now. A waiter that only a container limit holds back does not block a session that needs no container. A waiter that has not asked again for 15 minutes has left the queue. |
| R5 | The number of slots is `slots:` in `~/.config/fr/hosts.yaml` (`$XDG_CONFIG_HOME` honoured as for `models.yaml`), a whole number of at least 1. Without the file or the key it is half the host's CPUs, at least 1. A file that cannot be read or a wrong value is an error that grants nothing. |
| R6 | No new session starts while the 5-minute load average is above 1.5 per CPU, or while less than 15% of the memory is available, both as the operating system reports them. A session that runs is never touched. |
| R7 | The container runtime's own CPUs and memory limit the sessions that work in a container: one per CPU and per GiB, whichever is fewer, at least 1. |
| R8 | A load, memory or container sample that cannot be read limits nothing, and every answer and the command say which sample is missing and why. |
| R9 | `fr hosts capacity` first asks the runners about every holder and frees the slots of absent sessions, then shows: the slots and where the number comes from, load, memory and the container runtime with their limits, every holder with its runner, state and age, every waiter in order with its age and what holds it back, and a warning when container sessions exceed the container limit. It says that it counts only sessions that were reserved. `--json` prints the same as data. |
| R10 | fr detects a slot whose runner cannot answer, says why, and proposes `fr hosts release <session> --yes`: at once when the terminal server the slot was reserved from no longer runs, otherwise once the runner has failed to answer for an hour. When that server runs but cannot be asked from here (another terminal, or an fr without the runner), nothing is wrong with the slot: fr says where to ask, proposes nothing, and the attempt does not count toward the hour. fr never releases a slot whose runner has not said "absent". `fr hosts release` asks again; it refuses a session that is present, and one whose server runs but cannot be asked from here. Without `--yes` it changes nothing. |
| R11 | An operator page explains the ledger, its limits, the command and what to do about a stuck slot, and the generated command tables list both commands. |

## Design

### The package

`packages/fr/src/fr/capacity/`, which imports no runner, no `fr.triage` and no console:

- `model.py`: `SessionRef(runner, item)`, `Request`, `Holder`, `Waiter`, `Ledger` (frozen,
  `extra="forbid"`, `version: 1`), `CapacityError`.
- `admission.py`: pure. `decide(ledger, request, limits, sample, now)` returns the `Admission`
  and the next `Ledger`; `queue(...)` gives every waiter's reason for the command. It drops
  waiters not renewed within the window, walks them oldest first with the request in its place,
  gives each one that fits a free slot, and reserves only if the request itself was given one
  (R4). When the host is busy nobody fits (R6).
- `host.py`: the samples and the slot number. Load is `os.getloadavg()[1]` over
  `os.cpu_count()`. Memory is `MemAvailable`/`MemTotal` of `/proc/meminfo` on Linux and
  `sysctl -n kern.memorystatus_level` with `hw.memsize` on macOS, the kernel's own percentage of
  free memory. The container runtime is `docker info --format '{{.NCPU}} {{.MemTotal}}'`. Every
  process has a timeout and every failure becomes a reason, never an exception (R8).
  `host_slots()` reads the one key `slots:`; when S4-A's `load_host` is on `main` it replaces
  that read.
- `sessions.py`: what a runner says about a holder. `RunnerAnswers(load, item, place, alive)`
  groups holders by runner, calls `preflight` and then `session_statuses`, and returns an
  `Answer` per holder: `present`, `absent`, or one of three silences, each with its reason:
  `silent` (the runner was asked and failed, or said `unknown`), `elsewhere` (it cannot be asked
  from here) and `server-gone`. Only `silent` starts R10's hour, and `elsewhere` never proposes
  a release.
  `place` is the terminal server a caller sees: the resolved path of the socket the terminal
  names, `HERDR_SOCKET_PATH` for `herdr` and `HC_TERMINAL_SOCKET` for `herdr-core`, which hc sets
  in every terminal of one core beside `HC_TERMINAL_ID`. A holder stores the reserver's. An
  `absent` counts only when both places are known and equal, because another server does not
  list the session at all. A runner without a terminal server has no place, and its `absent`
  counts as it is. `alive` connects to the holder's socket for at most 2 seconds: a missing
  socket or a refused connection is `server-gone`, any other failure is not.
- `ledger.py`: the `HostCapacity` port and `FileHostCapacity`, its one adapter.

### The port

```text
reserve(request) -> Admission      reserved | held | wait, reason, notes
launch_over(holder)                the launch attempt ended, well or badly
settle() -> Snapshot               ask the runners, free the absent, return what is left
release(session) -> Holder         the operator's release; the command asks the runner first
```

`reserve` samples the host, takes the lock and decides. When the answer is `held`, or `wait` for
want of a slot, it leaves the lock, settles, and decides once more, so an ended session's slot is
found without another caller. Runners are always asked outside the lock, since a runner can take a
minute to answer. A holder therefore carries a random `token`, and an answer is applied only to
the holder it was asked about: the same token, and asked after `launch_over` or more than 15
minutes after the reservation (R3). The time that counts is when the asking began, never when
the answer is applied.

A caller whose launch failed calls `launch_over` too. The runner's next `absent` frees the slot,
and the caller's own next `reserve` asks, so a failed launch needs no rule of its own.
`launch_over` takes the holder that `reserve` returned. When that slot has lapsed it is recorded
again, and the answer says when this puts the host above its limit; when the session meanwhile
has a slot under another token, that one is left as it is and the answer says so.

A holder records `silent_since`, set at the first `silent` answer and cleared by `present` or
`absent`. That is R10's hour.

The ledger is written with `write_text_atomic`, mode 0600. `FR_HOST_CACHE_DIR` moves the
directory, as the other caches allow; `tests/conftest.py` sets it for every test.

### The commands

`commands/hosts_capacity_cmd.py` holds `capacity` and `release` and the one soft import of
`fr_dispatch` this feature needs (`load_runner`, `WorkItem`), so it joins `_SOFT_POINTS` in
`test_import_direction.py`; without `fr_dispatch` every runner is "not installed".
`commands/hosts_cmd.py` holds the `hosts` group. S4-A (`station-bindings`) adds the same group
for `check`; the second of the two PRs keeps both registrations. `hosts` joins
`READ_ONLY_COMMANDS`: it reads and writes no repo artifact.

`release <session>` takes the item id, and `--runner` when two runners hold it. Exit codes: 0,
1 when a release is refused, 2 when the ledger, the lock or `hosts.yaml` cannot be used.

### Not in this feature

Callers, spill-over, the Need after a set wait, and per-station limits belong to S4-D and
S4-E. Cloud sessions use no slot: their caller does not reserve.

## Design shape

```diff
  packages/fr/src/fr/
+   capacity/
+     model.py              # session identity, holders, waiters, the ledger file's shape
+     admission.py          # pure: who gets a slot now, and why the others wait
+     host.py               # load, memory, container runtime, the slot number
+     sessions.py           # a runner's answer about a holder: present, absent, silent
+     ledger.py             # HostCapacity port, FileHostCapacity adapter
+   commands/hosts_capacity_cmd.py  # fr hosts capacity | release; the soft import
+   commands/hosts_cmd.py           # the hosts group
~   cli.py                  # registers the group
~   artifacts/trigger.py    # hosts is read-only
~   placement/modes.py      # both commands leave the placement branch alone
~ tests/conftest.py                      # FR_HOST_CACHE_DIR sandbox
~ tests/unit/test_import_direction.py    # one more soft point
~ tests/integration/test_scenarios.py    # registers the scenario
~ .claude/rules/artifact-versioning.md   # names hosts among the exempt commands, with its mirror
~ AGENTS.md                              # one paragraph on fr/capacity
~ README.md, docs/reference/cli.md       # generated command tables
+ docs/host-capacity.md                  # operator page
+ tests/scenarios/host-capacity.sh       # with fixtures/host-capacity.py
```

```text
reserve(request)
  sample host                                  (outside the lock)
  lock: decide -> reserved | held | wait
  held, or no slot?         ask runners        (outside the lock)
                            lock: free absent, decide again
caller launches, then launch_over(holder)
...
runner says absent  ->  the next reserve or `fr hosts capacity` frees the slot
```

## Verification

strategy: candidate
gate: developer
- host-capacity-one-count: candidate — R1, R2, R4: `tests/scenarios/host-capacity.sh` starts several processes of the installed fr that ask for the last slot at once and counts one winner, then checks the order of the waiters.
- host-capacity-slot-until-gone: candidate — R3: the same scenario with a stub `herdr` that lists the session, fails, answers from another server, and then no longer lists it; and a retry after a failed launch while slots are free.
- host-capacity-limits: candidate — R5 to R8: the same scenario with a `slots:` value, a malformed one, and a stub `docker` that reports 2 CPUs and 2 GiB, then fails.
- host-capacity-command: candidate — R9, R10: the same scenario reads `fr hosts capacity` with holders and waiters, a slot whose terminal server is gone, one whose server runs but is asked from another terminal, and `fr hosts release` with and without `--yes`.

R11 has no row: `fr docs check` in CI and at `deliver`, and the generated-table tripwire, hold it.

## Test Plan

Nothing to walk: every requirement is proven by CI and the candidate walk before merge; no row needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-host-capacity--batch-host-capacity | `derio-net/super-fr` | `2026-12-batch-host-capacity--batch-host-capacity` | — |
