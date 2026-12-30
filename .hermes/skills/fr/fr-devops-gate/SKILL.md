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
First, if `fr settings show --json` reports `artifacts.gates` as `off`, no gate is computed,
labelled or held: there is no DevOps stage, so stop (`forge.labels`/`comments`: the explainer).

A run whose plan carries ops does not end at `deliver`. Its DevOps stage applies the
pre-merge ops, passes `gate:ops-pre` so the merge queue lands the PR, applies the
post-merge ops, records the ops-post Test Plan steps, passes `gate:ops-post`, hands the
tester steps to the Tester gate and archives. One command drives it; this skill holds only
the judgement it cannot. `ops-pre` holds the merge while a pre-merge op is open, `ops-post`
the close-out while a post-merge op is (spec `2026-12-09-gates-and-queue` R29a). The old
`devops` reads as `ops-post`, holding an open PR before its merge too; `fr migrate
artifacts` rewrites it (R29b, R57).

## The command

```bash
fr ops gate --run <run-id>          # preview the 8 stages; changes nothing
fr ops gate --run <run-id> --yes    # act; resumes at the first unrecorded stage
```

It runs on the harness host at a terminal, from a checkout holding the run (the feature
workspace, or the base clone once merged), and refuses a non-interactive context: the operator
types it, or watches you. It needs an `ops: true` profile, written on a branch cut from the
default branch (`fr init scaffold --ops --profile <name> --purpose "<one line>"`; under quiet it prints the files to commit), own PR.

**Two units.** `--gate ops-pre` runs stages 1 and 2 and does not wait for the merge (a plan
with no pre-merge op passes nothing, exit 0). `--gate ops-post[@<env>]` runs stage 1 (cut
from the default branch), stage 3 and the instance's stages 4-6, on any host. It takes the
merged head from the forge and refuses an unmerged PR, a PR with a pre-merge op (or
`gate:ops-pre`) and no pass, and a merged head neither the pass's marker nor this host's
stage 1 verified (bar a clean succession); labels never waive a check. Post-merge ops run in
landing order: the unit stops, naming the PR, while an earlier landed PR holds an `ops-post`
instance ordered before its own; `--before <n> --why "<reason>"` goes ahead of PR `<n>`,
recorded in the feature's `after-merge/gate-passes.yaml`. An ops profile with `gates:` serves
only those gates. With no `--gate`, every due stage runs.

| Stage | What it does |
|---|---|
| 1 | Refuses an ops gap (an ops-post-gated run with command steps and no op, no `none:`), reading the PR head, or the default branch's tip once merged; then brings up the ops workspace `chore/ops-<slug>` from the PR head (from the default branch once the PR merged; a branch left from an earlier cut is first brought to an open PR's moved head, by a merge when the PR only gained commits, by a replay of the branch's own commits when it was rewritten, else the stage stops and prints the commands to run by hand) on the ops profile, asks you to trust the op set when it changed (`fr ops trust`, on the host), then runs pre-merge status and applies each open op after its own confirmation |
| 2 | Passes `gate:ops-pre`: posts the marker comment `<!-- fr:gate-pass ops-pre head=<sha> patch-id=<id> -->` (a schema-2 run's adds `run=<run> obligations=<digest>`, the run and the digest of the reviewed obligations its delivery published), then adds the label `gate:ops-pre-passed` (an older `fr-queue:release` with its marker is read as the same pass), only with no open pre-merge op, a walk that counts for every row those ops name, green required checks, the head stage 1 verified, and a confirmation naming the PR, its head and the pre-merge state. It merges nothing: the wave merge queue lands the PR like any other entry (a repo with no `queue:` in `.fr/triage.yaml` has none: the pass is written all the same, and the operator merges the PR by hand), and the run stops until the forge reads it merged; the driver then names `fr ops gate --run <id>` under Needs you, which resumes at stage 3. The label and the marker count only from an account with write, maintain or admin permission (never a `[bot]` account); when they do not, the operator removes the label and adds it again from an account with such a permission. A label already on the PR from such an account is never "already released": the stage asks, removes it and adds it again itself |
| 3 | `fr isolation verify-merge`, rebases the ops branch onto the default branch (its one rewrite after the merge, made before its first push; stage 3 refuses once a push is recorded, unless the recorded push is the branch's head and already holds the merged PR head, which stage 3 then finishes without a rebase; every later update merges), runs every `ready:` |
| 4 | Post-merge status and apply of the instance's ops. It says nothing to the merge queue: post-merge ops hold no later landing (no barrier) |
| 5 | Probes each `(op: <id>)` step of the instance, asks for the others' outcome and records it; then asks about each unwalked row of the instance |
| 6 | Stops while the ops-post instance owes anything (PR-head evidence excluded); else `fr gate pass --gate <instance> --run <id>`, which binds a schema-2 run's pass to the run, landing and reviewed obligations |
| 7 | Per tester instance: keeps `gate:<instance>` and lists the steps and rows the Tester gate owns there, naming `fr tester gate --run <id>`, or passes it with `--run`. Stages 4-6 run per ops-post instance, 7 per tester instance (a spec's `environments:`; none: the unscoped two); a held tester instance before the next ops-post one stops the command with exit 0, a hand-off: re-run once it passed |
| 8 | `fr archive --branch <feature>` (or says `archive held`), then opens the ops branch as the housekeeping PR; only pushes the ops branch while a tester instance is still held, since the walker that passes the last instance archives |

Each stage's completion is recorded in your own state outside every checkout (`~/.local/state/fr/ops-gate/` by default); before the merge the ops branch is only committed locally (it still holds the unmerged PR), and from stage 3 on a stage counts only once its record is pushed. The `gate-stage-<n>` journal decisions are an audit trail. The default branch is the forge's, checked against `origin/HEAD`; a PR based elsewhere, or touching the archived journals, is refused. The PR controls the ops workspace, so inside the stage an op closes only by its live check or by an attestation or proof that counts. No attestation, proof or Test Plan outcome that the PR head carries counts; under `repo` an op record, or the walk of a row a pre-merge op names, counts only when `fr ops` made it on the ops branch in this clone, so one from another machine or an older release is asked for again. A PR whose own diff changes the ops profile is refused before anything comes up (it merges in its own PR first), and so is a cut whose profile is not the default branch's (rebase an open PR onto it). So stopping is always safe: re-run the same command. Pre-merge evidence never lands on the PR head, so the reviewed head and its checks stay valid. Stage 2 is done only when the forge reads the PR merged, which the queue brings about (or the operator, by hand, in a repo with no queue); fr never records it. A push to the PR after the release changes its diff, and the driver then removes the label: run the command again.

Under the quiet and stealth placements the run lives on the artifact branch (`fr`, or a stealth tracking repo: pass `--stealth <repo>@<branch>`). The stage records an artifact pin first, so evidence already on that branch counts for nothing (a run whose stage 1 predates the pin: `--artifact-pin <sha>`, the sha the refusal names); the pin does not stop a writer of that branch who forges a ledger entry. Evidence is committed on the artifact branch (only the run's journals and the feature's fragments, on a clean start), never on the ops branch, which stage 3 resets; stage 8 records the merge and opens no housekeeping PR; refresh and trust read the plan on the artifact branch.

## Reading an OPEN reason

An op is OPEN when its `check:` exited non-zero; the reason is the check's last line (masked;
a body-like line shows only `exit N`). Read it before confirming anything:

- **The op simply is not done yet** (a key absent, a secret unset): confirm the apply.
- **The check proves nothing** (`fr ops status --explain` shows the op's `vacuous_if:`):
  stop and fix the check in the plan; the trust prompt then shows the change.
- **CANNOT-VERIFY** (exit 127, a credential reference that could not be read, a timeout):
  the environment is wrong, not the op. Fix the profile or the identity, never attest.
- **ESCALATE**: what the op guards against is already happening. Tell the operator first.

## Attest, or write a check?

Attest an UNVERIFIABLE op only when no probe could tell (if a command could read the result, write that `check:`; an op with a `check:` cannot be attested), at a terminal: `fr isolation
exec --branch chore/ops-<slug> -- fr ops attest <op> --note "<what you did and saw>" --plan <plan>` (a runbook op too; add `--run <id>` for an op that names rows). A `check: proof` op closes only by a recorded proof: run it by
hand, then the same with `fr ops prove <op> --note "<what you ran and saw>"`.

When only a person can close an op, the stage runs the ops that do not need it, then stops
and prints the exact `attest` or `prove` command for each: do the step, run it, re-run the
stage. If it still does not count an op that reads DONE (attested) or DONE (proof), the
record came with the PR, was not made by `fr ops` in this clone (`repo`) or predates a refresh: run the same command again and confirm.

**Asked how to do a manual step?** Answer with its op and the `fr ops` command that runs or records it (the `attest` or `prove` the stage prints, or `fr ops apply`). Closing an op that names rows walks each row in the same commit, once every op naming it is closed; a proof or attestation of such an op counts only for the build and the op text it was made on. When the op is wrong, correct the op in `ops.yaml`, commit and push it, and `fr ops publish --run <id>` puts it on the PR (it takes off a pass that no longer covers the run); under quiet the next `--gate ops-pre` opens it and asks for trust again; under `repo` the change moved the PR head, so first cut the ops workspace again with the command the stage prints; under stealth `publish` refuses and nothing is published. Never hand over loose commands.

## Confirming the ops-pre pass

Stage 2 asks its own question even under `--yes`: the PR number and head must be the ones
you reviewed, and every pre-merge op must read closed. If the head moved since stage 1, it
refuses and names the way back (take the ops workspace down and re-run, which re-cuts it
from the new head and re-checks trust). On a forge fr cannot label through, it stops naming
the label: the operator adds it by hand, then you re-run.

## Ops-post steps and the tester hand-off

Stage 5 runs the probe of each step that points at an op (`(op: <id>)`). A passing check
records `ran` with its evidence lines and asks nothing. A failing probe (OPEN, UNVERIFIABLE,
CANNOT-VERIFY, ESCALATE) shows its reason and asks `retry`, `na <reason>` or `owed <why>`,
never `ran`. A step with no pointer, an N/A op or one closed without a check you walk, then
answer `ran <evidence>` (or `ran: x`), `na <reason>` or `owed <why>`; another answer is asked
again. End a probe with a plain summary line (the fr ops guide's evidence bound). `owed` does
not close the step: stage 6 stops and prints the `fr closeout outcome` command that records it
once walked (a later `ran`/`na` supersedes it); then re-run. Steps the Tester gate owns, its
unwalked rows and a spec's `gate: tester` keep `gate:tester` on the PR, not this stage's to
walk; when it owns nothing, stage 7 passes it with a generated note. Never pass it by hand.

A step names the rows it proves with `(rows: <id>, …)` after its op pointer; recording it
`ran` walks them. A walk or status the PR head, or an earlier head the stage knew, carries never discharges a row here: each harness
it owes needs a latest passing walk none of them carries. Stage 5 asks about every unwalked
ops-post row (`ran <evidence>` or `owed <why>`); stage 6 stops before `fr gate pass` while one is
owed, printing one `fr acceptance set-status --walk` per harness. Run by hand, `fr gate pass`
judges the checkout as it is (fr ops guide, rows a gate owns).

## What the stage never does

- It never runs a probe of an untrusted op set, and trust is granted only on the host.
- It never pushes to the PR head, releases a head it did not verify, or calls a merge.
- It never skips a failed stage: the first failure stops the run, naming the stage.
