---
title: "Verification strategies"
tldr: |
  A verification strategy says how a change is proven before or after it merges. This page is for the person who writes a strategy, or makes a repo usable by one.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/verification/**
---

# Verification strategies

A verification strategy says how a change is proven before (or after) it merges.
A run's spec names one in its `## Verification` section. `fr verification walk`
runs the agent-driven pre-merge ones. `deliver` does not finish a run whose agent-driven walk is
owed and not there. This page is for the person who writes a strategy, or makes a repo
usable by one.

A planless debug fix declares verification in its reviewed `followup`.
Checks before merge are part of delivery, not post-merge labels. Each
post-merge step adds `tester` or `tester@<environment>` to the exit.
Operations remain separate: `ops-pre` is always unscoped. An unreadable
declaration is not proof that no gates are owed.

<!-- site:illustration up-gate -->

## The four that ship

| Strategy | When | Driver | Source | What it does |
|---|---|---|---|---|
| `candidate` | pre-merge | agent | the PR's worktree | installs the PR's build into a throwaway prefix, runs each row's scenario in a fresh fixture repo |
| `client-live` | pre-merge | operator | the PR's worktree | the same install; the operator drives the scenario inside a real client repo (`--client <path>`) |
| `prerelease` | pre-merge | operator | an on-demand rc tag | installs from `fr verification prerelease --branch <b>`'s output. `fr verification walk` stops with an error on it (it never runs a `source: prerelease` strategy). A person walks each row through the op that names it |
| `live` | post-merge | operator | none | the released build, run by the operator after merge |

`fr verification list` shows every strategy that resolves and where each came
from; `fr verification check <name>` (or `--all`) validates manifests.

A row on a pre-merge strategy the operator drives (`client-live`, `prerelease`, or a repo's
own with `when: pre-merge` and `driver: operator`) is walked by a person, so it has a tracked
op: a pre-merge op that names it in `rows:`, or a written reason in `rows_without_op:`.
`fr plan self-review` and `deliver` refuse the run until each such row that is not walked
has one (see the fr ops guide, "Rows a person walks before the merge"). Closing the op (the
last one, when several name the row) records the row's walk in the same commit.

## Resolution order

When the default comes from a workflow, fr uses the version the run started with.
For example, `fr-goal@1` keeps its schema 1 default after a newer shape ships.
A conflicting repo override must be reconciled, not treated as the older version.

A strategy name resolves in this order, and the first hit wins. A repo file replaces a
shipped one wholesale (fields are not merged):

1. `.fr/verifications/<name>.yaml` in the repo's configuration space (see below);
2. `$FR_SHIPPED_DEFAULTS_DIR/verifications/<name>.yaml`, an explicit escape. The older
   `$FR_SHIPPED_VERIFICATIONS_DIR` works only before fr 9.2, with a notice. From 9.2 it
   makes the command exit 2 and name `$FR_SHIPPED_DEFAULTS_DIR`;
3. the manifests inside the `fr` wheel, in `fr/defaults/verifications/`;
4. the plugin clone's `plugins/super-fr/defaults/verifications/<name>.yaml`.

The configuration space is the product checkout under `repo`. It is the `fr-config` branch
under `quiet`, and the tracking repo's `<branch>-config` branch under `stealth`.

A repo strategy can run commands. Under `quiet` and `stealth`, fr requires protection
of the configuration branch by default (see below). If neither enforcement nor a quiet
owner grant applies, fr uses the shipped strategy of the same name. If fr cannot verify
the policy or fetch the authorized tip, it stops instead. Before fr 9.2, a strategy that still
sits in `docs/superpowers/verifications/` is read until `fr migrate artifacts --yes` moves <!-- fr-paths-fallback -->
it. From fr 9.2 the command exits 2 and names the migration.

fr does not accept a manifest whose `verification:` does not match its file name. The
word `none` is reserved. It is not a strategy: it marks a row verified some
other way.

## Write a strategy

A manifest is one YAML file:

```yaml
verification: <name>        # must equal the file name; never `none`
schema: 1
description: one line
when: pre-merge             # or post-merge
driver: agent               # agent: the walk runs it; operator: a human drives it
install: <argv or null>     # how to install the build, see below
scenario: <argv or null>    # how to run one row's scenario
source: worktree            # worktree | prerelease | none
gate: tester                # schema 2 only: none | tester | ops-post (default none)
notes: free text
```

`schema: 2` is the version that may carry `gate:`, the strategy's default
post-merge gate. The gate says who must act on a run that uses the strategy, once the run
has merged. A schema 1 manifest with a `gate:` is not accepted, and an absent `gate:`
means `none`. The shipped `live` is schema 2 with `gate: tester`; the others stay schema 1.

A repo can remap a kind's gate in `.fr/triage.yaml`, in its configuration space
(`exit: {gates: {<kind>: <gate>}}`). A spec's `## Verification` section can set the run's gate with
`gate: <gate>`, and one row's gate with `gate: <row-id>=<gate>`. `fr verification exit
--run <id> | --spec <path>` prints the kinds, gates and gated rows that result.

The same section can declare the spec's environments, once, in order:
`environments: staging, prod`. A `gate:` line may then name an instance of a post-merge
gate, `<gate>@<env>`, such as `gate: tester@prod`. An environment the line does not declare,
or one on a gate that is not post-merge, is an error that names the line. The repo can list
its environments (`environments:` in `.fr/settings.yaml`, in its configuration space). Then
the line must name listed ones, or
the `brainstorm` step refuses the spec. A Test Plan step
names its instance with a tag, `[ops-post@staging]`, and a step may point at probes with
`(probe: <id>, …)`, declared in the plan's `probes.yaml`. See
[the tester gate](tester-gate.md) for what the walker does with them.

The same section can change how this feature's PR settles. A line
`settle.conflicts: <off|report|fix> — <reason>` or `settle.ci: <off|report|fix> — <reason>`
replaces that key of the repo's `git.settle` setting for this PR only. The reason is
required. A `settle.` line that breaks this form is an error that names the line. A
section that holds only `settle.` lines sets no strategy and no gate, but its
overrides still apply. The PR body's `## PR settle` section
shows each mode, where it came from and the reason.

The repo's settings (`fr settings show`) can switch this off. Under
`artifacts.gates: off`, no gate is computed, labelled or held. A spec whose
`## Verification` still sets `gate:` is then not accepted when its `brainstorm` or
`spec-review` step resolves, and `fr validate artifacts` fails it too. Under
`artifacts.test_plan: off`, a spec that has a `## Test Plan` is not accepted at the same
points, and close-out owes no Test Plan outcomes. Strategies and walks still run. The PR's
`verification:*` and `gate:*` labels follow `forge.labels` alone.

`install` and `scenario` are a string (split like a shell would) or a list of
strings. They may interpolate these placeholders and no others:

| Placeholder | Value |
|---|---|
| `{repo}`, `{worktree}`, `{source}` | the checkout being verified (for `prerelease`, the rc source) |
| `{prefix}` | a fresh temporary directory outside the repo; everything the install creates goes here |
| `{bin}` | `<prefix>/bin`, put first on `PATH` for every step |
| `{fixture}` | a fresh `git init` repo; each row's scenario runs in a copy of it |
| `{client}` | the `--client` repo, else the fixture |
| `{scenario}` | the row's `scenario:` script, repo-relative in its acceptance fragment |

`fr verification check` fails these:

- a post-merge strategy that installs anything (the released build is what runs);
- an agent-driven pre-merge strategy with no `scenario` template;
- a `{source}` placeholder when `source:` is `none`.

A row on an agent-driven pre-merge strategy also needs a `scenario:` on its matrix row.
`fr plan self-review` and `deliver` do not accept one without it.

### Example: a `staging` strategy

This strategy checks the PR's build against a staging backend, and an operator drives it.
The install comes from the PR's worktree build (`{worktree}`), so the manifest sets
`source: worktree`. A manifest that omits `source:` gets `none`. The walk still needs a
`scenario:` on every row that it covers. It runs that scenario after the install and smoke,
so the scenario is what reaches staging. The operator gives the client wired to staging
with `--client`:

```yaml
# .fr/verifications/staging.yaml, in the configuration space (on fr-config under quiet)
verification: staging
schema: 1
description: Install the PR's worktree build, then run each row's scenario in a client wired to staging.
when: pre-merge
driver: operator
install: .fr/candidate-install {prefix} {worktree}
scenario: "{scenario}"
source: worktree
notes: Run with --client pointing at a checkout wired to staging; every covered row needs a scenario.
```

Then `fr verification check staging` validates it, and the spec's section opts
in with `strategy: staging` or a per-row `- <row-id>: staging` line.

## The install contract

Any strategy that installs a build goes through the repo's own executable
`.fr/candidate-install`:

```
.fr/candidate-install <prefix> <source>
```

- `<source>` is a worktree path, or `git+<url>@<ref>` (what a pre-release
  prints). Package subdirectories of a git source are addressed with
  `#subdirectory=<path>`.
- It installs into `<prefix>` and nothing outside it. For a `uv tool` install,
  that means `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` under the prefix. The operator's
  own install is never touched, and the walk fails if it was.
- Its last line of standard output names the tool, found at `<prefix>/bin/<name>`.
- The contract mirrors all else that the repo's real installer adds (extra packages,
  plugins), so the candidate is the thing users get. For every `fr.runners` package,
  super-fr's own `.fr/candidate-install` carries the same `--with` set as `scripts/install.sh`.

A repo without it cannot use `candidate`, `client-live` or `prerelease`, and
`fr verification walk` says so by name.

Under `quiet` and `stealth`, the contract is on the configuration branch. The walk
normally requires the forge to protect that branch. The ruleset must require a pull
request with at least one approving review. A push after the approval must not keep
it. So set the rule to dismiss stale approvals on push, or to require approval of the most
recent push. It must also block force-pushes and deletion. fr reads the rules of the branch, but it cannot see the bypass actors of a
ruleset. Thus a ruleset with bypass actors passes this check, so keep its bypass list
empty.

GitHub does not enforce rulesets on a private repo on the free plan. Under quiet an
eligible [owner grant](merge-protection.md#trust-one-quiet-configuration-commit)
can authorize the strategy and install contract at one exact `fr-config` commit.
Without either authority the walk refuses and gives the fix. A failed read of
the rules also refuses. When the walk runs, it first fetches the configuration branch.
Then it runs the contract from that fetched tip, copied to a private directory. Every argument
of the install or scenario command that is a file in the configuration space runs from
that tip. It never runs the files of your configuration checkout.

An argument can hold a `.fr/` path in a form that fr cannot map to the tip, such as
`--cfg=.fr/x`. Then the walk refuses before it runs anything. To fix it, write the file
as a whole argument, such as `.fr/x`.

## What the walk checks

After its checks and before the install, the walk takes up to 2 CPUs from this host's budget, and
waits when none is free. When the wait runs out, or the code, the strategy or the rows to walk
changed meanwhile, it stops with an error and has run nothing
([Host capacity](host-capacity.md#cpus-for-tests-and-builds)).

`fr verification walk --run <run-id> --model <m>` always runs a baseline smoke
first: the install, the tool's `--version`, and one command in a fresh fixture
repo. Then it runs the scenario of each row that the run's spec cites, when the row's
effective strategy is the walked one. It writes a log outside the repo. The log
records the code tree, strategy, harness, model and each step's exit status. The walk
exits non-zero when any step fails.

Run it as a bare command (`fr` or `uv run
fr`, no env prefix, pipe or redirect). `deliver` only trusts a log that it can tie to
that command, to the run and strategy, and to the manifest's hash.

`walk` stops with an error on a strategy whose `source:` is `prerelease`, because it never installs
an rc. For those rows, the PR body's `## Pre-merge verification owed` section names the
ops that prove each row and the command that runs them, `fr ops gate --run <id> --gate
ops-pre`, or the written reason a row is left out with. The op's `commands:` say how to cut
the rc (`fr verification prerelease`), install it through the install contract and walk the
row in the client.

## Write a scenario

A scenario is an executable script, one per row (`tests/scenarios/<row>.sh` in
this repo). It runs with the installed tool first on `PATH`, and with a fresh git
fixture as its current directory. It asserts with `grep` on the tool's output, and
exits non-zero on the first failed assertion. It never reaches a forge. See
`tests/scenarios/` for worked ones, and `tests/integration/test_scenarios.py`
for how CI installs a candidate and runs them.
