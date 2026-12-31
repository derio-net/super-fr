---
title: "fr ops: manual operations you can check and run"
tldr: |
  A plan's manual operations become typed records with a probe that says whether each is done, an apply that does it, and evidence that survives the session.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/ops/**
  - packages/fr/src/fr/commands/ops_cmd.py
---

# fr ops — manual operations you can check and run

A planless fix records operations in the debug record's `followup.ops`,
not a new plan. `fr ops stub --run <id>` is a read-only checklist of the
cause and fixed findings. Use `--plan` instead for the plan stub writer;
never combine `--run` with `--plan` or `--yes`. A declaration needs a real
check or proof, and a dependency must be possible in phase and environment
order. Review is not permission to execute commands.

A plan's manual operations used to be prose: "create the deploy key", "rotate the
token after merge". Nothing checked them and nothing ran them. At delivery, someone
found out by hand which ones were done, and in what order the others should run.

`fr ops` turns each one into a typed record. The record has a probe that says whether
the operation is done, an apply that does it, and evidence that survives the session.
Two gates hold a run whose plan carries ops. `ops-pre` holds it when the plan has an op of
`phase: pre-merge`. `ops-post` holds it when the plan has an op of `phase: post-merge`. A
plan whose ops cannot be read gets both. These two replace the one `devops` gate of earlier versions: fr reads
that old name as `ops-post`, and writes it nowhere. `fr migrate artifacts --yes` changes the
old name to `ops-post` in a spec's `gate:` lines and Test Plan tags. It also changes a
journal's `gate=` tokens and exit baseline, and a strategy manifest. It does not change the files of a merged
feature: fr changes their old name when it reads them. The run's **DevOps stage**
(`fr ops gate`) applies the ops, releases the PR to the merge queue and closes it out. (Spec:
`2026-10-22-fr-ops`.)

Everything below that names a tool (an encryption tool, a cluster CLI, a forge) is an
example only. fr itself knows none of them.

<!-- site:illustration up-recipe -->

## Write an op

### The fields

```yaml
# ops.yaml in the plan folder. Under quiet and stealth: $FR_PLANS_DIR/<plan>/ops.yaml,
# in the feature's directory on the placement branch (fr settings paths prints it).
# Under the repo placement: docs/fr/plans/<plan>/ops.yaml on the feature branch.
schema_version: 1
ops:
  - id: deploy-key                      # required
    summary: Create the deploy key the CI job pulls with   # required
    phase: pre-merge                    # required: pre-merge | post-merge
    check: 'forge-cli api repos/acme/app/keys --jq ".[].title" | grep -qx ci-deploy'
    apply: './scripts/make-deploy-key.sh'
    identities: [admin]
    mutating: true
    side_effects: [adds a deploy key to acme/app]
    undo: 'forge-cli api -X DELETE repos/acme/app/keys/$(…)'
  - id: rollout-ready
    summary: Restart the worker on the new image
    phase: post-merge
    needs: [deploy-key]
    ready: 'cluster-cli get deploy/worker -o jsonpath="{.spec.template.spec.containers[0].image}" | grep ":v2" >/dev/null'
    check: 'cluster-cli rollout status deploy/worker --timeout=5s'
    apply: 'cluster-cli rollout restart deploy/worker'
```

| Field | Meaning |
|---|---|
| `id`, `summary`, `phase` | Required. `phase` is `pre-merge` or `post-merge`. |
| `needs` | Op ids that must be done first. A cycle or an unknown id is refused before anything runs. |
| `check` | A probe: exit 0 is DONE; any other exit is OPEN, its last stdout line the reason. The reserved value `proof` means "done only once a recorded proof says so" (`fr ops prove`). |
| `na_if` | A probe: exit 0 means the op does not apply here (N/A). |
| `apply` | Idempotent automation that performs the action. Absent for an op only a human can do in a UI. An `apply` that only prints (`echo`, `printf`, a `cat` heredoc) changes nothing: `fr plan self-review` refuses it, and `apply` treats the op as a manual step. Put instructions for a person in `commands`. |
| `undo` | A command, or the mapping `{none: <reason>}`. Shown when a mutating op is confirmed or fails. |
| `mutating` | Default `false`. A mutating op's confirmation names its side effects and undo, and needs `--yes-mutating` as well as `--yes` without a terminal. |
| `interactive` | Default `false`. `true` runs the apply with your terminal attached (an authorisation prompt). |
| `side_effects` | Prose list, shown at confirmation. |
| `identities` | Names from `.fr/ops.yaml`; the check and the apply run once per identity. |
| `ready` | Post-merge only: a probe of something only the merged revision produces. Apply refuses the op until it passes. |
| `disables` | The consequence when this optional dependency is missing; such an op is never N/A. |
| `escalate` | A probe: while the op is not done, a passing `escalate` means the thing the op guards against is already happening (ESCALATE). |
| `vacuous_if` | Prose: what the check would look like if it proved nothing (`fr ops status --explain`). |
| `rows` | Pre-merge only: the acceptance rows the op proves (`rows: [<row-id>, …]`). Closing the op walks them (see "Rows a person walks before the merge"). Needs `schema_version: 4`. |
| `commands`, `verify` | Human prose, kept for the reader. |

An unknown key is not accepted. The error names the key and its file and line.

### Two carriers

`ops.yaml` in the plan folder is canonical. A plan may also carry ops the older way: a
fenced YAML block, inside a step's text, whose first line is `# manual-operation`. A
lenient legacy model reads those. It accepts the keys of the older convention
(`layer`, `app`, `plan`, `when`, `why_manual`, a `status:` such as `done`). It keeps a
key that fr does not know as prose, with a warning, and does not reject it. An
op id defined in both carriers is an error.

### A fix with no plan

A fix delivered through `fr-debugging` has no plan. Its ops are in the run's `followup`
declaration, which the `debug` step records and the review checks with the fix. Name the
run instead of a plan: `fr ops trust`, `fr ops status`, `fr ops apply <op> --yes`, `fr ops
attest` and `fr ops prove` all take `--run <id>`. Each call checks that the declaration is
still the one the run pinned. If it changed after the fix was reviewed, nothing runs, even
at the same head, until the fix is reviewed again (`fr run reshape --reopen-debug`). A grant
for a run is kept outside the checkout like a plan's, under the run's name. It holds the
declaration's digest, so a grant for one declaration never trusts another. The records go
to the run's debug journal. Once the fix has merged, they go to that journal's part in the
feature's `after-merge/` directory, which holds only those records. `--runbook` needs a
named plan.

`fr ops gate` serves such a run only its pre-merge unit: `fr ops gate --run <id> --gate
ops-pre`. The last lines of `deliver` and the `fr pickup` brief print that command. It refuses an open PR whose head holds a change the fix's review did not read, and
names `fr run reshape <id> --reopen-debug`. Any other unit, and a run with no `--gate`, is refused with the post-merge route.
After the merge, do its post-merge work one environment at a time, in the declared order.
If the environment has post-merge ops, run `fr ops apply <op> --run <id> --yes` in an ops
workspace for each one. Then, on the host, go to the worktree of that workspace, which holds
the evidence, and pass the instance with
`fr gate pass --pr <n> --gate ops-post[@<env>] --run <id> --notes "<evidence>" --yes`. If
the environment has tester steps, walk them with `fr tester gate --run <id> --yes` before
you start the next one. `fr ops apply --phase post-merge` runs the ops of every environment,
so use it only when there is one. Under stealth nothing can pass these gates. Before a
post-merge op runs, fr reads the forge. It runs nothing unless all of these hold:

- The PR merged.
- The obligations its delivery published are the ones the run's pinned declaration gives.
- When they owe `ops-pre`, the run's latest ops-pre marker names that declaration's digest.
  It also names the merged head, or a head the merged head follows by a clean succession.
- No PR that landed earlier still holds an `ops-post` instance that orders against these
  ops. Its label counts, and so do the typed obligations its runs published.

A removed label does not erase a typed obligation. A read that fails refuses.

### The repo runbook

`.fr/ops.yaml` may name a repo-wide runbook (`runbook: <path>`) in the same legacy
shape. Its ops are read only into an explicit selection (`--runbook`, or an id a plan
op names in `needs`), never into a plan's default set.

## Rows a person walks before the merge

Some acceptance rows can only be walked by a person, before the merge: their effective
strategy is pre-merge and driven by the operator (`client-live`, `prerelease`). Each such row
that is not walked yet has an op, or a written reason. (Spec:
`2026-12-batch-premerge-ops-coverage`.)

### The link

A pre-merge op names the rows it proves:

```yaml
schema_version: 4
ops:
  - id: walk-cloud-grant
    summary: Walk a real Cloud session on a pre-release of this branch
    phase: pre-merge
    rows: [cloud-grant-live-walk]
    check: proof
    commands:
      - fr verification prerelease --branch feat/cloud-grant
      - start a disposable session on it, ask for a grant, sign it
```

A debug run writes the same key in its `followup.ops`. `fr plan self-review` reports an
error, and `deliver` refuses, while such a row has neither. The message names each row, its
strategy and where the op goes. Spec review warns about the same rows before a plan exists.
`fr ops stub --plan <dir> --yes` writes one op `walk-<row-id>` per row: `rows: [<row-id>]`,
the walk's commands in `commands:`, and `check: TODO`. Self-review refuses the `TODO` until
you read the commands and write `check: proof` or a real check. A row that names harnesses
cannot be walked by a check, so its op closes by `check: proof` or an attestation.
`fr ops stub --run <id>` lists the rows of a debug run and writes nothing.

Put the row in the `rows:` of each op whose result depends on the build, not only of the last
one. Only an op that names a row is bound to the build, so in a walk of several ops the others
are not asked for again after a code change.

### The reason

When nobody walks a row before this merge, say why, beside the ops:

```yaml
schema_version: 4
rows_without_op:
  cloud-grant-live-walk: only a disposable Cloud session shows it; walked after the release
```

The row keeps its status, and the PR body says it was not walked and why. The whole-file
`none: <reason>` leaves out every such row; the two keys together are refused. Self-review
and `deliver` also refuse a `rows:` or `rows_without_op:` id that is no such row of the run,
a row that is both covered and left out, and a blank reason. In a debug run's `followup`,
`rows_without_op:` needs an op or a tester step beside it. When the fix has no other step,
write `none: <reason>`, which leaves out every such row. Under `artifacts.acceptance:
off` or `artifacts.gates: off` none of this is checked.

### Closing the op walks the row

When an op that names rows closes, fr writes a passing walk on each row in the same commit as
the op's evidence: `fr ops apply` (a check that passes), `attest` and `prove` alike. When
several ops name a row, the walk is written once all of them are closed and one is DONE, and
its evidence names each op's entry (`ops: <op> (<entry>), …`). An op closed as N/A walks
nothing; a row whose every op is N/A holds the gate until it is left out with a reason. A
later `failed` or `open` record of the op writes a failing walk and sets the row to
`walk-owed`. The walk names its source: `operator` and `human` for a proof or an
attestation (`--harness` and `--model` name another, for a row that names its harnesses), and
`fr-ops-probe` and `op:<id>` for a check.

For a plan op that names rows, a command names the run too: `--plan <dir> --run <id>`.
Two runs on one plan cannot be told apart without it. The DevOps stage prints the full
command.

### What a proof is bound to

A proof or an attestation of an op that names rows records two things: the PR head it was made
on (`head`, the merge base of the ops workspace and the run's branch) and a digest of the op's
definition (`text`). It counts only while both still hold:

- the op's definition is the same; and
- the product code of the PR has not changed since that head. fr follows the PR's own commits
  back from the head to the one that was proven. A commit that only changes fr's own artifacts
  keeps the proof, and so does a clean merge of the default branch, in any order. So does a
  change that is reverted before the next merge. Anything else asks for the proof again: a merge
  that was edited by hand, dropped the default branch's side or brought in another branch, and a
  branch rewritten without the proven commit.

When a record does not count, the `ops-pre` unit says why, and prints the full command that
records it again. One of the two moved, or whether the build moved could not be read, or the
recorded head is no full commit sha. Under `repo` there are two more reasons: nothing shows that
`fr ops` made the record on the ops branch in this clone (see "What the stage trusts"), or the PR
carries another record with the same id. So under `repo` a proof made in another clone or on
another machine, or before this release, is asked for again. A record with no head or no digest
does not count. An op that closes by a check is bound to nothing: the unit looks at it again on
each run. When its record does not count here, for example because the PR head or the artifact
pin already carries it, the unit runs `fr ops apply <op> --again`, which records the check again
as a new entry, with a new walk of its rows. An op that names no row is not bound to the build.

The `ops-pre` unit passes only when, for every row its ops name, each op is closed by
evidence that counts, and the row has a passing walk (one per harness it names) that counts.
Under quiet and stealth that is a walk that neither the PR head nor the artifact pin carried.
Under `repo` it is a walk that `fr ops` wrote on the ops branch in this clone: one made by hand
with `fr acceptance set-status --walk` does not count. The unit works this out from the ops each
time, never from the row's status. `fr run dod` lists those rows in its `ops-pre` group.

### Late ops: `fr ops publish`

An op added or corrected after `deliver` reaches the open PR with one command, from the
feature's workspace:

```bash
fr ops publish --run <id>
```

It reads the run's ops, brings the `verification:*` and `gate:*` labels to the run's exit and
replaces the run's obligations marker in place. It needs no new delivery. Under quiet it needs
no new PR head either. Under `repo` the ops are files of the PR, so the commit that changes them
moves the head.
It prints the labels it added and removed, and the old and new digest; a second run with
nothing changed writes nothing.

It removes `gate:ops-pre-passed` when that pass no longer covers what the run owes: the
obligations changed, the pass was given for others, or a pre-merge op or a row it names is open.
It reads what is open from the gate's own evidence, and judges each proof on the PR's head as it
is now: a code commit pushed after the pass takes the pass off, a clean merge of the default
branch does not. A run of a schema-1 workflow (`fr-goal@1`) publishes no digest. Under `repo` its
ops are compared with the ones at the PR head the pass was given for; under quiet no PR head
holds them, so only the machine that passed the run can tell that they changed.

What the PR tells by itself takes the pass off on any machine: another digest, or, when a proof
or an attestation closed a row, product code that changed since the head the pass names. For the
rest, only the machine whose pass is on the PR
can tell which evidence is the gate's own: its record of the unit is kept there, outside every
checkout. A machine that has not finished the ops-pre unit refuses, and the pass stays: it never
ran it, stopped in it, or was sent back to stage 1 by a changed op. So does one that finished it
for another head or, on a run that publishes a digest, for other ops. So does every machine for a
pass label with no marker behind it. On a schema-1 run under quiet nothing on the PR names the
ops: a machine that finished the unit for that head takes the pass off when the ops changed since,
even when another machine has passed the changed ops at the same head. With no pass on, any
machine will do. If that machine or its record is gone, run `fr ops gate --run <id>
--yes --gate ops-pre` on the one you have. It asks for the proofs again, because none from before
counts there, and the pass can then be judged there.

The marker is written first. A pass names the digest it was given for, so a new digest voids the
old pass at once, whatever the labels say. Then the `gate:ops-pre` hold goes on, if it is not on
already, and the pass comes off. When a write fails, the error says how the PR reads now, held
or passed, and that the same command must run again. It can read as passed: when the marker
itself was not written, and, where the digest did not change or the run publishes none, until
the pass label is off. The command never adds a pass label, and never removes a hold the run
still owes.

It refuses, and writes nothing, when: the run's `deliver` is not done; the PR is not open; the
ops cannot be read, or self-review would refuse them (a row with no op, a wrong row, a
`check: TODO`, the other op checks); under `repo`, the checkout is on another branch than the
run's, or the PR is of another one; the ops are not committed, or `origin` holds others (it
names the push, the pull, or both); the evidence or the record of a pass, the PR's head, or a
branch it is judged by cannot be read; the run's exit cannot
be read; `forge.labels` is off, or the forge cannot label a PR; `forge.comments` is off while
the run owes something; `artifacts.gates` is off; the run is under stealth. A debug run's
changed declaration is reviewed again: `fr ops publish` names `fr run reshape <id>
--reopen-debug --yes`. With an unchanged declaration it works as for a plan.

A pass refused for published obligations that differ names the fix: `fr ops publish --run
<id>` for a planned run, the review route for a debug run, and, when the ops workspace does
not hold the PR head, the command that cuts it again.

### The loop

When an op is wrong, change the op, never hand over loose commands. Each step is recorded:

1. **Change the op** in `ops.yaml` (or the debug run's `followup`, which is reviewed again).
2. **Commit and push it.** Under quiet and stealth that is the artifact branch: the commit is
   its record. Under `repo` the op is a file of the PR, so the commit moves the PR head.
3. **Publish it:** `fr ops publish --run <id>`. The PR's labels and obligations marker are the
   record. Under stealth nothing is published, and the command refuses.
4. **Trust it again:** the next `fr ops gate --run <id> --yes --gate ops-pre` shows what
   changed, and the grant is recorded (`op-trust-<n>`).
5. **Run it again.** Under quiet and stealth, a plan's pre-merge op that changed after stage 1 is
   named, asked about, opened again, and the unit goes back to stage 1. The op's evidence and
   its rows' walks are one commit, and the pass is a marker bound to the head and, for a
   schema-2 run, the digest.

Under `repo`, the changed `ops.yaml` moves the PR head, so the unit asks for the ops
workspace to be cut again: `fr isolation down --repo <primary> --branch chore/ops-<slug>`,
then the gate again. `down` asks for `--force` while the PR is not merged; the ops branch keeps
its evidence commits. A proof of an op that did not change stays valid, because the product code
did not change either; the pass is bound to the head, so it is given again.

## Where a post-merge step goes

A step that someone must do after a PR merges has one tracked place: an op in the plan's
`ops.yaml`. Give it `phase: post-merge`. The op adds the `ops-post` gate, and the PR body shows
it under `## Manual operations`.

The wave driver does not import a change to a repo copy of its triage state. After the landing
of such a change, run `fr triage state import --from <dir> --only <path>`.

Do not write a post-merge step as prose. fr refuses it in two places:

- The `brainstorm`, spec-review and `deliver` steps refuse a spec that has a command in a
  section whose heading names a post-merge step. Such headings contain words like
  `rollout`, `after merge`, `post-merge` or `deploy`. The `## Test Plan` and
  `## Verification` sections are not searched.
- The `deliver` step refuses a live PR body that has a hand-written after-merge heading
  or bold label. The headings that fr writes itself are permitted.

A step that a person does before the merge has the same place: an op with `phase: pre-merge`.
The same three steps refuse a spec, and `deliver` refuses a live PR body, with a command in a
section whose heading contains `before merge`, `before merging`, `before the merge`,
`pre-merge`, `pre merge`, `operator walk` or `manual step`. In a PR body, a bold label counts as
a heading. An `fr ops` or `fr tester` command is permitted there, and so is text with no
command. In a spec, the `## Test Plan` and `## Verification` sections are not searched.

There is no flag that skips these checks. Move the step into `ops.yaml`, or remove the
command from that section. The same steps refuse a spec file that is there and cannot be
read as UTF-8 text, and the refusal names the read error. A run whose spec file is not
there passes `deliver`'s check.

## Identities and the probe environment

`.fr/ops.yaml` runs commands, so it is executable configuration. Under the `quiet` and
`stealth` placements it lives on the configuration branch. By default fr requires
the forge to enforce a pull-request rule on that branch. That rule is a ruleset that requires
at least one approving review. A push after the approval must not keep it. So set the rule to
dismiss stale approvals on push, or to require approval of the most recent push. The rule
also blocks force-pushes and deletion. Keep the bypass
list of that ruleset empty, because fr cannot see it. Under quiet, an eligible
[owner grant](merge-protection.md#trust-one-quiet-configuration-commit) can authorize
one exact configuration commit, **not** the separate ops trust below. Without either, each `fr ops`
command that needs the file refuses and gives the fix. The file is read at the fetched tip
of the branch, never from the local checkout.

```yaml
# .fr/ops.yaml
identities:
  admin:
    env:
      FORGE_TOKEN: {from: 'secret-manager read forge/admin-token'}
env_passthrough: [KUBECONFIG]
timeout_seconds: 60
```

Each `from:` runs live when a check needs it, once per invocation. Its value is
never inlined, logged or recorded. Every identity that an op names must pass for DONE, and
the report names the one that failed. A reason line never echoes a response body.
Identity and passthrough values are masked (raw, base64 and URL-encoded). A line
that looks like a body (JSON, or over 200 characters) is replaced by `exit N`.

Every probe runs with stdin closed and with a timeout (`timeout_seconds`; a timeout reads
CANNOT-VERIFY). It also runs with a minimal environment:

- `PATH`, `HOME`, `LANG`, `LC_ALL`, `TERM`, `TMPDIR`, `USER`;
- the `env_passthrough` variables;
- for `check`/`apply` only, the identity's variables.

## Trust

Probes are code that the repository wrote. So no probe runs until you trust the exact op set:

```bash
# the plan folder: "$FR_PLANS_DIR/<plan>" under quiet and stealth (fr settings paths --shell),
# docs/fr/plans/<plan> under the repo placement
fr ops trust --plan "$FR_PLANS_DIR/<plan>"
```

It shows every probe and command, and the files that a probe names by path. On re-trust,
it also shows what changed since your last grant. At a terminal, it records the grant in
YOUR store, outside the repo (`$XDG_STATE_HOME/fr/ops-trust`, `FR_OPS_TRUST_DIR` overrides).

The grant covers the ops, the probe settings of `.fr/ops.yaml` and the repo's whole
committed tree, except fr's own evidence files. So any other commit makes it invalid. Probes
do not run while a covered path has uncommitted changes. An ops profile's container sees
the store read-only: it can use your grants, never write one.

fr refuses the grant when a probe names a path in the repo that is a link to a place
outside it. Two examples are a linked `scripts/probe.sh` and `.venv/bin/python`. The target
could change while the grant holds. Name a file of the repo, or a command on `PATH`. fr
strips control characters from everything it shows you before it asks.

## Run ops

```bash
fr ops status [--plan <dir>] [--phase pre-merge|post-merge] [<op>] [--json] [--explain] [--ready]
fr ops apply <op> | --phase pre-merge|post-merge [--yes] [--yes-mutating] [--again]
fr ops attest <op> --note "<what you did and saw>" [--harness <h>] [--model <m>]
fr ops prove <op> --note "<what you ran and saw>" [--harness <h>] [--model <m>]
fr ops publish --run <id>    # a delivered run's changed ops, on its open PR
```

`status`, `apply`, `attest` and `prove` take `--plan <dir>` or `--run <id>`, and both for a
plan op that names rows.

| Status | Meaning |
|---|---|
| DONE (checked) / (attested) / (legacy) / (proof) | Closed, and how. Attested is always shown apart from checked. |
| OPEN | The check failed; its reason follows. |
| N/A | `na_if` passed. |
| UNVERIFIABLE | No check, and not closed. |
| CANNOT-VERIFY | The check could not run (exit 127, an unreadable credential, a timeout). |
| ESCALATE | Not done, and its `escalate` probe passed. |

`status` writes nothing. It exits 0 when everything is DONE or N/A, and 1 when anything is
OPEN, UNVERIFIABLE or CANNOT-VERIFY. It exits 3 on an ESCALATE, and 2 on a refusal. `--ready`
runs only the `ready:` probes and exits 0 once every one passes.

`apply` runs in `needs` order and checks each op first. It skips a DONE or N/A op, and
records its closure once. It confirms each op. It stops at the first failure, and names the
op and its undo. It checks again after the apply. A second run over a done phase writes nothing.
An op whose `apply` only prints is not run and not recorded. `apply` stops there and shows
the text, so you do the step by hand. It also names what closes the op after that: `attest`,
`prove` or the check of the op.

`attest` closes an UNVERIFIABLE op at a terminal. An op that has a check cannot be
attested. `attest` also records over an op that is already DONE (attested), after a separate
confirmation. Use that when the DevOps stage does not count the earlier attestation, for
example one that the PR head carried.

`prove` records the proof of a `check: proof` op at a terminal. No probe can close such an
op, so the note says what you ran and what you saw. Status shows the op as DONE (proof).
`prove` refuses an op that is not a proof op. It also records over an op that is already
DONE (proof), after a separate confirmation. Use that when the DevOps stage does not count
the earlier proof, for example a proof that the PR head carried.

`apply` does not fail on a proof op. With no `apply`, it shows the commands to do by hand.
With an `apply`, it runs it once and records "applied; awaiting a recorded proof". In both
cases it names `prove` and exits 0. A second run does not apply the op again.

When only you can close an op, the DevOps stage goes on with the ops that do not need it. Then
it stops, and gives for each open op what closes it: its check, or the full `attest` or
`prove` command. An op that needs an open op does not run. The stage says so, and gives no
command that closes it. The next run applies it.

`apply`, `attest`, `prove` and `seal` run only in an ops profile.

### Write a check that tells the truth

Each probe and each `apply` runs with `bash -euo pipefail`. A pipe fails there when any
command in it fails. `grep -q`, `grep -m`, `head`, `sed 1q` and an `awk` program with `exit`
can stop before they read all of their input. The command that writes to them then fails, and the check fails although it found its
match. Plan self-review gives a warning for such a pipe. Use a reader that reads all of its
input: `grep 'x' >/dev/null` or `sed -n 1p`.

Make the check examine each thing that the `apply` sets up. A check that examines one part
reads DONE while the other parts are missing. Make it read what the op did, not something
that changes by itself: a check of "the latest release" reopens the op each time someone
releases. When the `apply` is a setup script, look for a
read-only check in the script itself. For example, the check for
`scripts/setup-config-app.sh <owner>/<repo>` is the same command with `--check`.

### Evidence

Every apply result, recorded check, proof and attestation is an `op` entry in the plan's
journal. The entry has `key: value` lines (`op`, `result`, `identity`, `reason`, `phase`,
`attested_by`), never secret material. A proof or an attestation of an op that names rows also
has `head`, `text`, `harness` and `model`. The latest entry per op wins. A `done` entry from
`apply` gives its `reason`. Either the check passed after fr ran the apply, or the check
passed first and fr did not run the apply. `deliver` renders
a `## Manual operations` PR-body section from the recorded evidence (no live probe). It
never stops on an OPEN op, because the DevOps stage owns them.

## The helpers

Four generic subcommands for the safety bugs that hand-written op scripts often have:

```bash
# Encrypt stdin into a file without ever leaving plaintext behind
printf '%s' "$VALUE" | fr ops seal --target secrets/app.enc.yaml \
  --encrypt 'encryption-tool --encrypt --filename-override {target} {in} > {out}'
# Pass a secret to a command on stdin, never to stdout or argv
fr ops secret --from 'secret-manager read app/token' -- cluster-cli create secret generic app --from-file=token=/dev/stdin
# Put a value on the clipboard (pbcopy, wl-copy, xclip or clip.exe)
fr ops clip --from 'secret-manager read app/token'
# Run a command, then its cleanup on success, failure, Ctrl-C or SIGTERM
fr ops scratch --cleanup 'forge-cli repo delete acme/scratch --yes' -- ./scripts/try-scratch.sh
```

`seal` substitutes these values:

- `{in}`: a 0600 plaintext temp file outside the repo, filled from stdin;
- `{out}`: an empty 0600 temp file beside the target;
- `{target}`: the target's full path.

Each substitution is shell-quoted. It replaces the target only when the command exits
0 and `{out}` is non-empty. Otherwise the target is byte-identical to before. Both temp files are removed on every
exit path, signals included.

## The ops profile

Ops need credentials that the agent who delivers the work does not have. So they run in
an **ops profile**: a devcontainer profile declared `ops: true`.

```bash
fr init scaffold --profile <name> --purpose "<line>" --ops           # a new ops profile (FR_PROFILE set, trust store mounted read-only)
fr init scaffold --profile <name> --purpose "<line>" --ops --force   # an existing profile gains the key; then fr isolation rebuild
```

Under quiet, `fr init scaffold` writes nothing. It prints the `.fr/profiles.yaml` to propose
on `fr-config` by a pull request, and the `devcontainer.json` to commit to the product. When it
cannot, it says what to fix first ([fr-init](explainers/fr-init.md)). Under stealth it refuses.

`apply`, `attest`, `prove` and `seal` do not run outside one, and they print the route:
`fr isolation up --profile <ops> --branch chore/ops-<slug> --base <ref>`, then
`fr isolation exec --branch chore/ops-<slug> -- fr ops …`.

**Pushes from an op.** On GitHub, the scaffolded ops profile tells git to ask `gh` for its
credentials. So a command that pushes over HTTPS uses the `GH_TOKEN` of the profile. A
profile from an older fr does not have this. Make it again with `--ops --force`, then run
`fr isolation rebuild`. For another host, fr sets no credential helper. Add one to the
`postCreateCommand` of the profile.

**Each record is committed when it is written.** `apply`, `attest`, `prove` and `trust` add
an entry to the plan journal and commit that journal at once. The commit goes where the
placement keeps fr's artifacts. Under quiet, the record of a post-merge op is also pushed.
Where git has no identity, the commit carries the name `fr ops`. If the commit or the push
fails, the command says so and keeps the entry. Under stealth, a push that fails stops the
command and removes the entry, because the commit and the push are one step. An op can also
change the placement of the repo. Then fr cannot record the result in that workspace: `apply`
prints what ran, says that the result was not recorded, and exits 2. If the journal already had uncommitted
changes, fr does not commit it: examine those changes and commit the file yourself.

<!-- site:illustration pendants -->

## The DevOps stage

A run whose plan carries any op (or whose spec declares `gate: ops-post`) has a DevOps
stage. `gate:ops-pre` holds its merge only when the plan has a pre-merge op.
`gate:ops-post` holds its close-out when the plan has a post-merge op or the spec names it. `fr pickup --run <id>` prints a DevOps
brief for it. The stage record on the host can hold all 8 stages. Then, if the run's
Definition of Done (`fr run dod <run-id>`) is discharged, the brief says that the stage is
complete and names `fr isolation down --branch <branch>`. If not, it names each item still
owed. `fr run dod` runs on the host and writes no file itself; fr may first migrate stale
files, as for every `fr run` command but `fr run ready`. The brief's one command is:

```bash
fr ops gate --run <run-id>          # preview the 8 stages
fr ops gate --run <run-id> --yes    # act
fr ops gate --run <run-id> --yes --profile <ops-profile>
```

`--profile` names the ops profile when the repo declares more than one (`ops: true`).
When fr cannot read the profiles, every `fr ops` command that needs one says so and names
the error. It does not say that there is no ops profile.

The stage uses the forge that the checkout declares (`forge:` in `.fr/profiles.yaml`), on
the host declared there or in the `origin` remote. On GitLab, also self-hosted and with
nested groups, the preview works. `--yes` does not work there yet: before anything runs, it
stops and names the operations that fr cannot do on GitLab. `fr ops trust` and `fr ops
status` work on every forge.

The stage never merges: the merge queue lands the PR (stage 2 below).

The stage is two units, and each can run alone:

| Unit | Command | Runs |
|---|---|---|
| Pre-merge | `fr ops gate --run <run-id> --yes --gate ops-pre` | Stages 1 and 2: the pre-merge ops, then the pass of `gate:ops-pre`. It does not wait for the merge. A plan with no pre-merge op passes nothing, because `gate:ops-pre` holds nothing there, and it exits 0. If the PR carries `gate:ops-pre` all the same, stage 2 passes it like any pass, with nothing to run. |
| Post-merge | `fr ops gate --run <run-id> --yes --gate ops-post[@<env>]` | Stage 1 (the workspace, cut from the default branch), stage 3, then stages 4 to 6 of that one instance. No tester walk and no close-out. |

With no `--gate`, the command runs every stage that is due, as before. The same two rules
as for the units apply. First, each ops-post instance keeps the landing order below before
its stage 4. Second, the profile must serve each unit it reaches. Stage 2 is `ops-pre`'s,
stages 4 to 6 are their instance's, and stages 3 and 8 are those of any `ops-post` instance. The post-merge
unit needs no state from the host that ran the pre-merge unit. It reads the merged PR, its
labels and the pass's marker from the forge. It refuses a PR that is not merged. It refuses a
PR whose plan has a pre-merge op (or that holds `gate:ops-pre`) and that has no pass. Under
quiet and stealth it reads the plan at the artifact pin. A change to the plan on the
artifact branch after the pin does not change this. It refuses a merged head that is not
the marker's head, unless the head follows it by a clean succession. A clean succession is
a later commit that does not change the diff. When this host ran stage 1, the
merged head must also be the head stage 1 verified, or follow it in the same way. Labels
never waive either check.

**Landing order.** Post-merge ops run in the order the PRs landed on the default branch
(its first-parent log, read to its end). The post-merge unit of a PR stops with exit 2
while an earlier PR still holds an `ops-post` instance that orders against its own. A run with no `--gate` stops the same way. An instance orders against another when it
is the same instance, or when either one is unscoped. A passed instance, or one at another environment, does
not hold it. A PR the log does not name refuses, because its place cannot be told.

An earlier PR's `gate:ops-post-passed` label must count
([what a pass label needs](explainers/fr-exit-gates.md#what-a-pass-label-needs)), or that PR still
holds. A pass on a PR that merged before the last final release is not checked, because no
final is released over a held gate. An environment with `holds_final: false` gets no such proof,
and neither does a repo with no final. There fr checks the 100 PRs with that pass label that were
updated last, and takes the older ones as passed. When a final does bound the check and those 100
PRs do not reach back to it, fr refuses.

To go
ahead of one earlier PR, run
`fr ops gate --run <run-id> --yes --gate ops-post@prod --before <n> --why "<reason>"`.
That records the skip in the feature's `after-merge/gate-passes.yaml` and closes nothing of
PR `<n>`. `--before` needs `--why`. A recorded skip is read back. The next run of that
instance goes ahead of PR `<n>` with no `--before`, and `--before <n>` again records nothing
new.

**Profile scoping.** An ops profile may carry `gates: [ops-post@prod]`. A unit refuses to
run its gate's ops in a profile that names other gates. A gate named without an
environment serves every environment of it: `gates: [ops-post]` serves `ops-post@prod`, and
`gates: [ops-post@prod]` serves only `prod`. A profile with no `gates:` serves every gate.

It runs on the harness host at a terminal. It does not run in a non-interactive context (no
terminal, or `CI` set). That keeps out the agent that delivered the work. Under the `repo`
placement, run it from a checkout that holds the run's cursor. Before the merge, that is the
feature workspace (`fr isolation status` names it). After the merge, the base clone on the
default branch holds it too. Under quiet and stealth the cursor is on the artifact branch,
and the stage finds the run there (see "Under quiet and stealth" below).

The skill `fr-devops-gate` holds the judgement it needs from you.

The table describes the stages under the `repo` placement. There the stage commits its
evidence on the ops branch, and stage 8 archives the run. Under quiet and stealth, stage 3
resets the ops branch rather than rebasing it. Stage 8 then closes the feature out with no
housekeeping PR (see "Under quiet and stealth" below).

| Stage | |
|---|---|
| 1 | Before anything comes up, stop on a PR that changes the ops profile itself. That is a PR whose own diff, from the merge base, touches `.devcontainer/<ops>/**`, `.fr/profiles.yaml` or the older `.devcontainer/fr-profiles.yaml`. That change must merge in its own PR first. (Under quiet the profile declarations, `.fr/profiles.yaml`, are on `fr-config`, and a change to them is a pull request into that branch.) Bring up or reuse the ops workspace `chore/ops-<slug>` on the ops profile. Cut it from exactly the PR head, or from the default branch's tip once the PR has merged (a merged head can never be rebased). The branch `chore/ops-<slug>` can still be there from an earlier cut, without the head of the open PR. Then bring it to that head: by a merge commit when the PR only gained commits, or by a replay of the branch's own commits, which get new ids, when the PR was rewritten. When that cannot be done, stop with exit 2, push nothing, keep the evidence commits and print the commands to run by hand. Stop on a cut whose profile is not the same as the default branch's, because the workspace runs the cut's copy with the ops credentials. Rebase an open PR onto the default branch; a merged PR's stale workspace is cut again. Grant trust on the host if the op set changed. Then show the pre-merge status, then each open op. Each op is confirmed on the host terminal and run as `fr isolation exec --branch chore/ops-<slug> -- fr ops apply <id> --yes [--yes-mutating]`. Records the head it cut from. |
| 2 | Pass `gate:ops-pre`, only when all of these are true: no pre-merge op is open; every row that those ops name has a walk that counts (see "What a proof is bound to"; not asked under `artifacts.acceptance: off`); the PR's required checks are green on that head; the head is unchanged since stage 1; the operator confirms a terminal prompt that names the PR, its head and the pre-merge state (asked even under `--yes`). It then posts the marker comment `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> -->` (for a schema-2 run, `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> run=<run> obligations=<digest> -->`, naming the run and the digest of the reviewed obligations its delivery published) and adds the label `gate:ops-pre-passed`, and merges nothing. The driver records the pass only at that diff: a push after stage 2 is no pass, and the driver removes the label. A label with no marker is none. An older `fr-queue:release` label with its own marker is read as the same pass. The label and the marker count only when an account with write, maintain or admin permission on the repo added the label and wrote the marker. A label that a bot account adds never counts. If the label does not count, the driver names the account and its permission: an account with write permission removes the label and adds it again. When stage 2 finds the label on the PR from such an account, it does not treat the PR as released: it asks, then removes the label and adds it again itself. The stage never edits a marker comment that such an account wrote. It says why that marker does not count and posts its own. The queue then lands the PR like any other entry. A repo with no `queue:` in `.fr/triage.yaml` (on `fr-config` under quiet) has no queue: stage 2 still passes `gate:ops-pre`, says so, and you merge the PR by hand. The run stops until the forge reads the PR as merged. Then a Needs-you entry names `fr ops gate --run <id>`, which resumes at stage 3. If fr cannot add the label, the stage stops and names it. |
| 3 | `fr isolation verify-merge`. Then take the merged head from the forge, checked as the post-merge unit above says. Then rebase the ops branch onto the default branch (it then carries only its own evidence commits). This is the one rewrite of the ops branch after the merge, made before its first push: stage 3 refuses once a push is recorded, unless the branch still holds the recorded push and the merged PR head, which stage 3 then finishes without a rebase. Then every `ready:`. |
| 4 | Post-merge status and apply, for the ops of the gate instance being walked (below). An op that a check already shows DONE still goes through `fr ops apply --yes`. That runs nothing and records the closure, so stage 6 can fold it. The stage says nothing to the merge queue: post-merge ops hold no later landing, and the wave drains while they are open. |
| 5 | Each Test Plan step whose effective gate is the ops-post instance being walked. A pointed step's probe runs (see Test Plan probes), and the stage asks about the others. Each answer is recorded with `fr closeout outcome`: `ran`, `na`, or `owed` (stage 6 then stops on it; see below). Then each row of that instance that is still not walked is asked about: `ran <evidence>` walks it, `owed <why>` sets it to `walk-owed` (see Rows a gate owns). |
| 6 | Lists what the ops-post instance still owes (its ops, steps and rows), with the PR head's own walks and outcomes left out. While anything is owed, the stage stops without running `fr gate pass` and prints the command that records each open step and one walk command for each harness a row still owes. Otherwise it runs `fr gate pass --gate <instance> --run <id>` from the ops workspace. The stage is done only when the host state records it. A `gate:<instance>-passed` label that stage 6 has not recorded is re-checked by stage 6 itself. An unreadable fragment, section or setting stops the stage with its message. |
| 7 | For each tester instance: the Tester gate's work there is listed, `gate:<instance>` stays, and the stage names `fr tester gate --run <id>` as the command that walks it. That work is its steps with no outcome, its rows that are not walked (each with the reason), and a spec that declares it as the run's gate. When the instance owns nothing, the stage passes `gate:<instance>` with a generated note. |
| 8 | While a tester instance after the last ops-post instance is still held, the stage only pushes the ops branch: the tester walker passes the last instance, archives on that branch and opens the housekeeping PR. Otherwise: `fr archive --branch <feature>`, with `--issues` to file the run's out-of-scope findings, as the close-out brief would. Under `tracking: none`, use `--no-issues`. Then open the ops branch as the housekeeping PR. `fr archive` exits 0 when it holds the plan, so the stage checks that the plan directory moved: if it did not, the stage says `archive held` with each `held:` reason, writes the same in its audit record, and still opens the housekeeping PR. |

### Under quiet and stealth

Under the quiet and stealth placements, fr keeps its artifacts on an artifact branch. Under
quiet, this is the `fr` branch. Under stealth, it is the branch of the tracking repo. No
product branch holds them. The stage then works as follows:

- **Find the run.** `fr ops gate --run <id>` reads the run cursors of every feature on the
  `fr` branch, live and archived. Exactly one feature must hold the run. For a stealth run,
  give the tracking repo with `--stealth <repo>@<branch>`, or run the command from a stealth
  workspace.
- **The ops workspace acts for the feature.** Stage 1 brings up `chore/ops-<slug>` with
  `--acts-for <feature branch>`, and with `--stealth` under stealth. The `fr` commands in the
  workspace then read and write the artifacts of that feature. A reused workspace that does
  not act for the feature stops the stage. Under quiet, the workspace can be a devcontainer
  or a host worktree. In both, it reads the `fr` worktree at its host path. A devcontainer
  records that path and mounts the `fr` worktree there, and the `fr-config` worktree beside
  it. A container from an older fr does not mount `fr-config`: `fr isolation rebuild` mounts
  it. Sometimes a devcontainer acts for a
  feature but records no path. Then the stage stops in the container. Remove the workspace
  with `fr isolation down --branch <branch>`, then run the stage again. Under stealth, the
  workspace must be a host worktree (`FR_ISOLATION_TARGET=worktree`) or an external
  workspace, because each stealth commit pushes to the tracking repo at once. Set the
  variable for the stage also on a host whose host file says `isolation: worktree`. The stage
  names the ops profile, and the host file alone never answers for a named profile. The stage stops
  a stealth devcontainer before it does anything. The fr worktree lock does not stop a host
  process across the boundary of a container's virtual machine. The lock files of git still
  guard each git operation.
- **The artifact pin.** Before stage 1 reads evidence, it fetches the artifact branch,
  fast-forwards the artifact checkout and records its tip as the artifact pin. Evidence that
  the pin holds counts for nothing in the stage, as evidence on the PR head does. A rerun
  never moves the pin. Stage 1 can have run before the pin existed. Then
  record the pin with `fr ops gate --run <id> --artifact-pin <sha>`. fr accepts one sha only: the commit before
  the first ledger entry of the stage. The refusal gives that sha.
- **The limit of the pin.** The artifact branch has no author separation. The pin keeps the
  evidence of the feature run from counting in the stage. It does not stop a writer of the
  artifact branch who forges a stage ledger entry.
- **Evidence.** Each stage commits its evidence on the artifact branch, through the commit of
  the placement. A stage starts only when the files of the feature on the artifact checkout
  have no uncommitted changes. It commits only the journals of the run and the acceptance
  fragments of the feature, and stops on any other uncommitted file. From stage 3, it also
  pushes the artifact branch. Under stealth, the commit pushes to the tracking repo, and a
  push failure stops the stage. Earlier evidence can thus reach the remote sooner. Under
  quiet, any other push of the shared `fr` branch carries the commits of stages 1 and 2.
  Under stealth, each commit pushes at once. These commits hold only fr evidence, never PR
  code. The ops branch holds no evidence, and fr does not push it for evidence.
  Stage 3 resets the ops branch to the default branch. It does not rebase it.
- **Product changes of an op.** An op can change product files in the ops workspace. Before
  stage 8 closes out, it compares the ops branch with the default branch. The commits of
  the ops branch can change product files that the default branch does not have yet. Then
  stage 8 pushes the ops branch and opens it as a draft code PR, as any other code PR. That
  PR holds only those product files. The push and the PR ask under `git.push: ask` and
  `git.pr: ask`. fr records the head that the PR carried. It keeps this record in the state
  of the stage on your host. A later run carries only the commits after that head. Thus a merged code PR is not
  opened again. If no op changed a product file, stage 8 pushes nothing and opens no PR. Stage 8 stops
  with exit 2, and does not close out, in these conditions:
    - The ops workspace has uncommitted or untracked files. Commit them on the ops branch
      to put them in the code PR, or remove them.
    - The ops branch changes a path that only fr writes.
    - The remote has an ops branch that fr did not push. That is a branch that the local
      ops branch does not hold, or a branch at a commit of the default branch.
    - The forge does not open the PR.
  Under stealth, fr first examines the commits to push: a path that only fr writes, or a
  commit message that names fr, stops the stage. The title and the description of the PR
  do not name fr. The close-out does not wait for the code PR to merge.
- **After the merge.** The feature has merged before its gates run, so its own files on the
  artifact branch do not change. Each Test Plan outcome and walk that a stage records goes to
  the `after-merge/` directory of the feature, and is pushed at once. Every reader reads
  the feature's own files first, then that directory.
- **No housekeeping PR.** Stage 8 pushes the evidence, then closes the feature out as
  `fr closeout feature` does. The close-out checks the Test Plan outcomes, files the
  out-of-scope findings and records the close-out in the `merged.yaml` of the feature, in one
  push. The stage opens no PR. If the close-out is held, stage 8 is not recorded, and
  `fr ops gate` exits 1. It names each held step and the command that records its outcome. A
  rerun closes out once the hold clears.
- **Refresh.** Stages 4 to 7 compare the ops and the Test Plan of the run with the fetched
  tip of the artifact branch. They compare the version that the stage saw last. The stage saw the pin first, then
  each update that you confirmed. When you confirm a change, fr fast-forwards the artifact
  checkout to the commit that it compared, and records that commit. Another fr command can
  have moved the checkout past that commit already. Then fr compares the newer commit. It
  asks again when more changed, and records the newer commit. It merges nothing into the ops branch. The pin
  does not move. Other fr commands can move the shared checkout between two refreshes. The
  trust check below asks again when a moved plan or ops config changed what runs. Stage 2 makes
  the same comparison for a plan's pre-merge ops only. A change that you confirm there sends the
  unit back to stage 1.
- **Trust.** Each `fr ops` call of the stage gives the full path of the plan directory on the
  artifact checkout. The trust grant also covers each file of that plan directory and the
  `.fr/ops.yaml` of the configuration branch, by blob. A change to one of them asks for trust
  again. The ops workspace can also hold the plan path. If its copy differs from the artifact
  checkout's, the stage stops. A copy with the same files and bytes is the same plan. The
  default branch holds such a copy from the move to quiet until its artifacts are removed.
- **After the removal.** An op of the run can itself move the repo to quiet. Its ops workspace
  then comes from before the removal of fr's files. Stages 4 to 8, and the Tester walk, first
  examine the default branch. The workspace can hold the plan when the default branch does
  not. Then fr adds a merge commit to the branch. After that commit, the files are exactly
  those of the default branch. The stage names the commit that the branch was at. It asks for
  trust again before it runs an op. The branch can have changes of its own to product files,
  or to files that the default branch still holds. The stage then stops with exit 2, and
  gives the merge to make by hand. It also stops when an uncommitted change or an ignored
  file is in the way.

### Gate instances: one walk per environment

A spec can declare environments (`environments: staging, prod` in its `## Verification`).
Each post-merge gate then exists once per environment, as `ops-post@staging`,
`tester@staging`, `ops-post@prod` and `tester@prod`, beside the unscoped `ops-post` and
`tester`. Their order is fixed. First come the unscoped ops-post and tester instances.
Then, for each environment in declared order, come its ops-post instance and its tester
instance. A post-merge op with `env: <e>` belongs to `ops-post@<e>`; an op with no
`env` belongs to the unscoped `ops-post`. An environment name has at most 29 characters, so
that `gate:ops-post@<env>-passed` fits the forge's limit of 50 characters for a label. The
plan's self-review refuses a longer one. fr still reads up to 31 characters, the earlier limit,
so a merged plan keeps working.

Stages 1 to 3 run once. Stages 4 to 6 run once for each ops-post instance, in that order,
and only with that instance's ops, steps and rows. Stage 7 runs once for each tester
instance. Sometimes a held tester instance comes before the next ops-post instance. The
stage then stops after stage 7 and exits 0. Its last line is
`next: fr tester gate --run <id>`. Walk the tester steps with that command. Once it has
passed the instance, run `fr ops gate --run <id> --yes` again. It starts at stage 4 of the
next ops-post instance. A run that declares no environment walks the unscoped `ops-post` and
`tester` instances, as before.

A run with an ops-post instance has one evidence branch, `chore/ops-<slug>`, which both
walkers commit to and push. Each push is leased on the sha that the last push left. The DevOps stage's host-side
state keeps that sha, so a push by one walker never overwrites the other's. Under the `repo`
placement, the walker that passes the run's last held instance runs `fr archive` on that
branch and opens the housekeeping PR. When `fr archive` holds the plan, the PR description
says that the archive is held and names the command that archives it. Under quiet and
stealth that walker closes the feature out instead, with no housekeeping PR. When that is the
tester walker, the DevOps stage's stage 8 only pushes, and the stage ends with the same
`next:` line.

Under `git.push: ask` or `git.pr: ask` each walker asks once per run of the command, on the
terminal. It asks before its first write whose setting is `ask`. Under `git.push: ask` that
write is its first push of the evidence branch. Under `git.pr: ask` alone it is, under the
`repo` placement, the housekeeping PR, after the walker pushes the evidence branch. Under quiet
and stealth there is no housekeeping PR: the only PR is stage 8's code PR, opened only when an
op changed product files. The question names the push and, under `repo`, the housekeeping PR.
A declined question stops the stage before that write.

### What the stage trusts

The ops workspace is cut from the PR, so the PR's author wrote anything that it carries.
So the stage keeps its own progress in a different place, and never lets the PR
close anything:

- **Its state** is host-side, per operator, and outside every checkout. It holds each
  stage's completion (per gate instance for stages 4 to 7) and the PR head stage 1 cut
  from. It keeps every head that stage 1 cut from or asked the workspace to be brought to, also
  after a new cut. It also holds the sha of the last push of the ops branch. The path is
  `$XDG_STATE_HOME/fr/ops-gate/<repo-key>/<run-id>.json`, by default
  `~/.local/state/fr/ops-gate/` (`FR_OPS_GATE_DIR` overrides). fr still commits a
  `gate-stage-<n>` decision to the plan journal. It is an audit trail that no one reads back.
- **An op** closes only by its live status row (DONE or N/A). A closure can come from
  the journal (an attestation, a proof, a recorded N/A). Under the `repo` placement its entry,
  and the walk of a row that a pre-merge op names, count only when `fr ops` made them on the ops
  branch in this clone. fr notes each one, by a digest of its content, in
  `fr/ops-records` below the clone's git directory, which no commit, merge or checkout can
  change. Under quiet and stealth the journal is on the artifact branch. An entry counts only
  when it was added after the artifact pin: what the pin already holds never counts. A closure
  that the PR already carries never counts.
- **A Test Plan outcome** that the PR head carries is asked for again. Under `repo`, so is one
  that an earlier head in the host state carried. Under quiet and stealth, so is one that the
  artifact pin holds.
- **An earlier head that cannot be read** never holds the gate, because no commit can repair it.
  It does not count as clean either. When one of its files does not parse, the stage leaves out
  only what that file could have carried: an outcome with an id that is in it, a walk with its
  time, a `[manual]` tick with its state. When its commit is no longer in the clone, the stage
  leaves out the outcomes, walks and ticks that the ops workspace held when fr first missed it.
  What you record after that counts. fr names each such head and file once in a run. The op
  records and the walks of pre-merge rows need no such read: fr's own notes decide them.

- **The default branch** comes from the forge's repo metadata, never from the PR's base ref.
  The stage cross-checks it with the base clone's `origin/HEAD`, and stops when they disagree.
  It stops with exit 2 when the forge read fails, for example on an SSO login page, and names
  the error.
  It stops on a PR based on any other branch. It also stops on one that adds or changes files
  under `docs/fr/implemented/journals/`, where the `repo` placement archives journals. The
  stage checks that path in the PR's diff under every placement.
- **A journal, acceptance fragment or phase file that cannot be parsed at the PR's current head**
  is a refusal, never an empty exclusion. The refusal names the head and the file: repair it on
  the PR, push, and run the stage again.

Under the `repo` placement, before the merge, each stage commits on the ops branch LOCALLY
only. (Under quiet and stealth the evidence goes on the artifact branch instead, as "Under
quiet and stealth" says.) Until stage 3
rebases it onto the default branch, the branch holds the unmerged PR head. That head must
never reach a branch of the base repo (an `on: push` workflow there would run it with the
repo's secrets). From stage 3 on, each stage is committed and pushed, and only then marked
done. A failed push leaves the stage to retry.

Under `repo`, the stage also commits its records before it applies an op, because an op can
refuse a workspace with uncommitted changes. A stage that stops commits the records that it
has. It pushes neither commit: the push at the end of a later stage carries them.

The first push makes the branch, and stops if the branch already exists. Every later push
is leased on the sha that fr last pushed (`--force-with-lease`), recorded in the host state.
A rerun resumes at the first stage that the host state does not record. A PR that the forge
reports MERGED, merged by the queue or by hand, is what counts as stage 2 done; fr never records it. Stage 2 releases only the
recorded head, and stage 3 checks that the merged PR's head is that one.

The first failure stops the run, and names the stage (exit 1). This includes an op set that
is not trusted when the stage asks. A refusal such as a moved head or a changed ops profile
exits 2. A PR label set that the forge does not return is a refusal too: fr never reads it as
no labels. At stage 8, a push of the ops branch that the remote refuses exits 2, because
another push moved the branch since the lease. The preview says `gate instances unreadable`
when it cannot read the instances to walk; `--yes` then refuses. Pre-merge evidence never lands on the PR head, so the reviewed head and its checks
stay valid.

### When the default branch moved

This section describes the `repo` placement. Under quiet and stealth, stages 4 to 7 compare
with the fetched tip of the artifact branch instead, and so does stage 2 for a plan's pre-merge
ops. They merge nothing into the ops branch (see "Refresh" under "Under quiet and stealth" above).

Under `repo`, stages 4, 5, 6 and 7 first fetch `origin/<default>` and compare the ops workspace with it.
They do this each time they run, reruns too. If the fetch fails, the stage stops with exit 2
and names the error. It never compares against an old copy of the default branch. They
compare two things:

- each op that the run's plan loads, by id, on its full definition, runbook ops included;
- the Test Plan steps of the run's spec.

Rows are not compared. The ops branch records row walks that the default branch does not have
yet.

When both are the same, the stage continues and prints nothing. When one differs, the stage
names each op that was added, removed or changed. It also tells you if the Test Plan changed.
Then it asks you to confirm the update. It asks even under `--yes`. If you do not confirm, the
stage stops and changes nothing.

If you confirm, the stage does these steps in order:

1. It commits the workspace's records under `docs/` on the ops branch.
2. It reopens each changed or added op, and forgets the stages after the one it goes back
   to. It writes both to the host state before the merge.
3. It merges `origin/<default>` into the ops branch with a merge commit. It merges the
   exact commit that it compared and that the question names, also if the branch moved after.
4. It pushes the ops branch, leased on the sha that fr last pushed.
5. It asks for trust again, on the merged content, before a probe or an apply runs.

The stage-3 rebase is the one rewrite of the ops branch after the merge. It keeps ordinary commits and drops
merge commits. If a merge commit that you made by hand also holds a change of its own, stage
3 stops before the rebase. It names the commit and the files, and prints the commands that make your evidence
one ordinary commit. The rebase occurs before the first push of
the branch. When the host state records a push, stage 3 does not accept a rebase. There is
one exception. The recorded push can be the head of the branch and already hold the merged
PR head. Then stage 3 finishes without a rebase. Every later update merges. The stage uses a merge, not a
rebase, because the ops branch is already pushed. A merge
only adds a commit, so the pushed branch moves forward only and the lease stays correct.

A merge that conflicts is aborted. The workspace stays at the records commit, and the stage
stops. It names the conflicted paths and the commands to merge by hand. The ops are already
reopened at that point, and the later stages are already forgotten, so a rerun after your
merge applies them again. If the merge commit itself fails, the stage stops and tells you to
run `git merge --abort` in the workspace first. In both cases the host state keeps the
commit you are told to merge. The next run adds that commit's journal entries to the ones
that do not close a reopened op.

A reopened op is open until stage 4 completes again. A closure recorded before the update
does not close it. Only its live status, or evidence recorded after the update, closes it.
A journal entry that the merge brings in from the default branch is not evidence recorded
after the update.

If the update occurs at stage 5, 6 or 7 and reopens an op, the host state forgets stage 4 and
the stages after it. The same run then goes back to stage 4, which applies the reopened ops
again. If only the Test Plan changed, the update reopens no op. At stage 6 or 7 it then
forgets stage 5 and the stages after it. The run goes back to stage 5, which records the
Test Plan steps again.

A `gate:ops-post-passed` (or the old `gate:devops-passed`) label can be on the PR when stage 6 has not recorded it. This can
occur after a restart, or without one. Such a label counts only when the ops-post blockers on
the updated workspace are empty. Stage 6 reads those blockers itself. If one remains, stage 6
stops and names it, and the label stays. The label must also count at all. It counts when a login
with write access added it and fr's `fr:gate-pass` comment is on the PR
([what a pass label needs](explainers/fr-exit-gates.md#what-a-pass-label-needs)). One that does
not count is a held gate. Stage 6 passes it again, and fr removes that label just before it does.

If the ops branch already holds the pinned commit and the comparison still differs, a merge
changes nothing. The stage stops, names the ops that differ, and tells you to resolve it by
hand. It does not merge, reopen or restart again.

If the run's plan directory is not on `origin/<default>`, the stage stops and names the
directory. It does not update the workspace.

### When an ops-post step is owed

An `owed` answer at stage 5 is recorded, but it does not close the step. So stage 6's
gate pass stops, and prints the command to close it. Walk the step, then record it in
the ops workspace and re-run the stage:

```bash
fr isolation exec --branch chore/ops-<slug> -- \
  fr closeout outcome --run <run-id> --step <n> --ran --evidence "<what it showed>" \
  --supersede --no-discharge
fr ops gate --run <run-id> --yes
```

A later `ran` or `n/a` outcome supersedes the owed one. So does a `fixed` resolution of the
owed entry with `fr journal resolve`. `fr closeout outcome` records over an outcome that is
already there, owed included, only with `--supersede`. An owed step may already be filed as an
`fr:owed` issue, so it is never overwritten silently. Stage 6 prints the command with the
flag already on it.

The stage's own call records the outcome and leaves the owed entry open. The recovery
command above does the same, with `--no-discharge`. Outside the stage, `--ran` or `--na`
with `--supersede` over an owed step also resolves that entry `fixed` in the same commit.
Then fr closes its `fr:owed` issue, or prints the `Closes` line for it. An owed entry
names that command as its discharge.

Under quiet and stealth, the journal is frozen once the feature has merged. The outcome then
goes in the `after-merge/` part, and the owed entry stays as it was. You close its issue by
hand: fr prints which one.

### Test Plan probes

An ops-post-gated run's Test Plan steps that run commands should be ops. Then stage 5 can
run their checks, and does not have to ask.

- **The pointer.** A step may lead its text with `(op: <id>)`, after the optional gate
    tag: `- [ops-post] (op: guest-verify) Run the verify playbook`. `fr plan self-review`
    errors when the id names no op of the plan.

- **The gap.** A run has an ops gap when all of these are true: its gates include `ops-post`,
    and its plan declares no op and no `none:`. Also, its ops-post steps carry commands. These are
    fenced lines, or inline spans that look like an operations command. This test is a
    heuristic, so a prose span can be a false positive. `fr plan self-review` and the spec
    review warn about the gap.

    `fr ops gate` stage 1 stops on it (exit 2, nothing brought up
    or recorded). Under the `repo` placement, the stage reads the PR head, or the default
    branch's tip once merged. Fix the gap on the PR branch while the PR is open. After it has
    merged, land the fix on the default branch through a follow-up PR (stage 1 then reads the
    default branch's tip). Under quiet and stealth, stage 1 reads the run's artifacts at the
    artifact pin. It also reads the acceptance rows of every merged feature, because the run
    can amend those rows. Fix the run's plan or spec there, on the artifact branch: the next
    run pins its new tip.

- **`fr ops stub [--plan <dir>] [--yes]`.** For each ops-post command step without a
    pointer, it proposes the op `step-<n>` and the `(op: step-<n>)` pointer. The op has
    `phase: post-merge`, `apply:` the step's commands joined with ` && `, and `mutating: true`.
    For each acceptance row a person walks before the merge that no op names, it proposes the
    op `walk-<row-id>` with `phase: pre-merge`, `rows: [<row-id>]` and the walk's commands in
    `commands:` (see "The link"). Without `--yes` it prints them and writes nothing. With
    `--yes` it writes `ops.yaml`, stamped with the current `schema_version` (4), and the spec.

    It stops, and writes nothing, on a declared `step-<n>` id, a `none:` file or a plan with
    no spec. A `walk-<row-id>` that is already declared is left as it is, and the rest is
    written. When that op does not name its row, fr says so. Each stub's `check:` is the
    sentinel `TODO`.
    `fr ops status` reports it UNVERIFIABLE ("write a real probe"), and self-review shows an
    error on it until you replace it (with `proof` for a walk a person proves).

- **`none: <reason>`.** When the steps have no ops on purpose, say so in `ops.yaml`
    (`schema_version: 2`, `none: <reason>`, no `ops:`). It is not accepted beside `ops:` or a
    `# manual-operation` step block. A `none:` plan does not promote the run to the
    ops gates.

- **Stage 5.** For a pointed step it runs `fr ops status <id> --json` in the ops workspace
    (after the trust check). A check that passes records `ran` with `<op id>: check passed` and
    the evidence lines, with no question. An OPEN, UNVERIFIABLE, CANNOT-VERIFY or ESCALATE
    op shows its reason and asks `retry`, `na <reason>` or `owed <why>`. An N/A op, or a
    DONE that ran no check, asks the usual `ran | na | owed`.

    Answers take an optional `:`
    or `-` separator (`ran: x`). If an answer does not match, the stage asks again. Three
    such answers in a row fail the stage.

- **Evidence bound.** The screen shows the last 40 lines of a probe that passes (each at most
    200 characters). Only the last three **status lines**, 300 characters in all, are
    recorded. The rule fails closed:

    - a status line holds only letters, digits, spaces and `, . ; ( ) / % + # _ * -`
      (no colon, quote, `=` or angle bracket);
    - a line that starts with `- ` or `* ` (a list item) is dropped;
    - a line with a word of 20 or more characters is dropped;
    - a line with a word of 12 or more that mixes letters and digits (token-shaped) is dropped;
    - output with a `{`, `}`, `[` or `]` anywhere records none of its lines.

    So a JSON or YAML body, an env assignment, a URL, a JWT or a key is never committed. The
    evidence reads `no output` instead. The mask hides known secret values only. It does not
    filter hostnames, IPs or other text that identifies a system. So end a probe
    with a plain one-line summary (`converged 3 of 3`) and keep it free of them.

### Rows a gate owns

A gate owns acceptance rows as well as ops and steps: each row whose effective gate is that
gate. A row is walked when its status is `walked` and its latest walk passed. `fr gate pass`
stops, for `ops-post` and for `tester`, while a row it owns is not walked. It names the cause:
no walk, a failed latest walk, or the harnesses still owed. `fr gate pass` that you run by
hand judges the rows as the checkout holds them.

Inside the DevOps stage the rule is stricter. The PR controls its head, so a walk or a
status that the head carries never discharges a row, and neither does a walk that an earlier
head of the PR in the host state carried. The stage reads those walks from every
fragment on those heads. A row is walked only when each harness it
owes has a latest passing walk that none of those heads carries. Its status does not count. For
a row that a pre-merge op names, see "What a proof is bound to".

- **The pointer.** A step may name the rows it proves with `(rows: <id>, …)`, after the
    optional gate tag and `(op: <id>)` pointer, then a space:
    `- [ops-post] (op: guest-verify) (rows: guest-boots) Run the verify playbook`.
    Under `artifacts.acceptance: off` the pointer is read and ignored.

- **The walk.** `fr closeout outcome --ran --evidence <e>` on such a step also records a
    passing walk on each named row, in the same commit. The walk's strategy is the row's
    effective strategy, its evidence `Test Plan step <n>: <e>`. Its harness and model are
    `operator` and `human`, or `--harness` and `--model`. A probe that passed at stage 5
    walks as `fr-ops-probe` and `op:<id>`. A row that the walk makes walk-verified moves to
    `walked`. Any other row keeps its status, and the command names the harnesses it still
    owes. A row that an earlier feature merged is amended into the spec's fragment. The
    command refuses, and writes nothing, an id that is no row citing the spec, or a row whose
    strategy is `none`.

- **The question.** Stage 5 asks about each ops-post row that is still not walked, unless a
    walk that the stage wrote discharged it. That includes a row whose step you answered `na`.
    `ran <evidence>` runs
    `fr acceptance set-status --walk` (harness `operator`, model `human`). `owed <why>` sets
    the row to `walk-owed`, with the reason as its note.

- **Self-review.** `fr plan self-review` warns about each gated row that no step of the same
    gate names. It also warns about each `(rows: …)` id that names no row of the spec.

### Test Plan tags

A Test Plan step that starts with `[ops-post]` or `[tester]` belongs to that gate (the old
tag `[devops]` reads as `[ops-post]`). An untagged step belongs to `ops-post` when the run's gates include it, else to `tester`
when they include that.
