---
title: "fr-progress: Where Does This Plan Stand?"
date: 2026-11-11
draft: false
tldr: |
  A plan is a folder of facts, so "how far along is it" is a computed answer, not
  something to keep in sync. fr-progress is the set of read-mostly commands that
  compute it, plus the checks to run before you touch the planning tree by hand.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-progress/SKILL.md
  - packages/fr/src/fr/commands/status_cmd.py
  - packages/fr/src/fr/commands/spec_cmd.py
  - packages/fr/src/fr/commands/archive_cmd.py
  - packages/fr/src/fr/commands/repair_cmd.py
reviewed: 2026-12-21 under stealth the merge is recorded on the tracking branch (review p4-r8); 2026-12-21 the buckets, the one-plan example, the hand-edit preflight and the archive section lead with quiet, where a plan merges when its feature's branch did, is named by its id, and is recorded with `fr archive --branch` or closed out with `fr closeout feature`; the `git mv` archive is the `repo` case (docs-placement-accuracy); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-08 metadata-off-product-branch phase 3, `fr status` lists the owed artifacts of every merged feature and prints `fr archive --branch <branch>` for a plan whose artifacts live on the fr branch; one sentence added; 2026-11-30 closeout-across-release phase 2, still true; the archive and journal command changes touch no step described here; 2026-11-28 still true; `fr repair` reads the old plan-config as a mover at every version (S1 follow-ups R3), no reader-visible change here; 2026-11-27 ci-hygiene retired the spec-status workflow; the sentence naming it is gone; 2026-11-27 still true, isolation/local.py split into modules (#1517), no reader-visible change; 2026-11-25 still true; `fr archive` and `fr repair` read the memory ref and the plan format through the configuration space (S1 R9), with no change a reader sees; 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; 2026-11-18 still true; the owed-followups batch only makes fr archive refuse unknown states (a symlinked live root, an unreadable default ref, an unreadable open-issue listing), which the page does not detail. 2026-11-16 owed-archive-side-effects phase 3, the page now describes `fr archive --dry-run` and its two refusals. 2026-11-15 phase 1, a refused archive writes nothing (page now says so); fr status's open count now includes local rows that are debt, which the page does not detail (spec 2026-11-14-acceptance-local-status)
---

<!-- site:illustration up-conveyor -->

## Why is there nothing to sync?

Most trackers keep a second copy of the truth and then spend effort reconciling it with
the first. fr does not. A plan's `_meta.yaml` and per-phase `NN.yaml` files are the
source of truth, and fr computes every projection (a GitHub issue's body, its labels and
state, a row in the spec's plan table) on demand. When you want to know where things
stand, a command reads the files and, where relevant, the forge, and tells you.

You reach for these commands to answer "what is in progress", "is this plan done and
merged", "has GitHub drifted from the plan", and to clean up once work has shipped.

## What does a worked example look like?

You return to a repo after a week and want to know what is going on:

```bash
fr status
```

With no argument it fetches, then sorts every plan into four buckets, judged against the
default branch on the remote:

- **merged but not archived**, each listed with the exact `fr archive` line to run;
- **merged with manual phases still open**;
- **complete locally but not yet on the default branch**;
- **in progress**.

Under quiet and stealth a plan counts as merged when its feature's branch has merged into
the default branch, and as archived once the merge is recorded on the placement branch
(`fr` under quiet, the tracking branch under stealth), by
`fr archive --branch <branch>`, the line the bucket prints, or by `fr closeout feature`.
Under `repo` a plan counts as merged only
when every agentic phase is complete *on the default branch*. Ticks that exist only on
your machine never count. If you see `merge state unknown`, there is no remote-tracking
default ref: try `git fetch` or `git remote set-head origin -a`.

One plan in more detail, by its id under quiet (`fr status` lists it) or by its folder
under `repo`:

```bash
fr status <plan-id>                 # quiet and stealth
fr status docs/fr/plans/<slug>      # repo
```

That prints a per-phase table, any completion-guard refusals, drift warnings and an
archive nudge. It never mutates anything, though it may update remote-tracking refs with
a fetch.

## Which commands are there?

| You want | Run |
|---|---|
| Every plan, bucketed | `fr status` |
| One plan's detail | `fr status <plan-dir>` |
| One spec's rollup | `fr spec status <spec-path>` |
| Every spec's rollup | `fr spec status --all` |
| What GitHub would change | `fr apply <plan-dir>` (dry run) |
| Mark a step done | `fr plan edit <plan-dir> --tick P<n>.T<n>.S<n>` |
| Mark a phase done | `fr plan edit <plan-dir> --complete-phase N` |
| Acceptance debt | `fr acceptance status` |

`fr spec status` prints Markdown: per-plan state (Not Started, In Progress, Complete,
Missing or Unreachable), step and phase counts and a total. Plans in another repo resolve
through the GitHub contents API; `--no-gh` keeps it local, and those rows then read
`Unreachable`.

`fr apply` is where drift shows. Without `--yes` it only previews what it would change on
GitHub; with `--yes` it applies; `--all` walks every plan and `--format json` is the
machine form, where an empty diff means in sync. It is safe to run repeatedly.

`--tick` is idempotent. `--complete-phase` refuses an agentic phase that still has
unticked steps, and a manual phase needs `--note` saying what was done.

## What do you run before you touch fr's files by hand?

Do not create, move or archive fr's files yourself: under quiet the `fr` worktree
(`$FR_ARTIFACT_ROOT` from `fr settings paths --shell`), under `repo` the `docs/fr/` tree.
Change them through fr's commands. In a repo you have not worked in,
run this in order (`status` only reads and takes no `--yes`; `repair` and `migrate`
preview unless you pass `--yes`):

```bash
fr --help                 # fr is installed, and the repo is fr-managed
fr status                 # the repo-wide sweep above
fr acceptance check       # the matrix gate; exit 2 on failing rows
fr repair                 # preview stale-reference rewrites
fr migrate v1-to-v2       # only if plans/*.md files exist (legacy v1 plans)
fr spec status --all      # per-spec rollup, before deciding what is done
```

`fr repair --yes` normalises stale plan and spec references and strips dead config keys.
A legacy `archived-plans/` layout stops every verb until `fr migrate dirs --yes` runs.
The `.md.v1-archive` files a migration leaves behind are pre-migration originals kept for
history; leave them.

<!-- site:illustration up-archive -->

## How do you archive finished work?

Archive preflights check each path in the worktree that holds it, without
refreshing another worktree's index.

When `fr status` lists a plan as merged but not archived, use the verb it printed. When the
artifacts live on the `fr` branch (quiet and stealth), that verb is `fr archive --branch
<branch>`: it records the merge on that branch and moves nothing. `fr closeout feature
--feature <id>` does the whole close-out of a merged feature in one command. For a plan in
the `repo` placement it is:

```bash
fr archive docs/fr/plans/<name>
```

Under `repo`, the move is a gate-checked `git mv` into `docs/fr/implemented/plans/`. The gate
wants every phase complete: a dispatched phase by evidence on GitHub, an agentic one
fully ticked and on the default branch, a manual one ticked locally. `--force` overrides
for one plan. A refused archive of one plan changes nothing: it stages no move and records
no owed entry. Under `--all` or `--branch`, a run that refuses partway leaves the moves it already
staged for earlier plans staged, but it runs no follow-up: it files no issue. The owning spec follows once every plan in its Implementation Plans table has reached the
archive.

Under `repo`, fr stages the moves and does not commit them, so you commit them. `--branch <merged-branch>`
archives everything that branch added, and prints `held:` for anything not yet ready. The
archive leaves acceptance rows alone: they cite a spec as `spec:<slug>`, which names it in
either place.

Under quiet or stealth, `fr status` also lists a merged run waiting only for its
last `deliver`, even if the feature was already archived. Run the printed
`fr archive --branch` command to record that the run closed **without verified
delivery**. This changes neither the frozen cursor nor any gate or close-out outcome.

To see what an archive would do before you run it, add `--dry-run`. fr runs the same
archive with a forge that records each write and does not make it. In the repo placement
it runs in a temporary git worktree of your checkout, which it adds and then removes. Under
the quiet or stealth placement it previews the record and the push in place. It prints the
moves, the holds, the owed entries and the issues the real run would make, and exits with
the code the real run would. It changes no file in your checkout, no branch and nothing on
the forge, and it never asks you a question. A fetch can move your remote-tracking refs. It refuses with exit 2
in two cases. The first is when your fr artifacts need a migration: the real run would
migrate them first, and a preview cannot show that honestly. The second is under the quiet
or stealth placement, when it cannot see what the real run would read: there is no `fr`
worktree yet, or the tracking clone is gone, cannot be reached or is behind. If the preview
meets a forge call it does not know, it exits 1 and names that call.

## What can these commands not tell you?

- `fr status` is only as current as your last fetch.
- Progress here means *plan steps*. Whether the behaviour works is the acceptance
  matrix's job: see [fr-acceptance](fr-acceptance.md).
- Archived plans are history, and they stay as they are. No command rewrites them.

## Where do you go next?

- [fr-brainstorming-and-plan](fr-brainstorming-and-plan.md) explains the plan folder you
  are querying.
- [fr-dispatch](fr-dispatch.md) covers the GitHub side `fr apply` reconciles.
