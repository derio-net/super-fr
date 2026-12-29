---
fr_schema: 4
---
# An acceptance row that a person must walk before the merge always has an op

## Background

super-fr#2307. A run can deliver a PR while the work a person must do before the merge exists only
as text. super-fr#1848 closed this for work after the merge. The earlier half is open.

What the code does today:

- `ops_gap` (`packages/fr/src/fr/ops/gap.py`) returns nothing unless the run's gates include
  `ops-post`. It reads Test Plan steps, never acceptance rows.
- A row whose effective strategy is operator-driven and pre-merge (`client-live`, `prerelease`)
  adds no gate, because both manifests declare none. Its only trace is the text that
  `pre_merge_owed_lines` (`packages/fr/src/fr/record/pr_body.py`) puts in the PR body: a command
  line built by `prerelease_route` or `walk_command`, and a checkbox.
- `Op` (`packages/fr/src/fr/ops/model.py`) has no link to a row. An op can be DONE while its row is
  `walk-owed`, and the reverse.
- `sync_exit_labels` (`packages/fr/src/fr/verification/labels.py`) updates the gate label and the
  obligations marker. It runs inside `brainstorm`, spec-review and `deliver`, and in
  `fr verification set` only when that command changed the spec. After `deliver` nothing runs it for
  a changed `ops.yaml`.
- A schema-2 pass is bound to the digest of the ops' text (`run_owed`, `run_binding`). So each
  corrected op needs the marker written again, or stage 2 refuses the pass.
- A recorded proof has no link to the PR head or to the op's text. It stays valid when either moves.

The regression case is PR #2296 (run `2026-12-batch-cloud-worker-adoption`). Its row
`cloud-grant-live-walk` uses `prerelease`. The run passed spec review, self-review, `deliver` and
three lens reviews with no `ops.yaml`, and two of the steps in its text were wrong. This change reads
that case and copies its shape into a fixture. It never touches the PR, its labels or its hold.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | An op may name the acceptance rows it proves: `rows: [<row-id>, …]`. Only an op of `phase: pre-merge` takes it. The same key works in a plan's `ops.yaml` and in a debug run's `followup.ops`. |
| R2 | A row of the run is covered when a pre-merge op names it. The rows this asks about are those whose effective strategy is pre-merge and operator-driven and that are not walked yet. |
| R3 | `fr plan self-review` reports an error, and `deliver` refuses, while such a row is neither covered nor left out with a reason. The message names each row, its strategy and `ops.yaml`, and names the command that writes the op. |
| R4 | Spec review warns about the same rows before a plan exists, as rows that will need ops. |
| R5 | A row may be left without an op by a written reason: `rows_without_op: {<row-id>: <reason>}` in `ops.yaml`, or in a debug followup beside its ops or tester steps. The agent may write it. The existing whole-file `none: <reason>`, in `ops.yaml` or in a followup, leaves out every such row; the two keys together are refused. Leaving a row out means that nobody walks it before this merge: the row keeps its status, and the PR body says it was not walked and why. |
| R6 | Self-review and `deliver` also refuse a `rows:` or `rows_without_op:` id that is not a pre-merge, operator-driven row of the run (walked or not), a row that is both covered and left out, and a blank reason. |
| R7 | A debug run is held to R2, R3, R5, R6 and R12 for the rows its own feature adds or amends. It is refused when `debug` resolves, and again at `deliver`. |
| R8 | Under `artifacts.acceptance: off` or `artifacts.gates: off` nothing in R3, R4, R6 or R7 is checked. |
| R9 | `fr ops stub` proposes, for each uncovered row of a plan, one op `walk-<row-id>`: `phase: pre-merge`, `rows: [<row-id>]`, the walk's commands in `commands:` and the stub sentinel `check: TODO`, which self-review refuses until the author has read the commands and written `check: proof` or a real check. `fr ops stub --run <id>` lists the same rows in its checklist and writes nothing. |
| R10 | When an op that names rows closes, fr records a passing walk on each named row in the same commit as the op's evidence. This holds for `fr ops apply`, `attest` and `prove`, and for a check that passes. When several ops name a row, the walk is written once all of them are closed, and it names the evidence entry of each. When a walked row's op is later recorded `failed` or `open`, fr records a failing walk and sets the row to `walk-owed` in that commit. |
| R11 | The walk names its source: `operator` and `human` for a proof or an attestation, `fr-ops-probe` and `op:<id>` for a check. Its strategy is the row's effective strategy, and its evidence names the op and the journal entry. `attest` and `prove` take `--harness` and `--model` for a row that names its harnesses. |
| R12 | A row that names harnesses cannot be walked by a check, so self-review refuses an op that names such a row and closes by a check. |
| R13 | An op that its check closed before it named a row gets the missing walk the next time `fr ops apply` looks at it, and its `apply` is not run again. A proof or attestation from before the op named the row does not count (R15) and is recorded again. |
| R14 | The `ops-pre` unit passes only when, for every row its ops name, each naming op is closed by evidence that counts, and the row has a passing walk (one per harness it names) that neither the PR head nor the artifact pin carried. It works this out from the ops each time and never from the row's status. `fr run dod` lists those rows in its `ops-pre` group. For a delivered run with an uncovered row the unit prints a warning and goes on. |
| R15 | A proof or an attestation of an op that names rows records the PR head it was made on and a digest of the op's definition. It counts only while the definition is the same and the product code of the PR has not changed since that head: the code tree is the same, or the head follows it by a clean succession. So a merge of the default branch that leaves the diff the same keeps it, and so does a commit that only changes fr's own artifacts. A record of such an op without a head or a digest does not count. |
| R16 | When a record does not count, the `ops-pre` unit says which of the two moved and prints the full command that records it again. Ops that name no row keep today's rule. |
| R17 | `fr ops publish --run <id>` publishes a delivered run's ops again on its open PR: it reads the ops, brings the `verification:*` and `gate:*` labels to the run's exit and replaces the run's obligations marker. It needs no new delivery and no new PR head. |
| R18 | `fr ops publish` refuses, and writes nothing: a run whose `deliver` is not done; a PR that is not open; ops that cannot be read, or that self-review would refuse (R3, R6, R12 and the existing op checks); ops that are not committed and pushed where the gate reads them; an exit that cannot be read; a repo with `forge.labels` off or a forge that cannot label a PR; a stealth run. |
| R19 | `fr ops publish` removes `gate:ops-pre-passed` when that pass no longer covers what the run owes: the obligations changed, or a pre-merge op or its row is open. It never adds a pass label and never removes a hold that the run still owes. |
| R20 | A debug run's changed declaration is reviewed again. `fr ops publish` refuses it and names `fr run reshape <id> --reopen-debug`. With an unchanged declaration it works as for a plan. |
| R21 | When a pre-merge op was added, removed or changed after the `ops-pre` unit had closed its first stage, the next run of that unit says so, asks, opens the changed ops again and goes back to that stage, as the unit after the merge does today. |
| R22 | The refusal of a pass whose published obligations differ names `fr ops publish` for a planned run and the review route for a debug run. When the ops workspace is older than the PR head, it names the command that cuts the workspace again. |
| R23 | In the PR body, a covered row names `fr ops gate --run <id> --gate ops-pre` and its ops, a row left out shows its reason (R5), and the hand-assembled install line and the checkbox are gone. |
| R24 | `brainstorm`, spec-review and `deliver` refuse a spec section whose heading names a person's work before the merge and that holds a command, as they do for work after it. A command that is an `fr ops` or `fr tester` call does not count. `deliver` refuses the same in the hand-written part of the live PR body. |
| R25 | `fr plan self-review` warns when the `scenario:` of a pre-merge row is a script that only prints. |
| R26 | `docs/ops.md` describes the link, the reason, late ops and the loop: change the op, commit, publish, trust, run again, each step recorded. |
| R27 | fr-brainstorming, fr-plan, fr-goal, fr-debugging and fr-devops-gate say that an agent asked how to do a manual step answers with the op and its `fr ops` command, corrects the op when it is wrong, and never hands over loose commands. |

### Not in this change

- Epic intake and its operator verification, which super-fr#2322 owns.
- The CI evidence contract of `deliver` (`ci_evidence.py`), which super-fr#2337 owns.
- A check that reads something which changes by itself (the latest release) and so reopens an op.
  The op's author writes a check for what the op did. `docs/ops.md` says so.
- PR #2296 and its ops. Its plan keeps working: `fr ops gate` warns about an uncovered row and does
  not refuse it (see Compatibility).

## Design

### One module decides coverage

`packages/fr/src/fr/ops/coverage.py` is pure over data and holds the only definition:

- `owed_rows(rows, verification)`: the rows of R2, each with its strategy. A strategy that does not
  resolve is left to `row_verification_issues`, which reports it today.
- `coverage(rows, ops, left_out, none)`: which rows are covered (by which ops), left out (with the
  reason) or missing, and the R6 and R12 problems. R6 is judged over every pre-merge,
  operator-driven row of the run; only the walked ones never count as missing.
- `coverage_message(...)`: the refusal text.

One loader beside it, `run_coverage(repo_root, state)`, binds the inputs for a run: the spec's rows
and the plan's ops for a planned run, the feature's own rows and the declaration for a debug run.
`fr plan self-review` binds them from the plan and its spec, as `_ops_gap_issues` does.
Self-review, the `debug` resolve, `deliver`, the PR body, the stub, `fr ops publish` and the
`ops-pre` unit all call it, and none decides coverage again.

A debug run emits no spec, so its rows come from its feature: the rows its acceptance fragment
holds and those it amends. Under `repo` that is what the branch adds or amends since its merge
base. With no `## Verification` section only a row's own `verify:` counts, which is today's rule.

`deliver` calls one new gate function in `packages/fr/src/fr/run/deliver.py`, next to
`deliver_prose_gate`. It is a separate function so that super-fr#2337's edits do not meet it. An
input that cannot be read refuses, with the read error: unknown is never "covered".

### Closing an op records the walk

`fr closeout outcome --ran` already turns a step's `(rows: …)` into walks (`_row_walks` in
`closeout_cmd.py`). The part both callers need moves to `ops/row_walks.py`: build the walk and its
acceptance item for a given row, strategy, walker and target fragment. The callers bring the rest.
`closeout` keeps its reading of the spec, the PR head and the pin. The ops commands take the rows
from `run_coverage`, and the target is the fragment that holds the row when this branch added it,
else the fragment of the branch's own feature, as an amendment. The status written is bookkeeping:
`walked` when no named harness is left over all the row's walks. The gate never trusts it (R14).

Order of the writes:

1. Before an op runs or a note is recorded, fr resolves the named rows and their fragment. An
   unknown row, an unreadable fragment, or a fragment with uncommitted changes refuses here, with
   nothing run.
2. After it, the op entry and the walks are written, then committed together by `Recording`.
3. A commit that fails leaves both files on disk and is said, as today. The result of an op that
   ran is never taken back, except under stealth, where a refused push takes back both.

A failing walk is written only over a passing one that an op wrote (R10), so a row nobody walked
does not collect failures.

### What a proof is bound to

The `op` journal entry gains four keys: `head`, `text`, `harness` and `model`. They are written for
an op that names rows, and only such an op needs them.

- `head` is the merge base of the ops workspace's HEAD and the feature's branch: the PR commit the
  workspace was cut from, below fr's evidence commits. When it cannot be told, the record is refused.
- `text` is the per-op digest that `fr.ops.trust` computes, over the op's definition with its unset
  keys left out.

One predicate in `evidence.py` says whether a record's `text` still counts for an op.
`recorded_close` and `engine.status` both call it, so `fr ops status`, the live rows the gate reads,
`fr gate pass` and `fr run dod` agree. Only the gate knows the PR head, so it adds the entries whose
`head` fails R15 to the set it already excludes (`_excluded`). It compares code trees first
(`fr.run.code_tree`), then asks `GateHost.clean_succession`.

An op that closes by a check is looked at again on each run, so it is bound to nothing.

Reopening a changed op has two layers. The host-side refresh (`refresh.py`), which runs before the
stages after the merge today, also runs in the `ops-pre` unit (R21) and covers every op. The digest
in the record holds on any other host, for the ops that name rows.

### Publishing late ops

`fr ops publish` runs on the host, from the feature's workspace. It calls `sync_exit_labels` with
the run's recorded PR, so labels and marker keep their one writer. It adds the checks of R18
before, and the withdrawal of a stale pass (R19) after. Every outcome that `sync_exit_labels`
returns instead of raising (an unreadable exit, labels off, a forge that cannot label) is a refusal
here. It reads the published obligations before and after, and prints the labels it changed and the
old and new digest. A second run with nothing changed writes nothing.

```mermaid
sequenceDiagram
  participant A as agent
  participant F as fr branch
  participant P as open PR
  participant O as operator
  A->>F: change ops.yaml, commit, fr push
  A->>P: fr ops publish --run <id>
  Note over P: gate:ops-pre held, marker names the new digest
  O->>P: fr ops gate --run <id> --yes --gate ops-pre
  Note over O: trust again, run the open ops, prove
  O->>F: op evidence and the row's walk, one commit
  O->>P: gate:ops-pre-passed, bound to head and digest
```

The diagram shows the quiet placement. Under `repo` the evidence goes to the ops branch, and
`ops.yaml` is a file of the PR, so changing it moves the PR head. The run is not delivered again,
but the ops workspace is cut again from the new head, which stage 1 asks for today. The proofs
stay valid, because the product code did not change (R15). `gate:ops-pre-passed` is bound to the
head, so the pass is given again.

### Text that carries a person's work

`packages/fr/src/fr/ops/prose.py` gains a second word list for headings such as `before merging`,
`pre-merge`, `operator walk` and `manual steps`. The section reader is the one that exists. For
these words a section counts only when it holds a command, in the spec and in the PR body alike,
because a plain "before merging, read this" is normal text.

`packages/fr/src/fr/ops/lint.py` gains a reader for a whole script, beside `print_only`: shell
options, `exit`, functions that only print and the terminal questions around them do not count as
acting. Anything it cannot read counts as acting, so the warning errs toward silence.

### Compatibility

- The checks apply to a run that has not delivered yet, also one that started before this release.
  The fix is one op or one reason, and the message says it.
- A run that has delivered is not asked again. `fr ops gate` prints a warning for an uncovered row.
- An op that names no row behaves as before in every command. An unset `rows` is left out wherever
  fr digests an op (the published obligations in `run_owed`, the trust grant), so no delivered run
  needs a new pass and no grant lapses. A test holds a digest published by an earlier version.

### Artifact versions

| Kind | From | To | Why |
|---|---|---|---|
| `ops` | 3 | 4 | `rows:` on an op, `rows_without_op:` on the file |
| `journal` | 7 | 8 | `head`, `text`, `harness` and `model` in an `op` entry's body |
| `followup` | 1 | 2 | the same two keys in the debug declaration |
| `record` | current | next | the debug step's record embeds the declaration |

Each hop only moves the stamp, and refuses a file that already carries the new key under the old
stamp, as `ops_env.py` does. A followup is pinned by a digest of its text, so its kind gets
`pinned_at: 1` and a stamp span, and each reader of that digest (`pinned`, `resolve_proof`, the run
source and its trust key) reads the text as pinned at version 1. A delivered debug run then keeps
its digest after the hop.

## Design shape

The ops engine:

```diff
  packages/fr/src/fr/ops/
+   coverage.py        # which rows need an op, which have one, the messages
+   row_walks.py       # the walk and acceptance item for a row an op or a step proves
+   publish.py         # checks, label and marker sync, withdrawal of a stale pass
    model.py           # Op.rows; OpsFile.rows_without_op
    evidence.py        # whether a record counts for an op; recorded_close
    engine.py          # live status asks the same predicate
    apply.py           # resolves the rows first; the missing walk of a closed op
    attest.py          # the walker's harness and model
    record_commit.py   # op entry and row walk in one commit
    holds.py           # the rows of the ops-pre group
    gate.py            # ops-pre: rows settled, records bound to the head
    refresh.py         # changed ops reopen in the ops-pre unit too
    trust.py           # the per-op digest leaves out unset rows
    prose.py           # headings that name work before the merge
    lint.py            # a script that only prints
    stub.py            # walk-<row-id> stubs
    debug_stub.py      # the same rows in the debug checklist
```

Its callers, the artifact kinds and the text:

```diff
  packages/fr/src/fr/
    run/followup.py          # rows_without_op; the pin reads the text as version 1
    run/deliver.py           # one coverage gate, for plan and debug runs
    plan_review/checks.py    # coverage errors, the scenario warning
    record/pr_body.py        # the owed section names the gate command; prose before the merge
    verification/lifecycle.py # the obligations digest leaves out unset rows
    journal/model.py         # op entry keys head, text, harness, model
    artifacts/registry.py    # ops 4, journal 8, followup 2, record 16
+   artifacts/ops_rows.py    # the four stamp hops
    commands/run_cmd.py      # spec-review warning, the debug refusal
    commands/ops_cmd.py      # fr ops publish; --harness and --model
    commands/closeout_cmd.py # calls ops/row_walks.py
  docs/ops.md                # the link, the reason, late ops, the loop
  plugins/super-fr/skills/   # fr-brainstorming, fr-plan, fr-goal, fr-debugging, fr-devops-gate
+ tests/scenarios/ops-premerge-coverage.sh
+ tests/scenarios/ops-premerge-publish.sh
```

```text
resolve deliver:
  coverage = run_coverage(root, run)        # unreadable -> refuse, naming the read
  missing or inconsistent rows -> refuse    # row, strategy, ops.yaml, fr ops stub
  … the gates that exist today, unchanged
```

## Verification

strategy: candidate
- ops-answer-with-the-op: none — skill text; a unit test pins the sentence in the five skills, and the docs-accuracy lens reads the pages

Two scenarios run the installed candidate on a fixture repo, with no forge account. CI runs both.

`ops-premerge-coverage.sh` builds a planned run shaped like #2296: a `prerelease` row, a scenario
that prints instructions, no `ops.yaml`. It checks the self-review error, the `deliver` refusal, the
stub, the reason, the wrong ids, the spec section, and a debug run with a `client-live` row.

`ops-premerge-publish.sh` continues from a covered and delivered run with the fake forge of
`ops-gate-split.sh`. It checks an op added after delivery (the gate label and the new marker), the
queue's hold, the pass, the walk written with the proof in one commit, a changed op that withdraws
the pass, a moved head that asks for the proof again, and a merge of the default branch that does
not. One part runs under the `repo` placement: an op changed by a commit on the PR, the workspace
cut again, and the earlier proof still valid. Unit tests hold the digests of a run delivered by an
earlier version and of a debug run pinned at followup version 1.

## Test Plan

Nothing to walk: both scenarios run before the merge against the candidate build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-premerge-ops-coverage--premerge-ops-coverage | `derio-net/super-fr` | `2026-12-batch-premerge-ops-coverage--premerge-ops-coverage` | — |
