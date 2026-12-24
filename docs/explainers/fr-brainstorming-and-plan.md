---
title: "From an Idea to a Plan Your Agent Can Execute"
date: 2026-11-11
draft: false
tldr: |
  Before anyone writes code, three skills turn a loose idea into a spec you can hold the
  agent to and a plan it can tick off. fr-brainstorming designs the thing in isolation,
  fr-plan cuts it into phases, and fr-execute builds one phase at a time, test first.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-brainstorming/SKILL.md
  - plugins/super-fr/skills/fr-wayfinding/SKILL.md
  - plugins/super-fr/skills/fr-plan/SKILL.md
  - plugins/super-fr/skills/fr-execute/SKILL.md
  - plugins/super-fr/skills/fr-review/SKILL.md
  - packages/fr/src/fr/commands/plan_cmd.py
  - packages/fr/src/fr/commands/pickup_cmd.py
reviewed: 2026-12-23 still true; `fr pickup --run` gives the same unit, now read through a ticket source (#2186); 2026-12-22 still true; fr-wayfinding names the index-behind refresh, which this page does not describe (#2169); 2026-12-21 the worked example leads with quiet, where the spec is `spec.md` in the feature's directory, and the plan is created, reviewed and picked up below `$FR_PLANS_DIR`; the `repo` paths follow (docs-placement-accuracy); 2026-12-21 still true; the skills name the fifth shipped lens, docs-accuracy, in their lens note (docs-placement-accuracy R13), which this page does not list; 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true; the skill names ops-post where it named devops, a gate this page does not name (gates-and-queue R29a); 2026-12-15 still true; omp-harness phase 6 adds omp sentences to the harness clauses of the skills this page covers and changes none of the behaviour it describes; 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-01 still true; the skill adds one sentence that a spec command under a rollout, after-merge or deploy heading is refused and the step belongs in ops.yaml (post-merge-steps R2, R7); 2026-11-30 a new spec is stamped `fr_schema` 3, the kind the environments and `[gate@env]` grammar needs (tester-gate-walker R1, R2); 2026-11-28 a spec's `## Requirements` is now the `| ID | Requirement |` table, and `fr migrate artifacts` rewrites an `R<n>.` list into it (spec kind 2, spec-requirements-table R8), and an id may carry one lowercase letter (R9a), and a multi-paragraph requirement folds into one cell with `<br>`; 2026-11-28 still true; fr-plan now asks a step that proves a gated row to name it with a rows pointer, and self-review warns about a gated row no step names (ops-gate-truth R16), neither of which this page details; 2026-11-27 still true; run-verdict slice 2 re-points an import to fr/run/steps.py, no behaviour change (#1519); 2026-11-27 still true, import-only change (plan_ops split); 2026-11-24 the spec carries a `## Design shape`, drawn with fr-show-me (show-me-visuals R7, R14); 2026-11-20 still true; the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; 2026-11-14 still true after VK support was removed; fr-execute's PR-format note names runners, not VK
---

<!-- site:illustration up-paperwork -->

## How can I ask for just a review?

Use **fr-review** when the next thing owed is a review. Ask for the spec, the
light workflow's combined spec and plan, a mechanical plan check, a completed
phase or an existing debug fix. You get that review and a handoff, not an
implementation or a PR. If a prerequisite is missing or the review is already
done, the skill stops rather than doing other work. It uses one applicable run.
Without a run, only a document can enter: [preview its adoption first](../reference/workflow-shapes.md).

A standalone brainstorm can stop at the design or include its independent
review. A standalone plan can stop at the plan or include its mechanical check.
The pause survives a new session. Read `fr pickup --run <id> --json` before
continuing. The next agent keeps the ticket from its own template, never the
previous agent's. A missing skill or missing dispatch capability is a reason to
stop, not permission to do the review yourself.

## Why write the idea down twice?

An agent that starts coding from a sentence will build something. Whether it is the
thing you meant is luck. fr puts two documents between the sentence and the code. It
makes the second one mechanical enough that a machine can check it.

The first document is the **spec**: what must be true when the work is done, written as
a table of numbered requirements. The second is the **plan**: the spec cut into phases,
tasks and steps, each with an id. So progress is a fact on disk instead of a claim in a
chat. Three skills own this stretch:

- **fr-brainstorming** produces the spec, inside an isolated workspace.
- **fr-plan** produces the plan folder from the spec.
- **fr-execute** is what an agent follows to implement one phase of that plan.

You rarely call them yourself. [fr-goal](01-fr-goal.md) runs all three in order. You
reach for them directly in three cases:

- You want only the design (stop after brainstorming).
- You want a plan for work you have already specified.
- You are picking up one phase by hand.

For a design spanning independently deliverable features, start with **fr-wayfinding**
instead. It [charts an epic](../epics.md#chart-an-epic-with-fr-wayfinding): shared
decisions, child features, dependencies and unresolved questions, without producing a
spec. Once the chart lands, brainstorm only a ready child. Its spec links back to the
chart and cites the decisions it implements.
If omp refuses the chart commit at base, [continue in a new session](../omp.md#selective-commits-from-a-base-session)
in the same worktree. Keep the chart and journal rather than repeating the interview.

## A worked example

You want rate limiting on a webhook receiver, and you want the design settled before
anyone builds anything.

```bash
fr isolation up --branch feat/webhook-rate-limit
```

That is the first command, always. [fr-isolation](fr-isolation.md) creates a worktree
outside your clone. So the exploration, the spec draft and the later build share one
branch, and your checkout stays untouched. From inside it you brainstorm. The agent reads
the code, asks what it cannot decide for you, and proposes approaches. It writes the
result as the spec: in a quiet repository, `spec.md` in the feature's own directory on the
`fr` branch (`$FR_SPEC_FILE` from `fr settings paths --shell`); under the `repo` placement,
`<date>-webhook-rate-limit-design.md` in the specs directory. `fr spec show <slug>` prints
the path under either.

With the spec committed, the plan comes next. Describe the phases in a scratch file
outside the repository (git would commit a draft inside it with the plan). A one-phase
plan is enough to start:

```yaml
# $TMPDIR/phases.yaml
- number: 1
  title: Rate-limit the webhook endpoint
  tag: agentic
  depends_on: []
  tier: standard
  tasks:
    - number: 1
      title: Token bucket per sender
      steps:
        - {id: P1.T1.S1, text: "RED: a test that the 11th request in a second gets HTTP 429."}
        - {id: P1.T1.S2, text: "GREEN: add the bucket and return 429 when it is empty."}
        - {id: P1.T1.S3, text: "REFACTOR: move the limits into config."}
```

`--prose-file` is the plan's narrative in Markdown. Leave it out, and fr writes a stub.

In a quiet repository the plan folder sits below the feature's own directory on the `fr`
branch, `$FR_PLANS_DIR/<plan>/`, and nothing lands on the feature branch. The slug is the
plan's short name:

```bash
eval "$(fr settings paths --shell)"
fr plan create --slug webhook-rate-limit \
    --target-repo example-org/example-repo \
    --spec "$FR_SPEC_FILE" \
    --phases-file "$TMPDIR/phases.yaml"
fr plan self-review "$FR_PLANS_DIR/webhook-rate-limit"
```

Under the `repo` placement the plan folder is `docs/fr/plans/<slug>/` on your branch:

```bash
fr plan create --slug 2026-11-11-webhook-rate-limit \
    --target-repo example-org/example-repo \
    --spec "$(fr spec show 2026-11-11-webhook-rate-limit --path)" \
    --phases-file "$TMPDIR/phases.yaml"
fr plan self-review docs/fr/plans/2026-11-11-webhook-rate-limit
```

`create` scaffolds the folder and adds a row to the spec's
`## Implementation Plans` table.
`self-review` lints what the schema cannot: a missing tier, a phase that cites no
requirement, a step that tells an agent to dispatch another agent.

An agent then takes phase 1. In a quiet repository:

```bash
fr pickup "$FR_PLANS_DIR/webhook-rate-limit" --phase 1
fr plan edit "$FR_PLANS_DIR/webhook-rate-limit" --tick P1.T1.S1
fr plan edit "$FR_PLANS_DIR/webhook-rate-limit" --complete-phase 1
```

Under `repo`, give the same commands `docs/fr/plans/2026-11-11-webhook-rate-limit`.

`pickup` prints the phase as Markdown: title, dependencies, tasks and steps, and the
plan's prose. `--tick` marks a step done. `--complete-phase` closes the phase once every
step has its tick. This is separate from `fr pickup --run`, which reports
a run closed after merge without verified delivery rather than giving it a
normal handoff.

## What does fr-brainstorming add?

A schema-2 brainstorm can record the first acceptance rows without running
`fr acceptance init`. Cite this repo's requirements as `spec:<slug>#R1`, not
with the checkout directory's name. If you want CI scaffolding under `repo`,
run `fr acceptance init` before opening the gate.

To stop at the design, use `fr run start fr-goal --branch <branch> --driver standalone
--stop-after brainstorm`. Choose `spec-review` instead if you want an independent
review first. `fr pickup --run <id>` shows the handoff. Only `fr run advance <id>
--continue` resumes the run. See [workflow shapes](../reference/workflow-shapes.md)
for selecting a later stop or reviewing a document without a cursor.

It is the ordinary brainstorming discipline (understand the goal, explore, propose
approaches, refine) with one change: **isolation comes before everything**, even a
harmless-looking read. If the branch is `feat/<slug>` from the first command, a
brainstorm that turns into a build never has to move. One that dies leaves your checkout
as it was. In devcontainer mode a repo with no profile is a hard stop (the skill offers
the [fr-init](fr-init.md) interview); a docker-less host skips that.

It adds five things to a plain brainstorm:

- **The brief, recorded.** The skill saves the operator's request verbatim as a
  spec-journal entry (`fr journal add --scope spec --slug <spec-slug> --kind discovery --input
  --title "..." --body "..."`), after it redacts any third-party names. Nothing downstream
  reads it. The spec is the contract, and nobody builds a requirement the spec does not
  state.
- **A `## Requirements` section** before `## Design`: a two-column table, `| ID | Requirement |`,
  one row per requirement (`| R1 | ... |`), so it renders as rows in any Markdown previewer.
  A literal `|` in the text is written `\|`, and the spec starts with front matter
  `fr_schema: 4`. An id is `R1`, `R2`, ...; a letter after the number (`R9a`) inserts a
  requirement without renumbering the rest. Plans and acceptance rows cite these ids. An older spec's `R1. ...` list
  is rewritten into the table by `fr migrate artifacts --yes`. A requirement that runs to
  several paragraphs or a list keeps all of it: each paragraph, list item and quote line goes
  into the same cell, split by `<br>`, and a nested item keeps its indent. If the rewrite
  cannot convert a spec, for example because an id is malformed, or a heading or a code block
  sits inside the list, it leaves that spec unchanged. The error
  names the line to fix, and you run the command again.
- **A `## Design shape` section**: a small picture of the change, drawn with
  [fr-show-me](fr-show-me.md)'s views, such as the files it touches as an annotated tree.
  When no picture would help, the section is one line, `none — <reason>`. fr refuses a
  spec without a valid one when the brainstorm and the spec review close.
- **The verification question.** Every brainstorm asks once how you will prove the change
  before merge. `fr verification list` shows the available strategies. The answer goes in
  the spec's `## Verification` section. See
  [verification strategies](../verification-strategies.md).
- **Acceptance rows, presented.** Each requirement, or closely related group of
  requirements, gets a row in the acceptance matrix that says what the product does (see
  [fr-acceptance](fr-acceptance.md)). The brainstorm ends by showing you those rows, with
  a one-line defense each. Silently creating them is not you accepting the scope; seeing
  them is.

Standalone, it is fully interactive: it asks questions as they arise. Under fr-goal, it
collects the questions into one round instead.

## What is in an fr-plan folder?

A plan is a directory, not a document. Per-phase files keep two branches that tick
different phases from conflicting.

- `_meta.yaml`: the plan's slug, spec reference, target repo and schema version.
- `_prose.md`: the narrative for humans. Tooling never parses it.
- `01.yaml`, `02.yaml`, ...: one file per phase, with its header, tasks and steps.

Every step id has the shape `P<phase>.T<task>.S<step>`. Everything else (progress
reports, GitHub tracking, the executor's ticks) depends on that shape.

The rules the skill applies when it writes a plan:

- **Test first.** Each task is red, green, refactor, or it records why there was nothing
  to clean.
- **Few phases.** One phase per independently reviewable ask. A phase costs a fixed
  round trip however small it is, so a one-phase plan is often right. Every phase after
  the first needs a recorded reason for existing.
- **Agentic phases are fully agent-completable.** Secrets, UI operations and deploys go
  in a separate `[manual]` phase, never hidden inside an agentic one.
- **Steps name outcomes, not mechanisms.** "Gather evidence following the protocol",
  never "dispatch the reviewer". A step that names a tool rots silently when the tool
  changes, and the executor cannot dispatch anyway.
- **Each agentic phase declares a tier**: `mechanical`, `standard` or `hard`. The tier is
  a hint that `fr models resolve` turns into a model. `hard` needs a written
  justification, because it sends the whole phase to the costliest one.
- **Acceptance linkage and `files:`.** A phase lists the matrix rows it advances and the
  paths it expects to touch. So `fr plan proportionality` can report work outside the
  plan at delivery.

After a plan ships, items that surfaced but were never built go into a sibling rework
plan. You do not reopen the parent. Run `fr plan rework <parent-plan-dir>` (the parent may
be live or archived; fr does not check that it is complete). If the spec's Implementation
Plans table is missing or malformed, fr refuses the row and removes the new folder.
Fix the table and retry. The failed attempt does not use up a rework number.
Then run `fr plan rework-add` to record each item and `fr plan rework-list` to see what is open.

<!-- site:illustration stack-light -->

## How does fr-execute run one phase?

The executor works from `fr pickup`. If the phase's dependencies are not complete, it
stops and says so. Otherwise it implements task by task and ticks each step as it
finishes (or `--state - --note "<reason>"` for a deliberate skip). It completes the phase
when every step has its tick.

Inside an fr-goal run, `pickup` ends with a **step record** template. The executor fills
that in (ticks, refactor reasons, what it learned) instead of calling the tick verbs. The
orchestrator applies the whole record in one commit. That is what makes a phase's outcome
a durable artifact instead of a summary.

Constraints worth knowing:

- An executor is a leaf. A step that tells it to dispatch or delegate is a **blocker**:
  the executor reports that, leaves the step unticked and does not complete the phase. To
  do the work inline would defeat the point of dispatching it.
- It touches only its own phase. Under fr-goal it does not open a pull request; the
  orchestrator opens the single PR after review.
- Outside fr-goal, in the dispatched flow, a phase gets its own PR, titled
  `[owner/repo] slug · Phase n/total · title`. `fr apply` pushes the label changes
  (`fr:ready`, `fr:in-progress`, `fr:pr-ready`) that it derives from the issue and its
  PRs. See [fr-dispatch](fr-dispatch.md).

## What do the skills not do?

- The skills cover *where* and *in what shape* the work happens. They do not cover the
  craft of brainstorming or test-driven development: they delegate that to the underlying
  superpowers skills, unchanged.
- `fr plan self-review` is a lint, not a proof. It cannot tell whether a spec's
  requirements are the right ones.
- What a spec and plan contain depends on the repo's settings (`fr settings show`).
  Under `artifacts.acceptance: off` there are no acceptance rows to present or link.
  Under `test_plan: off` there is no Test Plan. Under `gates: off` there is no gate split.
  You can never turn off the spec, the plan or the journals themselves.
- Outside fr-goal, the executor pushes with `fr push` and opens its draft with
  `fr pr create`, never `git push` or the forge's CLI, so the repo's git policy applies.
- A plan that is a single `.md` file is the old v1 format. `fr migrate v1-to-v2 --yes`
  converts every completed v1 plan in the repo at once (add `--include-in-progress` for
  the rest). Commit that as its own change.

## Where do you go next?

- [fr-goal](01-fr-goal.md) runs this whole sequence unattended.
- [fr-isolation](fr-isolation.md) explains the workspace all three skills run in.
- [fr-progress](fr-progress.md) shows where a plan stands.
- [fr-dispatch](fr-dispatch.md) queues a plan's phases to a runner.
