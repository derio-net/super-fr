---
title: "Dispatch labels and the per-repo plan profile"
tldr: |
  The labels a dispatched phase carries as it moves from queued to done, the gate that stops you dispatching work the runner cannot see, and the optional plan-config file.
standalone_style: broadsheet
covers:
  - packages/fr-dispatch/src/**
  - packages/fr-cncd/src/**
  - packages/fr-herdr/src/fr_herdr/runner.py
  - packages/fr-claude-cloud/src/**
  - packages/fr/src/fr/commands/repos_cmd.py
  - packages/fr/src/fr/repos.py
  - packages/fr/src/fr/labels.py
  - packages/fr/src/fr/item_state.py
  - packages/fr/src/fr/commands/apply_cmd.py
  - scripts/validate-plans.sh
reviewed: 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true; only a gate name in the driver's held line changed (gates-and-queue R29a); 2026-12-15 still true after omp readers (validate_model accepts omp provider/id as OpenCode does; no label or lifecycle change); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-09 still true after quiet-cutover phase 1 (the artifact root is named through one constant in tests and scripts; no behaviour changes); 2026-12-05 still true; a mistyped gate label now holds its gate, a gate label this page does not describe (batch gate-truth-2); 2026-12-01 still true after restart-fresh-sessions phase 1 (the restart summary gains lost names and unreadable ages; no lifecycle change); 2026-11-30 still true after herdr-restart-truth (restart failure reasons only; no lifecycle change); 2026-11-30 still true; 2026-11-30 still true after batch-driver-truth phase 3 (herdr messages the agent pane; 2026-11-28 the validator reads the old plan-config only before fr 9.2 (S1 follow-ups R7); 2026-11-27 board-session-state adds the optional SessionActivity protocol, described above; 2026-11-27 still true, import-only change (plan_ops split); 2026-11-27 still true, isolation/local.py split into modules (#1517), no reader-visible change; 2026-11-25 the plan profile moves to `.fr/plan-config.yaml`, and `fr repos sync` proposes it under quiet and stealth (S1 R9, p4-r9); 2026-11-22 the ready-fr label description now names fr triage admit; 2026-11-20 the two fr-queue labels (release, postmerge-done) are DevOps-stage words to the merge queue, not dispatch labels; 2026-11-17 still true after batch triage-intake (the new ready-fr label is an operator label of triage, not a dispatch label); 2026-11-15 no shipped tick caller; labels.py gained readers for the gate labels of an environment instance (`gate:<gate>@<env>`), which are not dispatch labels and which this page does not describe (tester-gate-walker R4); the lifecycle is unchanged); `fr repos sync` resolves its default manifest from `$HOME` when it runs (R15); the lifecycle is unchanged (triage-hardening). 2026-11-22 gate names, runner status and timestamp refactors preserve this interface. 2026-11-19 a failed dedup lookup hands nothing over (#1499); the cncd symlink refusal (#1501) changes no label; forge-off refusals checked against apply and undispatch
---

# Dispatch labels and the per-repo plan profile

`fr apply --to <runner>` queues a published plan's phases through tracking issues. The
bridge hands ready phases to a runner, which opens one PR for each phase. The walkthrough is in
[fr-dispatch](../explainers/fr-dispatch.md). This page is the reference for what the
labels mean.

## The label lifecycle

A runner is the program that picks up queued phases and works them (the `cncd`
adapter, for one). This repo ships no process that calls `fr_dispatch.tick`. The
deployment that runs a runner supplies that scheduled process, and each call is a tick. A
queued phase carries exactly one lifecycle label. On every tick, the label is derived from the issue and its PRs:

```
fr:ready ──→ fr:in-progress ──→ fr:pr-ready ──→ (issue closed)
   │
   └─ fr:blocked   while phases it depends on are not complete
```

Two more labels are markers, not states. `fr:synced` is the record stamp that says a
phase was handed to the runner, so the phase is never handed over twice. `manual` marks a
human-only phase, which is never routed to an agent. An issue made without `--to` is
tracking-only and carries no lifecycle label.

The runner's dedup snapshot is the second check: before a handover, `tick` asks the runner which phases it
already holds. If the runner cannot answer, `tick` hands over no phase in that tick,
writes no label, and reports each phase as a failure. The next tick asks again.

All of this is what the defaults give you. A repo's forge settings (`.fr/settings.yaml`
on its default branch, `fr settings show`) can switch writes off by kind:

- **`forge.labels: off`**: `tick` writes none of these labels, and not `fr:synced`
  either. The runner's dedup snapshot is then the only thing that stops a second handover
  of a phase. `fr apply --yes` stops (exit 2) and names the setting.
- **`forge.issues: off`**: no tracking issue is made or closed. `fr apply --yes` and
  `fr undispatch --yes` stop (exit 2) and name the setting.

If `tick` cannot read the settings of a repo, it does not write to that repo, and it
reports the failure. It never falls back to the defaults.

## The reachability gate

Under `repo`, `fr apply --yes --to <runner>` stops unless the plan and its spec are merged to the
default branch. The runner works from its own checkout of that branch, so it cannot see
anything that is not there. The command then exits 2 and lists the paths that the runner
cannot reach.

Under quiet the source is `origin/fr`, not the product branch. A plan and its spec
must belong to the same live feature and match the pushed bytes. Discovery excludes
merged features, including squash or rebase merges that have not yet closed out.
A pushed feature with no claim yet waits for `fr run adopt`: it is never dispatched,
`fr apply --to --all` names it on its own line, and discovery logs it and returns it in
`notices`. Naming that plan alone is refused.
An unreadable history, missing input or failed merge check stops dispatch. `cncd`
receives the files, the spec text and the paths on `fr`; the bridge needs no
worktree of that branch. Fetch the default branch, `fr` and `fr-config` before
each pass (`git fetch origin` in a normal clone). The product owns those inputs
even when another repository tracks the issue. New tracking
URLs are committed and pushed on `fr` by `apply`. Under stealth `--to` is refused.

## Optional runner protocols

A runner may implement protocols beside `Runner`: `SessionInspector` (session status),
`SessionNotes` (why a session is blocked) and `SessionActivity`. `SessionActivity` has one
method, `session_background(items)`, and returns the ids of the items whose session is idle
while background work runs. A runner that raises costs the Batches page one note and no
background reading.

## The optional plan profile

A repo can add `.fr/plan-config.yaml` to set the plan filename pattern, the
required headers and the allowed status values. Only `scripts/validate-plans.sh` reads it.
The script falls back to defaults when the file is absent, so a repo works without one.
Before fr 9.2 it also reads the older `plan-config.yaml` below the previous artifact root while the new
file is absent. From fr 9.2 it ignores that file and prints one line that names
`fr migrate artifacts --yes`.
`fr repos sync` writes the new file; under the quiet and stealth placements it proposes it
as a pull request to the configuration branch.

To add the file to several repos that you already have checked out, with no clone:

```bash
fr repos sync owner/one owner/two          # dry-run preview (the default)
fr repos sync owner/one owner/two --yes    # write plan-config.yaml in place
```

fr finds repos through `$FR_REPOS_DIR` or `~/repos/<name>`, or through a manifest at
`$FR_REPOS_MANIFEST` or `~/.config/fr/repos.yaml`. An absent checkout is a warning, not a
failure. With `--yes`, the names that you pass are appended to that manifest, unless you
add `--no-save`. `--force` overwrites a file that already exists. `fr repair` and `fr migrate`
also tidy this file: they remove keys that the toolchain no longer reads.
