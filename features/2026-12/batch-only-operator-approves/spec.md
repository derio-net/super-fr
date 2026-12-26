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
| R1 | `.fr/triage.yaml` takes `approvers:`, a list of at least one forge login. An empty list, or one that is not a list of names, makes the file invalid, and fr then merges nothing in that repo and says why. Logins are compared without case. fr obeys the list also while the configuration branch is unprotected, because ignoring it would let every login with write access approve. |
| R2 | In a repo with the list, an `approved-fr` label counts only when the login that last added it is on the list and has write access. This holds for a batch's PR and for one the operator added to the queue. R4 is the one exception. |
| R3 | In a repo with the list, fr checks R2 on every pass and not only when it first records the approval. A recorded approval whose label no listed login added, or whose label was added to a different diff, does not count: fr ends the record, keeps the label, and says why and what to do. When fr cannot read who added the label or what was labelled, the approval does not count on that pass and the record stays. |
| R4 | In a repo with the list, `--preapproved` works only while the PR carries a `preapproved-fr` label that a listed login last added. While it does, the driver approves each green head as today: it makes its own checks, records the approval and sees that `approved-fr` is on. Such a recorded approval counts whoever added `approved-fr`, and only while the `preapproved-fr` label counts. `fr triage queue add --preapproved` still records the request and says that the label is needed. fr creates the label in the repo when it is missing and never adds it to a PR. |
| R5 | In a repo without the list, approvals and `--preapproved` work exactly as before. |
| R6 | The board, the queue list and `fr triage batch merge` never show or treat as approved a PR the driver would not count. Where a page did not read who added the label, it says so. |
| R7 | A post-merge pass label counts only when a login with write access added it and a `fr:gate-pass` comment for the same gate, by a login with write access, is on the PR. With `forge.comments: off` the label alone is enough, as before. When the comments or the setting cannot be read, whether the gate passed is unknown, never passed. |
| R8 | A pass label that does not count leaves its gate held, also when the `gate:…` label it replaced is gone. This holds for every reader of the gates: the release status, the release checker, the train's release, the merge queue's waiting list, the driver's close-out, a batch that waits for another, the board, the tester and DevOps walkers, and the acceptance matrix where a change to a gated row waits for that gate. `fr gate pass` treats such a gate as held: it makes its usual checks and passes it properly. |
| R9 | On Claude Code, OpenCode, Hermes and omp, a session that works on a run is refused a shell command that merges a PR, marks one ready, adds `approved-fr`, `preapproved-fr` or a gate's pass label, or removes a gate's label, through `gh`. A session works on a run while its fr pipeline is live or it holds an fr workspace; on Hermes, which records neither, while the command runs inside an fr workspace. The refusal says why, and that the operator or a session outside the run does this. Any other session may run these commands, so an orchestrator can merge when the operator asks. Hermes' isolation guard already refuses these commands in the base clone, so there an orchestrator runs them from outside a checkout. fr's own commands, reading a PR, removing `approved-fr` and turning a PR back into a draft stay allowed everywhere, and a command the operator types is never refused. |
| R10 | A test fails when a skill, agent, rule or brief that fr ships, or a message fr prints, tells a session to merge a PR, mark one ready, or add one of R9's labels with a forge command or by hand, unless the sentence forbids it or leaves it to the operator. Telling a session to run fr's own command for a step is fine. The existing check for `approved-fr` stays. Every brief for a batch session says never to do any of these. |
| R11 | The docs say who may approve and how to set it up, what `--preapproved` needs, what a pass label needs, what the shell guard refuses and in which sessions, and what none of this stops. They say that the list is only as safe as the review rule on the branch that holds it, that an orchestrator with a login of its own can be put on the list, and that the list must wait until every host that drives the repo runs an fr that knows it, because an older fr ignores the key. |

## Design

### The list (R1)

`TriageConfig.approvers: list[str] | None`, None when the key is absent. It is not added to
`config.protection.GUARDED_TRIAGE_KEYS`: those keys are dropped on an unprotected branch because
leaving them out is the safe side, and here leaving it out is the weaker side. A file that does
not validate already makes `collect` skip the repo, and a skipped repo merges nothing.

### Who approved (R2, R3, R5)

`TrustReader` carries the repo's approvers. `label_trust` gains the one question every reader
asks, whether an approval label counts, answered from the PR's label events: the last adder must
be `Trusted` as today and, with a list, on it. `WaveDriver.trust`, `board_reads` and the settle
functions build the reader from `facts.config_for(repo)`. A reader for gate labels has no list and
is unchanged.

`approval.py` gets one function around `judge_approval` that the settle functions and the
snapshot both use, so a verdict cannot differ between them. With a list and the label on:

| Who last added `approved-fr` | What else | Result |
|---|---|---|
| anyone | `preapproved-fr` counts and a live record exists | judged by the record, as today; before a void, the next row is tried |
| a listed login | the label was added to the live diff | counts, as the recorded approval or a first one |
| a listed login | it was added to another diff, but a record says the live one is approved | the record is ended; not approved |
| another login | | a live record is ended; not approved |
| cannot be read, or the diff it was added to cannot be told | | not approved this pass; the record stays |

The rows are tried in this order. Who added `approved-fr` does not matter under a preapproval: the
driver and the sessions may share a login, so the adder proves nothing there. What counts is the
approver's `preapproved-fr` and the driver's own record of the diff it checked. When fr cannot read
whether `preapproved-fr` counts, that row does not apply on that pass and no record is ended.

What was labelled comes from `labelled_head.first_head`, which reads the forge's push record of
the PR's own branch. `Refused` gains a field that tells "the diff changed" from "cannot be told".
Where that record cannot tell, a first approval cannot be recorded today either, so no PR that
could be approved before is blocked. Ending a record writes the event `_end` writes today, with no
forge write. A push that changes the diff after a good approval is still a void, with its comment.

Each labelled PR costs two short reads per pass, its label events and its branch's pushes, cached
for the pass. The push read asks for that branch alone, so it is one page for all but a PR with
over a hundred pushes.

### `--preapproved` (R4)

`labels.PREAPPROVED_FR` is new. `_preapprove` asks, with a list, whether the PR's `preapproved-fr`
counts, before anything is written, and reports once per head when it does not. It no longer stops
at an `approved-fr` that does not count: it makes its own checks, records the approval, and adds
the label only when it is absent. It never takes a label off.
`ensure_approval_label` takes whether the repo has a list, and then creates `preapproved-fr` too.
The help text of `fr triage queue add` stops saying that any credential holder can preapprove, and
says when that is still so.

### Pages (R6)

In a repo with a list, `board_reads._approvals` judges every labelled PR of the queue, recorded
approvals and operator entries included, through the function above. `BoardReads.approvals` holds
any verdict, and `counted` returns what was read for it, or `Unlabelled(NOT_READ)` when nothing
was. The lanes and `operator_readiness` get their verdict from there. A snapshot built with no
forge read shows an approval in such a repo as not counted, with that reason.

### Which passes count (R7, R8)

One rule, in `ops_pre_pass`: `vouched_passes` also asks for the comment, through `parse_gate_pass`
and the write-access rule markers already have. An old gate name matches its new one, as
everywhere. `labels.without_unvouched_passes` puts the hold back in place of a pass it drops.
Today it only drops the pass, so a PR whose hold label was swapped by hand reads as holding
nothing. A pass label that names no gate instance is still dropped. `counted_labels` is the two
together: a PR's labels as every reader should see them.

| Reader | How it applies the rule |
|---|---|
| `fr release status`, the train's `release_facts.py` and `queue_release.py` | through `vouched_passes`, as now; the record key `passesVouched` keeps its shape and means "passes that count" |
| `scripts/release_forge.py`, which cannot import fr | reads the comments it already fetches, and `forge.comments` from the reviewed settings (`origin/fr-config` under quiet, else the checkout) as `release_check.py` reads its key; a missing branch is unknown |
| the waiting list | `collect` also lists the merged PRs that carry a pass label, last updated first; when that read hits its limit before it reaches the last final, the repo is unread. A repo with no final yet is not held by such a cut |
| the waiting list, close-out, `after`, the board, the driver's own pass | `collect` judges the pass labels of the listed PRs and of each merged batch PR, keeps the answer beside the labels, and carries it while the PR has not changed; these readers ask one helper for the gate labels, and an answer that was not read is unknown |
| the tester and DevOps walkers, the DevOps landing order | their labels are `counted_labels` |
| `fr gate backfill` | through `vouched_passes`; a gate whose pass does not count is held |
| the acceptance matrix and every other reader of `MergedPr.labels` | `ClientMergedPrs` fills it with `counted_labels`; a failed read is None, "not read", as today |

A test holds the script and fr to the same answers over the same PRs.

`fr gate pass` on an already passed gate asks the same rule instead of looking for the viewer's
own comment, so a pass another login made is accepted. One that does not count is a held gate: the
command makes its usual checks and passes it. Adding a label that is already on leaves no trace of
who did it, so `pass_gate` first puts the hold back in place of the uncounted pass, and then
passes. A failure between the two leaves the gate held.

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
the TypeScript matcher. The guard has a row in `harness/parity.yaml`.

It judges a `gh`, also by its full path, that stands where a command starts: at the start of a
line, after a separator, an opening bracket or `--`, behind environment assignments and words such
as `env`, `command` or `xargs`, and as the first word of a quoted command given to `sh -c` or
`fr isolation exec --`. So a search for the text `gh pr merge`, or a commit message that contains
it, passes. It refuses:

- `gh pr merge`, `gh pr ready` without `--undo`;
- `--add-label` or `--label` with one of the labels, `--remove-label` with a `gate:` label that is
  not a pass, and `gh label delete` or `gh label edit` of any of them;
- through `gh api`, the merge route, a write to a `labels` route that names one of the labels or
  replaces the whole set, and the GraphQL mutations that merge, queue or ready a PR or change
  labels.

It is a guard against habit, not a boundary: a script file or another program can still call the
forge, and outside a run's session a removed `gate:` label still opens the gate of a run that
published no obligations. The docs say so. On omp the operator's own `!` commands are not judged,
because the operator typed them.

### The tripwire, the briefs and fr's messages (R10)

`test_tripwire_approval_label_prose.py` learns the `gh`, `glab` and `tea` commands and the label
names, never the bare word "merge" or an `fr` command. It keeps its exemption for a sentence that
forbids it or names the operator, and scans every brief renderer, the close-out and hand-back
briefs included, and the text in fr's own source. `NO_APPROVAL_LINE` names all of it. The messages
in `ops/gate.py` that tell the reader to add `gate:ops-pre-passed`, and the one in
`labels.pass_spelling` that has a hold removed by hand, now say to run the stage again or that the
step is the operator's.

### Already fixed on main

A push that changes the diff after an approval already voids it (`judge_approval`, pinned by
patch-id). The history of the `fr` branch is protected by a ruleset the operator applied on
2026-12-22. Neither needs code.

## Design shape

```diff
  packages/fr/src/fr/
    labels.py                       # PREAPPROVED_FR; an uncounted pass becomes its hold again
    triage/model.py                 # TriageConfig.approvers; a merged PR's passes that count
    triage/label_trust.py           # whether an approval label counts, with the list
    triage/labelled_head.py         # Refused says whether the diff changed
    triage/approval.py              # one verdict for settle and snapshot, checked every pass
    triage/operator_entries.py      # preapproval asks for preapproved-fr
    triage/wave_driver_*.py         # the reader gets the list; the snapshot uses the one verdict
    triage/board_reads.py, views.py, lanes.py, readiness.py   # pages count what the driver counts
    triage/ops_pre_pass.py          # a pass label also needs fr's comment; counted_labels
    triage/collect.py, gated_merged.py, batch.py, batch_drive.py   # gates from counted labels
    triage/release_facts.py, queue_release.py   # same record, stricter meaning
    placement/merged.py             # MergedPr.labels are the counted ones
    ops/gate.py, tester/gate.py     # labels() is counted; messages name the operator
    commands/gate_cmd.py            # accepts any pass that counts; says how to redo one
    commands/triage_queue_cmd.py    # help and the note about preapproved-fr
    triage/batch_dispatch.py        # NO_APPROVAL_LINE
    harness/parity.yaml             # row fr-approval-guard
  scripts/release_forge.py          # the same rule, with the repo's comments setting
+ plugins/super-fr/hooks/fr-approval-guard.sh
+ plugins/super-fr/hooks/hermes/fr-approval-guard.sh
+ plugins/super-fr/hooks/lib/fr-approval-command.sh
  plugins/super-fr/hooks/hooks.json, .hermes/config.snippet.yaml   # register both
+ packages/fr-harness-core/src/approval.ts
  packages/fr-opencode-plugin/src/index.ts, packages/fr-omp-extension/src/index.ts
  tests/unit/test_tripwire_approval_label_prose.py
```

## Verification

strategy: candidate

- approval-prose-check: none — it is a test over fr's own text, and CI runs it
- approver-docs: none — the docs-accuracy lens and `fr docs check` judge the pages

## Test Plan

Nothing to walk: the scenarios run the built fr against a fake forge with two logins, and the operator sees the real thing when he switches the logins, which is not part of this change.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-only-operator-approves--only-operator-approves | `derio-net/super-fr` | `2026-12-batch-only-operator-approves--only-operator-approves` | — |
