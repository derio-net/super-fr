---
title: "Host capacity: one count of agent sessions per host"
tldr: |
  Every agent session a caller starts on a host takes a slot in one ledger, so two drivers on one host cannot each fill it.
  `fr hosts capacity` shows who holds a slot, who waits and why; `fr hosts release` frees a stuck one.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/capacity/**
  - packages/fr/src/fr/commands/hosts_capacity_cmd.py
  - packages/fr/src/fr/commands/hosts_cmd.py
reviewed: 2026-12-23 written with the ledger (#2187)
---

# Host capacity

A host has one ledger of agent sessions, `~/.cache/fr/host/capacity.json`. A caller reserves
a slot there before it starts a session, and the slot stays taken until the session's runner
says the session is gone. The caller that has waited longest gets the next free slot.

Nothing reserves in it yet: the Local Router (S4-D) and the wave driver (S4-E) will. Until then
`fr hosts capacity` shows an empty ledger, and sessions started any other way are not counted.

## The four limits

A new session starts only when all four allow it. A session that already runs is never touched.

| Limit | Rule |
|-------|------|
| Slots | `slots:` in `hosts.yaml`; without it, half the host's CPUs, at least 1 |
| Load | the 5-minute load average is at most 1.5 per CPU |
| Memory | at least 15% of the memory is available, as the system reports it |
| Containers | a session that works in a container also needs a place in the container runtime: one per CPU and per GiB of the runtime, whichever is fewer, at least 1 |

When fr cannot read the load, the memory or the container runtime, that reading limits nothing,
and every answer and the command say which one is missing and why.

## Setting the number of slots

Put a whole number of at least 1 in `~/.config/fr/hosts.yaml` (`$XDG_CONFIG_HOME/fr/hosts.yaml`
when that is set):

```yaml
slots: 4
```

A file fr cannot read, or a wrong value (`0`, `"4"`, `2.5`, `true`), stops every reservation and
the command with exit 2 until it is fixed. Other keys of the file are left alone.

## Reading `fr hosts capacity`

The command first asks each runner about its holders and frees the slots of sessions that are
gone. Then it shows the slots and where their number comes from, the load, memory and container
runtime with their limits, every holder with its runner, state and age, and every waiter in order
with its age and what holds it back. `--json` prints the same as data.

A holder's state is one of:

- `present`: the runner lists the session.
- `absent, kept until its launch is over`: the caller has not said its launch ended, so absent
  means "not started yet". After 15 minutes absent ends the slot anyway.
- `silent`: the runner failed to answer, or does not know.
- `cannot be asked here`: the session belongs to another terminal server, or this fr lacks the
  runner. Ask from a terminal of the server it names.
- `server gone`: the terminal server the slot was reserved from no longer runs.

A warning shows when container sessions hold more slots than the container runtime takes.

## A stuck slot

fr frees a slot only when the runner says the session is absent, asked from the terminal server
the slot was reserved from. When a runner cannot say, the command proposes
`fr hosts release <item> --yes`: at once when the terminal server is gone, and after an hour of
silence otherwise. A slot that is only `cannot be asked here` is not stuck: run the command from a
terminal of the server it names.

`fr hosts release <item>` asks the runner again and, without `--yes`, only says what it would do.
It refuses a session that is present and one that can only be asked from another terminal (exit
1). Add `--runner <name>` when two runners hold the same item.

## When the ledger cannot be used

fr then reserves nothing and exits 2, so that a broken file never reads as an empty host.

- **`capacity.json` is broken.** Repair it, or move it aside once the sessions it counts have
  ended. The next reservation starts an empty ledger, so a session that still runs is no longer
  counted and the host can take one too many.
- **The lock cannot be used**, for example on a network filesystem that does not enforce it. Set
  `FR_HOST_CACHE_DIR` to a local directory, the same one for every fr on the host: two
  directories are two counts.
