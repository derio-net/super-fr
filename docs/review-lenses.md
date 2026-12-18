---
title: "Review lenses: examine the whole feature from one angle at a time"
tldr: |
  A phase review reads one phase. A lens reads the whole feature under one concern:
  security, tests, errors, simplicity, or one your repo defines. Any agent can add a
  lens when the work gives it a reason, a path rule can require one, and a lens review
  before delivery dispatches one reviewer per lens and refuses to continue until each
  has reported. This guide covers what a lens is, the four shipped texts, how one gets
  added, the review, the table in the pull request, and `.fr/lenses.yaml`.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/lenses/**
  - plugins/super-fr/defaults/lenses/**
  - packages/fr/src/fr/commands/lenses_cmd.py
reviewed: 2026-12-14 still true; the journals are read through the layout (fr-branch-layout); 2026-12-02 lens ids continue after the plan journal's highest, and a lens leftover returns the run once (run-leftovers-phase R10, R10a); 2026-11-28 still true; the per-kind lens variable is refused from fr 9.2 (S1 follow-ups R6) and this page names only `$FR_SHIPPED_DEFAULTS_DIR`; 2026-11-27 still true; shared-helper refactor (batch arch-shared-helpers), no behaviour change; 2026-11-25 the shipped texts move to `plugins/super-fr/defaults/lenses/` (wheel `fr/defaults/lenses/`), `FR_SHIPPED_DEFAULTS_DIR` points at another tree, and `.fr/lenses.yaml` is read from the configuration space (S1 R1, R15, R16); 2026-11-24 the brief gains a `shape` key and the return rule a sentence on it (show-me-visuals R16); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; explicit run merge targets and fail-closed target alignment
---

<!-- site:illustration up-audit -->

## What a lens is

Phase reviews are good at what a phase got wrong. They are poor at what only shows when
you stand back. Examples are a token that one phase logs and another phase sends to the
forge, and a helper that two phases each wrote. Another is a failure path that nobody
tested, because each phase thought it was the other's.

A **lens** is an instruction text for a reviewer who reads the whole diff from one angle.
It is not a checklist that the code must pass. It is a question put to a fresh context,
one that has not seen the arguments for the implementation.

A feature has a **lens set**. It starts empty. Lenses get into it for a reason, and the
reason is kept, so the pull request can say why a reviewer was asked to look.

## The four texts fr ships

The texts are in `plugins/super-fr/defaults/lenses/`, and the `fr` package carries a copy in
`fr/defaults/lenses/`. `$FR_SHIPPED_DEFAULTS_DIR` points fr at another tree that holds a
`lenses/` directory. A repo has no lens directory of its own: `.fr/lenses.yaml` is its only
override.

Each one ends the same way: a reviewer still reports a problem outside its lens, as an
ordinary finding.

- **security**: the lens looks for these problems:

    - input that reaches a shell, a query, a path, a template or a deserialiser without
      validation;
    - secrets or tokens written to logs, errors, artifacts or the forge;
    - authorisation checks that are absent, or made after the act they guard;
    - new dependencies, and what they can reach;
    - permissions wider than the change needs.

- **tests**: whether the new tests would fail if the behaviour were wrong. The lens looks
    for a test that restates the code under test, and one that covers only the easy input or
    one kind of user. It also looks for a failure path with no test, and a mock in place of
    the thing that the test must exercise. Not coverage numbers.

- **simplicity**: the lens looks for these problems:

    - a helper, layer, option or abstraction that the change does not need;
    - code that duplicates something the repo already has, or that two phases each wrote;
    - names that do not say what the thing is;
    - a function that a reader cannot follow in one pass.

    Not style that a formatter or linter owns.

- **errors**: the lens looks for these problems:

    - a failure that is swallowed, turned into a default, or reported without what a person
      needs to act on it;
    - a new failure path with no log or signal;
    - a retry or fallback that hides the cause.

`fr lenses list` prints the set your repo has, and `fr lenses show <id>` prints one
text in full.

## How a lens gets added

There are two ways in, and neither is the operator's job.

**An agent asks for one.** Any step that writes a journal can carry a lens in its step
record:

```yaml
journal:
  - {kind: lens, lens: security, title: "the retry path builds a shell command"}
```

The title is the reason, one line. fr assigns the entry's id and stamps the step that
added it. So two agents that add the same lens never collide, and the pull request can say
who wanted it. The brainstorm, the spec review, the plan, an implementer and a phase
reviewer can all do this. A read-only reviewer suggests one in its return, and the
orchestrator records it.

Outside a run, `fr journal add --scope plan --slug <plan> --global
--kind lens --lens <id> --title "<why>"` does the same with no step. A lens is never removed.
Nothing closes or withdraws it, because the point is that a concern once raised stays raised.

**A path rule needs one.** A repo can say that a change to certain files always
gets a lens, whatever any agent thought (see the config below). The rules in force are
the union of the merge target's rules and the branch's own. By default the target is
the remote's default branch. So one pull request can add a
repo's first rule and be held to it. But no pull request can remove a rule from under
itself.

### A non-default merge target

Before lens review starts, record a different target on the existing run:

```bash
fr run target <run-id> --base maintenance/example
fr lenses status --run <run-id>
```

The named remote branch must be fetched and share history with the feature.
The command preserves the run ID, steps and evidence. It does not change the
remote default or guess a target from the feature's upstream branch.

Lens review uses that target's rules and merge-base. Delivery uses it for the
proportionality and docs checks, and draft PR creation uses the same branch.
A missing target fails closed rather than falling back to the default branch.
Once lens review has started or a PR is recorded, the target cannot be changed.
`fr pr create --base` cannot silently select a different target after review.

<!-- site:illustration inspection-seal -->

## The lens review

Between the per-phase reviews and delivery there is one step, `lens-review`. At that
point, fr computes the set again from the journals and the branch's diff. The step's brief
carries it. For each lens, the brief gives its text, why it is there, the diff's merge-base
and the rule that its reviewer must return by.

Beside a non-empty set the brief also gives
`shape`, the absolute path of the run's shape file (see [fr-show-me](explainers/fr-show-me.md)).
It is `null` when the file did not exist when fr built the brief. Each reviewer reads that file and reports, as a finding of
its own lens, any way the shape contradicts the diff. The shape file is not a changed file
of the feature, so the reviewer does not list it under `examined`.

With an empty set there is nothing to do, and the step closes at once. Otherwise the
orchestrator dispatches **one reviewer per lens**. Each reviewer has its own context and
gets only its own lens. It is never one of the phase reviewers and never the implementer.
Each one ends its return with a `review-lens` block that names the lens and the changed
files it examined. Its findings carry the lens in their id (`l-security-r1`).

Findings are handled as a phase review's findings are. They are fixed with a test, refuted
with reasons, or filed as out of scope.

A reviewer numbers its findings after the highest `l-<lens>-r<k>` in the plan journal. Thus
a second lens review does not use an id again.

A lens finding with the `in` tag that the run files as out of scope without your answer is a
leftover. One time in each run, fr then adds a lens leftovers phase to the plan. The run goes
back to its phase step, and the steps after it, up to `lens-review`, go back to `pending`.
After the new phase, `journal-check` and `lens-review` run again with new reviewers. If the
second lens review has leftovers, `deliver` refuses them.

The step does not close when:

- a lens in the set has no reviewer, or one id is named for two lenses, or an id was
  never dispatched in this session;
- a return names another lens, or a file the feature did not change;
- a lens finding is still open;
- a lens was added during the review, or a fix newly matched a path rule. The set is
  computed again at the close. The refusal then prints that lens's text, so that someone
  can send it to a reviewer.

A run started before this existed is not lost. `fr run reshape` inserts the step into a
run that has not reached delivery, and `fr run adopt --supersede` carries one that has.

## What the pull request shows

The pull request body gets a **Review lenses** section after the findings sections:

| Lens | Why | Files examined | Findings |
|---|---|---|---|
| security | rule `src/auth/**` (src/auth/session.py) | 2 | l-security-r1 fixed, l-security-r2 out of scope (#1432) |
| tests | implement-phase phase 2: "the retry path is only tested with a mock" | 5 | none |

With an empty set, the section says that no lens was requested for this change. If the
branch changed `.fr/lenses.yaml`, the section says so, because a branch can change what a
lens asks. Where fr could not read a reviewer's return, the count reads "not observable".
A run that began before lenses existed says so. Under `forge.pr_body: minimal`, the
section is in the full render that is kept beside the run, not on the pull request.

## `.fr/lenses.yaml`

The file is in the repo's configuration space. That is the product checkout under `repo`,
the `fr-config` branch under `quiet`, or the tracking repo's `<branch>-config` branch under
`stealth`. Under `quiet` and `stealth`, a feature branch cannot change it. A change is a pull
request to the configuration branch.

Every key is optional, and fr does not accept an unknown key:

```yaml
disable: [errors]            # a lens this repo does not use
lenses:
  accessibility:             # a lens of your own
    title: Accessibility
    brief: |
      Review the whole change for ...
  security:                  # the same id replaces the shipped text
    title: Security
    brief: |
      ...
require:                     # path rules
  - paths: ["src/auth/**", "**/migrations/*.sql"]
    lenses: [security]
```

A lens id is lowercase letters, digits and hyphens, and it starts with a letter. The reason
is that it travels inside journal headers and finding ids. A path rule cannot ask for a lens
that the repo has disabled. `fr lenses check` fails a config that does.

A branch is reviewed under the lenses that its default branch already has. It can add a
lens and use it in the same pull request. If it rewrites or disables a lens that the
default branch has, its own review still uses the default branch's text. A warning
from fr says so. The change takes effect once it is merged. The author of a change does
not get to write the instructions that its reviewer gets.

## The commands

All read-only:

- `fr lenses list`: the effective lenses and where each comes from.
- `fr lenses show <id>`: one lens's instruction text.
- `fr lenses check`: exit 1 when `.fr/lenses.yaml` has a problem.
- `fr lenses status`: the feature's lens set. Each lens has every reason and the step
  that added it, or the rule that needs it and one file that matches.

## What it does not prove

A lens review is a reviewer's judgement, not a measurement. There are three things that fr checks. It checks
that a reviewer for each lens was dispatched, and that its return names real changed files.
It also checks that the findings were closed. It cannot check that the reviewer looked hard,
or that an empty findings list means the angle is clean.

The count of files examined is what the reviewer says that it read, checked against the
diff. It is not a record of what the reviewer understood. And an empty set means that nobody
had a reason to ask, not that the change is safe on every axis.
