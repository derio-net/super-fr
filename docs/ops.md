---
title: "fr ops: manual operations you can check and run"
tldr: |
  A plan's manual operations become typed records with a probe that says whether each is done, an apply that does it, and evidence that survives the session.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/ops/**
  - packages/fr/src/fr/commands/ops_cmd.py
reviewed: 2026-12-23 every `fr run` command but `fr run ready` may migrate first (#2186); 2026-12-22 the pre-merge unit refuses a planless head no review read (#2174); 2026-12-21 the ask paragraph's housekeeping PR is the `repo` case, and under quiet and stealth an op closure or outcome counts only after the artifact pin (review p3-r3, p3-r4); the plan folder's path is given per placement (`$FR_PLANS_DIR` under quiet and stealth), the stage table, the instance walkers, the trust rules and "When the default branch moved" say they describe `repo` where quiet and stealth differ, where to run the stage under each placement, the ops-gap fix under quiet, and `.fr/profiles.yaml` on `fr-config` (docs-placement-accuracy); 2026-12-20 fr ops trust, status, apply, attest and prove take --run for a planless fix, reading the run's pinned declaration, its grant keyed by the run, its records in the run's debug journal and after the merge in that journal's after-merge part; a schema-2 ops-pre marker names the run and its reviewed obligations (spec 2026-12-batch-workflow-solo §D); 2026-12-19 still true; quiet-cleanup-and-default only renamed scripts/release.py to release_forge.py in a code comment; 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true after quiet-run-name-lookup (under quiet and stealth fr ops gate refuses a cursor whose run field names another run, as it already did under repo); 2026-12-16 the stage is two units, `--gate ops-pre` (stages 1 and 2, the pass `gate:ops-pre-passed`, no wait for the merge) and `--gate ops-post[@<env>]` (stage 3 at the merged head the forge names, then that instance's stages 4 to 6, in landing order, `--before`/`--why` records a skip); no queue barrier and no `fr-queue:postmerge-done`; an ops profile may name its `gates:` (gates-and-queue R29c-R29g); 2026-12-16 `fr migrate artifacts` changes the old gate name in specs, journals and strategy manifests (gates-and-queue R57); 2026-12-16 the devops gate is two gates, ops-pre from pre-merge ops and ops-post from post-merge ops; the old name is read as ops-post and never written; an environment name has at most 29 characters (gates-and-queue R29a, R29b); 2026-12-15 the gap section says what stage 1 reads under quiet and stealth, the run's artifacts at the pin and every merged feature's rows (fix ops-gap-quiet-cross-feature-rows); 2026-12-14 a feature's files are in one directory, features/<month>/<name>/ (fr-branch-layout); 2026-12-13 still true; one module now says where each of fr's files is, and no file moved (fr-branch-layout); 2026-12-13 the gate names what closes each open op and goes on with the ops that do not wait for it, `attest` records again over its own closure, self-review warns on a pipe that stops early, and a workspace cut before the removal of fr's files takes the files of the default branch (quiet-gate-ops); 2026-12-12 still true; the devops gate's own check is unchanged, the driver now passes it the ledger's outcomes (walks-after-merge); 2026-12-12 each op, proof and trust record is committed when it is written, a stopped stage keeps its records committed, the ops profile gives git its GitHub credentials, and a gate container mounts the fr-config worktree (quiet-gate-container); 2026-12-11 under quiet and stealth the stage stops only when the ops workspace's copy of the plan path differs from the artifact checkout's (fix gate-after-move-to-quiet); 2026-12-11 `fr ops prove` records the proof a proof op needs, and `apply` and the gate name it (fix ops-proof-writer); 2026-12-08 metadata-off-product-branch review p9-r1 to p9-r4, the code PR is a draft, a carried head is not carried again, a foreign remote ops branch and a refused PR stop with exit 2; 2026-12-08 metadata-off-product-branch R8a phase 9, under quiet and stealth stage 8 pushes the ops branch and opens a code PR when an op changed product files, before the close-out; 2026-12-08 metadata-off-product-branch review p8-r1, p8-r2, p8-r3, outcomes after the merge go to the ledger root, and a held close-out stops stage 8 with exit 1, naming each step and its command; 2026-12-08 metadata-off-product-branch R8, R8a, R9 phase 8, under quiet and stealth the last walker runs `fr closeout feature` after it pushes its evidence, and a held close-out leaves the walk to run again; 2026-12-07 still true after readers-and-closeout phase 1 (the artifact checkout's show, list and materialise read through fr.artifacts.view's git helpers; no behaviour this page states changed); 2026-12-05 still true; an op or step whose journal does not parse stays held and says journal unreadable (batch gate-truth-2); 2026-12-03 still true after epics phase 1 (ops trust gains a comment only, as ops stay in plan journals and never epic ones) (read again after merging main at fr 9.1.0); 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-01 new section on where a post-merge step goes, the spec and PR-body prose refusals and the driver's landed import (post-merge-steps R7); 2026-12-01 lens l-docs-accuracy-r1, the gate asks before its first write whose setting asks (under git.pr ask alone, the housekeeping PR after the pushes); 2026-12-01 both walkers ask once before their first push under git.push or git.pr ask (push-settings-gate R7); 2026-12-01 quiet gate workspaces may be devcontainers, stealth ones never; the lock limit across a container boundary stated (review p5b-r2); 2026-12-01 a gate workspace may be a devcontainer that mounts the artifact checkout at its host path (R13a); 2026-12-01 the update fast-forwards to the commit it compared, earlier evidence can reach the remote sooner and holds only fr evidence (review p5-r3, p5-r4); 2026-12-01 under quiet and stealth `fr ops gate` acts - evidence on the artifact branch, stage 3 resets, no housekeeping PR, refresh against the artifact branch, trust covers the plan, and the pin's limit stated (gate-blockers-shared R8, R14-R16); 2026-12-01 still true; under quiet and stealth `fr ops gate` finds the run in the feature's artifact space and previews only, `--yes` refusing until R14 (gate-blockers-shared R11-R13); 2026-12-01 stage 3 push-window clause, a label stage 6 has not recorded is re-checked (gate-blockers-shared review p2-r1, p2-r6); 2026-12-01 stage 3 refuses once a push is recorded and a pass label alone no longer marks stage 6 done (gate-blockers-shared R6, R9); 2026-12-01 still true after gate-blockers-shared, gate_blockers gained an optional exit_ argument, so the check is unchanged; 2026-11-30 lens review - unread labels refuse, a refused stage-8 push exits 2, the preview names unreadable instances, a held archive's PR says so; 2026-11-30 stages 4-6 run once per devops gate instance and stage 7 once per tester instance, recorded per instance in the host state; 2026-11-30 closeout-across-release R7 and R8, outside the DevOps stage a ran or n/a outcome resolves the owed entry it supersedes; 2026-11-29 stage 2 edits only its own marker comment and says why another one does not count (lens review); 2026-11-29 stages 2 and 4 remove a queue label that an account without write permission added and add it again (review p1-r2); 2026-11-29 the release and post-merge labels and their marker comments count only from an account with write, maintain or admin permission, never a bot account, and the remedy is to remove the label and add it again (release-app-hardening-2 R1-R3); 2026-11-28 still true; 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage's final line that read it (ops-gate-truth R17-R20); 2026-11-28 the stage judges rows without the PR head's walks and statuses, reads every head fragment, stops stage 6 before the pass while anything is owed, prints one walk command per owed harness (phase 2 review); 2026-11-28 the rows pointer and its walk identity, a row counts as walked only when its latest walk passed, stage 5 asks about unwalked devops rows, stage 6 lists what the gate owes and prints row commands, stage 7 reads the tester gate's items, stage 8 reports a held archive (ops-gate-truth R7-R16); 2026-11-28 a Test Plan change at stage 6 or 7 goes back to stage 5, merged-in entries never close a reopened op, an existing pass is re-checked after a restart, a no-op merge that still differs stops (phase 1 review); 2026-11-27 stages 4 to 7 compare the ops workspace with the default branch first and merge it after a confirmation, never a rebase; 2026-11-25 under quiet and stealth `.fr/ops.yaml` is read from the protected configuration branch's fetched tip or refused, and the ops gate's first stage also stops on `.fr/profiles.yaml` (S1 R7, R9); 2026-11-24 still true after ci-economy phase 1 (a cancelled check now reads as pending, never failing, in every check reader; 2026-11-24 still true; 2026-11-23 still true; 2026-11-22 gate names, runner status and timestamp refactors preserve this interface. 2026-11-21 gh#1614 a print-only apply is refused and never counted applied; 2026-11-21 stage 4 posts a marker comment beside the postmerge-done label, and the queue needs both; 2026-11-20 stage 2 adds `fr-queue:release` and merges nothing, stage 4 adds `fr-queue:postmerge-done`, `--method` removed (wave merge queue R26); 2026-11-19 a failed forge read of the default branch is an exit-2 refusal that names the error (batch consumer-followups, gh#1554); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); 2026-11-15 stage 4 records a live-DONE op; a held tester instance before the next devops instance stops the stage with exit 0 naming `fr tester gate --run <id>`; stage 8 only pushes while a tester instance is still held, the last walker archives, and both walkers share the ops branch's push lease (tester-gate-walker R7, R8, R8a, R22); stage 1 stops on both profiles paths at every version, so this page names the older one with no end date (S1 follow-ups); changed ops are trusted again and reopened, and a refresh after stage 4 goes back to stage 4 (ops-gate-truth R1-R6, gh#1617); the trust tree also leaves out a run shape file as fr bookkeeping, which this page does not list (show-me-visuals R12); no claim here names how a cancelled check is read); the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); a done entry says if the apply ran; still true; stage 7 passes a gate:tester nothing owns; pickup reports a finished stage (batch gate-truth)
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
ops-pre`. It refuses an open PR whose head holds a change the fix's review did not read, and
names `fr run reshape <id> --reopen-debug`. Any other unit, and a run with no `--gate`, is refused with the post-merge route.
After the merge, run its post-merge ops in an ops workspace with `fr ops apply --run <id>
--phase post-merge --yes`. Then pass the instance with `fr gate pass --run <id>`. Before a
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

## Where a post-merge step goes

A step that someone must do after a PR merges has one tracked place: an op in the plan's
`ops.yaml`. Give it `phase: post-merge`. The op adds the `ops-post` gate, and the PR body shows
it under `## Manual operations`.

Some steps change only the wave driver's own triage state. The driver does these steps
itself. After a queue landing, it reads the paths that the landing changed under its
export path. It then does an import of those paths into its state.

Do not write a post-merge step as prose. fr refuses it in two places:

- The `brainstorm`, spec-review and `deliver` steps refuse a spec that has a command in a
  section whose heading names a post-merge step. Such headings contain words like
  `rollout`, `after merge`, `post-merge` or `deploy`. The `## Test Plan` and
  `## Verification` sections are not searched.
- The `deliver` step refuses a live PR body that has a hand-written after-merge heading
  or bold label. The headings that fr writes itself are permitted.

There is no flag that skips these checks. Move the step into `ops.yaml`, or remove the
command from that section.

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

## Run ops

```bash
fr ops status [--plan <dir>] [--phase pre-merge|post-merge] [<op>] [--json] [--explain] [--ready]
fr ops apply <op> | --phase pre-merge|post-merge [--yes] [--yes-mutating]
fr ops attest <op> --note "<what you did and saw>"
fr ops prove <op> --note "<what you ran and saw>"
```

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
reads DONE while the other parts are missing. When the `apply` is a setup script, look for a
read-only check in the script itself. For example, the check for
`scripts/setup-config-app.sh <owner>/<repo>` is the same command with `--check`.

### Evidence

Every apply result, recorded check, proof and attestation is an `op` entry in the plan's
journal. The entry has `key: value` lines (`op`, `result`, `identity`, `reason`, `phase`,
`attested_by`), never secret material. The latest entry per op wins. A `done` entry from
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
not hold it. A PR the log does not name refuses, because its place cannot be told. To go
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
| 1 | Before anything comes up, stop on a PR that changes the ops profile itself. That is a PR whose own diff, from the merge base, touches `.devcontainer/<ops>/**`, `.fr/profiles.yaml` or the older `.devcontainer/fr-profiles.yaml`. That change must merge in its own PR first. (Under quiet the profile declarations, `.fr/profiles.yaml`, are on `fr-config`, and a change to them is a pull request into that branch.) Bring up or reuse the ops workspace `chore/ops-<slug>` on the ops profile. Cut it from exactly the PR head, or from the default branch's tip once the PR has merged (a merged head can never be rebased). Stop on a cut whose profile is not the same as the default branch's, because the workspace runs the cut's copy with the ops credentials. Rebase an open PR onto the default branch; a merged PR's stale workspace is cut again. Grant trust on the host if the op set changed. Then show the pre-merge status, then each open op. Each op is confirmed on the host terminal and run as `fr isolation exec --branch chore/ops-<slug> -- fr ops apply <id> --yes [--yes-mutating]`. Records the head it cut from. |
| 2 | Pass `gate:ops-pre`, only when all of these are true: no pre-merge op is open; the PR's required checks are green on that head; the head is unchanged since stage 1; the operator confirms a terminal prompt that names the PR, its head and the pre-merge state (asked even under `--yes`). It then posts the marker comment `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> -->` (for a schema-2 run, `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> run=<run> obligations=<digest> -->`, naming the run and the digest of the reviewed obligations its delivery published) and adds the label `gate:ops-pre-passed`, and merges nothing. The driver records the pass only at that diff: a push after stage 2 is no pass, and the driver removes the label. A label with no marker is none. An older `fr-queue:release` label with its own marker is read as the same pass. The label and the marker count only when an account with write, maintain or admin permission on the repo added the label and wrote the marker. A label that a bot account adds never counts. If the label does not count, the driver names the account and its permission: an account with write permission removes the label and adds it again. When stage 2 finds the label on the PR from such an account, it does not treat the PR as released: it asks, then removes the label and adds it again itself. The stage never edits a marker comment that such an account wrote. It says why that marker does not count and posts its own. The queue then lands the PR like any other entry. A repo with no `queue:` in `.fr/triage.yaml` (on `fr-config` under quiet) has no queue: stage 2 still passes `gate:ops-pre`, says so, and you merge the PR by hand. The run stops until the forge reads the PR as merged. Then a Needs-you entry names `fr ops gate --run <id>`, which resumes at stage 3. If fr cannot add the label, the stage stops and names it. |
| 3 | `fr isolation verify-merge`. Then take the merged head from the forge, checked as the post-merge unit above says. Then rebase the ops branch onto the default branch (it then carries only its own evidence commits). This is the one rewrite of the ops branch, made before its first push: stage 3 refuses once a push is recorded, unless the branch still holds the recorded push and the merged PR head, which stage 3 then finishes without a rebase. Then every `ready:`. |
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
  workspace, because each stealth commit pushes to the tracking repo at once. The stage stops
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
  trust check below asks again when a moved plan or ops config changed what runs.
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
  from. It also holds the sha of the last push of the ops branch. The path is
  `$XDG_STATE_HOME/fr/ops-gate/<repo-key>/<run-id>.json`, by default
  `~/.local/state/fr/ops-gate/` (`FR_OPS_GATE_DIR` overrides). fr still commits a
  `gate-stage-<n>` decision to the plan journal. It is an audit trail that no one reads back.
- **An op** closes only by its live status row (DONE or N/A). A closure can come from
  the journal (an attestation, a proof, a recorded N/A). Under the `repo` placement it
  counts only when its entry was added on the ops branch after the recorded head. Under
  quiet and stealth the journal is on the artifact branch. An entry counts only when it was
  added after the artifact pin: what the pin already holds never counts. A closure that
  the PR already carries never counts.
- **A Test Plan outcome** counts the same way. One that the PR carries is asked for again.
  Under quiet and stealth, so is one that the artifact pin holds.

- **The default branch** comes from the forge's repo metadata, never from the PR's base ref.
  The stage cross-checks it with the base clone's `origin/HEAD`, and stops when they disagree.
  It stops with exit 2 when the forge read fails, for example on an SSO login page, and names
  the error.
  It stops on a PR based on any other branch. It also stops on one that adds or changes files
  under `docs/fr/implemented/journals/`, where the `repo` placement archives journals. The
  stage checks that path in the PR's diff under every placement.
- **A PR-carried journal that cannot be parsed** is a refusal, never an empty exclusion.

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
with the fetched tip of the artifact branch instead. They merge nothing into the ops branch
(see "Refresh" under "Under quiet and stealth" above).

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

The stage-3 rebase is the one rewrite of the ops branch. It occurs before the first push of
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
the updated workspace are empty. Stage 6 reads them itself. If one
remains, stage 6 stops and names it. fr never removes the label.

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
    Without `--yes` it prints both and writes nothing. With `--yes` it writes `ops.yaml`
    (stamped `schema_version: 2`) and the spec.

    It stops, and writes nothing, on a declared id, a
    `none:` file or a plan with no spec. Each stub's `check:` is the sentinel `TODO`.
    `fr ops status` reports it UNVERIFIABLE ("write a real probe"), and self-review shows an
    error on it until you replace it.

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
status that the head carries never discharges a row. The stage reads those walks from every
fragment on the head that holds a row it judges. A row is walked only when each harness it
owes has a latest passing walk that the head does not carry. Its status does not count.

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
