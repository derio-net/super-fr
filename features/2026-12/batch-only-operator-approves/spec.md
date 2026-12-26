---
fr_schema: 4
---
# Only the operator can approve a merge

Every session works under a forge login with write access, and fr accepts an approval from any
login with write access. So a session can approve its own pull request, by adding the
`approved-fr` label or with `fr triage queue add --preapproved` (super-fr#1798). A post-merge gate
has the same weakness: a `gate:…-passed` label counts whenever a login with write access added it,
even when fr never passed that gate (super-fr#2006).

The operator decided on 2026-12-22 how to close this. Sessions will use a second login, and the
operator alone approves. fr first needs to know which logins may approve, which is this change.
Switching the logins comes after the release and is not part of it, nor is adding the list to this
repo's own configuration.

This stops a careless session. It does not stop an agent that writes to `main` directly with a
green commit, or one that controls the operator's browser. The docs say so.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `.fr/triage.yaml` takes `approvers:`, a list of at least one forge login. An empty list, or one that is not a list of names, makes the file invalid, and fr then merges nothing in that repo and says why. Logins are compared without case. The list only ever narrows who may approve, so fr obeys it even while the configuration branch is unprotected. |
| R2 | In a repo with the list, an `approved-fr` label counts only when the login that last added it is on the list and has write access. This holds for a batch's PR and for one the operator added to the queue. |
| R3 | In a repo with the list, fr checks R2 on every pass and not only when it first records the approval. A recorded approval whose label no listed login added, or whose label was added to a different diff, does not count: fr ends the record, keeps the label, and says why and what to do. When fr cannot read who added the label or what was labelled, the approval does not count on that pass and the record stays. |
| R4 | In a repo with the list, `--preapproved` works only while the PR carries a `preapproved-fr` label that a listed login last added. While it does, the driver approves each green head as today, and an `approved-fr` that fr's own login added counts. Once the label is gone or no longer counts, neither does that approval. `fr triage queue add --preapproved` still records the request and says that the label is needed. fr creates the label in the repo when it is missing and never adds it to a PR. |
| R5 | In a repo without the list, approvals and `--preapproved` work exactly as before. |
| R6 | The board, the queue list and `fr triage batch merge` never show or treat as approved a PR the driver would not count. Where a page did not read who added the label, it says so. |
| R7 | A post-merge pass label counts only when a login with write access added it and a `fr:gate-pass` comment for the same gate, by a login with write access, is on the PR. With `forge.comments: off` the label alone is enough, as before. When the comments or the setting cannot be read, whether the gate passed is unknown, never passed. |
| R8 | A pass label that does not count leaves its gate held, also when the `gate:…` label it replaced is gone. This holds for the release status, the release checker, the merge queue's waiting list, the driver's close-out, a batch that waits for another, and the acceptance matrix where a change to a gated row waits for that gate. `fr gate pass` on such a PR says how to pass it properly. |
| R9 | On Claude Code, OpenCode, Hermes and omp, a session that works on a run is refused a shell command that merges a PR, marks one ready, adds `approved-fr`, `preapproved-fr` or a gate's pass label, or removes the label of a post-merge gate, through `gh pr`, `gh issue` or `gh api`. A session works on a run while its fr pipeline is live or it holds an fr workspace; on Hermes, which records neither, while the command runs inside an fr workspace. The refusal says why, and that the operator or a session outside the run does this. Any other session may run these commands, so an orchestrator can merge when the operator asks. fr's own commands, reading a PR, removing `approved-fr` and turning a PR back into a draft stay allowed everywhere, and a command the operator types is never refused. |
| R10 | A test fails when a skill, agent, rule or brief that fr ships tells a session to merge a PR, mark one ready, or add one of R9's labels, unless the sentence forbids it or leaves it to the operator. The existing check for `approved-fr` stays. Every brief for a batch session says never to do any of these. |
| R11 | The docs say who may approve and how to set it up, what `--preapproved` needs, what a pass label needs, what the shell guard refuses and in which sessions, and what none of this stops. They say that an orchestrator with a login of its own can be put on the list, and that the list must wait until every host that drives the repo runs an fr that knows it, because an older fr ignores the key. |

## Design

### The list (R1)

`TriageConfig.approvers: list[str] | None`, None when the key is absent. It is not added to
`config.protection.GUARDED_TRIAGE_KEYS`: those keys are dropped on an unprotected branch because
leaving them out is the safe side, and here leaving it out is the weaker side. A file that does
not validate already makes `collect` skip the repo, and a skipped repo merges nothing.

### Who approved (R2, R3, R5)

`TrustReader` carries the repo's approvers. `label_trust` gains the one question every reader
asks, whether an approval label counts, answered from the PR's label events: the last adder must
be `Trusted` as today and, with a list, on it. `WaveDriver.trust`, the snapshot, `board_reads` and
`operator_entries` build the reader from `facts.config_for(repo)`; a reader for gate labels has no
list and is unchanged.

`approval.py` gets one function around `judge_approval` that the settle functions and the
snapshot both use, so a verdict cannot differ between them. With a list and the label on:

| Who last added `approved-fr` | What was labelled | Result |
|---|---|---|
| a listed login | the live diff | counts, as the recorded approval or a first one |
| a listed login | another diff, but a record says the live one is approved | the record is ended; not approved |
| another login, with a counting `preapproved-fr` | any | judged by the record, as today |
| another login | any | the record is ended; not approved |
| cannot be read | or cannot be told | not approved this pass; the record stays |

What was labelled comes from `labelled_head.first_head`, which already reads the forge's own push
record. `Refused` gains a field that tells "the diff changed" from "cannot be told". Ending a
record writes the event `_end` writes today, with no forge write. A push that changes the diff
after a good approval is still a void, with its comment.

The checks cost two forge reads per labelled PR per pass, cached for the pass.

### `--preapproved` (R4)

`labels.PREAPPROVED_FR` is new. `_preapprove` asks, with a list, whether the PR's `preapproved-fr`
counts, before anything is written, and reports once per head when it does not. `ensure_approval_label`
creates the label in a repo that has a list. The help text and docstring of `fr triage queue add`
stop saying that any credential holder can preapprove, and say when that is still so.

### Pages (R6)

`board_reads._approvals` judges recorded approvals as well as first ones in a repo with a list. A
snapshot built with no forge read shows such a PR as not counted, with the reason `NOT_READ`.

### Pass labels (R7, R8)

`ops_pre_pass.vouched_passes` adds the comment to its rule, using `parse_gate_pass` and the
write-access rule markers already have. An old gate name matches its new one, as everywhere.
`labels.without_unvouched_passes` puts the hold back in place of a pass it drops: today it only
drops the pass, so a PR whose hold label was swapped by hand reads as holding nothing. The driver
filters a landed batch's labels the same way before it judges the gate, for the PRs that carry a
pass label and are not closed out.

`scripts/release_forge.py` cannot import fr. It reports which passes have a trusted adder and
which have a trusted comment, and `fr release status --from-json` applies the one rule with the
repo's setting. A test holds the two readers to the same answers.

`fr.acceptance.ledger_fold` lets a change to a gated row stand once the merged PR carries the
gate's pass label. It asks the same rule, once per PR and only for a PR that carries one. A failed
read is what an unread label is there today.

`fr gate pass` refuses a pass label it did not set. The refusal now says: remove that label, put
the `gate:…` label back, and pass the gate again.

### The shell guard (R9)

The operator first decided that every harness shell refuses these commands. On 2026-12-26 he
narrowed it: an orchestrator must be able to merge when asked, and a session working on a run must
not merge or approve its own work. fr has no orchestrator station yet, so what it can tell apart
is whether a session works on a run. Writing the permission down belongs to that station's design
(super-fr#1730).

"Works on a run" is read from what fr already keeps per session: the pipeline sentinel, and the
session's binding to a workspace that still exists. A subagent counts as the session that started
it, as the isolation guard has it. The refusal names the workspace. When neither can be read, the
command is allowed: the guard is for a session fr knows is on a run.

A new hook `fr-approval-guard.sh` for Claude Code, its Hermes sibling, and
`fr-harness-core/src/approval.ts` for the OpenCode plugin and the omp extension. The bash hooks
share the matcher in a library file; a test runs the same list of commands through the shell and
the TypeScript matcher. It has a row in `harness/parity.yaml`.

It judges a `gh` that stands where a command starts: at the start of a line, after a separator, an
opening bracket or `--`, behind environment assignments and words such as `env`, `command` or
`xargs`, and as the first word of `sh -c '…'`. So a search for the text `gh pr merge`, or a commit
message that contains it, passes. Through `gh api` it refuses the merge route, the GraphQL
mutations that merge, queue or ready a PR or add labels, and a write to a `labels` route that names
one of the labels. It is a guard against habit, not a boundary: a script file or another program
can still call the forge.

Taking `gate:tester` or `gate:ops-post` off a merged PR opens the gate and leaves no pass to
check, so the guard refuses that too. Outside a run's session, a removal still opens the gate of a
run that published no obligations. The docs say so.

On omp the operator's own `!` commands are not judged by it, because the operator typed them.

### The tripwire and the briefs (R10)

`test_tripwire_approval_label_prose.py` learns the merge, ready and pass-label patterns, keeps its
exemption for a sentence that forbids it or whose subject is the operator, and scans every brief
renderer, the close-out and hand-back briefs included. `NO_APPROVAL_LINE` names all of it.

### Already fixed on main

A push that changes the diff after an approval already voids it (`judge_approval`, pinned by
patch-id). The history of the `fr` branch is protected by a ruleset the operator applied on
2026-12-22. Neither needs code.

## Design shape

```diff
  packages/fr/src/fr/
    labels.py                       # PREAPPROVED_FR; an uncounted pass becomes its hold again
    triage/model.py                 # TriageConfig.approvers
    triage/label_trust.py           # whether an approval label counts, with the list
    triage/labelled_head.py         # Refused says whether the diff changed
    triage/approval.py              # one verdict for settle and snapshot, checked every pass
    triage/operator_entries.py      # preapproval asks for preapproved-fr
    triage/board_reads.py, views.py # pages count what the driver counts
    triage/ops_pre_pass.py          # a pass label also needs fr's comment
    triage/wave_driver_*.py         # reader with the list; close-out reads counted passes
    release_status.py               # applies the pass rule to the checker's facts
    acceptance/ledger_fold.py       # a gated row needs a pass that counts
    commands/gate_cmd.py            # says how to pass a hand-labelled gate
    harness/parity.yaml             # row fr-approval-guard
  scripts/release_forge.py          # reports adder and comment of each pass label
+ plugins/super-fr/hooks/fr-approval-guard.sh
+ plugins/super-fr/hooks/hermes/fr-approval-guard.sh
+ plugins/super-fr/hooks/lib/fr-approval-command.sh
+ packages/fr-harness-core/src/approval.ts
  packages/fr-opencode-plugin/src/index.ts, packages/fr-omp-extension/src/index.ts
```

## Verification

strategy: candidate

- approval-prose-check: none — it is a test over fr's own text, and CI runs it
- approver-docs: none — the docs-accuracy lens and `fr docs check` judge the pages

## Test Plan

Nothing to walk: the scenarios run the built fr against a fake forge with two logins, and the operator sees the real thing when he switches the logins, which is not part of this change.
