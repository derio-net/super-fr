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
  - packages/fr/src/fr/commands/run_ready_cmd.py
  - packages/fr/src/fr/run/ready/**
  - packages/fr/src/fr/run/ticket_source.py
  - packages/fr/src/fr/placement/live.py
  - scripts/validate-plans.sh
reviewed: 2026-12-23 still true, the herdr runner only refuses a tab listing it cannot read (#2187); 2026-12-23 `fr run ready`, its two answers, the three reasons a run is not offered, its exit codes and `RunSource` (#2186); 2026-12-23 still true; runners may declare the harnesses they start, with no dispatch change (batch-station-bindings); 2026-12-21 the forge settings are read from `fr-config` under quiet and the default branch under `repo`; `.fr/plan-config.yaml` is named in its configuration space, and the sync example says what `--yes` does per placement (docs-placement-accuracy); 2026-12-19 a first assignment must open with the header naming the pinned commit; the pin binds trackers and the runner for the whole plan, reads strictly, keeps one pull request, and reports per-plan JSON states; quiet dispatch is pinned (D28); the pin on fr-config, what it binds and when a tick refuses; 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true; only a gate name in the driver's held line changed (gates-and-queue R29a); 2026-12-15 still true after omp readers (validate_model accepts omp provider/id as OpenCode does; no label or lifecycle change); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-09 still true after quiet-cutover phase 1 (the artifact root is named through one constant in tests and scripts; no behaviour changes); 2026-12-05 still true; a mistyped gate label now holds its gate, a gate label this page does not describe (batch gate-truth-2); 2026-12-01 still true after restart-fresh-sessions phase 1 (the restart summary gains lost names and unreadable ages; no lifecycle change); 2026-11-30 still true after herdr-restart-truth (restart failure reasons only; no lifecycle change); 2026-11-30 still true; 2026-11-30 still true after batch-driver-truth phase 3 (herdr messages the agent pane; 2026-11-28 the validator reads the old plan-config only before fr 9.2 (S1 follow-ups R7); 2026-11-27 board-session-state adds the optional SessionActivity protocol, described above; 2026-11-27 still true, import-only change (plan_ops split); 2026-11-27 still true, isolation/local.py split into modules (#1517), no reader-visible change; 2026-11-25 the plan profile moves to `.fr/plan-config.yaml`, and `fr repos sync` proposes it under quiet and stealth (S1 R9, p4-r9); 2026-11-22 the ready-fr label description now names fr triage admit; 2026-11-20 the two fr-queue labels (release, postmerge-done) are DevOps-stage words to the merge queue, not dispatch labels; 2026-11-17 still true after batch triage-intake (the new ready-fr label is an operator label of triage, not a dispatch label); 2026-11-15 no shipped tick caller; labels.py gained readers for the gate labels of an environment instance (`gate:<gate>@<env>`), which are not dispatch labels and which this page does not describe (tester-gate-walker R4); the lifecycle is unchanged); `fr repos sync` resolves its default manifest from `$HOME` when it runs (R15); the lifecycle is unchanged (triage-hardening). 2026-11-22 gate names, runner status and timestamp refactors preserve this interface. 2026-11-19 a failed dedup lookup hands nothing over (#1499); the cncd symlink refusal (#1501) changes no label; forge-off refusals checked against apply and undispatch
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
tracking-only and carries no lifecycle label. Under `repo` the `runner:<name>` label picks
each phase's runner, so phases of one plan may go to different runners. Under quiet the
plan's dispatch pin (below) names the one runner for the whole plan. Only that runner takes
its phases, whatever `runner:<name>` label an issue carries.

The runner's dedup snapshot is the second check: before a handover, `tick` asks the runner which phases it
already holds. If the runner cannot answer, `tick` hands over no phase in that tick,
writes no label, and reports each phase as a failure. The next tick asks again.

All of this is what the defaults give you. A repo's forge settings can switch writes off by
kind. They are in `.fr/settings.yaml`, on `fr-config` under quiet and on the default branch
under `repo` (`fr settings show`):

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

Under quiet the source is `origin/fr`, not the product branch, and dispatch also needs a
merged dispatch pin (below). A plan and its spec
must belong to the same live feature and match the pushed bytes. Discovery excludes
merged features, including squash or rebase merges that have not yet closed out.
A pushed feature with no claim yet waits for `fr run adopt` and is never dispatched.
`fr apply --to --all` names it on its own line. Discovery logs it and returns it in
`notices`. Naming that plan alone is refused.
An unreadable history, missing input or failed merge check stops dispatch. `cncd`
receives the files, the spec text and the paths on `fr`; the bridge needs no
worktree of that branch. Fetch the default branch, `fr` and `fr-config` before
each pass (`git fetch origin` in a normal clone). The product owns those inputs
even when another repository tracks the issue. New tracking
URLs are committed and pushed on `fr` by `apply`. Under stealth `--to` is refused.

### The dispatch pin (quiet)

Under quiet a runner takes a plan only under a **dispatch pin** merged on `fr-config`,
at `.fr/dispatch-pins/<feature>--<plan>.yaml`. `fr apply --to <runner> --yes` proposes it
as a pull request through the configuration branch's usual change path. It honours
`git.pr: ask`. Until the pin merges, it queues, creates and tracks nothing, and exits 2.
`--format json` gives each plan's `state` (`pending`, `failed`, `applied`), `cause` and
`pr`. The pin holds `fr_dispatch_pin: 1`, `repo`, `feature`, `plan`, `runner`,
`unit: phase` and `phases`. It also holds the applied `origin/fr` `commit`, the plan
`directory`, the `spec` path and a `digest`. Last come the `author` login and `trackers`:
each phase's tracking issue at the commit, or null. It is read with a loader that refuses a repeated key, and each field
must have its exact type (`true` or `1.0` is no `1`). The digest covers the spec's bytes,
every non-phase file of the plan folder, and each phase file without its `tracking_issue`
and `state` block. The commit is the oldest commit, within the last 500 on `origin/fr`'s
first-parent line, whose inputs still have that digest and trackers. The change branch is
named by every field but the commit. So an open pull request for the same pin is reused
after progress, after `fr-config` moved, or after another pin merged. Before reuse, fr checks
that its head changes only the pin file, on an ancestor of `fr-config`. It also checks that its
commit holds the same inputs and trackers. A merged new pin for the plan replaces the old one,
whichever runner either names.

`fr apply --yes`, `discover_plans` and every `tick` read it again, with no answer kept
from an earlier call, in this order:

1. the default branch, `fr` and `fr-config` are as current as origin's (else fetch);
2. `fr-config` is enforced on the forge. That means a pull-request rule with a review that
   a later push cannot keep, no force-push and no deletion. Unprotected, unknown or
   unreadable holds every plan of the repo (metric `unprotected`, subject `fr-config`);
3. the pin exists and parses in the current format;
4. it names this repo, feature, plan, runner and `unit: phase`, and the plan's paths;
5. its commit is on `origin/fr`, the bytes there hash to its digest and hold exactly its
   phases and trackers;
6. the inputs on `origin/fr`'s tip still hash to its digest;
7. each phase's tracker on the tip is the one the pin binds. That is the tracker at the
   commit. For a phase untracked there, it is the first one written after it on
   `origin/fr`. That tracker must be in the plan's target repo at the commit, authored by
   `author`. It must be open with the header apply renders under this pin
   (`fr.render.tracking_header`). That header is the plan line `fr@<pin commit>:<folder>`
   and fr's marker for the phase, in place. No other marker may be in the body. Any later
   change, a cleared tracker included, holds the whole plan. So no dependant runs on a
   relinked predecessor.

A failure at 3 to 7 refuses that plan (metric `unpinned`, subject `dispatch pin`) and
names the command that re-authorizes it. The plan a tick dispatches carries the bytes at
the pinned commit. The work item's plan and phase are read from them. `cncd` receives
those files and spec with `source_commit`. Item inputs name that commit as their `ref`,
and the issue body links the plan and spec there. Eligibility and the tracker come from
`origin/fr`'s tip, whose progress never reaches a runner. A retained item stays reachable
while only progress moves the tip (`check_reachable` reads the pinned commit) and is
refused once its execution inputs change. Quiet `discover_plans` needs `runner=`, the name
a pin binds.

An enforced `fr-config` shows that a rule is in force, not who approved a pin. The pin is
authority only while the operator keeps a reviewed `fr-config` baseline and no bypass
actor on its ruleset. The configuration app must only open pull requests, and a person
must review and approve each pin pull request.

## Ready tickets of every run

`fr run ready` lists every live run of the repo's own placement, and each stealth run that
has a workspace on this host. It works from the base clone and from any workspace of the repo.
For each run it gives the next ticket (step and phase) and the ticket's station. It also gives
two answers, each with the reason when it is no:

- **here**: this host has the run's workspace, not behind the published state, and the ticket
  does not wait.
- **elsewhere**: the cursor, every input and the product code are published, this host
  holds nothing newer of the run, and the ticket does not wait. A stealth run never starts
  elsewhere.

The next ticket is the one `fr run status --json` gives. A run with no workspace here is
decided from what is published: the placement branch and the product branch as last
fetched. So is a run whose workspace here is behind that. It does not start here until this
checkout is brought up to date. A run is live while a
branch claims its feature and the feature has not merged (under `repo`, until the default
branch holds its cursor). A delivered run is not a row: the last line counts and names
those that wait for their merge.

A run is listed but never offered when its workflow is schema 1, when it is paused, or when
it is solo. Every run is solo until station staffing exists, so nothing is offered yet.
`RunSource` (`fr_dispatch.run_source`) is the `Source` that yields the offered tickets as
run items.

A run that cannot be read or judged is named under `Unreadable` with the reason, and it is
not in the list. Examples:

- a published cursor written by a newer fr;
- an input (a spec, a plan) that is missing or changed since the ticket was issued;
- a workflow fr does not know;
- two live runs of one id.

Product code that moved is no input: that run stays in the list and says so.

What only this host cannot read hides no published run of the repo's own placement. fr names a
workspace under `Unreadable` in these cases:

- its directory is gone;
- it has another branch checked out, or none (a rebase);
- it was set up under another placement;
- its own copy of the cursor cannot be read.

Its run is still listed as published: `here` is no, with that reason, and `elsewhere` may be
yes. The command then lists a run that was never published from what this host has. Under `repo` that is
the workspace's local branch, under quiet the `fr` checkout. A stealth run
is found through its workspace alone. One whose workspace directory is gone is named and not
listed. Commits of a local branch that were not pushed count as newer state of this host with
or without a workspace.

The command never migrates an artifact, so one an older fr wrote is read as it is or named. A
run below the old artifact root is named; in a checkout with that root alone the command exits 2.

The command first fetches the origin's branches and each stealth run's tracking branch. It
moves remote-tracking refs and nothing else, and prunes none. A branch gone from the
origin counts as not published. Git holds no ref `topic` beside
`topic/x`, so such a leftover ref may keep another branch out. The command names that branch with the
command that removes the ref.

Anyone who can push names the origin's branches. So fr reads a ref only while it holds the
commit the origin reported. It names each of these branches and reads none of them:

- one that moved meanwhile;
- one named `HEAD`, or with a name that is not UTF-8;
- where the filesystem ignores case, two branches whose names differ in case alone, and a
  `Feat` beside `feat/x`. Of `FR` and `fr` that is `FR` alone, and the same goes for
  `fr-config` and the default branch.

The command exits 2 when `fr`, `fr-config` or the default branch does not hold the reported
commit.

What one branch may cost has a limit, and fr names what goes past it:

- Under `repo`, a branch may hold 200 cursors that the default branch does not, with
  1,000,000 bytes in total. Past that, fr reads none of them.
- A run's branch or feature may have 20,000 artifact files and directories, with 200 MB in
  total.
- Once the runs of one branch took 60 seconds to judge, fr judges no more of them.

`--no-fetch` reads the last fetch as git lists it and starts no git network process. Where the
filesystem ignores case, git may list `feat/y` as `Feat/y`, beside `Feat/x`. Such a branch then
counts as not published. fr still asks the forge which branches merged, and names a run it gave
no answer for. `--json` prints the same as data.

The exit codes:

- 0: fr read everything.
- 1: fr could not read a run, a workspace or a record. It names each under `Unreadable`.
- 2: fr could not fetch the origin, or cannot read the placement branch or the default history.

## Optional runner protocols

A runner may implement protocols beside `Runner`: `SessionInspector` (session status),
`SessionNotes` (why a session is blocked) and `SessionActivity`. `SessionActivity` has one
method, `session_background(items)`, and returns the ids of the items whose session is idle
while background work runs. A runner that raises costs the Batches page one note and no
background reading.

`fr hosts check` reads three things off the runner's class. It does not build the runner.

- `capabilities`, which every runner declares.
- `harnesses`, which is optional: the fr harness ids it can start.
- `SessionMessenger`: the method `message(item, text)`, which sends text to a session.

Declare the first two on the class. The check refuses a binding whose runner has no
`capabilities` there or no `SessionMessenger`.

## The optional plan profile

A repo can add `.fr/plan-config.yaml` to set the plan filename pattern, the required headers
and the allowed status values. The file is in its configuration space: on `fr-config` under
quiet, and `fr settings paths` prints it as `FR_PLAN_CONFIG_FILE`. Only
`scripts/validate-plans.sh` reads it.
The script falls back to defaults when the file is absent, so a repo works without one.
With no file argument it validates the plans directories that `fr settings paths` names. It
reads `docs/fr/` in the checkout only under the `repo` placement or outside a git repo. When
fr cannot name the placement and `origin/fr-config` or `origin/fr` was fetched, it validates
no product plans. It prints one line that says so and exits 0.
Before fr 9.2 it also reads the older `plan-config.yaml` below the previous artifact root while the new
file is absent. From fr 9.2 it ignores that file and prints one line that names
`fr migrate artifacts --yes`.
`fr repos sync` writes the new file; under the quiet and stealth placements it proposes it
as a pull request to the configuration branch.

To add the file to several repos that you already have checked out, with no clone:

```bash
fr repos sync owner/one owner/two          # dry-run preview (the default)
fr repos sync owner/one owner/two --yes    # write it in place (repo), or open the pull request (quiet, stealth)
```

fr finds repos through `$FR_REPOS_DIR` or `~/repos/<name>`, or through a manifest at
`$FR_REPOS_MANIFEST` or `~/.config/fr/repos.yaml`. An absent checkout is a warning, not a
failure. With `--yes`, the names that you pass are appended to that manifest, unless you
add `--no-save`. `--force` overwrites a file that already exists. `fr repair` and `fr migrate`
also tidy this file: they remove keys that the toolchain no longer reads.
