---
title: "fr-goal: One Conversation, Then a Reviewed Pull Request"
date: 2026-07-17
draft: false
weight: 2
series: [explainers]
post_number: 1
archetype: skill-presentation
tldr: |
  Tell fr-goal the outcome you want. Answer one question round sized to it
  (rarely two), and it carries the work to a pull request. The steps it follows
  are not buried in the tool: they are a workflow shape, a short YAML file that
  lists the steps, and your own repository can extend or replace it. Before the first step runs,
  `fr run start` creates or reuses an isolated workspace, so
  the autonomous run cannot wander through your original checkout. It also keeps a durable
  record of the run's progress (on the repository's `fr` branch under the quiet placement,
  on the feature branch under `repo`), so you can review the run
  or pick it back up after the chat ends. Inside that boundary the agent writes
  down the design, breaks the work into checkable pieces, builds each piece,
  runs acceptance tests, reviews it and fixes what the review finds. It leaves a
  written record of each review before it opens a pull request. After merge,
  the agent can guide you through a manual Test Plan in the real environment.
  You stay responsible for human decisions, privileged actions and the final
  merge.
tags: ["fr-goal", "agent-workflows", "automation", "pull-requests"]
target: "."
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-goal/SKILL.md
  - plugins/super-fr/defaults/workflows/fr-goal.yaml
---

<!-- site:illustration st3-line -->

## What does fr-goal do?

Imagine you hand a capable development team a short description of a feature.
The team studies the existing product. It asks a round of questions sized to
the decisions it found (rarely a second, and never a third). Then it designs,
builds, tests and reviews the change. You come back when a pull request is
ready for your review. `fr-goal` gives an artificial intelligence (AI) coding agent
that shape of responsibility.

The important idea is not "the agent writes code by itself." The important
idea is that the agent owns the **whole journey** from an outcome to a reviewed
change. It does not keep asking you to approve documents or to tell it to
continue. Instead, it works in small loops: build something, check it, fix what
the check finds, then continue.

The run writes the journey itself down. A **workflow shape** is a small YAML file
that lists the steps of a run. The steps are: brainstorm, review the spec,
plan, review the plan, implement (with a review inside every phase), confirm
every review left a record, review the whole change through its lenses, and
deliver. `fr-goal` reads that file; the sequence is not in its own prose.

Ask
for `fr-goal` with no argument and it runs the shape this article describes:
feature delivery, test first. Name one, as in `fr-goal ux-research`, and it
runs a different shape. A project can write shapes of its own. It can also
replace a shipped one: it saves a file of the same name in its own repository,
and the tool that runs them stays as it is.

That autonomy begins with a hard physical boundary, and the boundary exists
before the first step of the shape runs. The run does not set it up as a step;
it gets it ready-made. **`fr run start` creates or reuses the isolated workspace**:
typically a separate Git worktree plus the project's development container.
For an epic child the readiness check already needs that workspace. Only then does `start` write
down that a run exists. Everything after that happens inside it.

Autonomous
work does not happen in the original checkout. Where the project uses
containers, a missing container profile stops the run; the guarantee does not
quietly get weaker.

A run also keeps a **durable record of its own progress**. A file says which step
the run is on, what each finished step produced, and whether the run is waiting on
you. Under the quiet placement that file is on the repository's `fr` branch, beside
the run's spec and plan; under `repo` it is on the feature branch. Without that
file, all of this would live in the conversation and end with it: interrupt the
run, and the thread is gone. With it, you can ask where a run got to and pick it
back up. You can also read afterwards what happened in what order: under `repo` in
the pull request next to the code, under quiet on the `fr` branch, beside the spec
and the plan that the pull request body links to.

Verification also happens at two levels. **Acceptance tests** gather evidence
that the promised user-visible behavior works while the agent builds the
feature. For a deployed change, a separate **manual Test Plan** checks the
result in the real environment after merge. The agent does not merely leave
that plan in the pull request. It returns after the merge and walks the
operator through it.

```mermaid
flowchart TD
    A[You describe the outcome] --> X[fr run start ensures isolation and creates the run record]
    X --> B[Agent studies the existing project inside it]
    B --> C[You answer a question round, rarely two]
    C --> D[Agent writes the design and acceptance tests]
    D --> E[Agent breaks the work into small pieces]
    E --> F[Build the next piece]
    F --> G[Review it and run its tests]
    G --> H{Problems found?}
    H -->|Yes| I[Fix them]
    I --> G
    H -->|No| J{More pieces?}
    J -->|Yes| F
    J -->|No| K0[Confirm every review left a record]
    K0 --> K[Prepare the pull request]
    K --> L[You review and merge]
    L --> M[Agent confirms the change arrived]
    M --> N{Manual Test Plan?}
    N -->|Yes| O[Agent guides you through real-world checks]
    N -->|No| P[Close out the work]
    O --> P
```

This is autonomous work, not blind work. `fr-goal` stops when a choice belongs
to you, when an action needs human access, or when it meets a blocker it
cannot safely resolve. It never reads an unanswered question as consent
(`plugins/super-fr/skills/fr-goal/SKILL.md:14-27` and §1). The reviews shown above are
agent-driven, and the pull request discloses them. You still do the human
review and decide whether to merge.

## When should you use it?

Use `fr-goal` when you know the outcome you want and want the agent to own the
delivery process. Do not use it merely to get a design suggestion or a
one-file edit. A useful request states the outcome first. It uses the rest of
the prompt for constraints that are specific to this feature:

```text
/fr-goal Add import and export of saved dashboard filters.
Preserve existing filters, use a documented JSON format, and include migration tests.
```

The command itself already means "size the questions to the decisions, work
autonomously, and take this to a pull request." If you repeat that contract,
you waste the most useful part of the prompt. Add business rules,
compatibility requirements, examples or known risks instead.

Because the pipeline is a shape, the command also takes an optional shape name.
`/fr-goal` runs the feature-delivery shape this article describes.
`/fr-goal <name>` runs another one that the project or the plugin provides
(`plugins/super-fr/skills/fr-goal/SKILL.md:11-15`). Most requests never need
the argument. When you use it, nothing in the rest of this article changes:
the machinery is the same, and only the list of steps differs.

The skill also recognizes `/goal` and natural-language requests such as "build
this autonomously" or "take this to a PR"
(`plugins/super-fr/skills/fr-goal/SKILL.md:1-10`). Use interactive
`fr-brainstorming` instead when you want to shape the design together over
several conversations. `fr-goal` always works in an isolated workspace, never in
your own checkout. By default that is a devcontainer, which needs a profile in the
repository. If there is none, `fr-goal` pauses and offers the setup interview. A
host set to isolate with a git worktree, or a container that was prepared for fr,
needs no profile, so there is no interview
(`plugins/super-fr/skills/fr-brainstorming/SKILL.md:20-41`).

If the request spans several independently deliverable features, start with
[fr-wayfinding](../epics.md#chart-an-epic-with-fr-wayfinding), not a feature run. If
that becomes clear at an open feature gate, leave the original run blocked and chart
in a separate workspace and session. For an epic child, enter or resume isolation
first to read the landed chart and check the child’s status and readiness. Resume
existing work rather than starting a duplicate run. If you know only an
issue number, `fr epic child <issue>` says [whether it is a child](../epics.md#start-from-an-issue-number),
and `fr run start --issue` refuses a child that is not ready.

## How does the workflow fit together?

The simple loop above combines several narrower super-fr features, and the
combination itself is a file you can open. Each feature solves a different
failure:

- damage to the original checkout;
- building the wrong thing;
- losing track of unfinished work;
- hiding human-only steps;
- a skipped review that looks identical to a clean one;
- a merge before review fixes arrive;
- cleaning up before the change is actually present.

The next two sections describe the file that orders those features and the
record that tracks them. The numbered sections after them introduce each
feature at the point where it joins the whole.

### Why is the pipeline a manifest and not a script?

Here are two steps from the shape that runs when you ask for `fr-goal` with no
argument (`plugins/super-fr/defaults/workflows/fr-goal.yaml`), shortened: the
shipped file also gives each step a `station`, the role that does it, and more:

```yaml
workflow: fr-goal
schema: 2
unit: run
requires: [git, tests, scm]

steps:
  - id: brainstorm
    station: product-owner
    kind: agent
    skill: super-fr:fr-brainstorming
    gate: operator
    emits: [spec, journal:spec, acceptance]

  - id: plan-review
    station: engine
    kind: cli
    run: fr plan self-review {{ artifacts.plan }}
```

Three ideas in that fragment do most of the work.

**A step declares its kind.** `kind: cli` marks a deterministic command. `fr`
runs it directly and the exit code is the verdict. Nothing interprets the
result, and nothing negotiates with it.

`kind: agent` marks judgment work, and
`fr` does not run those steps at all. It prints a brief that says which skill
or agent should do the work, what that work needs and what it must produce.
The coding agent does the work, and then fr records the outcome back into the
run.

We separated the two kinds on purpose. It keeps the engine a plain program:
you can read it, re-run it and get the same answer. It also means every
unpredictable part of the pipeline happens on the far side of a clearly marked
handoff, where a human can see it. No path through the engine could call a
language model, even by accident.

**A step can carry a gate.** `gate: operator` means the run stops there until a
person answers. The shipped shape declares exactly one such gate, on the
question round or rounds. That is the single operator touchpoint the pipeline
promises, whether it takes one round or (rarely) two. An unanswered round is a
stop, not a timeout with a default.

On Claude Code the tool checks that the
stop really happened: to clear the gate, the session's transcript must hold an
answered question since the run paused there. The run record also states how
many rounds the agent asked and why, and the tool checks that against the
transcript too. It refuses a second round nobody was told about, and it
refuses a third one outright. When the gate did take two rounds, the pull
request says so.

An agent may decide that the request already settled everything. It can then
clear the gate without asking, but only if it writes down why, and that reason
lands in the pull request. Where the tool cannot read the transcript, it says
the gate is only advisory; it does not imply that it enforces it.

The same rule, *evidence you did not write yourself*, governs the two other
places where a run could vouch for its own work. A phase's review has to name
the separate reviewer that did it, and never the agent that wrote the code.
Delivery has to name the log of a test run the orchestrator did itself, not a
report it got from a helper. The tool can confirm who wrote that log and when.
It cannot confirm that the command was a real test suite. That check aims at a
relayed "all green", not at deliberate forgery. It does refuse a log that says it
is only part of the suite: a repository's test setup can print a fixed advisory
line when a run is narrowed, and the tool refuses any log that holds that line.
The log must also show a finished run that passed. A pytest or unittest summary
must count at least one passed test, and no run in the log may have failed. A
log of a run that only collected tests, or in which nothing passed, is refused.
A log with no such summary counts only when its last line is the suite's own
`exit=0`. [What a session can prove](#what-a-session-can-prove) says how far
these checks reach.

The suite may be too slow to run where the agent is (a small cloud container,
say). Then a phase or delivery may name the forge's CI instead, and the tool
reads the checks itself. It wants the checks the repository names as its gate,
each finished green on the pushed commit. Nothing may be left uncommitted or
unpushed, and an open pull request must not conflict.

A repository can also make CI its default evidence, with one line in its CI
settings file. Then each phase's agent runs only a quick check of the tests its
change reaches, as its last step, and delivery names the CI checks. The quick
check is the repository's own: it can name the command in the same file, and
without one the agent runs the tests its change touches. The tool ships no quick
check of its own. Either way the check is never evidence, so it can never stand
in for the whole suite.

CI tested your branch
merged into its base, not your branch alone, and the record says so by naming
both commits. While CI is still running, the tool says to come back later and
records nothing. It never takes "CI will pass" on trust.

A user-visible UI requirement asks for the same kind of evidence, in its own
shape. Its acceptance row names the states and the controls it has to cover.
The executor, the reviewer and delivery each open their own screenshots, never
someone else's. The tool confirms this straight from the transcript; it does
not take it on trust.

A script's pass or fail is not enough by itself. Where a
script can drive the interface reliably, it is still worth writing, because it
makes every later rerun cheap: one command, then a look at what it produced.
You no longer pay to re-drive the interface by hand each time. The tool checks
coverage and opening: every named state and interaction has a screenshot, and
a real agent actually looked at it. It never checks what the picture shows;
judging that stays the reviewer's job.

**A step declares what it needs and what it emits.** Artifacts have names:
`spec`, `plan`, `pr`. A later step can therefore find the specification an
earlier step wrote. The tool can also tell whether the inputs a step depends on
actually exist before it dispatches anything anywhere.

The tool looks up shapes in one order: your repository's
`.fr/workflows/<name>.yaml` first, then the copy shipped with the plugin. That
`.fr/` directory sits wherever the repository keeps its configuration. Under the
quiet placement (what `fr settings init` sets up on a fresh repository) it is on
the separate configuration branch `fr-config`, and under stealth on the tracking
repository's configuration branch; fr uses a shape from there only while the
forge protects that branch. Under the `repo` placement (a repository with no
placement setting) it is the repository itself. A repository file of the same
name replaces the shipped shape whole.
There is no field-by-field merging, and that is a decision, not an omission. A
list of steps that is half yours and half the plugin's fails in ways that are
very hard to see.

`fr workflow check` validates a shape before you rely on it.
It checks that step ids are unique, that there are no cycles, that every
`needs` can be met, and that capabilities come only from a known list. A typo is then an error you see, not a
step that quietly never runs
(the spec `2026-08-14-workflow-shapes-and-workitem-dispatch`,
section 4.A).

**A second shape ships beside it, for small goals.** Much of what a run costs
stays the same: it does not shrink when the goal does. On a goal that fits in one
phase, those fixed costs were most of the bill.

`fr-goal-light`
(`plugins/super-fr/defaults/workflows/fr-goal-light.yaml`) is the same pipeline with
one review stage fewer before any code exists. The agent writes the plan
first. Then a single reviewer reads the specification and the plan together.
`fr-goal`, by contrast, reviews the specification first and the plan in a stage
of its own. The per-phase code review stays.

You can start there with `fr run start fr-goal-light`. More often the question
round decides it: the brainstorm's record says `shape: fr-goal-light`, and the
run moves onto the lighter shape. fr allows that only at the first step,
before anything else has moved. The new shape must also begin with that same
step. The light `plan` step then refuses a plan with more than one
agentic phase and names them. So fr checks "this goal is small" when the agent
writes the plan; it is not a hope carried through the run
(the spec `2026-09-29-fr-goal-light-path`, section A).

### What a session can prove

fr reads the agent's session to check what the agent says it did. Did you
answer the question? Did a separate reviewer run? Who ran the tests and the
walk, and who opened the screenshots? This catches a careless agent. It does
not stop a hostile one. The agent runs as your user, so it can write the session
store itself.

So fr limits what it trusts. It reads your answer only from the harness's own
store. `FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` and `FR_OMP_SESSIONS_DIR` move
the store, and any process can set them. While one of them is set, fr refuses
to check your answer: the brainstorm gate, a claim in the journal, a push or
pull request approval, the grow-or-hand-off choice and a lowered exit all stop
with exit code 2. The message names the variable and how to unset it. Nothing
changes. `--no-questions --reason` still clears a gate, since it reads no
answer. Usage, dispatches and test logs still follow the three variables.

Some variables of the harness itself still move its store. `HOME` moves every
store, and `XDG_DATA_HOME` moves OpenCode's. fr follows these two, because they
move the harness and fr together. It does not follow these:

- Claude Code: `CLAUDE_CONFIG_DIR`.
- OpenCode: `OPENCODE_DB`.
- omp: `OMP_PROFILE` or `PI_PROFILE` (also `--profile`),
  `PI_CODING_AGENT_SESSION_DIR` (also `--session-dir`), `PI_CODING_AGENT_DIR`,
  `PI_CONFIG_DIR`, and `XDG_DATA_HOME`, which moves omp's sessions too once omp
  is set up for it.

Each would be one more variable that can supply an answer. If you use one, make
the harness's usual place a link to the moved one: `~/.claude/projects`,
`~/.local/share/opencode/opencode.db` or `~/.omp/agent/sessions`.

Where fr cannot read the session at all (always on Hermes, with no harness,
or with no readable session), it refuses a claim in your name that closes or
loosens something. That is a resolution of a finding, a decision that narrows
an issue, and a lowered exit. The message says what works without your claim.
For a finding this run owes, fix it and resolve it without the claim. If it was
already filed out of scope, reopen it first. For another change's finding, leave
it out of scope and file the fix as its own finding. Record the narrowing
without the claim. Keep the exit as it is. Or run the command from a session fr
can read.

Any other decision is still recorded as yours, with a note that fr could not
verify it. A brainstorm gate is still cleared as claimed, and marked unverified.

### How does the run keep its place?

Starting a run creates the run's record. Under the quiet placement it is
`run.yaml` in the run's own directory on the `fr` branch (`$FR_RUNS_DIR/<run>/`,
from `fr settings paths --shell`); under `repo` it is `docs/fr/runs/<run-id>.yaml`
inside the isolated workspace. It holds the shape's name, the branch and the
**cursor**: the step
the run is on now. It also holds one record per step, with its state (pending,
running, blocked on a gate, done or failed) and the paths of whatever that step
produced.

Six commands move it:

- `fr run start` begins a run.
- `fr run status` prints where it is.
- `fr run advance` executes the step under the cursor if it is a command, or
  prints the dispatch brief if it is agent work.
- `fr run claim` records which agent took that brief.
- `fr run resolve` records how a dispatched step turned out and answers an
  operator gate.
- `fr run check` fails loudly when the cursor sits on a failed step.

Both `check` and `status` also show completed work whose required evidence is
missing as visible debt. That does not change the check's exit code.

Resolving a step is **one call**, and that is a cost decision, not a tidy one.
Every command an agent runs is a turn, and every turn re-reads its whole
context. A phase whose bookkeeping took six separate commands (tick, tick,
journal, journal, resolve, commit) paid for its context six times over. It
paid to write things `fr` could have written in one go.

So each agent step now
keeps a **step record**: a small YAML file in the run's `records/` directory
(`$FR_RUNS_DIR/<run>/records/` under quiet, `docs/fr/runs/<run-id>.records/`
under `repo`). The dispatch brief hands it over
pre-filled (and `fr pickup` shows it), with only the sections that step may
carry; the shape's own `emits:` decides which. The agent adds ticks, journal
entries, finding resolutions and evidence as the work happens. It commits the
file with its work. Then `fr run resolve <run-id> --step <id> --record <file>`
applies all of it: it validates it, gates it exactly as before, writes it in
one commit and reports in one line.

A record that `fr` refuses changes nothing on disk. And because the agent
commits the half-filled record, a session that dies mid-phase leaves it for
the next one. `fr pickup` reports it as *record in progress*, and the next
session does not start over. The older one-thing-at-a-time commands still
exist, for you and for runners; they now go through the same engine.

Advancing twice does not hand out the same work twice. The step under the
cursor may already be running: the orchestrator dispatched an agent, and it
has not reported back. Then `fr run advance` refuses and names when that dispatch happened. It
gives you two ways forward: resolve the step, or, if you are sure the agent is
truly lost, `fr run advance <run-id> --redispatch` to re-issue the brief on
purpose.

The refusal matters more than it might seem. Agent work is a natural
place for one conversation to end and another to begin, and advancing is the
obvious first move on the way back in. Without the refusal, the second advance
would print a brief identical to the first, and two agents would edit the same
worktree at once.

`--redispatch` re-issues the brief for the unit that is outstanding and
nothing else: it never selects a different unit. It refuses in turn when
nothing is running at all. If you reach for it then, your picture of the run
is wrong, and it is more useful to say so than to behave quietly like an
ordinary advance.

One more command creates a run instead of moving one. You may have upgraded
your `fr` while a plan was already half-implemented. That work predates the run
model and has no cursor at all. `fr run adopt <plan-dir>` rebuilds one from
what is already on disk: which phases the work finished and which spec the plan
came from. The plan then rejoins the pipeline; it does not stay stranded
outside it.

The upgrade only ever *offers* adoption. It prints the command and adopts nothing
for you, because an unrelated command should not quietly add tracked files to
your repository.

A run may already exist but have started against an older shape, one that has
since gained or lost a step. That is a different problem, and if you move its
file aside by hand, you lose what it knew. `fr run reshape <run-id>` previews
moving it onto the current step list (and `--yes` applies it) when that loses
nothing the run recorded. When it cannot, `fr run adopt <plan-dir> --supersede`
replaces the run with a freshly adopted one. It carries forward the gate
answers, the emitted artifacts, and every unit with its attempts and evidence.
It closes an attempt that is still open as abandoned, and the preview names
whose work that cuts off before you pass `--yes`.

A phase's review may already sit in the plan journal. Someone wrote it before
the cursor existed and after the work it reviews. Then fr adopts that phase with the review
marked `done` as a *historical* review. It says nobody observed the reviewer,
and the PR body lists every such phase by name so you can check them.

Two details make this more than bookkeeping. First, a failed step **does not**
move the cursor. Success advances and failure stays put, so a stalled run keeps
reporting the same step until someone deals with it; it does not slide past
it.

Second, fr commits the file; it does not keep it in a scratch directory. Under
`repo` the commit is on the feature branch, which is why the run arrives in the
pull request with the code, and when you archive the plan after merge, its run
record goes to the archive with it. Under quiet the commit is on the `fr` branch
and goes out with `fr push`. It sits in `$FR_RUNS_DIR/<run>/`, beside the spec and the
plan that the pull request body links to, and after the
merge nothing moves: the feature's files stay where they are, frozen. Either
way a reviewer can see which steps ran, what each one emitted and where the run
paused, without having been there.

### Who is holding this phase right now?

`fr run status <id> --json` shows the unit the driver can issue or is waiting
for. On a schema-2 run, give the child its `ticket` and the ticket's
`revision`, keep them in the return record and include `--ticket <ticket>
--revision <revision>` on claims, including abandonment. A claim missing
either, or naming a stale revision, is refused.
The driver loads ordered skills and dispatches named agents in the same
workspace. It never substitutes itself for a child or reviewer. A coordinator
keeps the result, outstanding decisions and next action together across sessions;
that role does not inherit the operator's authority.

That question sounds like idle curiosity until a phase has run for an hour and
you cannot tell whether the agent doing it is alive. It came up for real. The
orchestrator dispatched eight phase executors across two runs. Hours later the
harness still listed one of them as running, and the run record could not say
whether that was a stuck agent or an accounting artifact.

So fr now writes down a dispatch as it happens. When `fr run advance` prints a
brief, it records that it did. It records the kind of agent the brief was for,
the model the phase's difficulty tier resolved to, the harness that resolved
it, and the moment it went out. A tier does not resolve to a model in the
abstract; it resolves *for* a particular harness. So the record keeps the two
together, and a model never sits there with nothing to explain where it came
from.

What `fr` cannot know is *which* agent picked the brief up, because only the
orchestrator that dispatched it ever sees that identifier. That is what
`fr run claim <run-id> --step <step> --item phase/<n> --agent <id>` is for. The
orchestrator calls it right after it dispatches, not when the agent returns.
An identity that only arrives on the way back cannot answer a question you have
while you wait. `fr run status` then shows each phase with its holder and since
when. `fr run check` counts dispatches that are still open, or that nobody
claimed, as visible debt, not as errors.

That point about timing is true of some harnesses and not of others, and the
first live run on a second harness showed it. On some harnesses, dispatching
hands back an identifier at once and lets the agent work in the background.
There you claim while you wait, exactly as described. On others the dispatch
call *blocks*: it does not return until the agent has finished, and the
identifier comes back with the result. There is no moment in between to claim
in. fr still opens the record, still writes down the harness and the model,
and still refuses a second dispatch.

But while the phase runs, the honest
answer to "who is holding this" is *an unclaimed agent on this harness*, and
the name only arrives afterwards. The tool now says which harness is which. It
no longer describes the better case as if it were the only one.

On OpenCode, one party does know the name while the phase runs: the agent
doing the work. Its session has an identifier from the start, and so does the
agent it runs as, which is where the tier lives
(`fr-phase-executor-mechanical`). So the super-fr plugin runs
`fr run claim --open-unit` with both on that session's first tool call. It
names no step, because the child does not know one.

`fr` claims the single
open, unclaimed unit dispatched to that agent. It refuses when none
fits or when more than one does. That refusal stops an unrelated helper agent
from claiming a phase it never held.

The same run also stopped trusting inherited environment variables. An
OpenCode started from a Claude Code shell carries Claude Code's markers, and
`fr` used to believe them. It now names the harness nearest to it in its own
process tree. It records a session only when that harness owns the session
variable it read.

That session also lets `fr` check a few things on OpenCode that it could only
take on trust before. OpenCode itself hands the calling session's identifier to
every shell command it runs. `fr` climbs from it to the top-level session, the
run's own, because a child that runs the command still acts for the run. From
that session `fr` reads what the gates ask about:

- whether the operator really answered the questions you put through
  OpenCode's question tool (a dismissed question is no answer);
- whether the reviewer you name is an agent the run dispatched;
- whether the session that owes a unit's screenshots opened them.

Sometimes it cannot read the session: an OpenCode 1.x session, or a database
it cannot open. Then it does not guess. It asks you to say who answered the
gate, and there is no default any more. It reports your word as a claim:
"cleared by the agent, as claimed, unobserved". When it did watch, it prints a
flat sentence instead.

One more limit applies to what the record may say: fr writes a model down only
when the tool has *seen* it. A tier binding says which model a dispatched phase
*should* get, and that is a promise, not an observation. For a while the tool
wrote the tier's model beside steps the orchestrating agent did itself. The
archive of this very project holds seven reviews credited to a model that did
not do them.

Now the tool reads the session's own transcript, where every reply
names the model that produced it. A dispatched phase records the model that
actually served it, not the alias it asked for. It keeps the tier and the
model bound to that tier beside it, so you can compare the two and neither
overwrites the other. A step the orchestrator ran records the orchestrator's
model. If you bind an `orchestrator` model and the session runs on something
else, every `fr run advance` warns you. It never blocks: which model you run is
your call.

The same record doubles as a lock. Ask `fr run advance` to brief a phase whose
dispatch is still open, and it refuses: exit code 2, naming the holder,
printing no brief at all. That refusal matters more here than elsewhere,
because every phase executor works in the *same* isolated worktree. fr denies
it a worktree of its own on purpose. A second worktree would strand it on the
main branch, where the spec and plan do not exist yet. Two executors briefed
for one phase would therefore be two writers in one checkout, with nothing
else between them.

When an executor really is not coming back, two named moves get you out; you
do not have to improvise one. `fr run claim … --abandoned` closes the record
without resolving the step, so the phase is free and the next `fr run advance`
briefs it again. `fr run advance <run-id> --redispatch` does the closing and
the re-briefing in a single step.

Neither move erases the previous holder. The
records pile up per phase, oldest first. So the pull request carries the whole
history of whom the run asked to do what. That includes the abandoned attempt,
which is usually the one worth reading.

### What did that phase cost, and who spent it?

There is one record per phase and every attempt lives on it. A phase that fr
had to dispatch twice keeps both; the retry does not overwrite what came
before. `fr run status` shows who held each attempt and since when. It shows no
cost: the run's usage file, described below, keeps what a run spent, and
`fr run cost` prints it. Cursors written before that change carried a
per-attempt estimate and measurement; those survive only in the frozen older
cursor shapes.

fr refuses a measurement more often than you might expect, and each refusal is
a fact, not a gap. The transcript fr measures an attempt from lives on the
machine that ran it, under the session that dispatched it, and neither travels
with the branch. So you might push a run mid-phase and pick it up on another
host. That attempt's cost then reads *not observable from here*, not zero.
`fr` will not fall back to a time window and quietly charge you for whatever
else happened to run inside it.

That refusal carries better news than the cost does. A holder dispatched from
a session this one cannot see may well have died with its host. So
`fr run advance` says exactly that when it refuses, and you are not left
waiting on it; `fr run claim … --abandoned` is the way on. Re-briefing then
starts from the last commit, because uncommitted work did not travel either.

Phases are only part of the bill. The orchestrator (the session you started,
which brainstorms, reviews and delivers) spends tokens of its own at every
step. Only the transcripts record any of it, and they do not survive.
Someone tears down a pod, the harness prunes a session, or you pick a run up
on another machine.

So `fr` captures the run's usage once per host into the run's usage file:
`usage.yaml` in the run's directory under quiet, `docs/fr/usage/<run-id>.yaml`
under `repo`. It does this at `deliver`, and on the
first resolve a new host makes. fr commits the file beside the cursor. Under
`repo` it archives it with the cursor; under quiet the close-out writes the
repriced figures to the feature's `after-merge/` directory. It holds figures per
session, per model and per step,
with dollars where the harness reports them. When a Claude Code session has
tokens but no dollars, the file also keeps the reason: for example, the
transcript held no price record, or more work followed the last one. Files
written by an older fr hold none. `fr run cost` explains what it knows and says
whether the price can still be found. The file holds no hostname, path or
message content.

`fr run
cost <run-id>` prints it as two tables on any checkout that has the file,
including one that never ran the run. The first table has a row per step. It
splits each step into what the orchestrating session spent itself and what its
subagents spent: turns, cache-read and output tokens, and dollars for each.

The second table has a row per phase. It shows the tier fr dispatched it at
and the model bound to that tier. It shows the model that actually ran (marked `≠` when the model that ran is from a
different family than the bound one). It also shows what the executor, the
reviewer and the orchestrator each spent on that phase.

The same honesty rule applies: a figure nobody could observe prints `—`, never
`0`. So does the model that ran on a phase recorded before the tool kept the
binding and the observation apart. Back then one field held whichever value
came last, so it cannot say which it was. Sometimes you want to know where
the money went, not how much there was: bookkeeping against implementation,
or before a process change and after it. The `fr-audit` skill
(`fr usage report`) rebuilds that from the harness's own session data.

### What happens when a turn ends on a run that is waiting for nobody?

The loop has one failure that no amount of recorded state can fix, because it
is not a state problem. An executor finishes and reports back, and the report
arrives as a message. The natural, polite reply to a report is to summarize it
and stop. Do that mid-run and nothing breaks. The record is intact, the
cursor is exactly where it should be, and the next command is obvious.

The run
simply stops, waiting for a person who believed it was still going. This
happened three times in a single day before we took it seriously.

We did two things about it, and it is worth being clear which is which.

The
first is wording. The skill now says that an iteration *ends on a dispatch*,
not on a report. You review, fix, push and record the review. Then, in the same
turn, you advance and brief the next phase, and you report afterwards, not
instead. That is the weak fix. It is also the portable one, because it works
wherever an agent reads the skill.

The second is a mechanism, and it catches the consequence, not the
inclination. `fr run check --idle` asks one question: is this run advanceable
with nobody working on it? It answers that question the same way everywhere.
When the answer is yes, it exits with a distinct code and names the command
that would move the run along.

A legitimate stop is not idle. That covers a
run waiting on your answer, a manual phase, a failed step, a finished run, and
above all a phase an executor is *still working on*. A turn that ends while a
background agent is busy is exactly right, and nothing interferes with it.

What each harness can do with that answer differs, and fr declares the
difference; it does not smooth it over. On Claude Code a stop-time hook can
refuse to let the turn end and hand the next command back, and that is what it
does. It does so at most once per position in the run. A command that keeps
failing therefore cannot trap the session in a loop, and to stop on purpose you
only need to stop a second time.

On OpenCode nothing can refuse a stop at all.
There the plugin continues the session with that command instead. That is weaker than a
refusal, and fr records it as weaker. We proved it on a live OpenCode session
in October 2026, and fr declares it enforced. Where no adapter exists, the wording
above is all there is.

The Claude Code guard costs two things worth knowing about. It calls whichever
`fr` is on your `PATH`. A global install older than the run it guards simply
fails, and the guard goes quiet. That is safe, but invisible, which is why we
write it down here instead of leaving you to discover it. And it adds one `fr`
start-up, roughly two seconds, to the end of every turn in a session that has a
workspace bound to it.

### 1. Why does the boundary come before everything else? (`fr run start`)

`fr-goal` creates an **isolation** for this one goal before it reads deeply,
runs measurements, asks design questions or changes code. This is not just a
temporary folder. It combines two boundaries:

- A separate Git worktree holds the branch and file changes outside the
  original checkout.
- A devcontainer supplies the tools and runtime that build and test those
  changes.

The worktree stays visible on the host, so the agent can edit it normally.
Builds, tests and project commands cross an execution bridge into the
container. Authenticated Git and GitHub operations stay on the host. The
container gets only the secrets explicitly assigned to its profile, and no
SSH identity (`plugins/super-fr/skills/fr-isolation/SKILL.md:55-71`). On a host
with no container runtime, the worktree is the isolation on its own, and the
project needs no container profile.

Normally `fr run start` creates the workspace. It resolves the shape first,
so a mistyped shape name fails before that command creates a worktree or
container. An epic child can already have a workspace from the readiness
check above. After resolving the shape, `start` ensures the isolation for the
branch, and then it writes the run's record: under `repo` inside the resulting
workspace, under quiet on the `fr` branch, in the directory of the feature that
workspace's branch names. You run every later command from the workspace.
fr normally bases a new feature branch on the latest remote default branch
(`plugins/super-fr/skills/fr-brainstorming/SKILL.md:23-53`).

It is worth knowing why isolation is a precondition and not the run's own
first step: we tried the alternative, and it does not work. Suppose entering
isolation were step one. Then fr would write the run's record in the original
checkout and create the worktree afterwards. The run could no longer find
itself from inside its own workspace. A command like `fr plan self-review`
would look for a plan in the checkout, where it does not exist.

Under `repo`, a run recorded
in the original checkout also misses the whole point of recording it: it
would not be on the feature branch, and would never reach the pull request.
Under quiet the record's directory on `fr` is named after the workspace's
branch, so it needs the workspace first too. A run is born in its workspace.

The same isolation lasts through brainstorming, specification, planning,
implementation, review fixes and pull-request delivery. The run never hands
off to a less protected workspace halfway through. An isolation marker, an
edit hook at the tool layer and a Bash guard keyed to a session sentinel also
make accidental drift back into the base checkout harder. These are
discipline backstops with documented escapes and fail-open cases, not a
security boundary.

### 2. Why does the agent explore before it asks? (`brainstorm`)

The agent does not begin by asking questions it could answer from the project.
It stores what you actually said (your goal text, or an issue's title and
body) word for word in the spec's journal, for the record. It redacts that
text first if it names a third-party host, org, repo or person. Then it studies
how the current system works and compares possible approaches.

Only then does it collect the decisions that really belong to you into a
single question round. It sizes the round to those decisions and puts the
recommended choices first. A second round follows only when the agent
announced it before the first question, when you ask for one, or when one of
your answers reopened the scope. That last case needs an answer in your own words,
not one of the offered choices, and the run record names which question it was. There
is never a third. A deployed change may include a question about how you will
verify it in the real environment
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §1).

This is the shape's one operator gate, and an unanswered round is a hard stop.
"Recommended" shows judgment; it is not a timeout default. The agent groups
stray decisions into the round; it does not drip them out as repeated
interruptions. Each question of a second round names the round-one answer or
code finding it is chasing.

When you do answer, the agent closes the step. It
records both the outcome and the path of the specification it produced, and
that path is how every later step finds that document. This is why "one
operator touchpoint" describes the expected path, not an unconditional promise
of one conversation turn.

| Event | Pause? | Why |
|---|---:|---|
| Initial product and architecture decisions | Yes, one round (rarely two) | These decisions belong to the operator. |
| Spec and plan approvals | No | Review-and-fix passes replace approval pauses. |
| A valid finding this change caused | No | The agent fixes it and tests the fix. |
| A true finding this change did not cause | No | The agent files it as out of scope and lists it in the PR for you. |
| A leftover would grow the change past twice its estimate | Yes, one question | You choose: grow the run with one more phase, or hand the leftovers off as one issue. |
| A review took its 3 rounds and is not finished | Yes, one question | You choose: mark what is still open as known defects, or allow one more round. |
| A factually incorrect finding | No | The agent records a reasoned refutation. |
| Missing access, profile, or required answer | Yes | A guess would change scope or cross a boundary. |
| Secret, UI operation, or deployment | Yes | These become manual phases. |
| PR merge | Yes | The agent never self-merges. |
| Post-merge environment validation | Usually | It needs the deployed environment. |

How fr enforces the pause differs by harness. Some harnesses have a built-in
structured question prompt, and there that prompt call itself pauses the run.
Elsewhere `fr-goal` cannot force a pause the same way. It puts the numbered
round in its reply and ends the turn, and `fr run advance` says so loudly
there; it does not behave as though the gate had fired silently. Either way
the record travels with the run. Wherever fr can see who answered, it observes
that; it does not take a claim.

Where fr can read the session transcript, resolving the gate looks for an
answered question since the gate blocked. If it finds one, it records
`operator`, whatever the agent typed. If it finds none, it refuses the
resolve. The exception is an agent that clears the gate on the record and says
why it needed no decision (`--no-questions --reason`). That records `agent`
and writes the reason to the spec journal.

Where fr cannot observe the
session, the resolve refuses until the agent states who answered
(`answered_by: operator` or `agent`). There is no default, and fr marks the
stated answer as unverified. `fr run gates <run-id>` prints that provenance. A
reviewer who reads the delivered pull request can then tell a round a human
answered from one the agent cleared on its own, and does not have to trust
silence.

### 3. How will the run prove success? (`spec-review` and acceptance tests)

Your answers become a **specification**, a document that says what will change
and why. The next step checks that document against both your answers and the
existing project. If it refers to a service, helper or path that does not
exist, someone must resolve the gap before planning.

The specification opens with a **Requirements** list: one numbered line per
requirement, `R1.`, `R2.`, in the author's own words. That list, and the
design under it, is what the questions settled. From here on it is the
contract: nothing after this step goes back to your original words. The run
does not build a requirement the specification does not state. If the
specification turns out to be wrong, the fix goes into the specification.

The specification also carries a **Design shape**: a small picture of the change,
such as an annotated file tree or a sequence diagram, drawn with
[fr-show-me](fr-show-me.md). When no picture helps, it is one line, `none — <reason>`.
fr refuses a specification without one.

The agent that wrote the specification does not check it. An author who
re-reads their own document finds what they meant to write, not what they
wrote. So `spec-review` dispatches a separate, read-only reviewer,
`fr-spec-reviewer`. It can read and search the project and nothing else.

The reviewer checks the specification against the decisions you gave. It cites a file and
line for every name the document relies on, and it looks for sections that
disagree with each other. It checks every name in the design shape against the code
and the drawing against the design text. It hands back a list of findings and changes
nothing itself. The driver corrects the same spec on the review ticket and
records the original and corrected digests. It need not restart the review
to apply a finding.

Nobody can mark the step done without that review on record. The record
needs three things:

- a review entry written after the step began;
- the reviewer's own identifier, which must be a reviewer this session really
  dispatched, where the harness lets `fr` read the conversation;
- no finding left open.

Under quiet the file is `spec.md` in the feature's directory on the `fr` branch
(`$FR_SPEC_FILE`); under `repo` it is `<YYYY-MM-DD-slug>-design.md` in the specs
directory. `fr spec show <slug>` prints where it is under either. That
path is `fr-brainstorming`'s, which `brainstorm` invokes
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §1;
`plugins/super-fr/skills/fr-brainstorming/SKILL.md`).

The important promises also become **acceptance tests**: concrete statements of
what a user or operator must be able to do when the feature is complete. For
example, "a saved filter survives export and import" is acceptance; "a helper
returns a dictionary" is only an implementation detail.

super-fr records each promise as a row in its acceptance matrix. The row starts
as not implemented. It names the intended verification level, and it links to
the plan phase that will satisfy it. As implementation lands, `fr-goal`
updates the row with honest evidence, such as a unit, integration or
end-to-end test. That way nobody mistakes completed code for proven behavior.

The run never edits a row that an earlier feature already merged. Instead it
appends an amendment to its own feature's fragment. `deliver` fetches the
default branch and refuses an amendment that another feature's merged one has
overtaken. So two features that change one promise cannot silently undo each
other (`plugins/super-fr/skills/fr-acceptance/SKILL.md`). Under `fr-goal`, the
agent presents these rows and a short defense for each during the spec review;
it does not ask for another approval
(`plugins/super-fr/skills/fr-brainstorming/SKILL.md`, §3 "Acceptance rows";
`plugins/super-fr/skills/fr-plan/SKILL.md:63-91`).

You cannot automate every promise at once. Any remaining acceptance debt stays
visible in the final pull request; nobody quietly describes it as done
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §8).

The specification also says how the run will **verify the work before it
merges**, in a short `## Verification` section. The agent asks you once, early,
because the answer decides what the agent has to prove at delivery and what
only you can prove afterwards. A *verification strategy* is a named recipe:

- `candidate` installs the pull request's own build into a throwaway directory
  and runs a script per promise against a fresh scratch repository.
- `client-live` does the same install but leaves you to try it inside a real
  project.
- `prerelease` installs a build cut on demand from the branch.
- `live` is the old way: it runs the released build after merge.

Your repository can add its own (a `staging` one, say) beside them;
`docs/verification-strategies.md` shows how. A promise you mark `live`, or
`none` (verified some other way), needs a one-line reason. You write it down so
that "we will check it later" is a decision with a name and not a habit.

### 4. How does the design become a checkable plan? (`plan` and `plan-review`)

The specification says what success means; the plan says how to get there.
`fr-goal` invokes `fr-plan` to divide the work into phases and small steps. It
skips `fr-plan`'s usual section-by-section approval, because the reviewed spec
already records your decisions. Each phase carries its own checklist, tests,
dependencies, and links to the acceptance criteria it advances
(`plugins/super-fr/skills/fr-plan/SKILL.md:15-38`,
`plugins/super-fr/skills/fr-plan/SKILL.md:61-95`).

How many phases? That question has a default answer: one agentic phase per ask
that someone can review on its own. The reason is cost, not taste. Every phase
pays a fixed round trip: an executor dispatched, a reviewer dispatched, and the
orchestrator's own turns to resolve and record both. That price does not shrink
when the phase does.

One measured run split a two-ask feature into four
phases, and the orchestrator's bookkeeping cost five times what the code did.
So a one-phase plan is not a shortcut; for most features it is the right shape.

A second phase has to say why it exists. `fr-plan` records a
`phase-split-<plan>-p<N>` decision in the spec's journal, where `<plan>` is the
`plan id:` that `fr plan create` prints. It names either the
ask the phase serves on its own or one of three other reasons. The phase may
need a different model tier, a risky piece may need to land before the rest,
or the diff may be too large for one review. The walking skeleton smokes the delivery path
before the expensive work starts. The plan folds it into the first ask's phase
as its first task; it does not stand as a phase with nothing to deliver.

Reviewing that plan is one of the shape's two command steps (the other is
`journal-check`, step 7). It is a good illustration of why the distinction
between kinds matters. `fr plan self-review` runs against the plan the
previous step emitted, and its exit code decides whether the run moves on.
Nobody has to judge whether the output "looks fine."

The CLI errors on defects
such as dependency cycles and manual work hidden inside an agentic phase. When
a local Test Plan and a readable acceptance matrix are present, it also errors
on unknown acceptance IDs. It checks that a plan naming its own workflow shape
names one that actually resolves. When the spec carries a Requirements table,
the CLI follows each phase's acceptance rows back to the requirements they
cite. It errors on a phase that serves no ask of its own, or on a later phase
with no recorded reason to exist. So the tool checks the sizing rule above; it
does not merely suggest it.

Hidden manual work is worth a closer look, because it has a twin. The agent that
carries out an agentic phase (the phase executor of step 6 below) is a
**leaf**. It writes code, but it cannot hand work to another agent, on any of
the harnesses fr supports. So a step that tells it to dispatch a researcher or
a reviewer of its own has nobody to carry it out. An obedient agent then makes
it worse than a plain error. It does the nearest thing it can reach, and it
ticks the step anyway, which records a finished phase for work nobody did.

Self-review therefore errors on such a step when it checks the plan, before
any phase runs. The reason is the same as for manual work in an agentic phase:
both give work to an actor that cannot do it. The executor is told to refuse as well and to leave
the step unticked, because a tick is a claim of performance. Self-review also
warns about unresolved local spec references
(`self_review` in `packages/fr/src/fr/plan_review/`). The agent
fixes what it reports and advances the run again. There is nothing to record
by hand, because a command step completes itself.

### 5. Which work can only a human do? (manual phases)

Some work you cannot safely delegate: entering a secret, approving an account,
changing a setting in a web interface, or deploying into an environment only
you can reach. The plan labels this as a **manual phase**; it does not hide it
inside an automated step. `fr-goal` then decides where that phase belongs:

```mermaid
flowchart TD
    A{Human-only work?} -->|No| B[Agentic phases only]
    A -->|Yes| C{Does later agentic work depend on it?}
    C -->|No| D[Back-load as final phase]
    D --> E[Operator completes it on the same PR]
    C -->|Yes| F[Front-load the manual phase]
    F --> G[Deliver reviewed spec and plan, then pause]
    G --> H[Operator does the work and ticks the phase]
    H --> I[Agentic work resumes with nothing outstanding]
```

Back-loading is the default. The final PR labels the phase as unimplemented.
The operator does it and records a completion note on the phase: on the same
branch under `repo`, on the `fr` branch under quiet. The
plan front-loads a manual phase only for a real prerequisite; then the manual
instructions are themselves the first deliverable: under `repo` a spec-and-plan
pull request, under quiet and stealth the reviewed spec and plan on the artifact
branch, which need no pull request
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §3).

Not everything a human does deserves a phase, though. A manual phase is for a
prerequisite the agentic work depends on, or for a real dispatch or deploy. An
operator *verification* step (take a screenshot, check the live page, watch
the next real run) is not a phase. It is a line in the spec's Test Plan, or an
acceptance row marked `verify: live`. It proves the work; it is not part of
it. A phase built around it only adds the round trip described in step 4.
A spec with nothing to check after the merge says `Nothing to walk: <reason>`
in its Test Plan; fr refuses other prose there.

`fr plan self-review` warns when the plan ends in a manual phase of a single
step, because that is almost always a verification step dressed as a phase.

Where a manual phase may sit is a rule the tooling checks, not a convention the
tool trusts you to keep: a manual phase must be in the plan's trailing block, or
already complete. Turned around, that rule shows why it exists. No manual
phase may still be **outstanding** when an agentic phase after it runs. A plan
shaped that way sends the loop into a phase whose prerequisite is a person who
has not acted yet. The loop then has nothing useful left to do but wait.

`fr plan self-review` errors on such a plan. So it fails at the plan-review
step above, before fr dispatches the first phase and while the author still
holds the plan. The `implement` step checks the same rule once more before it
dispatches anything, because nobody may ever have reviewed a plan adopted from
disk.

Both halves of the rule turn on *outstanding*, not on *manual*, and that is
exactly what keeps front-loading legal. The right-hand branch of the diagram
above ends with you doing the work and ticking the phase. That tick is not a
formality: it turns an outstanding prerequisite into a finished one. After it,
a later agentic phase may depend on the manual phase quite happily, because
depending on it no longer means waiting for anyone.

fr never dispatches a manual phase. The per-phase loop below lists the agentic
phases only. The run records a manual phase as `manual`, and fr builds no
dispatch brief for it under any circumstances: no code path could offer
human-only work to an agent. Nor does fr quietly drop it. The run's progress
counts only the phases fr will dispatch and names the ones it will not. A tally
of finished work therefore never hides a phase that is waiting for you.

<!-- site:illustration up-audit -->

### 6. How does the build, test and review loop work? (`implement` and `review`)

Now the central loop from the opening diagram begins. The shape says this step
runs once per plan phase, so the run works through the phases in dependency
order, one at a time. Each one goes to a dedicated phase executor. The
executor gets the phase's scope, the specification and the running journal of
what earlier phases found. It writes a failing test, implements the behavior,
and cleans up without changing that behavior. People commonly call this
test-first cycle **test-driven development (TDD)**.

Each phase carries a difficulty **tier**, which the plan assigns. That tier
chooses the model that implements the phase. The middle tier, `standard`, is
the default. `hard` sends the whole phase to the most expensive model, so the
plan has to say why: the plan check refuses a `hard` phase with no reason
recorded in the spec's journal.

Every turn of the loop is the same four moves:

1. Dispatch the executor.
2. Claim the dispatch, so the run knows who holds this phase.
3. Wait for it.
4. Resolve the phase with how it went.

The claim is a single extra command, and it makes an unattended run
inspectable from outside; see *Who is holding this phase right now?* above.

The work stays in the original isolated workspace, so the design reasoning, the
plan and your answers all stay in reach. The journal carries context from one
phase to the next. The agents write findings, decisions and discoveries down;
nobody has to remember them. That is what makes a phase handover survivable at
all. The agent records progress step by step, and it updates acceptance rows
only when there is honest test evidence
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §5;
`plugins/super-fr/skills/fr-execute/SKILL.md:52-100`).

At each completed phase the agent reviews the spec, plan and code together.
The review is part of every phase iteration, not a single pass at the end. It
fixes every valid finding that is in scope, with tests. It may reject a
finding only with explicit, factual reasoning; it may never dismiss one
silently. The agent records each finding as open, fixed or refuted. That
durable list, not anyone's memory of the review, is what the agent later
writes the pull-request description from
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §6).

A review is judgment work, the same kind of step as `brainstorm` or `plan`. Like
those, it finishes simply when someone marks it done, and on its own that
leaves no trace of what happened. A phase with a careful review and a phase
with a rushed review, or none at all, reach the same "done" with
nothing to tell them apart. Until now that was the one point in the whole
pipeline where skipping the work and doing it looked identical from outside the
conversation. So the agent writes the review down the same way it writes down
a finding. It notes which phase it reviewed and what it found, or that it found
nothing to fix.

The pipeline now requires the written review, not merely encourages it, and
what changed is where the requirement sits. Marking the review done is a command, and that
command asks for the written entry by name. Without it, the command refuses
the step, and the refusal names the flag. The command also checks the
identifier it gets; it does not just store it. The identifier must name a
review entry, and a review entry *for that phase*. Another phase's review, or
a stray finding, therefore cannot stand in for one that nobody wrote.

A review that really failed needs no evidence, because a failed review met no
obligation. To demand proof of one would make failure the hardest outcome to
report. All of this exists for a single distinction the pipeline could not
make before: "review skipped" and "review passed clean" used to reach the same
`done`. Now the first cannot reach `done` at all.

A review entry proves that a review happened. It says nothing about what the
agent did with what the review found, and that turns out to be the easier half
to lose. To ask for a review and to receive one are two different disciplines.
The second is the unglamorous part. The agent checks each finding against the
code, and then either fixes it with a test that pins it or refutes it with
reasons. It never quietly drops one, and it never agrees just to be agreeable.

For a while the pipeline named only the first of the two disciplines. It left
the second to whichever agent happened to hold the phase. So the step now names
both, in order, and backs the second with something it can actually observe.

Naming a discipline cannot prove anyone followed it, but the tool can check
its outcome. When someone marks the review done, the tool reads the journal itself.
It refuses while any finding raised against that phase is still open, and it
prints how to close each one: its entry in the step record, and the command that
returns the record. Nobody passes this in: anyone
who can type can satisfy a requirement that a typed flag satisfies. The tool
records what it saw: the findings it found closed, or that there were none.

The agent
files a finding that honestly belongs to a later phase against that phase,
where it holds *that* review open instead. The same check already ran once, at the
very end, just before delivery. It has simply moved to the moment a finding is
cheapest to fix: while the phase that caused it is still the one in hand.

"In scope" does real work in that sentence. Ask a reviewer to find problems
and it will find them, but not all of them belong to this change. Some are an
older bug in a neighbouring module, a test that was always slow, or a tidy-up
that would be nice. Fix all of those and the pull request quietly grows into
several changes at once. Each one is reasonable, but together they are much
harder to review.

So the reviewer tags every finding. In scope means this
change is wrong, incomplete, or worse than it needs to be; an algorithm
asymptotically slower than necessary counts. Out of scope means true, but not
caused by this change.

The agent fixes the first kind. It files the second as out of scope, with a
note that says why. The review gate lets it pass, and the pull request lists it
in its own section for you to decide which ones become issues. Moving it back
to fixed later is your call, not the agent's. The record must say the operator
answered; otherwise the journal check reports an unauthorized fix.

The agent can no longer file its own work away. If it overrules a reviewer's
"in scope", or files one of its own notes as out of scope, that finding is a
**leftover**: work this change still owes. Before the phase loop ends, fr adds
one more phase to the plan that carries every leftover, opens each one again,
and sends that phase to an executor and a reviewer like any other. Only your
answer lets a leftover stand as it is. The agent's own notes use ids that do
not look like a reviewer's, and fr refuses a reviewer-style id that no reviewer
returned, so the agent cannot pass its note off as the reviewer's call.

A run that would grow past twice its estimate asks you first: grow it by that
phase, or hand the leftovers off as one issue. fr checks your answer in the
session's transcript. Where it cannot read the transcript, it still grows the
run, since that only adds work, but it refuses the hand-off, because a hand-off
closes the leftovers in your name. The question covers only the leftovers it
named: if the set changes, fr asks again. A run inside its estimate never asks,
so it stays unattended.

What the gate deliberately does not do is reach backwards. It does not fail a
review marked done before this gate existed after the fact. It reports that
review as unevidenced debt, and the run carries on. An obligation enforced
backwards in time would fail every run that happened to be in flight on the
day the tool updated. That is an efficient way to teach people to distrust the
tool.

### 7. How does the run confirm that every review left a record? (`journal-check`)

Before a pull request exists, one more step reads back across the whole plan.
For every finished phase that is not a manual one, it looks for the record
described above: an entry naming that phase as reviewed. If it finds one for
every such phase, the run continues. If it finds a phase with none, the run
stops right there, before there is a pull request to hide the gap inside. It
gives a plain instruction: do the review, write it down and try again.

This check only confirms that a record exists. It does not reopen the review,
re-read what it says or judge whether it was thorough. That is a real limit,
and we state it plainly: a reviewer who wrote three careless words passes the
same way as one who wrote three careful paragraphs. What it closes is narrower
and still worth having: a skipped review can no longer pass for free. Manual
phases are exempt, because no agent review ever runs on them
(`plugins/super-fr/skills/fr-goal/SKILL.md`, §7).

Inside a run that walked the whole plan, this step now finds nothing to
complain about. The evidence gate in the loop above already refused to close
any of those reviews without evidence. That is composition, not duplication.
The gate fires per phase, as the phase finishes. This step reads back across
work no cursor ever walked: a plan carried over from before runs existed, a
plan adopted midway, a phase added after the loop had already finished. It is
the same rule, asked twice, of two different groups.

### 7a. How is the whole change reviewed through its lenses? (`lens-review`)

A phase reviewer reads one phase, and on purpose nobody tells it what to look
for in particular: a named concern narrows attention to itself. Some concerns
are better asked of the whole change at once. Is it safe? Do its tests prove
more than the happy path? Is it simpler than it could be?

Concerns of that kind are **lenses**. Any agent in the run can add one, with a reason. Your repository
can require one for the paths it names in `.fr/lenses.yaml`, in its configuration
space (on `fr-config` under quiet). So the change that
touches your authentication code always gets the security lens, whether or not
anybody thought to ask.

Before the last phase review closes, the agent draws what it delivered into the run's
shape file (`shape.md` in the run's directory under quiet, `<run-id>.shape.md` beside
the cursor under `repo`), and commits it. That close builds this step's brief and
reads the file then, so a file written later is not in the brief. This step dispatches one reviewer per lens in that
set. Each reviewer gets only its own lens, the feature's whole diff and the shape file,
and reports any place where the shape contradicts the diff. It ends its return with the
files it examined and its findings. The step will not close while a lens has no
reviewer, while a reviewer names a file the change never touched, or while a
finding is still open. The step reads the set again when it closes, so the step
also owes a lens that someone added during the review.

When nobody added a lens and no rule
matched, the step dispatches nobody and closes at once, and the record says
nobody requested a lens. The pull request then carries a **Review lenses**
table: each lens, why someone asked for it, how many files its reviewer
examined and how each finding closed. The
[review lenses guide](../review-lenses.md) has the five texts fr ships and the
config.

The lenses find leftovers too. When a lens finding is filed out of scope without
your answer, fr adds a lens leftovers phase and sends the run back to the phase
loop once. After that phase, the journal check and the lens review run again,
with new reviewers. A second lens review's leftovers are not sent back: delivery
refuses them. Lens finding numbers carry on from the last one, so the second
review never reuses an id.

#### What happens when a review finds a defect?

Phase reviews, lens reviews and fr-debugging's review work the same way. The review stays
open while its findings are fixed, and only the fix is read again. The agent commits the
fix and runs `fr run fix-check`. That prints a brief for a **checker**, an agent that
reads only the change since the last checked commit and says of each finding whether it
is fixed. Most checkers must be fresh agents; the agent that wrote the fix never counts.
A finding counts as fixed only when a checker says so. A change that no finding explains
voids the review, which is then issued again. On Hermes, and wherever fr cannot read the
session, there is no fix check: changed code needs a whole new review.

A review gets at most 3 rounds. After that, fr asks you once: mark what is still open as
known defects, or allow one more round. Whether the pull request lists those defects and
close-out files them as issues depends on the repo's settings
([what happens to a marked finding](../reference/workflow-shapes.md#what-happens-to-a-marked-finding)). When a review is issued again, fr keeps its findings in the journal, gives the
new reviewer the next free numbers, and lists the earlier findings. The reviewer
answers the open ones, and those the agent recorded fixed without a check. A
finding that comes back gets a new number that names the old one, and fr counts the two as
one. The [workflow shapes reference](../reference/workflow-shapes.md#when-a-review-finds-a-defect)
has the details.

### 8. Why does delivery stay a draft? (`deliver`)

The agent opens one **draft pull request**, a visible change that GitHub marks as
not ready to merge, and leaves it a draft. Marking it ready is yours: you do it
once CI is green, you have given an explicit review ok, and nobody has
committed since (`plugins/super-fr/skills/fr-goal/SKILL.md`, §8).

This order follows a recurring failure. Implementers opened mergeable PRs
before the orchestrator's review, and operators merged them. Later fixes then
went to branches whose PRs had already closed. The draft state, a merged-PR
push guard and a check of the merged content now protect that transition
(the spec `2026-06-20-fr-goal-merge-race-guard`).

The final PR discloses the spec and plan, the review findings and fixes, the
refuted findings, unfinished manual work, the operator-driven Test Plan and the
remaining acceptance debt. Its **Shape of the change** section is the run's shape file;
`deliver` refuses while that file is missing or holds no picture and no `none — <reason>`
line.

Under `repo`, fr commits the run's record on the same
branch, so the PR also shows the sequence of steps that produced all of it. Under
quiet the record is on the `fr` branch in `$FR_RUNS_DIR/<run>/`, beside the spec and
the plan that the body's **Requirements** and **Plan** sections (below) link to. Findings
come from both journals, the specification's and the plan's. The out-of-scope
ones get a section of their own, each naming the issue it went to. The
agent then stops. Merge stays the operator's decision.

Filing happens before that description exists, because a finding nobody filed
is a finding nobody will see again. `deliver` refuses while the run leaves
anything **unaccounted**:

- a leftover, which it never files: the run fixes it, or you let it stand;
- an out-of-scope finding;
- an action the journal says you owe;
- a promise in the acceptance matrix that the run still owes, but that neither
  waits for a post-merge gate nor names the issue that tracks it;
- a decision that narrows an issue: this change does part of #n, not all of
  it.

`deliver` prints each one with the command that accounts for it. A finding you
let stand is still an out-of-scope finding, so it needs a tracking issue too
wherever fr files issues. The agent says so before it asks you. Letting the
finding stand does not approve a new issue: you can name one that already covers
it, or refuse, and then the run stops at `deliver` and names the finding. One
kind needs no issue yet: a finding you marked with `Mark follow-ups` when a
review reached its limit. `deliver` passes it, and close-out can file it.
`fr journal file` files a finding, an owed action or a narrowing as an issue,
through the same filer the archive (under quiet, the close-out) uses, and records
where it went. A promise
gets a gate (`fr verification set --gate`) or its issue (`fr acceptance set-status
--issue`). A repository that declares no issue tracker keeps its out-of-scope
findings in the journal and the description, as before; only the gate route applies there.
On a forge that cannot list issues by label (GitLab and Gitea today), an owed
action stays in the journal too: `fr journal file` says so and exits 0, and
`deliver` accepts it as recorded.

You do not assemble that description, and neither does the agent. Resolving
`deliver` makes `fr` render it as `pr-body.md` beside the step's record. It
holds the findings from both journals, the out-of-scope ones under their own
heading (or "None."), the proportionality report and the cost table. The agent
opens the draft pull request with that file.

`deliver` then reads the live
description back and refuses to finish while any of those sections is missing.
That refusal exists because one pull request did ship without its out-of-scope
section. A section that someone must remember is a section that someone will
eventually forget.

Last, after that read-back and every other check, `deliver` makes sure the pull request
has settled. It asks the forge whether
the pull request merges cleanly into its base and whether its CI has finished, under
the repository's `git.settle` setting. If the pull request conflicts or a check
failed, `deliver` refuses. If the forge has no answer yet, `deliver` stops and
records nothing, and the agent waits with `fr pr settle` and tries again. A feature
can relax this for its own pull request with a `settle.` line in its specification.
The description's `## PR settle` section shows that line and its reason.

So before it resolves `deliver`, the agent runs `fr pr settle --wait <s>`. If it exits
4, the agent fixes the pull request. A conflict is fixed by merging `origin/<base>` into
the branch, never by rebase or force-push, so the history and any approval stay as they
were. The agent merges the base only for such a blocker: a conflict, an upstream fix the
pull request needs, or an integration failure that needs a change in it. Being behind is
none, because a merge changes the revision, which then needs its own checks. If
`deliver` refuses its test proof because the base moved, the agent fetches the base and
gives a full-suite log. CI counts then only from a newer pull-request run that also
reports the new base, and a push alone may not bring one. A red check is fixed by an
ordinary commit. The agent pushes with `fr push` and runs the command again. After three
fix rounds it stops and reports to you. When the `deliver` resolve has pushed, the agent
runs the same loop once more and reports what it said. A fix at that point is a commit
after `deliver`. If the command exits 2, it names what to fix, such as a missing pull
request. That fix does not count as a round.
The pull request can stay pending on the same commit: CI has not finished, or GitHub
has not yet said whether it merges cleanly. After 45 minutes of that, counted from the
first time the command reported it pending, the command exits 2 instead. The agent then stops and reports the pull request as blocked on what the
command names. That is not a fix round either.
If the run's pull request has merged already and no other is open, there is nothing to
settle, and the command exits 0 and says so. A closed one is refused: reopen it, or open
a new one with `fr pr create`.

The specification may ask for a pre-merge `candidate` verification. Delivery
then owes one more piece of evidence besides the test log: a **walk**. The
agent runs `fr verification walk` as a plain command, never wrapped in a pipe
or a variable prefix, because `fr` only trusts a walk it can see run as
written. The walk installs the branch's build into a scratch directory through
the repository's own `.fr/candidate-install` (in its configuration space: on
`fr-config` under quiet), and it never touches your
real `fr`. It then runs a baseline smoke (it installs, it reports a version, it
answers in an empty repository) and each promise's script, and it writes a log
outside the repository.

`deliver` accepts the log only if it belongs to this
run and this strategy, covers exactly the code now on the branch, and has
every step passing.

A promise that needs you to drive it before the merge has an operation in the
plan that names it, or a written reason why nobody walks it yet. Without one of
the two, `fr plan self-review` and `deliver` refuse the run. The PR body lists
the promise under **Pre-merge verification owed**, with its operations and the
one command that runs them, `fr ops gate --run <id> --gate ops-pre`, or with the
reason. There is nothing to tick: closing the operation (the last one, when several name the
promise) records the walk (the [fr ops guide](../ops.md) has the details).

Some promises only a live, operator-driven run can prove: the kind of claim no
unit test can settle. The PR body lists them under **Post-merge verification
owed** with their reasons. They keep nagging you after merge; they do not
block delivery. One more rule protects them. If such a promise belongs to a
GitHub issue, the pull request must say `Refs #n`, not `Closes #n`. Otherwise
the merge would close the issue on evidence nobody has seen yet, and `deliver`
refuses a description that does that.

The same holds for a promise that a post-merge gate (`tester` or `ops-post`)
waits on, whatever its strategy. It also holds for an issue a decision
narrowed, unless you answered that decision yourself: the agent cannot close
the rest of your issue by deciding it does not matter. You close the issue
later, when you record a passing walk (`fr acceptance set-status --walk`). That
command prints the close command; it does not run it.

An owed action works the other way round. When you discharge one with `fr
journal resolve --state fixed` on a branch, its issue does not close yet: the
branch could still be abandoned, and the issue would then be closed for work
that never shipped. For an issue in this repo, resolve prints a `Closes
owner/repo#n` line instead. The PR body lists that line under **Owed actions
discharged**, so the issue closes when the pull request merges, and `deliver`
refuses a description that leaves it out. `deliver` also refuses when it
cannot read the default branch to tell what the branch discharged. On the
default branch itself, resolve closes the issue at once. It does the same when
fr keeps its files outside your checkout (the quiet and stealth placements):
there the discharge never travels with the pull request, so the PR body lists what
resolve already closed, or says the section does not apply when there is nothing.

The body also shows the spec you are asked to accept, because a spec that lives
off the product branch is not in the diff. **Requirements** holds the spec's
requirements table, word for word, in a collapsed block. **Test Plan** holds the
spec's Test Plan the same way, and **Plan** lists each phase with its title and
state. Each section ends with a link to its file at the commit that `deliver`
pushed, so the link keeps showing what you reviewed even after later writes. A
run with no spec, or a spec with no requirements table, says so in one line.
`deliver` refuses a live PR whose body lacks **Requirements**. If the body would pass
60,000 characters, fr shortens it in steps and measures after each. First the Test
Plan, Plan, shape, review lenses and tests sections shrink to one line, `cut for size`,
with a link to their own file (the shape file, the plan, the spec; the run's cursor for
lenses and tests). Then the findings shrink to a link to the plan journal, then the
requirements to a link to the spec. The `Closes` lines of the owed actions and the
historical reviews are never cut, because `deliver` reads them. If those alone are still too
long, `deliver` refuses and names `forge.pr_body: minimal`. A spec block that opens a code
fence and never closes it is not pasted: a pointer to the spec stands instead, because the
rest of the body would read as code. Text pasted from the spec is changed in one way: a
closing word next to an issue number gets backticks, so merging cannot close an issue
by accident. A link appears only for a commit that a remote branch holds, and not under
stealth. Where fr keeps its files outside your checkout, the **Owed actions discharged**
section lists, from the feature's own journals, each owed issue that `fr journal resolve`
already settled, in words that are no closing keyword.

Two of those sections deserve a word. The first is the **proportionality
report** from `fr plan proportionality`. It lists:

- new files that nothing refers to;
- changed files that no phase said it would touch;
- the diff's size against the plan's own estimate, flagged when it runs past
  twice that;
- how many agentic phases the plan used against the requirements they serve,
  naming any phase with no ask of its own.

It exists because an autonomous run usually fails not with a wrong change but
with a larger one than you asked for. A reviewer who looks at a green diff has
no easy way to see what does not belong there. It is a report, not a
gate, so nothing in it blocks delivery. But it is not optional either: marking
`deliver` done runs the report itself and records a fingerprint of it. You can
then check the one in the pull request against the one the tool saw. The
second is the `fr run cost` table, which writes down what the run spent
beside what it produced.

Some changes code alone cannot finish: a deploy key to create, a token to
rotate once the merge lands, a setting only a person with the right
credentials can flip. The plan can declare those as **manual operations**
(`fr ops`, see `docs/ops.md`), each with a check that says whether it is done.
The description then gains a **Manual operations** section that lists each
one, its phase and its last recorded state. `deliver` never waits on them,
because the agent that delivers does not hold those credentials. Instead two
gates hold the run: `ops-pre` holds the merge while a pre-merge operation is
open, and `ops-post` holds the close-out while a post-merge operation is. The
operations belong to the DevOps stage described next. A label that still
carries the old single name, `gate:devops`, is read as `ops-post`. Before the
merge it is also read as `ops-pre`, but only while the plan has a pre-merge
operation, or while fr cannot read the plan.

### 9. How does the run confirm the merge and close out?

A run whose plan carries manual operations, or whose specification declares
`gate: ops-post`, closes out differently. Resolving `deliver` ends with
`fr ops gate --run <run-id>` instead of the close-out line below, and its
`fr pickup --run <run-id>` brief is a **DevOps brief** with that one command. You run
it yourself at a terminal. It refuses anywhere else, so an agent cannot run it
for you. It works through eight recorded stages:

1. apply the pre-merge operations in a separate workspace, on a profile that
   holds the credentials;
2. pass `gate:ops-pre`, so that the merge queue can land the pull request; the stage
   never merges;
3. verify the merge;
4. apply the post-merge operations;
5. record the specification's ops-post steps;
6. pass the gate;
7. hand any tester steps to the Tester gate;
8. archive under `repo`; under quiet and stealth, close the feature out on the
   artifact branch, with no housekeeping pull request.

It records each stage in your own state outside the repository. So it is safe
to stop, and a rerun picks up where it stopped. The rest of this section
describes the ordinary close-out, which every other run gets.

Resolving `deliver` prints a handoff line:
`closeout: after the PR merges, start a NEW session in <workspace> and run
fr pickup --run <run-id>`. The session that opens the PR is not the one that
closes it out. Close-out happens later, after a human merge, in a session with
none of the delivering one's context. At that point `fr-goal`'s only job is to
relay that line to you word for word, after it pushes the commit that carries
the final cursor.

You report the merge and open that new session. There, `fr pickup --run
<run-id>` reads the run's own record and prints a self-contained brief. It
builds the brief from nothing but that file and the artifacts it names:
branch, PR, spec and plan paths, and the closeout steps as exact commands. It
does so because the new session inherits none of the delivering one's memory.

For a schema-2 run, one line of JSON comes before the brief: the run's unit, which
`fr run status <id> --json` prints too. Read from a checkout that is not the run's,
a delivered run says `"action": "complete"` and `"publication": "published"` once its
finished cursor is the pushed one:

- under quiet, from any checkout, the base checkout and a fresh clone included;
- under `repo`, from a checkout that holds the cursor: the default branch does once the
  run's branch is merged;
- under stealth, from a workspace whose marker names the tracking repository.

An unfinished run, or one whose finished cursor is not the pushed one, says `wait`
there, and why. In its own workspace an unfinished run names its next unit, or what it
waits for. A delivered run's `publication` there says `local only` once the merged
branch is deleted and pruned. Neither command itself writes anything. `fr pickup --run`
without `--json` first runs the migration check, which may; `--json` skips it.

An unfinished delivery gets no brief: a schema-1 run is refused with exit 2, and a
schema-2 run prints its unit and exits 0. Under quiet or stealth, if the
branch landed before delivery finished, it can instead report an explicit
after-merge closure (below). That is a notice, not a delivery or gate brief.

Under quiet and stealth the brief is shorter, because nothing lands on a product
branch. You run it from the base clone (under stealth, from the workspace, whose
marker names the tracking repository). After `verify-merge`, described next, it
lists the Test Plan steps, each with the `fr closeout outcome` commands that
record its outcome in the feature's `after-merge/` directory and push it. Then
comes `fr status`, then the out-of-scope findings, then `fr closeout feature
--feature <b>`, which checks that every step has an outcome, files each listed
finding as an issue, records the merge on the placement branch and pushes it,
and last `fr isolation down`. With no tracker configured the brief says instead
that the findings stay recorded in the journal and the PR body. A step with no
outcome holds the close-out: the command names what to record, and once that is
recorded you run the same command again. It brings up no housekeeping workspace
and opens no pull request (see "What does merged mean under quiet and stealth?"
below). The rest of this section describes the brief under `repo`.

The brief opens with `fr isolation verify-merge --branch <b>`. That command
resolves the remote's own default branch itself (no flag needed). It freshly
fetches that branch, confirms the PR state, and checks both content and landing
history. A later edit can supersede a landed change, including a deletion
followed by a different file at the same path. For a squashed deletion, the
forge must tie the exact head to the landing on that base. If a change is
missing or uncertain, stop and inspect the history rather than replaying it.

Next the brief brings up the housekeeping workspace, `fr isolation up --branch
chore/archive-<slug>`. The Test Plan outcomes are committed with the close-out, and
the default branch takes no such commit, so the steps after this one run inside
that workspace.

Then comes the specification's manual Test Plan, if it has one, named by path.
This is different from the acceptance tests gathered during implementation. It
may require you to open the real application, watch production behavior, check
a dashboard, or do an operation with access the isolated agent never had. Under
each step the brief prints the `fr closeout outcome` commands that record it as
ran, owed or not applicable. Archive holds the plan until every step has one.

Next the brief runs `fr status` to confirm every phase is complete.

Then the brief lists each out-of-scope finding from both journals by its
qualified id (`<scope>/<slug>/<id>`) with its title. One command follows:
`fr archive --branch <b> --issues <ids>`. Archive itself files one tracker
issue per id you keep. `--no-issues` files none, and under `tracking none`
there is nowhere to file, so the findings stay in the journal and the PR body.
Archive writes a `deferred` record pointing at each issue into that finding's
journal, staged for the same housekeeping commit. A finding you do not file
stays visibly out of scope; nothing closes it silently.

The same archive run also prices any earlier closeout's session in its usage
file. No acceptance row needs retargeting: rows cite specs and plans
logically, so an archive moves nothing in them. Archive moves the plan, its
journal and its run record.

Then the brief gives the commands to commit and push that work, and to open
the housekeeping PR. When an outcome closed an owed step, its command printed a
`Closes` line. The PR body carries each of those lines, so the issue closes
when the PR merges. All of this runs in the housekeeping workspace, never
inside the just-merged feature branch. Last come two `fr isolation down`
commands: one for the feature branch, and one for the housekeeping branch once
its PR has merged
(`packages/fr/src/fr/run/closeout.py`,
`plugins/super-fr/skills/fr-goal/SKILL.md`, the "Post-merge close-out"
section).

### What happens when one goal spans several repositories?

The delivery unit is still one repository: one workspace, one plan, one branch
and one PR. A coordinating spec may cover several repositories. `fr-goal` then
locates each checkout and assigns one isolated agent per other repository. Each
agent runs this same pipeline from planning onward in its own repo. The spec
and the PR order hold the dependencies between repositories, not a plan
phase's local `depends_on` field (`plugins/super-fr/skills/fr-goal/SKILL.md`, §1 and §2).

The shape decides how finely fr hands out its work. It declares one of three
units: a whole run as a single item, which is what the shipped shape does; one
item per plan phase; or one item per target repository of a cross-repo spec.
The manifest declares the unit; the tool does not fix it. So how finely fr divides
a goal is a property of the pipeline you chose, not of the machine that
happens to run it.

<!-- site:illustration up-recipe -->

## How do you configure it?

There is still no `fr-goal` settings screen or per-command flag. It takes the
feature-specific intent from your request and gets the rest from the project,
including one optional repo settings file (below). The project supplies its
isolated development environment, specification folder, plan folder and
acceptance criteria. The sequence is one of those project-supplied inputs too.
A repository that wants a different pipeline writes a shape; it does not look
for a flag that bends this one.

| Input or boundary | Source | Effect |
|---|---|---|
| Goal and autonomy request | Operator prompt | Defines scope and activates the skill. |
| Workflow shape | `.fr/workflows/<name>.yaml` in the configuration space (quiet: on `fr-config`), else the shipped copy | Defines the steps, their kinds, gates, and dispatch granularity. |
| Run record | quiet: `run.yaml` in `$FR_RUNS_DIR/<run>/` on `fr`; `repo`: `docs/fr/runs/<run-id>.yaml` | Tracks the cursor, each step's outcome, and what it emitted. |
| Product decisions | One question round (rarely two) | Constrains the spec and all later work. |
| Devcontainer profile | `.devcontainer/<profile>/devcontainer.json` | Defines isolated execution. |
| Profile secrets | `~/.config/fr/secrets/<repo>/<profile>.env` | Exposes only configured runtime secrets. |
| Spec | `$FR_SPEC_FILE` under quiet or stealth (`fr settings paths --shell`); under `repo`, the specs directory (`fr spec show <slug>`) | Records design, acceptance tests, and optional manual Test Plan. |
| Acceptance matrix | one fragment per feature, folded into the effective matrix (never stored): quiet, `acceptance.yaml` in the feature's directory on `fr`; `repo`, `docs/acceptance/features/<spec-slug>.yaml` | Tracks each business promise and the evidence proving it. |
| Plan | quiet: `$FR_PLANS_DIR/<plan>/` on `fr`; `repo`: `docs/fr/plans/<slug>/` | Defines phases, TDD steps, and acceptance-test links. |
| Model per phase tier | `~/.config/fr/models.yaml` | Chooses which model implements a phase of a given difficulty. |
| Manual-phase placement | Dependency on human action | Selects back-loaded continuation or front-loaded pause. |
| Repository topology | Local and cross-repo spec references | Produces one plan and PR per repository. |
| Repo settings | quiet: `.fr/settings.yaml` on the `fr-config` branch; stealth: `<target-dir>/.fr/settings.yaml` on the tracking repo's `<branch>-config` branch; `repo`: `.fr/settings.yaml`, read from the default branch | Turns policy features off, withdraws workflow shapes, drops informational PR-body sections, quiets the forge, sets the git policy, and (quiet) moves fr's records onto the `fr` branch. |

### What can the repo settings change?

A repository can change what fr does on its behalf with one file,
`.fr/settings.yaml`, in its configuration space. Under quiet it is on the `fr-config`
branch, which `fr settings init` creates on a fresh repository (below), and a change
to it is a pull request into `fr-config`. Under `repo` it is a committed file of the
product, which `fr settings init --repo` writes with every key commented out at its
default, and with a line that says what the other value trades away.
`fr settings show` prints what is in effect and where each value came from.
A repository with no settings, and so no placement switch, reads as `repo`; only an
initialization or a move changes placement.

fr reads the file from the fetched tip of `fr-config` under quiet, and from the
default branch under `repo`, never from your working tree or the feature branch.
That is deliberate: otherwise a branch could relax the very controls that review
it. An edit to the settings takes effect once it lands there. A file fr cannot
read stops the command with a message; fr does not quietly fall back to the
defaults.

- **Policy off.** `artifacts.acceptance`, `artifacts.test_plan` and `artifacts.gates`
  each take `on` or `off`. Off means fr neither writes nor asks for that kind of
  record. Every place that would have mentioned it says "disabled by repo
  setting" instead of going silent.

- **A quiet forge.** `forge.labels`, `forge.comments` and `forge.issues` stop fr
  from writing that kind of thing to the forge; an out-of-scope finding it would
  have filed stays in the journal. `forge.pr_body: minimal` keeps the live pull request to
  a plain summary. The full body fr renders stays beside the run: `pr-body.md` in the
  run's directory under quiet, `<run-id>.pr-body.md` under `repo`, and that is what
  you review.

- **Fewer PR-body sections.** `forge.pr_sections` (settings `schema: 3`) takes
  `proportionality`, `cost` and `settle`, each `on` or `off`. An off section is
  left out of the PR body and `deliver` no longer requires it. The settle check
  itself still runs; only its section goes.

- **Fewer workflow shapes.** `workflows.disabled` (settings `schema: 3`) lists
  shapes the repository does not offer. `fr run start`, a brainstorm's `shape:`
  change and `fr run adopt` refuse a listed shape and name the ones still
  available. A run that already started on it keeps going.

- **Asking before a push or a pull request.** The skills push with `fr push` and
  open the draft with `fr pr create`, never with `git push` or the forge's own
  command. Under `git.push: ask` or `git.pr: ask` each of them stops once,
  prints a request and waits for you: the agent asks you a question that names
  the request and offers the option `Approve <request-id>`. It records your
  answer as a decision in the run's own journal (the spec's, or a debugging
  session's debug journal). Before it writes anything, fr checks the session's
  transcript for that exact answer to that question; any other answer is a no.
  Where fr cannot read the transcript, or pair your answer with its question,
  it refuses and does not trust the claim; marking the pull request ready and
  merging it stay yours either way. Those three, `fr push`, `fr pr create` and
  a change to the repo's configuration, ask through the run's journal. A
  configuration change asks under `git.pr` only: the branch it pushes is fr's
  own, so `git.push` does not ask for it. Some
  commands push or open a pull request outside any run: `fr placement move` and
  `migrate-branch`, `fr debt
  archive-pr`, `fr ops gate` and `fr tester gate`. Under `ask` each of them asks
  you once, on the terminal, before its first write whose setting is `ask`, and
  names every push and pull request it will make. For `fr ops gate` and `fr tester
  gate` under `git.pr: ask` alone, that write is, under `repo`, the housekeeping
  pull request, after their pushes; under quiet and stealth there is no housekeeping
  pull request, and the only one is `fr ops gate`'s code pull request, opened only
  when an operation changed product files. A no stops the command before that write. With no terminal
  it refuses, before that write; the debt sweep skips instead and exits 0, so its
  scheduled job stays green. The
  unattended triage driver never asks. In a repo under `ask` it pushes no branch
  and opens no pull request (it still pushes its own lease and state): it holds the repo's merge queue and
  says why. It still closes a landed feature out, on fr's own branch. `fr triage batch
  merge` holds the queue the same way.

- **Squashing what you never pushed.** Under `git.history: squash-unpushed`, `fr
  push` folds the commits the remote does not have yet into one per stretch of
  work. It keeps merge commits and fr's own migration commits as they are. It
  never rewrites a commit you already pushed and never force-pushes, and
  the code it pushes is exactly the code you had.

- **Commit subjects.** `git.commit.with_issue` and `git.commit.without_issue` are
  templates over `{type}`, `{scope}`, `{summary}` and `{issue}`. fr's own commits
  use them, the agents are told them, and `fr push` refuses a commit whose
  subject does not match. The issue comes from the run (`fr run start --issue <n>`).

#### What is the quiet placement?

Some repositories do not want fr's records on their feature branches at all:
no plans, journals or run cursors in the pull request, and no `chore(fr):`
commits in its history. For them there is the **quiet** placement.
Run `fr settings init` on a fresh repository: one with an `origin` whose default branch
holds no fr records, product settings or fr configuration yet, and that has no `fr` or
`fr-config` branch. It pushes an orphan
`fr-config` branch holding `.fr/settings.yaml` with `placement: quiet` and a separate
`fr` branch for records. It tells you if `fr-config` still needs its protection rule or
the optional configuration app is missing. If fr cannot check the forge, it says so.

The unflagged command refuses to switch an existing repository when the default branch
already holds fr records, product settings or configuration which belongs on `fr-config`,
or when `origin` already has an `fr` or `fr-config` branch.
Use `fr placement move --to quiet` to carry those files. If there is no `origin`,
initialization writes product settings (`repo`) and says why. `--repo` and `--quiet`
choose explicitly. `--stealth <tracking-repo>@<branch>` only writes a stealth target's
settings on the tracking repository; stealth itself is chosen per run, never by a
repository setting (below).

Explicit `fr settings init --quiet` still supports finishing an interrupted setup: if
only `fr-config` was pushed, it can push the missing `fr` branch (before fr 9.2 the
old-copy sync was needed instead). If `origin` holds only the old `fr` switch, it
builds `fr-config` from those bytes. Initialization never overwrites an existing switch.
The product-branch placement notice stays off until a separate release, after three
consecutive waves on super-fr with no open `placement-defect` issue and quiet runner
dispatch working.

The switch is that file on `origin/fr-config`, with a line naming `placement`.
fr fetches both branches and reads `fr-config` first. A repository without a
switch is `repo`, and so is any clone with no `origin`. Some other branch that
happens to have the name `fr`, with a `settings.yaml` that names no placement,
is not a switch either, and `fr placement move --to quiet` refuses to build on
it. A clone that keeps its refs in a reftable reads the switch through git.

From then on fr writes every record into a second worktree of `fr`, at
`~/.cache/fr/worktrees/<repo>/fr`. Each feature has one directory there,
`features/<month>/<name>/`: the month its work started, and the branch name without
its prefix. So the branch `feat/q`, started in December 2026, writes in
`features/2026-12/q/`, and everything about that work is in this one place:

- `spec.md`, `spec-journal.md`, `acceptance.yaml` (its acceptance rows) and
  `change.yaml` (its change fragment);
- `plans/<plan>/`, with the plan's phases, its `ops.yaml` and its `journal.md`;
- `runs/<run>/`, with `run.yaml`, `usage.yaml`, `shape.md` and `records/`;
- `after-merge/`, for what is recorded once the feature has merged.

The feature, its spec and its first run share one id, `2026-12-q`. Use that id
wherever a command asks for a spec or a run. A second run is `2026-12-q--run-2`,
and the plan `api` is `2026-12-q--api`. Acceptance rows work the
same way: `fr acceptance add` and `set-status` write this feature's
`acceptance.yaml`. `fr acceptance init` creates no CI workflow,
rule file or `.gitignore` lines on the product branch.

One feature is one branch and one pull request. The first command that writes
something for a branch makes its directory, with a `feature.yaml` that names the
branch, and pushes that commit at once, so another clone cannot take the same
name. When the name is taken, the next branch gets `q-2`. From then on each fr
commit on `fr` touches only its own feature's directory. A second branch cannot
build a spec that another branch is building: fr refuses and names that branch.
When the first branch was given up, `fr run adopt <spec or plan> --take-over`
hands the feature to the branch you are on. The run the first branch left stays
as it is, and yours is the feature's next one, `2026-12-q--run-2`. To carry its
answers and finished phases into one run instead, add `--supersede`: fr shows
what it would do, and `--yes` does it. fr refuses the take-over once the first
branch has merged, or when it cannot ask the forge whether it has. A refused or
previewed take-over changes nothing: the feature stays with its branch.

An older fr kept these files in another layout, one directory for each branch
name. fr still reads a branch in that layout. A command that would write there
refuses, and names `fr placement convert`. Only the results that `fr ops`
records still go in.

Every workspace of
the repository shares the one `fr` worktree, so fr's commits and pushes there
take a lock in its git directory. A rebase left in progress there, or hand
edits to its tracked files, fr reports as exactly that. `fr migrate artifacts`
and the migration check before every command rewrite only your own feature's
records. They report another feature's stale ones for its own workspace to
migrate. `fr validate artifacts` reads every feature.

Renaming a branch cannot move its files on `fr` yet: it refuses before it writes
anything, so nothing lands in your checkout. `fr debt archive-pr` has nothing to
archive by pull request, so it says so, writes nothing and exits 0. `fr archive`
works only as `fr archive --branch` (see merged status below). A repository-configuration
command such as `fr init agents` may write files that do belong on the product
branch. fr then makes no commit for them and says so: you commit them yourself.
If an fr record ever does reach your checkout, the commit fails with an error,
not a warning.

`fr push` pushes your feature branch and `fr` together in one
`git push --atomic`, or `fr` alone when only bookkeeping moved. Another
feature may have pushed `fr` in between. Then it fetches, replays its own fr
commits on top (the paths never overlap) and tries again, at most three times.
It never force-pushes `fr` and never rewrites what is already there. The
commit-subject check and the squash apply to your feature branch only.
[Runner dispatch](fr-dispatch.md) (`fr apply --to`) reads the pushed plan and spec
together from `origin/fr`. Fetch the default branch, `fr` and `fr-config` with
`git fetch origin` in the bridge checkout; it needs neither a run cursor nor a checkout of `fr`.

Under quiet the policy keys come from `.fr/settings.yaml` on the `fr-config`
branch, and fr ignores a `.fr/settings.yaml` on the default branch
(`fr settings
show` says so). Whoever can push to `fr-config` can therefore change the
policy, so **give the `fr-config` branch the same branch protection as your
default branch.** The records themselves still go to the `fr` branch.

fr fetches `origin/fr` and `origin/fr-config` at `fr isolation up` and at
`fr run start`. Both refuse when they cannot reach `origin`, and name
`git remote -v`; they do not guess the placement. `fr isolation up --no-fetch`
and `fr run start --no-fetch` read the last fetched branches instead and say so.

The workspace records the
placement it was set up under, and a later disagreement refuses, naming both.
If you change the `placement` in `fr-config`'s `.fr/settings.yaml`, or, from
fr 9.2, delete or rename `fr-config`, the workspace stops (before 9.2 fr falls
back to the old copy on `fr` while `fr-config` is gone, so the workspace stops
only once that copy is gone too);
fr does not quietly send records back onto the feature branch. A workspace set
up before the switch appeared counts as `repo`. It refuses the same way. fr
never adopts a local `fr` branch that is neither behind nor ahead
of `origin/fr`, and `fr settings init --quiet` refuses while one
exists. One known limitation: a host whose fr predates quiet support never
looks for the switch, and writes its records on the feature branch as before.

#### What is the stealth placement?

Quiet still puts fr's records in the product's own remote. Sometimes even that
is too much: the repository is someone else's, and nothing of fr may reach it,
not a branch, not a label, not a comment. For that there is the **stealth**
placement. Unlike quiet, it is never a setting of the repository: you choose it
for one run.

Tell fr-goal or fr-debugging `mode=stealth <tracking-repo>@<branch>`,
and they pass `--stealth <tracking-repo>@<branch>` to `fr isolation up` and
`fr run start`. Or start from a clone of the tracking repository with
`mode=stealth target=<path>`. That passes `--target <path>` and takes the
tracking repository and branch from that clone. fr refuses a
`.fr/settings.yaml` saying `placement: stealth`, because you choose stealth per
run.

The workspace's isolation state and its `.fr-isolation` marker record
`placement: stealth` and the tracking ref. Every later fr command run there
therefore knows it. git excludes the marker, so `git clean -fdx` removes it. fr then
finds the placement in the isolation state and refuses every command. It names
the `fr isolation up --branch <branch> --stealth <ref>` that writes the marker
again. A marker fr cannot read (truncated, recorded for another directory)
refuses the same way: fr never reads a lost placement as `repo`.

fr clones the tracking repository to
`~/.cache/fr/worktrees/<repo>/stealth--<tracking-slug>`. Each target has its own
directory there, named `<host>--<owner>--<repo>` from the target's remote
(`local--<name>` for a local path). Below it the layout is quiet's, with the same
directory for each feature and the same rules.

fr commits every state write of a feature in that clone. It pushes each one to the tracking
branch with a compare-and-swap push, and only as a fast-forward: fr never
forces a commit over one another host pushed. Another target or host may have
pushed in between. Then fr fetches, replays its own commit on the new tip and
tries again, at most three times.

The first look at the clone by a command that writes a feature's state
fetches it under the clone's lock and brings it to the tip. fr refuses a clone
that cannot fast-forward. It also refuses one that holds unpushed commits that
will not replay. It does not read such a clone as the state. An epic write works
differently: it does not need the clone to be at the tip, and leaves its unpushed
commits alone. See [Epics under quiet and
stealth](../epics.md#epics-under-quiet-and-stealth).

A push the tracking repository refuses is fatal. So is a commit the clone
refuses, because a change fr did not write, outside any feature's path, is in
the way. The command exits 2. fr drops this command's commit and puts back the
files it wrote, so the cursor never moves on your machine while the tracking
branch did not. Nothing else in the clone changes, not even another
workspace's file waiting for its own commit. The tool refuses an
unreachable tracking repository, or a branch it does not have, at
`fr isolation up`, at `fr run start` and before any other fr write. It writes
nothing.

The target receives only your code and one draft pull request with a plain
summary. `fr push` pushes the feature branch alone. It refuses a commit that
carries a path only fr writes (its artifact trees, `.fr/`,
`.claude/agents/fr-*.md`, the plan validator). It also refuses a message that
names fr (`chore(fr)`, an fr command, the placement).

`fr pr create` refuses a
title or body that names fr or carries its markers. Under `git.history:
squash-unpushed` the squashed commit's message is the subject and the folded
subjects, with no line crediting fr. Every push of a product branch fr makes,
from any command, goes through the same check.

The commands that would write repository configuration into the target
(`fr init scaffold`, `fr init agents`, `fr init validator-wrapper`,
`fr settings init`) refuse before they write. So does every forge write except
that one draft: `fr apply --yes`, `fr gate pass --yes`, `fr debt issue --yes`
and the rest exit 2. The forge clients themselves refuse an issue, a label or a
comment there. Stealth sets `forge.labels`, `forge.comments` and `forge.issues`
to `off` and `forge.pr_body` to `minimal` itself. `fr settings check` and
`fr run start` refuse a tracking file that sets one of them to anything else.

The policy keys come from `<target-dir>/.fr/settings.yaml` on the tracking
repository's `<branch>-config` branch.
`fr settings init --stealth <tracking-repo>@<branch>` writes and pushes that
file. fr ignores a `.fr/settings.yaml` in the target and prints that it did. fr
refuses a tracking repository more visible than the target. That means a
public one for a private target, or an internal one. It also refuses a visibility it cannot
read or does not recognise; a local path counts as private. fr reads the
target's visibility through the forge type its checkout declares. It asks on
the host of the target's own remote, so it asks a self-hosted target on its
own forge. A checkout
whose forge names another host counts as unreadable, and so does a Gitea forge
(whose client fr cannot pin to a host).

You resume a stealth run from the tracking repository, on any host:
`fr isolation up --stealth <tracking-repo>@<branch> --resume <run-id>` from a
clone of the target. fr pushes code before state. Beside the run cursor it
keeps `<run-id>.stealth.json` with the target's remote, its branch and the
pushed product head the state describes. On resume fr compares that head with
the branch:

- equal: it resumes;
- the branch ahead: it records the new head again (the last step's
  bookkeeping);
- the state ahead: it refuses, naming the commit the branch lacks.

Under stealth, code reaches the target only after you approve it. Stealth sets
`git.push` and `git.pr` to `ask`, whatever the tracking file says, and
`fr settings check` refuses a tracking file that sets either one to `auto`.
So no phase pushes, and no phase uses `tests: ci` as its own evidence, because
that needs a push: a phase proves its work with a local test log, or, under a
`tests: ci` the repository declares, runs its fast tier and leaves the suite
evidence to `deliver`, as anywhere. The first code push is when
`deliver` opens. There `fr push` asks you to approve it, `fr pr create` asks
again, and every later push that adds code asks once more. fr's own records
still go to the tracking repository on every write, without asking.

That has two costs. Until the first push, the phases' code exists only on the
host that wrote it, so a `--resume` on another host before `deliver` does not
bring it along. And fr checks your approval by reading the session's
transcript. On a harness where it cannot, a stealth run cannot push or open its
pull request through fr, and stops when `deliver` opens.

fr refuses runner dispatch (`fr apply --to`) under stealth.

One resolver answers where fr's records live, and `fr settings paths` prints
its answers. `--shell` gives `FR_PLACEMENT`, `FR_ARTIFACT_ROOT`, `FR_FEATURE`
and one shell-quoted `FR_<KIND>_DIR` (or `_FILE`) line per kind, such as
`FR_PLANS_DIR`, ready for `eval` in a hook. `--json` gives the same keys as one
object. Outside a git repository it prints `FR_PLACEMENT=none` and still
succeeds, so a hook can call it anywhere. Under `repo` the paths are the ones
in the table above. Under quiet, `FR_PLACEMENT=quiet`, `FR_ARTIFACT_ROOT` is
the `fr` worktree and `FR_FEATURE` the feature id.

The workflow is not one large program. The shape supplies the sequence, the
skill supplies the judgment each step needs, and smaller commands and safety
checks enforce the risky parts. They protect the original checkout and inspect
the plan. They keep remote work from starting before its instructions are
available. They warn about pushes to closed pull requests, and they compare
the merged result. These checks are guardrails with documented limits, not a
security boundary.

Shapes and run records arrived in super-fr 4.0.0, which matters in two narrow
cases. An older `fr` cannot read a plan that names its own workflow shape at
all. So such a plan requires the new version; it does not degrade. Plans that
name none do not change. And you may have written your own runner to execute
work elsewhere. Its interface now receives a single work item, not a
plan-and-phase pair, and that lets one runner serve shapes of different
granularity.

#### What does merged mean under quiet and stealth?

Under both placements the default branch carries none of fr's files, so "this
feature merged" cannot mean "its plan is on `main`". It means its code branch
merged. A feature's first fr commit writes its `feature.yaml`. That file names the
branch and, as `base`, the commit the branch started from. Only commits past
`base` are the feature's. A branch fresh from the default branch, or behind it,
never counts as merged, however reachable its head is. Each `fr push` also adds the
head it pushes to the `heads` in that file, in the same atomic push.

A feature counts as merged when one of its heads holds a commit of its own and is
reachable from the default branch. A head is a live ref of its branch or one
recorded in `heads` (under stealth, the product head each run recorded). Its
place in the order is the first-parent commit of the default branch that
brought it in. That answer only grows: a commit after the merge, or a branch
deleted after it, never un-merges a feature.

A squash or rebase merge leaves no head on the default branch. So
`fr archive --branch` and `fr acceptance status` also ask the forge for the
branch's merged pull request (a read, which stealth allows). They take its
merge commit when that commit is on the default branch's first-parent line.
With the forge unreadable, they say that they found no merge and that a squash
or rebase merge needs the forge.

The acceptance fold applies merged features' amendments in merge order. It
reads each merged feature's rows as they were at its merge: from the last
pushed fr commit of its directory at or before the merge commit. From then on
those files are frozen, and `fr validate artifacts` names one that changed. What
is recorded later (a walk, an outcome of the Test Plan, a status change) goes to
`after-merge/`, and fr reads it after them. A change never pushed does not count
as merged.
On the feature's own branch it is pending, and `fr acceptance check` refuses an
in-place edit of a merged row there, as on the default branch under `repo`.
A directory that holds only such later records and no feature is a record filed in the
wrong place: `fr validate artifacts` names it and says where its files go.

`fr acceptance status` shows a feature's amendment the moment its code merges,
and lists the merged features. `fr status` and `fr debt` read the same answer
for plans; they date a plan by the history of its path in the fr worktree. A
feature that has not merged counts only in its own branch's view.

Archiving moves nothing. `fr archive --branch <branch>` checks that the branch
has merged. It then appends one record to `after-merge/merged.yaml` in the feature's
directory: `merged: <sha>`, the commit that brought the feature in (and the pull
request, for a forge merge). When fr can prove which head landed, the record names
it as `head: <sha>` with `landed: true`: the merged pull request's head, or the
second parent of a merge commit when `fr push` had recorded that head before the
merge. When it cannot, the record has no `head`. That is so after a fast-forward, and
when the branch, or a head fr recorded for it, is at that merge or at a later commit
of the default branch's own line. The record then lists the known heads that show the
merge as `evidence: [<sha>, …]`, which says nothing about which one landed. An older record with a `head` and no `landed: true` still
reads: that head counts as the landed one only beside a `pr`. fr writes the record
in one commit on `fr` that it
pushes (under stealth, on the tracking branch, compare-and-swap). Run again, it
writes nothing, except that it pushes a record whose earlier push the remote refused. It
works for a branch deleted after its merge.

If the branch landed with only the final `deliver` pending or running, run
`fr archive --branch <branch>` **even if you already archived it**. It appends
a `merged_before_deliver` note for each eligible run. `fr status` stops listing
that run as owed, and `fr pickup --run <id>` reports that delivery was not
verified. A converted run's original id still works. The note applies only to
the matching landing and unchanged frozen cursor. A missing recorded head,
an unfinished prerequisite, a blocked or failed delivery, or a workflow that
no longer matches the cursor prevents this recovery. The cursor stays as it
was. This supplies no test or review evidence, passes no gate and does not
replace feature close-out.

If a branch name was reused, follow the exact command printed by pickup:
`--branch` can take the older feature's id when no branch claims that name.
Archive needs the forge to confirm a squash or rebase by PR, head and merge
commit. Status reads the pushed records offline; a note is an administrative
record, not independently verifiable proof. Resolve dirty or conflicting records
before retrying. An operator step cleared without asking counts only with its
recorded reason; it never becomes an operator answer.

`fr archive <plan>` and
`fr archive --all` refuse, naming `--branch`.

The whole close-out of a merged feature is one command:
`fr closeout feature --feature <feature-id>`. It checks that every Test Plan step of the
feature's runs has an outcome. It files the runs' out-of-scope findings as issues, with
the same code and the same marker as `fr archive --issues` under `repo`. Then it writes
the `merged:` record and the repriced usage files of the feature's own runs, in one
commit on `fr`, pushed once. It opens no branch and no pull request on the product
remote, and it writes nothing below another feature. Stealth turns the forge's issues
off, so there the findings stay in the journal, as under `repo` with `forge.issues:
off`. Its record carries `closeout: true`. The second time, it reads that record and says
`already closed out`. A record from `fr archive --branch` does not count, because that
command checks no outcome and files nothing. A step with no outcome holds the close-out:
the command prints each held step and the `fr closeout outcome` lines that record it,
exits 1 and records nothing on the placement branch. If it filed an issue before a hold
or a refusal, it lists that issue, and the next run reuses it.

The record is a cache, never the truth. Every read checks it again. fr ignores
a record that disagrees with the default branch and names it in a note, and a
record never makes an unmerged branch merged. A forge merge's record counts
without the forge only when its head is one fr recorded for the feature and
neither it nor its merge commit is in `base`.

#### How do you move between placements?

A repository is not stuck with the placement it started under. `fr placement move --to
quiet` (or `--to repo`, or `--to stealth --tracking <repo>@<branch>`) moves every one
of fr's files, archived features included, in four steps: **copy**, **verify**,
**switch**, **remove**.

Out of `repo`, the copy reads the default branch and gives each feature its own
directory, `features/<YYYY-MM>/<name>/`. What belongs together lands together: a
run goes beside the spec and the plan that its cursor names, also when that cursor
names the default branch. The same rules decide this when `fr placement convert`
converts an older branch. Each feature gets a `feature.yaml` and a `merged:` record
worked out from the default branch's history. So a feature merged long ago still
reads as merged, in the same order, and it is frozen at its own merge. A spec with
an unstarted plan gets no merge record: it stays open for the branch that takes
it. When fr cannot tell whether anyone started a spec, it keeps the record and
names the spec. A repository that still keeps its files below the
old root, `docs/superpowers/`, moves too. After the copy, the move lists each branch on origin that
changes fr's files, with the command that carries it,
`fr placement migrate-branch`.

The copy is not published yet: no branch names it. Verify re-reads it. It refuses
unless its files and its acceptance fold are the same as the source's, and each
feature has the branch that its runs name. It names
each difference. A `.gitkeep` file is not copied, and the move says so. It also
refuses unless `fr validate artifacts` passes on the destination as it is laid
out, every feature with the `feature.yaml` and `merged:` record
fr wrote for it. The source may have moved since the copy (a feature merged in
the meantime). Verify and the switch both notice, and the move copies again
first, so it never switches on a copy that is missing a feature.

Only then does the switch happen. It first pushes the copy in one push, which is
never forced. Then it changes what says where fr's files are: the quiet switch written on
`fr-config` (and, before fr 9.2, in step on `fr`), or, moving back, a new
commit there that writes `placement: repo`, never a force push. A move from
`repo` to quiet creates `fr-config` itself at this step: one commit that holds
the switch and every configuration file of `.fr/` (`.fr/profiles.yaml` and
`.fr/plan-config.yaml` too, an executable file still executable). The switch is
the repository's own `.fr/settings.yaml` with its placement set to quiet and
every other key kept, so no setting goes back to its default. Only
`.fr/isolation-allow` stays in the product: the edit gate reads it from the
working tree. It opens no
pull request, because the branch has no rule yet; you add the rule after the
move. A move that stops before the switch leaves no `fr-config` behind. When
`fr-config` already exists, a file it lacks or holds with other bytes, and a
change to its switch, go through a pull request that fr opens. The move then
pauses, and you run it again after that pull request merges.
Remove opens a branch that deletes from the default branch the two trees fr
keeps its files in and the `.fr/` files the move carried to `fr-config`, and
nothing else. It pushes that branch and prints the `fr pr create` command for
its pull request. It pushes nothing to the default branch itself, and it
reminds you that git history still holds the files.

Other work can land on the default branch after the copy. The removal leaves those
files where they are and names each one, because the copy does not have them. On a
move to quiet it also prints the commands that carry them, to run in a new workspace.
On a move to stealth you run the same move again after the removal has merged. A file
that only went to the archive meanwhile is in the copy already, so it is removed.

A move back into `repo` lands through a pull request
too. So that move checks its copy, pushes the branch, and pauses. It finishes when
you run it again after the merge. A copy that fails the check is not pushed. CI recognises that pull request by what it holds: it accepts
it under quiet because its files are exactly the merged features `fr` holds,
byte for byte, and nothing more.

A move copies only fr's own files, the ones below `docs/fr/` and
`docs/acceptance/`. It may find anything else where it copies from, such as a
`.github/workflows/` file or a `.gitattributes` planted on `fr`. The move then
refuses, naming the path, before it writes anything;
`fr placement migrate-branch` refuses the same way. A name that holds a control
character, such as a newline, is not one of fr's either.

You can run every step again. A state file under the git directory records the
steps done. A move interrupted anywhere (a refused push, a closed terminal,
even between a step's commit and its push) completes when you re-run the same
command, with the same options. A different move refuses until it does. A move to quiet that
stopped between the push of `fr` and its switch leaves a repository that no reader
can judge, so every other fr command refuses there. The command that you started
goes on.

The default branch may have changed between that push and the switch. A new feature
is then added on top of the copy. A changed file of a feature that was already
pushed cannot be: what `fr` says of a feature is written once. The move ends with the
copy it pushed, and the last step names the files that came later. When an `fr` from
an earlier attempt is in the way, the refusal prints every command that puts it aside.

A move refuses while any
workspace of the repository has uncommitted work. It also refuses while other
work is in flight, and names each thing it waits for: a merge-queue entry
that is building, testing or green, a close-out under way, an open archive,
close-out, triage-state or debt-sweep pull request, and one of fr's change
fragments (a `.changes/<name>.yaml` that holds exactly `bump` and `summary`)
that no release has used yet. Other files below `.changes/`, such as another
changelog tool's, do not stop it. It reads the queue and the close-outs from
the scopes in this host's triage cache that cover the repository, or may, and
from every triage state branch on origin and on the state repositories that
those scopes or the repository's settings name, so a driver on another host counts
too. Anything it cannot read (the open pull requests, the default branch, a
triage state) also stops it, with the reason. When origin is not a forge URL (a
local bare repository), there is no pull request to read, and the move says
so. A move to stealth checks
that the tracking repository is reachable and no more visible than the target
before it writes, and it puts nothing of fr's on the target. A move from quiet
to stealth refuses while any quiet feature has not merged yet, and lists them,
because a live branch cannot follow the repository into stealth.
`fr placement move --run <id>`, run in a stealth workspace, moves that one run
out of its tracking repository. More people may read the repository than the tracking
one, so a move to quiet takes the run's files as they are now, in one commit. It
leaves behind every earlier version, every deleted file and the old commit messages.
A run that has merged stays under stealth when its files changed after the merge, or
when something was recorded after it. Only that private history tells what was true at
the merge, so the move refuses and names the files.

A stopped move of one run goes on only in the workspace it was started in. Run
elsewhere, the command changes nothing and names that directory. If the workspace is
gone, it prints the command that makes it again. Before it takes the run off the
tracking repository, it checks that the new place holds the run.

A move leaves a branch that was live during it as it was: its workspace
recorded the old placement. From then on every fr command there, `fr push`,
`deliver` and `fr validate
artifacts` (which is how CI notices) refuse, naming
`fr placement migrate-branch`. None of them moves anything.
`fr placement migrate-branch`, run in that workspace, moves the branch's own
files to where the placement keeps them and pushes both sides. When moving to
quiet, fr commits the copy on `fr`, removes the files from the product branch,
then records that branch's head on `fr`. Product commit hooks still run on the
product branch. fr's own commits on `fr` and `fr-config` skip those hooks without
changing Git settings or disabling signing for `git commit`. The initial copy,
built directly as a Git object, is unsigned.

If the move to quiet fails before publication, fr takes back its own changes.
If a writer moved a tip or edited a file in the meantime, inspect the reported
commits and paths before retrying. If Git lost the reply to a push, fr checks
both remote tips. Matching tips mean success. When publication is uncertain,
fr keeps the local commits: check both remote branches, then run
`fr placement migrate-branch` again in the same workspace to finish the push.
The retry uses the exact pair of commits, even if a hook rewrote the commit
message. If either local tip has moved, fr reports the pending pair and stops.

A branch cut before the acceptance rows had a file for each feature still holds
`docs/acceptance/matrix.yaml`, one file with every row. The command compares each
row with what the branch started from and with the merged rows on `fr`. A row the
branch added goes into its own feature with its walks and notes, a row it changed
becomes an amendment there, and a row it left alone stays as `fr` has it. If a row
changed on both sides, the command names it and changes nothing. Reports tracked
beside the matrix leave the branch, since `fr acceptance report` makes them again.
A change of the old `.devcontainer/fr-profiles.yaml` becomes a pull request to
`fr-config`. The file stays on the branch until that is merged. Run the command
again then, and it takes the file off.

The branch gets a feature of its own there, and that feature always names
the workspace's branch, whatever a run's cursor says. The branch may also have changed
a file of another feature: its spec, a journal, a plan or a run. That feature stays as
it was and keeps its names. The changed file goes into the branch's own feature, below
`evidence/changed-elsewhere/`, and the command names it. The same happens to a shared
file, such as an audit, that changed on both sides. Before it pushes, the command checks
that every old name still finds what it found, and that the merged acceptance rows read
the same.

A plan that no run had started when the repository moved sits in the feature of
its spec. In a new workspace, `fr run adopt
<plan slug>` finds it there and gives that feature to the workspace's branch in one
commit on `fr`: its `feature.yaml` names the branch from then on. The plan, the
spec and the acceptance rows stay in the one directory, and the run goes beside
them. Adoption refuses, and writes nothing, when two features hold a plan of that
name, when a run already took the plan, or when the feature has merged.

The cut-over is one way, by the operator's decision. `fr placement move --to repo`
can still write the switch back, but fr does not support that as a way out of the
cut-over, and the scenario below does not test it. The command refuses while
a merged feature has records made after its merge, or while `fr` holds an epic root, because
the repo placement has no place for either and the move would drop them. So the
real cut-over follows a fixed order, and a scenario walks the same order on a
small repository first.

Before the order starts, the artifacts must sit below `docs/fr/`. The default
branch and each open branch take that rename first: run
`fr migrate artifacts --yes`, and on an open branch merge the default branch
before you run it. Until then, fr refuses to read the old root and names that
command. The order is:

1. Cut a final release by hand, so that no change fragment is waiting.
2. Wait until the queue is empty and no close-out is under way. Close any open
   archive or export pull request.
3. Copy the triage inputs below `docs/triage/` to the scope's state branch:
   `fr triage state import --from docs/triage --repo <owner>/<repo>`. It copies
   them into the scope's state and pushes that state to its branch.
4. Run `fr placement move --to quiet`. It copies the artifacts, checks them,
   and then creates `fr-config` with the switch and the configuration. If
   `fr-config` already exists and holds files that the product does not, the
   move stops and lists them. Nobody reviewed those files. Read them on
   `origin/fr-config`, then delete them there, or keep them with
   `--keep-config-from-branch <sha>`, where `<sha>` is the tip you read. The
   move stops again if that tip or those files change.
5. Run `scripts/setup-config-app.sh <owner>/<repo>`. It creates the rule for
   `fr-config`, with or without the app that opens configuration changes.
   `--rules-only` creates the rule alone and never touches an installed app.
   Before it protects the branch, it shows the tip of `fr-config`, its files and
   the commits that no pull request brought, and asks you to trust that tip.
   With `--yes`, give `--trust-fr-config <sha>` instead. When
   the app is installed on the repository, the script also creates the
   environment `fr-config-app`, which only the default branch can read. Give
   `--key <path>` as well to store the app's key in that environment. If the
   default branch requires an approving review, the script refuses the app
   steps, because the app is a second identity that weakens the two-person
   guarantee. Run it again with `--accept-single-approver` to accept that, or
   remove the repository from the app's installation.
6. Run `fr placement migrate-branch` in the workspace of each open branch that
   carries artifacts, while the default branch still holds them.
7. Land the removal pull request through the queue, as any other pull request.
   It deletes only what the move carried. Each open branch then merges the
   default branch.
8. Adopt each later plan with `fr run adopt <plan slug>` in a new workspace.

The scenario is `tests/scenarios/cutover-rehearsal.sh`. It builds a repository
with live and archived features, runs and usage files, two epics, two
acceptance fragments (one with an amendment), an evidence file, a branch still
in flight, and a local remote. It checks that the in-flight branch moves with
`migrate-branch` before the removal lands, and still passes `fr push` after it
merges the default branch. From a fresh clone, `fr acceptance status` and
`fr debt` read the same as before the move, and `fr acceptance check` and
`fr validate artifacts` pass. `fr run adopt` leaves a run at `implement`, and
a run lands by merge and closes out with no housekeeping branch on the remote.
Run it with
`uv run pytest -m "" tests/integration/test_scenarios.py -k cutover_rehearsal`.

Under stealth there is no second side to commit on, because fr never commits
its own files on the target's branch, and pushes it only through `fr push`, on
your approval. A stealth branch's own commits may carry
fr's files (a spec committed with `git add -A`, say). Then `fr push` refuses
and names them. `fr placement migrate-branch` copies them into the tracking
repository, then refuses too. It lists the unpushed commits that carry them and
prints a `git filter-branch` command that takes the files out of exactly those
commits. Files you already pushed have reached the target, and it says so
plainly: taking them back would need a force push, which fr never makes.

A branch that only deletes fr's files is not drift. In CI, a checkout too
shallow to see `origin/fr` and the default branch refuses, asking for
`fetch-depth: 0`; it does not pass a branch it could not check. Elsewhere it
warns and goes on.

## How do you try it yourself?

Start in a repository that someone has prepared for super-fr. State the outcome
on the first line. Then use the second line for constraints that are unique to
the feature:

```text
/fr-goal Add import and export of saved dashboard filters.
Keep existing saved filters compatible, document the JSON format, and test round trips.
```

Expect this visible sequence:

1. The agent announces `fr-goal`, starts the run, and enters isolation before
   it examines code.
2. It explores the implementation and asks one question round sized to the
   decisions (rarely two).
3. After your answers, it writes and reviews the spec without section approvals.
4. It creates the plan, and the plan self-review runs as a command whose exit
   code decides whether the run continues.
5. It implements the agentic phases with TDD, one phase at a time. It reviews
   and fixes each one before it moves to the next.
6. Once every phase is done, it confirms that each one's review left a record,
   before any pull request exists.
7. It opens a draft PR and verifies it. Marking it ready is yours.
8. You complete any disclosed manual phase and merge the PR.
9. After you report the merge, it verifies the merged content.
10. When a manual Test Plan exists, it guides you through each real-world check.
11. It reports remaining acceptance debt and closes out the isolated workspace.

At any point you can ask `fr run status <run-id>` where the run has got to.
After the fact, the same record is in the pull request under `repo`. Under quiet it is
on the `fr` branch in `$FR_RUNS_DIR/<run>/`, beside the spec and the plan that the pull
request body links to.

If you leave a required
design question unanswered, do not expect a guessed implementation. The agent
should restate the open questions and wait. If a manual prerequisite blocks
later code, expect a reviewed spec and plan followed by a pause: under `repo` as a
spec-and-plan PR, under quiet on the `fr` branch. Those
stops are not failures of autonomy. They are the controls that keep
autonomous work from silently making operator decisions.

For a compact list of the surrounding skills and commands, run `fr skills`.
The canonical contract is `plugins/super-fr/skills/fr-goal/SKILL.md`, and the
shipped shape it drives is `plugins/super-fr/defaults/workflows/fr-goal.yaml`.
