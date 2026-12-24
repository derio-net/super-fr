---
title: "fr-dispatch: Handing Phases to a Machine That Works Alone"
date: 2026-11-11
draft: false
tldr: |
  Dispatch turns a plan's phases into GitHub issues a runner can pick up, and keeps
  those issues in step with the plan as it changes. A runner takes the queued phases
  through one shared contract, so the steps are the same for every runner.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr-dispatch/skills/fr-dispatch/SKILL.md
  - packages/fr/src/fr/commands/apply_cmd.py
  - packages/fr/src/fr/commands/undispatch_cmd.py
  - packages/fr-dispatch/src/**
  - packages/fr-cncd/src/**
  - packages/fr-herdr/src/fr_herdr/runner.py
  - packages/fr-claude-cloud/src/**
reviewed: 2026-12-23 still true, the herdr runner only refuses a tab listing it cannot read (#2187); 2026-12-23 still true; `RunSource`, the run-state `Source`, is described in dispatch-lifecycle (#2186); 2026-12-23 still true; runners may declare the harnesses they start, read off the class by `fr hosts check` (batch-station-bindings); 2026-12-21 the worked example names the plan by its id under quiet first and by its folder under `repo`; the tracking writeback, the archive hint, the settings file and "needs the plan and spec merged first" say which placement they mean (docs-placement-accuracy); 2026-12-19 a first assignment must open with the header naming the pinned commit; the pin also binds each phase's tracker and the runner for the whole plan; quiet dispatch is pinned (D28); apply proposes a dispatch pin on fr-config, discovery and every tick verify it afresh, runners get the pinned bytes; 2026-12-16 herdr-core-runner, a fourth adapter, herdr-core, starts whole-run sessions in hc terminals; 2026-12-15 still true after omp readers (validate_model accepts omp provider/id; the dispatch flow is unchanged); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-08 still true; the dispatch skill names the archive by the command that resolves it, not by a path (metadata-off-product-branch R19); 2026-12-01 still true after restart-fresh-sessions phase 1 (the restart summary gains two defaulted fields, lost names and unreadable ages; the runner protocol is otherwise unchanged); 2026-11-30 still true after herdr-restart-truth (a restart failure reason names its recovery; the runner protocol is unchanged); 2026-11-30 still true after batch-driver-truth phase 3 (herdr messages the agent pane and a restart restores the name; the runner protocol is unchanged); 2026-11-27 board-session-state adds the optional SessionActivity protocol, described above; 2026-11-27 still true, import-only change (plan_ops split); 2026-11-27 still true, isolation/local.py split into modules (#1517), no reader-visible change; 2026-11-22 gate names, runner status and timestamp refactors preserve this interface. 2026-11-19 the dedup failure reason (#1499) and the cncd symlink refusal (#1501); 2026-11-15 no shipped tick caller; preflight reasons; issues stranded on the removed VK runner
---

<!-- site:illustration up-robots -->

## Why does the plan stay the source of truth?

You wrote a plan. Now you want something else, a runner on another machine, to work on
its phases while you do something different. fr's answer is the GitHub issue. Each phase
of a plan becomes one issue. Its body embeds the spec link, the plan's prose and the
phase's own YAML, and its labels say where it stands. A runner watches for issues
labelled as queued for it.

fr stores nothing twice. The plan files are the truth. fr computes the issue body and
labels from them on demand, and compares them with what GitHub actually shows. One
command, `fr apply`, does the render, the observe, the diff and the mutations. The same
command handles first creation, incremental updates and ongoing reconciliation. There is
no separate "first dispatch" verb.

You reach for it when you want a plan's phases tracked as issues, queued to a runner, or
brought back in line after you edited the plan. This is a different path from
[fr-goal](01-fr-goal.md), which runs a whole feature to one pull request in one
workspace. Dispatch is for phase-sized work handed to someone or something else.

## A worked example

In a quiet repository, name the plan by its id, or by its folder below `$FR_PLANS_DIR`
(`fr settings paths --shell`):

```bash
fr status 2026-11-webhook-limiter--implement
fr apply  2026-11-webhook-limiter--implement
```

Under the `repo` placement, name it by its folder on your branch:

```bash
fr status docs/fr/plans/2026-11-11-webhook-limiter
fr apply  docs/fr/plans/2026-11-11-webhook-limiter
```

`fr status` is the read-only audit. A locally complete plan shows "would refuse create":
it is done, so close it out (under `repo`, archive it) instead of dispatching it. `fr apply`
with no flag is a **dry
run**. It lists what it would do: ensure labels, create an issue, edit labels, edit a
body, set a state. Read the preview, then act.

Under `repo`, merge the plan and spec to the default branch first. The runner works
from its own checkout of it. Otherwise this exits 2:

```bash
fr apply docs/fr/plans/2026-11-11-webhook-limiter --to cncd --yes
```

`--to cncd` queues the phases. It adds `fr:ready` and `runner:cncd` labels, checks the
runner name against the registered runners, and enforces the reachability gate. It also
refuses a runner that does not take phases, before it calls the forge (see "Which runners
are there?" below). `--yes` applies.
Afterwards fr prints the URLs of the issues it created. Under `repo` it stages the
`tracking_issue` line into each affected phase file.

Under `repo`, commit and push that change, and name the issue URLs in the
commit body. Then the runner's checkout can see them, and you have a trail if a dispatch
turns out to be wrong.

Under **quiet**, push the plan and spec to the `fr` branch instead. Fetch the
default branch, `fr` and `fr-config` in both the queueing and bridge checkouts:

```bash
git fetch origin
fr apply 2026-11-webhook-limiter--implement --to cncd   # preview
fr apply 2026-11-webhook-limiter--implement --to cncd --yes
```

Use the plan id or its folder, or `--all` for every live plan. The product checkout
needs no run cursor. The folder and its spec must match the pushed files together:
if they differ, push the changes with `fr push` first. The command records new issue
URLs on `fr` and pushes them itself. If publication fails, fix the reported problem
and repeat the same command. It looks for the issues it already created before it
creates any more. A quoted or ambiguous marker is not proof of ownership: check
the named issues before retrying. Plans awaiting adoption are skipped by `--all`.
A stale default or placement ref stops the write; fetch and preview again.
The bridge reads the pushed plans without checking out `fr` and
dispatches only after it can see the tracking URLs. Stealth does not support `--to`.

### Under quiet, a reviewed pin authorizes the dispatch

Anyone who can push to `fr` can change a plan, and `fr` takes pushes without review. So
under quiet a runner never works from whatever `fr` holds when it ticks. The first
`fr apply <plan> --to <runner> --yes` proposes a **dispatch pin** instead: a pull request
to the protected `fr-config` branch that adds `.fr/dispatch-pins/<feature>--<plan>.yaml`.
It queues nothing, creates no issue and writes no tracking, and it exits 2 with the pull
request's URL (`--format json` reports each plan as `pending`, `failed` or `applied`, with
the cause and the pull request). Once a person reviews and merges the pin, fetch and run
the same command again: it queues the phases. Running it while the pull request is open
reuses that pull request, even after `fr-config` moved or `fr` recorded more progress.

The pin names exactly what is authorized:

```yaml
fr_dispatch_pin: 1
repo: example/work                      # the product repository
feature: 2026-11-webhook-limiter
plan: 2026-11-webhook-limiter--implement
runner: cncd                            # the one runner it binds
unit: phase
phases: [1, 2, 3]                       # the phases the runner may take
commit: 4b1f…                           # the origin/fr commit applied
directory: features/2026-11/webhook-limiter/plans/implement
spec: features/2026-11/webhook-limiter/spec.md
digest: sha256:9c0e…                    # the spec and each phase's execution inputs
author: octo-operator                   # whose issues may track a phase untracked here
trackers:                               # each phase's tracking issue at that commit
  1: https://github.com/example/work/issues/41
  2: null
  3: null
```

A reviewer approves a pin by reading the plan folder and the spec **at that commit**
(`git show <commit>:<directory>/…`): those bytes, and nothing newer, are what the runner
receives, and the trackers listed are where the work is tracked. `fr apply --to <runner>`
without `--yes` previews the same fields and says whether a merged pin already matches.

A tracker is routing, not progress. A phase tracked at the pinned commit keeps that issue.
A phase untracked there takes the first issue written for it on `fr` after the pin, and
only one that `fr apply` created under the pin: in the plan's target repo (its `_meta.yaml`
at that commit), authored by the pin's `author`, and opening with the header apply writes
under this pin: the plan line `📋 Plan: fr@<commit>:<folder>` naming the pinned commit and
fr's marker for that phase, in place. An issue made for an older pin, or one that only
carries the marker somewhere in its body, proves nothing.
A tracker that changes afterwards, is cleared, or points elsewhere holds the whole plan,
so neither the phase nor any phase that depends on it runs, until a fresh
`fr apply --to --yes` proposes a pin that names the new tracker.

Every tick checks the pin again, from scratch. It refuses, naming the reason, when:

- `fr-config` is not protected by a rule that requires a reviewed pull request, or the
  forge cannot say (unprotected, unknown and unreadable all hold dispatch);
- the plan has no pin, or the pin is in an older format, unreadable, or names another
  repo, feature, plan, runner or phase set;
- the pin's YAML repeats a key or a field has the wrong type (`true` or `1.0` is no `1`);
- the bytes at the pinned commit do not hash to the pin's digest or hold other trackers
  (the pin was edited), or the commit is not on `origin/fr`;
- the plan or the spec on `origin/fr` changed since the commit applied;
- a phase's tracker is not the one the pin binds (above).

The digest leaves out a phase's `tracking_issue`, bound as above, and its `state` block
(step ticks, notes, completion): fr's own progress, which can change on `fr` while the pin
holds and never reaches a runner. Any other change to the folder or the spec needs a fresh
`fr apply --to --yes`, which proposes a new pin for the new bytes. A merged new pin
replaces the old one: the plan runs under the newest pin only. A pin removed or changed
on `fr-config` stops the next tick; no earlier pin, issue label or marker stands in for it.

`fr-config` being protected proves that a rule is in force, not who approved a given pin.
The pin is only as good as these operator prerequisites:

- a trusted `fr-config` baseline: review what the branch held when the ruleset was added,
  since content pushed before it was never reviewed;
- no bypass actor on the `fr-config` ruleset (fr cannot see bypass lists);
- the configuration app, if installed, only opens pull requests and never approves them;
- a human reviews and approves each pin pull request.

## How does tracking differ from queueing?

Plain `fr apply` is **tracking only**: it records attribute labels so GitHub mirrors the
plan, and queues nothing. Queueing is explicit, with `--to <runner>`. Under `repo` the
runner choice lives on the issue as a label, never in the plan files, and mixing runners
per phase is legal. Under quiet the dispatch pin binds one runner to the whole plan: the
`runner:<name>` label still marks the issues, but only the pinned runner takes them, and
queueing to another runner means a fresh `fr apply --to <other> --yes` and a new pin, which
replaces the old authority. To take a phase back, `fr undispatch <plan-dir> --yes` closes
the issues (reason: not planned) and nulls the tracking fields. Without `--yes`, it
previews. Under quiet, a cleared tracker is a changed one, so the next `fr apply --to
--yes` proposes a new pin before it creates another issue.
`apply` checks every proposed GitHub close before it writes. Both the `undispatch`
preview and `--yes` check one phase at a time. An open child or an unreadable child list leaves that
phase's issue and tracking field in place; other phases can still be closed and
cleared. Resolve the blocker and rerun the command.

The issue then moves through labels that fr derives from what GitHub shows:

- `fr:blocked` while a phase it depends on is not complete;
- `fr:ready` with no assignee and no open PR;
- `fr:in-progress` with an assignee or a draft PR;
- `fr:pr-ready` with an open, non-draft PR;
- closed once the plan records completion *and* fr observes a merged PR.

A `[manual]` phase closes once its completion records a time and a note, with no PR. That
is why `fr apply` is safe to run before a PR merges: it can only set `pr-ready` then.

A repo can opt out of these writes in its `.fr/settings.yaml`, in its configuration space
(on `fr-config` under quiet). Under `forge.issues: off`
or `forge.labels: off`, `fr apply --yes` refuses with exit 2, and the dry run warns that
it would. Under `forge.issues: off`, `fr undispatch --yes` refuses with exit 2 too. The
bridge skips each kind of write (labels or issues) that is off for the repo. See
[the dispatch lifecycle reference](../reference/dispatch-lifecycle.md).

## What do you check before you dispatch?

1. **Audit** with `fr status <plan-dir>`. Spec rows marked Unreachable for plans that
   exist locally are stale references; `fr repair --yes` normalises them.
2. **For a plan never dispatched, look for work that already landed.** Search the target
   repo for merged pull requests that match the plan's slug, and read the file at each
   deliverable path. If the work is there, stop and reconcile with the operator. This
   check exists because a plan with nothing ticked once had fifteen merged PRs behind it.
3. **Publish the plan and spec first.** Under quiet, push both to `fr` as above.
   Under `repo`, a remote runner pulls the repo, so `fr apply --yes
   --to` refuses (exit 2, listing the unreachable paths) unless both are on the default
   branch. Open a PR for spec and plan, merge it, and make the dispatch writeback a
   second, small PR. If you have never run `git remote set-head origin --auto`, `apply`
   tells you to.

## What do the exit codes mean?

| Exit | Meaning | What to do |
|---|---|---|
| 0 | success, or nothing to change | relay any issue URLs |
| 2 | usage error, completion-guard refusal, legacy layout, or (quiet) a dispatch pin proposed or refused | read the message; a finished plan is archived (`fr archive`, under `repo`) or closed out (under quiet), `--force` to override, `fr migrate dirs --yes` for the layout; under quiet, get the pin pull request reviewed and merged, then fetch and rerun |
| 4 | forge CLI or network failure | check the forge CLI's auth and retry |
| 5 | the plan failed to parse | inspect the plan files |

`fr apply --format json` gives the machine-readable form, and an empty diff means in sync.

## How does a runner take a queued phase?

The runner is the autonomous consumer of queued phases. The framework half is the
`fr_dispatch` package. Its `tick` function discovers the eligible items and hands each one
to a runner through the `Runner` protocol. Runners register through the `fr.runners`
entry-point group, so adding one edits no existing package.

`tick` is a library function, not an `fr` command, and super-fr ships nothing that calls
it. The deployment that runs a runner supplies the scheduled process that calls
`fr_dispatch.tick`. `fr apply --to` and `fr triage batch dispatch` call other parts of
`fr_dispatch` (its runner registry, item graph and reachability gate). `fr hosts check` reads
the runner registry.

When a queued phase sits still, work through these, in order:

1. **Is anything calling `tick`?** If your scheduled process passes `tick` a metrics
   pusher, `tick` stamps a heartbeat gauge, `<namespace>_heartbeat_last_success_timestamp`, at the end of each
   tick. Each failure increments `<namespace>_failure_total` with a `reason`: `preflight`,
   `dedup`, `repo_gate`, `unknown_repo`, `unit_mismatch`, `backend_error` or `gh_error`. Plan
   discovery adds `stale_artifact` for a plan whose files this `fr` cannot read. Under quiet,
   a refused read of `origin/fr` is labelled by its cause: `forge_off` when the repo's
   settings forbid the issue and label writes, `gh_error` when the forge could not be read,
   `settings` when the settings could not, and `stale_artifact` for the pushed inputs. A
   plan refused for its dispatch pin counts `unpinned`, and an unverified `fr-config`
   counts `unprotected` (see "Under quiet, a reviewed pin authorizes the dispatch"). Quiet
   discovery needs the runner's name (`discover_plans(repo, gh, runner=...)`), because a
   pin binds one runner.

   `preflight` means the whole tick was refused before dispatch: a missing required
   capability or tracker state, or the runner's own preflight (for example `cncd` with no
   `CNCD_URL`). `unknown_repo` means the runner refused the item, usually because of its
   repo. `unit_mismatch` means an issue has the label of a runner that never takes that
   unit. `fr apply --to` refuses that up front, so look for labels set by hand or by an
   older `fr`.

   `dedup` means the runner could not say which items it already holds, so `tick` handed
   nothing over that tick and tries again on the next one. Guessing "none" would hand the
   same phase over twice.

   A `backend_error` from `cncd` that names a symlink means the plan folder holds a link.
   `cncd` sends the folder's files to its server, and it refuses a link because it would
   send whatever the link points to. Replace the link with the file.
2. **Is the phase eligible?** `fr status <plan-dir>`. A phase dispatches only when its
   rendered labels say ready-but-not-synced, it has a `tracking_issue`, and plan and spec
   are on the default branch (`repo`) or together on `origin/fr` under a merged, matching
   dispatch pin (quiet). A merged
   feature is not eligible even if close-out is still pending. If fr cannot tell
   whether it merged, check the reported Git history or forge read before retrying.
3. **Dispatched in error?** `fr undispatch <plan-dir> --yes` closes the issues. It leaves
   the runner's own records alone: reaping them is the runner's job.
4. **Was the issue queued to the VK runner?** That runner was removed, so nothing picks up
   an issue that still carries its runner label. Queue them to a runner that remains with
   `fr apply <plan-dir> --to <runner> --yes`, which swaps the label, or close them with
   `fr undispatch <plan-dir> --yes`. If an issue also carries `fr:synced`, remove that
   label too, or the new runner skips it as already handed over.

## Which runners are there?

The repo ships four adapters. `cncd` (a control plane that keeps a ledger of phases)
takes phases, so it is the one `fr apply --to` queues to. `herdr`, `herdr-core` and
`claude-cloud` take whole runs only, so `fr apply --to` refuses them. The triage batch driver
uses those three to start whole-run sessions. `herdr-core` starts them in terminals of
herdr-core, the newer herdr, whose CLI is `hc`. See [fr-triage](fr-triage.md), the [herdr
guide](../herdr-control-sessions.md) and the [cloud guide](../cloud-setup.md).

Beside the runner itself, a runner may add small optional protocols. `SessionInspector` reports
each session's status, and `SessionNotes` says why a session is blocked. `SessionActivity`
says which idle sessions still have background shells, monitors or subagents running. The
Batches page uses it to show `waits for background`. The herdr runner implements it by
reading the screen of each idle Claude pane; a runner without it simply reports none.

[`fr hosts check`](../stations.md) reads a runner without starting it. So a runner declares
`capabilities` on its class, and may declare `harnesses` there: the harnesses it can start,
in fr's ids (`claude-code`). The check refuses a binding whose runner sets `capabilities`
only when it is built. It also refuses a runner without `SessionMessenger`, the protocol that
sends text to a session (`message(item, text)`), so `cncd` cannot staff a station.

## What does dispatch not do?

- A runner's bridge never creates issues (only `fr apply --yes` does, at an operator's
  command), and never implements work itself.
- Dispatch needs the plan and spec published first: merged to the default branch under
  `repo`, pushed to `fr` and pinned under quiet. That is a feature: the runner works from
  its own checkout.
- Operating a runner is not queueing to it, and neither is implementing the phase. See
  [fr-brainstorming-and-plan](fr-brainstorming-and-plan.md) for what the executor does.

## Where do you go next?

- [fr-progress](fr-progress.md) for the read-only audit commands.
- [fr-brainstorming-and-plan](fr-brainstorming-and-plan.md) for authoring the plan you
  dispatch.
