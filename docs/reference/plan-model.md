---
title: "The plan model"
tldr: |
  A plan is a folder of small YAML files, one per phase, kept where the repo's placement keeps fr's artifacts. This page is the shape of that folder and the rules about who delivers what.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/types.py
  - packages/fr/src/fr/parser.py
  - packages/fr/src/fr/plan/**
  - packages/fr/src/fr/commands/plan_cmd.py
reviewed: 2026-12-23 a plan file that expands past 30,000 YAML nodes is refused (#2186); 2026-12-21 where a plan lives, its folder, id and journal under quiet and stealth first, then `repo`; stealth's commit of `create` (docs-placement-accuracy); 2026-12-21 a schema-2 run's planning ticket owns the spec table edit of plan create (spec 2026-12-batch-workflow-solo); 2026-12-19 archived phase zero keeps its original step ids across placement moves
---

# The plan model

A plan is the written answer to "what will we build, in what order, and how will we know
each part is done". Where it lives depends on the repo's placement (`fr settings show`
names it). Under quiet it lives on the repo's `fr` branch, in the feature's directory,
and fr commits and pushes it there. Under stealth it lives in the same layout on the
tracking repo's branch. `fr settings paths` prints the directory as `FR_PLANS_DIR`. Under
`repo` it lives in the same repo as the code it changes, under `docs/fr/plans/`, so it is
reviewed, branched and merged like code.

## One folder per plan

Under quiet and stealth the plan folder is `plans/<name>/` in the feature's directory
(`features/<YYYY-MM>/<name>/plans/<plan>/`), and the plan's id is `<feature id>--<plan>`.
The folder also holds the plan's journal, `journal.md`. Under `repo` the folder is
`docs/fr/plans/<slug>/`, by convention a slug that starts with a date (`YYYY-MM-DD-...`),
and the journal is `docs/fr/journals/plans/<slug>.md`. Under every placement the folder
holds:

```
<plan folder>/
├── _meta.yaml    # plan (its id), spec, target_repo, fr_version, created, schema_version
├── _prose.md     # the human-readable narrative
├── 01.yaml       # phase 1: header, tasks, steps
└── 02.yaml       # phase 2 ...
```

`_meta.yaml` names the plan, the spec it implements (`spec:`) and the repo it changes
(`target_repo:`). It also names the range of `fr` versions that it accepts (`fr_version:`).

Each phase file has a `phase:` header. The header holds the phase's `number`, `title`, `tag`
and `depends_on` phases. It also holds the `acceptance` rows the phase moves, a model `tier`
hint and the `files` it expects to touch. After the header come `tasks:` and a `state:` block. The block
records each step's tick and the phase's completion. A task holds `steps:`, and every step has an id of the form
`P<phase>.T<task>.S<step>` (for example `P2.T1.S3`) plus its text.

Live plans, strict checks and v1-to-v2 migration start at phase 1. Some archived
plans start at `00.yaml`. You can read them or move them to quiet or stealth
without a change to phase numbers. `P0.T1.S1` still names the same step, and
`depends_on: [0]` still refers to phase 0. A move back to `repo` restores those
plans to their archive folders.

fr refuses a plan file that contains itself or has more than 1,000,000 characters. It also
refuses one with more than 30,000 YAML nodes once its aliases and merges are written out.

The `tag` is `agentic` (an agent does it) or `manual` (a human does it, such as secrets, UI
work or a deploy). Manual phases are never routed to a runner.

## Make and change one

```bash
fr plan create --slug <slug> --target-repo <owner/repo> \
  --spec <spec-file> --phases-file <phases.yaml>   # scaffold the folder
fr plan edit <plan-dir> --tick P1.T1.S1                          # mark a step done
fr plan edit <plan-dir> --complete-phase 1                        # close a finished phase
fr plan self-review <plan-dir>                                   # soft lints beyond the schema
fr plan rework --help                                            # a sibling plan for follow-up work
fr pickup <plan-dir> --phase 2                                   # print one phase's scope for an agent
```

Run any of them with `--help` for the full flags. The skills drive these for you. Edit plans
through the commands, not by hand, so that the ticks, the spec's plan table and the run
cursor stay in agreement.

Under a run on a schema-2 workflow, the spec's plan table belongs to the run's open
planning ticket. `create --spec` then takes that ticket's identity: both `--ticket` and
`--revision`, as the brief issued them. It refuses a missing or stale pair. It also refuses
unless exactly one planning ticket is open on the branch. That ticket must have been issued
with this spec, and the spec must be unchanged since. The run's cursor is written in the
same commit as the plan folder and the
spec. Without an open planning ticket, `create` works as before.

Under the quiet placement, `create` writes the plan folder below this
feature's directory in the `fr` worktree (`features/<month>/<name>/plans/<plan>/`).
It commits the folder on the `fr` branch, not the feature branch. Under stealth it commits
it in the tracking clone, on the tracking repo's branch. See the quiet section of
[the fr-goal explainer](../explainers/01-fr-goal.md).

## One plan, one repo, and when PRs split

- **One plan is one repo's work.** A feature that spans repos gets one plan per repo,
  coordinated through the shared spec's "Implementation Plans" section.
- **Local runs deliver one PR.** Under `/fr-goal` every phase lands as commits on one
  branch and the whole plan arrives as a single pull request.
- **Dispatched phases deliver one PR each.** With `fr apply --to <runner>`, each phase gets
  its own tracking issue and its own PR, so each can be reviewed alone. See
  [dispatch lifecycle](dispatch-lifecycle.md).

The skills that write and run plans are described in
[From an idea to a plan](../explainers/fr-brainstorming-and-plan.md).
