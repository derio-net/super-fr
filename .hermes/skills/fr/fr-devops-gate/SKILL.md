---
name: fr-devops-gate
description: >
  Use when a delivered run's effective gates include ops-pre or ops-post (its plan carries
  manual operations, or its spec declares `gate: ops-post`), when `fr pickup --run` prints a
  DevOps brief, or when the operator asks to run the DevOps stage, apply a PR's manual
  operations, or release to the merge queue a PR that gate:ops-pre holds.
---

# fr-devops-gate

**Announce at start:** "I'm using fr-devops-gate to run the DevOps stage of run <id>."
Check the setting first: if `fr settings show --json` reports `artifacts.gates` as `off`,
no gate is computed, labelled or held, so neither ops gate applies and there is no
DevOps stage to run. Stop there. (`forge.labels` and `forge.comments`: the explainer.)

A run whose plan carries ops does not end at `deliver`. Its DevOps stage applies the
pre-merge ops, releases the PR to the merge queue (which lands it), applies the post-merge ops, records the ops-post Test Plan
steps, passes `gate:ops-post`, hands the tester steps to the Tester gate and archives. One
command drives all of it; this skill holds only the judgement the command cannot.

Two gates (spec `2026-12-09-gates-and-queue` R29a): `ops-pre` holds the merge while a pre-merge op is
open, `ops-post` the close-out while a post-merge op is. The old name `devops` reads as `ops-post`
(an open PR labelled `gate:devops` is held before its merge too), and `fr migrate artifacts` rewrites it (R29b, R57).

## The command

```bash
fr ops gate --run <run-id>          # preview the 8 stages; changes nothing
fr ops gate --run <run-id> --yes    # act; resumes at the first unrecorded stage
```

It runs on the harness host at a terminal, from a checkout that holds the run (the
feature workspace, or the base clone once the PR merged). It refuses a non-interactive
context, so a delivering agent cannot run it: the operator types it, or watches you run
it in their terminal. It needs a profile declared `ops: true`. Write one on a new branch cut from the
default branch, with `fr init scaffold --ops --profile <name> --purpose "<one line>"`,
and land it by its own pull request, not on the feature branch.

**Two units.** `fr ops gate --run <id> --yes --gate ops-pre` runs stages 1 and 2 and does not wait for the merge (a plan with no pre-merge op passes nothing and exits 0). `fr ops gate --run <id> --yes --gate ops-post[@<env>]` runs stage 1 (cut from the default branch), stage 3 and that instance's stages 4 to 6, on any host: it takes the merged head from the forge and refuses an unmerged PR, a PR whose plan has a pre-merge op (or that holds `gate:ops-pre`) with no pass, and a merged head that neither the pass's marker nor this host's stage 1 verified (unless it follows it by a clean succession). Labels never waive a check. Post-merge ops run in landing order: the unit stops, naming the PR, while an earlier landed PR holds an `ops-post` instance that orders against its own; `--before <n> --why "<reason>"` goes ahead of PR `<n>`, recorded in the feature's `after-merge/gate-passes.yaml`. An ops profile with `gates:` serves only the gates it names. With no `--gate`, every due stage runs.

| Stage | What it does |
|---|---|
| 1 | Refuses an ops gap (an ops-post-gated run with command steps and no op, no `none:`), reading the PR head, or the default branch's tip once merged; then brings up the ops workspace `chore/ops-<slug>` from the PR head (from the default branch once the PR merged) on the ops profile, asks you to trust the op set when it changed (`fr ops trust`, on the host), then runs pre-merge status and applies each open op after its own confirmation |
| 2 | Passes `gate:ops-pre`: posts the marker comment `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> -->`, then adds the label `gate:ops-pre-passed` (an older `fr-queue:release` with its marker is read as the same pass), only with no open pre-merge op, green required checks, the head stage 1 verified, and a confirmation naming the PR, its head and the pre-merge state. It merges nothing: the wave merge queue lands the PR like any other entry (a repo with no `queue:` in `.fr/triage.yaml` has none: the pass is written all the same, and you merge the PR by hand), and the run stops until the forge reads it merged; the driver then names `fr ops gate --run <id>` under Needs you, which resumes at stage 3. The label and the marker count only from an account with write, maintain or admin permission (never a `[bot]` account); when they do not, a write-permission holder removes the label and adds it again. A label already on the PR from such an account is never "already released": the stage asks, removes it and adds it again itself |
| 3 | `fr isolation verify-merge`, rebases the ops branch onto the default branch (the one rewrite of it, made before its first push; stage 3 refuses once a push is recorded, unless the recorded push is the branch's head and already holds the merged PR head, which stage 3 then finishes without a rebase; every later update merges), runs every `ready:` |
| 4 | Post-merge status and apply of the instance's ops. It says nothing to the merge queue: post-merge ops hold no later landing (no barrier) |
| 5 | Probes each `(op: <id>)` step of the instance, asks for the others' outcome and records it; then asks about each unwalked row of the instance |
| 6 | Stops while the ops-post instance owes anything (PR-head evidence excluded); else `fr gate pass --gate <instance> --run <id>` |
| 7 | Per tester instance: keeps `gate:<instance>` and lists the steps and rows the Tester gate owns there, naming `fr tester gate --run <id>`, or passes it with `--run`. Stages 4-6 run per ops-post instance, 7 per tester instance (a spec's `environments:`; none: the unscoped two); a held tester instance before the next devops one stops the command with exit 0, a hand-off: re-run once it passed |
| 8 | `fr archive --branch <feature>` (or says `archive held`), then opens the ops branch as the housekeeping PR; only pushes the ops branch while a tester instance is still held, since the walker that passes the last instance archives |

Each stage's completion is recorded in your own state outside every checkout (`~/.local/state/fr/ops-gate/` by default); before the merge the ops branch is only committed locally (it still holds the unmerged PR), and from stage 3 on a stage counts only once its record is pushed. The `gate-stage-<n>` journal decisions are an audit trail. The default branch is the forge's, checked against `origin/HEAD`; a PR based elsewhere, or touching the archived journals, is refused. The PR controls the ops workspace, so inside the stage an op closes only by its live check, and an attestation or Test Plan outcome only when added on the ops branch, never one the PR already carries. A PR whose own diff changes the ops profile is refused before anything comes up (it merges in its own PR first), and so is a cut whose profile is not the default branch's (rebase an open PR onto it). So stopping is always safe: re-run the same command. Pre-merge evidence never lands on the PR head, so the reviewed head and its checks stay valid. Stage 2 is done only when the forge reads the PR merged, which the queue brings about (or you, by hand, in a repo with no queue); fr never records it. A push to the PR after the release changes its diff, and the driver then removes the label: run the command again.

Under the quiet and stealth placements the run lives on the artifact branch (`fr`, or a stealth tracking repo: pass `--stealth <repo>@<branch>`). The stage records an artifact pin first, so evidence already on that branch counts for nothing (a run whose stage 1 predates the pin: `--artifact-pin <sha>`, the sha the refusal names); the pin does not stop a writer of that branch who forges a ledger entry. Evidence is committed on the artifact branch (only the run's journals and the feature's fragments, on a clean start), never on the ops branch, which stage 3 resets; stage 8 records the merge and opens no housekeeping PR; refresh and trust read the plan on the artifact branch.

## Reading an OPEN reason

An op is OPEN when its `check:` exited non-zero; the reason is the check's last line
(masked; a body-like line shows only `exit N`). Decide what the reason says before
confirming anything:

- **The op simply is not done yet** (a key absent, a secret unset): confirm the apply.
- **The check proves nothing** (`fr ops status --explain` shows the op's `vacuous_if:`):
  stop and fix the check in the plan; the trust prompt then shows the change.
- **CANNOT-VERIFY** (exit 127, a credential reference that could not be read, a timeout):
  the environment is wrong, not the op. Fix the profile or the identity, never attest.
- **ESCALATE**: the condition the op guards against is already happening. Tell the
  operator before anything else.

## Attest, or write a check?

Attest an UNVERIFIABLE op at a terminal, from the ops workspace: `fr isolation exec
--branch chore/ops-<slug> -- fr ops attest <op> --note "<what you did and saw>" --plan
<plan>` (a runbook op needs `--plan` too). Attest only when no probe could tell; if any
command could read the result, write that `check:`. An op with a `check:` cannot be attested.
An op whose `check:` is `proof` closes only by a recorded proof: run it by hand, then
`fr isolation exec --branch chore/ops-<slug> -- fr ops prove <op> --note "<what you ran and saw>"
--plan <plan>` at a terminal.

When only a person can close an op, the stage runs the ops that do not need it, then stops
and prints the exact `attest` or `prove` command for each: do the step, run that command, re-run
the stage. If it still does not count an op that reads DONE (attested) or DONE (proof), the
record came with the PR or predates a refresh: run the same command again and confirm.

## Confirming the release

The release asks its own question even under `--yes`. Before answering yes, read it:
the PR number and head must be the ones you reviewed, and the pre-merge state must list
every pre-merge op as closed. If the head moved since stage 1, the stage refuses and
names the way back (take the ops workspace down and re-run, which re-cuts it from the
new head and re-checks trust). On a forge fr cannot label through, the stage stops
naming the label; add it by hand, then re-run.

## Devops steps and the tester hand-off

Stage 5 runs the probe of each step that points at an op (`(op: <id>)`). A passing check records
`ran` with the check's evidence lines and asks nothing. A probe that fails (OPEN, UNVERIFIABLE,
CANNOT-VERIFY, ESCALATE) shows its reason and asks `retry`, `na <reason>` or `owed <why>`; `ran` is
refused. A step with no pointer, an N/A op or one closed without a check is walked by you, then
answered `ran <evidence>`, `na <reason>` or `owed <why>` (`ran: x` works too; an answer that does
not match is asked again). End a probe with a plain summary line (the fr ops guide's evidence
bound). An `owed` answer is recorded but does not close the step, so stage 6 stops and prints the
`fr closeout outcome` command that records it once you have walked it (a later `ran`/`na` supersedes
the owed one); then re-run the stage. Steps the Tester gate owns keep `gate:tester` on the PR; they
are not this stage's to walk. Its unwalked rows, and a spec that declares `gate: tester`, keep it
too. When the Tester gate owns nothing, stage 7 passes `gate:tester` itself with a generated note:
never pass it by hand with a note you made up.

A step names the rows it proves with `(rows: <id>, …)` after its op pointer; recording it
`ran` walks them. Inside the stage a walk or status the PR head carries never discharges a row:
it is walked only when each harness it owes has a latest passing walk the head does not carry.
Stage 5 asks about every ops-post row still not walked (`ran <evidence>` or `owed <why>`); stage 6
stops before `fr gate pass` while anything is owed, printing one `fr acceptance set-status --walk`
per owed harness. Run by hand, `fr gate pass` judges the checkout as it is
(fr ops guide, rows a gate owns).

## What the stage never does

- It never runs a probe of an untrusted op set, and trust is granted only on the host.
- It never pushes to the PR head, releases a head it did not verify, or calls a merge.
- It never skips a failed stage: the first failure stops the run, naming the stage.
