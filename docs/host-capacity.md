---
title: "Host capacity: one count of agent sessions per host"
tldr: |
  One ledger per host counts the agent sessions that reserved a slot in it, so that two drivers cannot each fill the host. No driver reserves yet.
  `fr hosts capacity` shows who holds a slot, who waits and why; `fr hosts release` frees a stuck one.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/capacity/**
  - packages/fr/src/fr/commands/hosts_capacity_cmd.py
  - packages/fr/src/fr/commands/hosts_cmd.py
  - packages/fr/src/fr/triage/drive_limits.py
---

# Host capacity

A host has one ledger of agent sessions, `~/.cache/fr/host/capacity.json`. A caller reserves
a slot there before it starts a session. The slot stays taken until the session's runner
says the session is gone.

The caller that has waited longest gets the next free slot it can use. A caller that only the
container limit holds back is passed over until a container place is free. A caller that has not
asked again for 15 minutes has left the queue. It joins at the back when it returns.

Nothing reserves in it yet: the Local Router (S4-D) and the wave driver (S4-E) will. Until then
`fr hosts capacity` shows an empty ledger, and sessions started any other way are not counted.

The wave driver has two limits of its own ([Why are there two
limits?](explainers/fr-wave-driver.md#why-are-there-two-limits)). `--max-inflight` counts the
batches one drive has dispatched and not landed. `--max-workers` counts the active workers of
one scope. Both are counts of one driver, not of the host: two drivers on one host each keep
their own. The ledger is the one count for the whole host. Until the driver reserves in it, set
`--max-workers` so that the drivers you run together fit the host.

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

- **`capacity.json` is broken.** Repair it, or move it aside once the sessions it counts have
  ended. The next reservation starts an empty ledger, so a session that still runs is no longer
  counted and the host can take one too many.
- **The lock cannot be used.** Its network filesystem does not enforce it, or its directory is
  another user's or shared with other users, such as `/tmp`. Set `FR_HOST_CACHE_DIR` to a local
  directory you own that is not shared. Use the same one for every fr you run on the host: two
  directories are two counts. When the message says that `capacity.lock` is a link or another
  user's file, remove that file.
