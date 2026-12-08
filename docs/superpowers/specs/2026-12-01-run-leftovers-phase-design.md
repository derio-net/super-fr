---
fr_schema: 3
---
# A run's own leftovers are fixed in the run: the leftovers gate and the generated leftovers phase

Issues: derio-net/super-fr#1893.

## Background

fr-goal's scope rule (SKILL.md §6) is already right. **In scope** means this change is wrong,
incomplete, or worse than it needs to be, and it must be fixed. **Out of scope** means true but
not caused by this change, and it is filed. Yet about 60% of pipeline-found issues are defects in
the run's own change. The run's own review caught them, and they were filed the day its PR
merged (issue #1893: 116 "leftover" issues with a median lag of 0 days, out of 306).

Today a leftover reaches the backlog this way:

- `fr.archive_followups.open_ends` (`packages/fr/src/fr/archive_followups.py:112-128`) lists
  every journal finding whose folded state is `open` or `out-of-scope`. `fr archive --issues`
  and `fr journal file` (`packages/fr/src/fr/journal/file.py:87`) file each one as a
  `follow-up` issue.
- A finding gets to `out-of-scope` through an `open` resolution record that carries
  `out_of_scope=true` (`fr.journal.model._record_state`, `model.py:646-653`). Nothing checks who
  wrote that record. The orchestrator can override a reviewer's `review_scope=in` (the PR body
  only labels it "reclassified"). It can also author a finding about its own change, tag it
  `review_scope=out` itself, and resolve it out-of-scope. The plan journal of
  `2026-12-01-gate-blockers-shared`, entry `followup-stealth-devcontainer`, became #1887 this
  way.
- The fold already guards the opposite move. A `fixed` record that follows an effective
  `out-of-scope` needs `answered_by=operator` (`_fold_full`/`unauthorized_fixes`,
  `model.py:701-747`), and `fr.journal.operator.verify_operator_claim` checks that claim against
  the transcript.

Reviewer-returned finding ids have a fixed grammar: `p<N>[a-z]?-r<k>` for a phase reviewer
(`fr.run.review_return.FINDING_ID_RE`, `review_return.py:24`), `l-<lens>-r<k>` for a lens
reviewer (`fr.lenses.review.LENS_FINDING_ID_RE`, `lenses/review.py:35`), and `s<k>` for the spec
reviewer (`plugins/super-fr/agents/fr-spec-reviewer.md`, "The findings block").

The phase loop re-reads the plan on every advance. `_advance_group`
(`packages/fr/src/fr/commands/run_cmd.py:944`) gets its units from
`fr.run.steps.group_phases` (`run/steps.py:217`), which reads the plan's phase files from disk.
It completes the `implement` group only when no expected unit is left
(`run_cmd.py:1040-1050`). So a phase file appended to the plan before that point is dispatched
like any planned phase, as an `implement-phase` plus a `review-phase`, with no cursor reshape.

`lens-review` runs after `journal-check` and examines the whole diff once per lens. Its findings
(`l-<lens>-r<k>`, `global`) are filed against no phase. The operator noted that the lenses find
many leftovers of this kind.

`fr plan proportionality` (`packages/fr/src/fr/proportionality.py`) already has a size check: the
diff's added plus deleted lines from the merge-base, compared with the plan's summed
`estimate_lines` and flagged above 2× (`_size`, `proportionality.py:482`).

`fr.git_policy.ask` (`packages/fr/src/fr/git_policy/ask.py:111-200`) already turns a
non-interactive refusal into one operator question. It provides a request id, an exact
`Approve <id>` option, and approval read back from the transcript (advisory where fr cannot read
one).

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A **leftover** is a finding in a run's spec, plan or debug journal whose effective state is `out-of-scope`, whose last out-of-scope record does not carry `answered_by=operator`, and which is either tagged `review_scope=in` or **run-authored**. Run-authored means its id is outside every reviewer grammar: `p<N>[a-z]?-r<k>` (`FINDING_ID_RE`), `d-r<k>` (`DEBUG_FINDING_ID_RE`), `s<k>` (`SPEC_FINDING_ID_RE`) and `l-<lens>-r<k>` (`LENS_FINDING_ID_RE`), each imported from where it is defined, never re-spelled. A finding with a reviewer-grammar id and `review_scope=out` is not a leftover. One function in `fr.journal` owns this definition, and every check below reads it. |
| R1a | A reviewer-grammar id counts as reviewer-returned only when a reviewer returned it. Where fr reads the reviewer's return (a phase review, the debug review, the spec review, a lens review), resolving that step refuses a finding journaled since the step opened, in that step's grammar, that no observed `review-findings` block names. Where fr cannot read the return, the check is noted `unobserved=reviewer-return`, as the existing checks are. The orchestrator's own notes therefore take ids outside the reviewer grammars, and R1 treats them as run-authored. |
| R2 | An out-of-scope record may already carry `answered_by: operator`, and the record engine (`fr.record.apply._verify`) already verifies that claim on every write path. It looks for an operator answer since the finding's last out-of-scope record, or since the finding itself when there is none. This spec changes neither and pins both with tests. |
| R3 | `fr journal check --require-reviews` (the `journal-check` step of `fr-goal` and `fr-goal-light`) fails while the plan journal or the journal of the plan's spec holds a leftover. It prints each leftover by qualified id with its two ways out: fix it, or record the operator's answer on an out-of-scope record. |
| R4 | `deliver` refuses while any journal of the run (spec, plan, or the debug journal for `fr-debugging`) holds a leftover, and prints the same lines as R3. This applies to every shipped shape. The existing unaccounted-leftovers gate (`fr.record.pr_body.unaccounted`, `fr.run.deliver.deliver_leftovers_gate`) and the PR body's out-of-scope section exclude every leftover, so no gate tells the run to file one. |
| R5 | `fr journal file` refuses to file a leftover and names it. `fr archive --issues` (run after merge, when nothing can be fixed any more) still files a leftover, so it is never dropped from the backlog, and its issue says it is an unauthorized leftover of the run. No leftover of a run delivered under this fr reaches archive, because R4 refused it. |
| R6 | Every path that completes a grouped `for_each: phase` step first calls one leftovers decision: `_advance_group`'s nothing-pending branch, `_resolve_member` when the last unit resolves, and a whole-group `resolve --step <group>`. When the run holds leftovers and no phase leftovers marker exists, fr generates the leftovers phase instead of completing the group. It appends one agentic phase file to the plan, writes the marker, reopens each carried finding, and the run's write machinery commits all of it with the resolve. The group then dispatches the new phase's `implement-phase` and `review-phase` like any other phase. |
| R7 | The marker is a plan-journal `decision` that fr writes itself: `leftovers-phase` for the phase leftovers phase and `leftovers-lens` for the lens leftovers phase. Its body names the generated phase's number and the qualified ids (`<scope>/<slug>/<id>`) of the findings it carries. A run gets at most one of each. Once a marker exists, fr never generates that kind of phase again, and the leftovers left after it are judged by R3–R5 alone. |
| R8 | The generated phase file passes `fr plan self-review`'s phase checks. It carries the next phase number, `tag: agentic`, `depends_on` every earlier agentic phase, the highest `tier` among the plan's agentic phases, `files` set to the union of the earlier agentic phases' `files`, and `estimate_lines: 0`, so the plan's budget does not grow. It has one task per carried finding, whose title is the finding's qualified id and title, whose body is the finding's body, and whose steps are red → green → refactor. |
| R9 | "Reopens" means fr appends an `open` resolution record for each carried finding, in that finding's own journal, whose body names the leftovers phase. The executor's fix then resolves it `fixed` from `open`, which needs no operator answer. The leftovers phase's `review-phase` findings gate also counts the carried findings, read from the marker's qualified ids across both journals, and its refusal prints each one's resolve command with its own scope and slug. `fr run adopt` counts them the same way before inferring that phase reviewed. The leftovers reviewer returns `p<N>-r<k>` ids for the new phase N, so the existing reviewer-return check is unchanged. |
| R10 | `lens-review`'s resolve first runs every existing evidence check (the lens reviewer-return checks and the findings gate) and closes the step's dispatch. Then, if its lens findings include leftovers and no `leftovers-lens` marker exists, fr generates the lens leftovers phase (R6–R9, the budget and ask of R11–R13 included) and **returns the run**. The step that runs the phases (the shape's grouped `for_each: phase` step) goes back to `running`, and every step after it, up to and including the step whose evidence derives `lenses`, goes back to `pending`, keeping its closed attempts and dropping its evidence. The first lens review stays in the plan journal, and the marker names its review entry. After the phase, those steps run again, with fresh dispatches and evidence. If the second lens review returns leftovers, R4 refuses `deliver`. |
| R10a | A lens review's return rule numbers its findings from after the highest `l-<lens>-r<k>` already in the plan journal (k from 1 when there is none), as the spec and debug rules already do, so a second lens review never reuses an id. |
| R11 | Before generating either phase, fr compares the run's diff (from the merge-base with the remote-tracking default ref, as `fr plan proportionality` takes it, without fetching) with 2× the plan's summed `estimate_lines`. It uses one numeric size function that `fr plan proportionality`'s size section also uses. At or below the budget it generates the phase without asking. Above the budget, or when the size or the estimate cannot be read, it asks the operator once per marker id and generates nothing. |
| R12 | The ask refuses (exit 2) the command that reached the decision, and the record engine restores every byte of a refused resolve. It prints a request id (git-policy `request_id` with a new request kind, `leftovers`, over the branch and `HEAD`), the question text to ask with that id in it, two exact options `Grow <id>` and `Hand off <id>`, and the `fr journal add --scope spec --kind decision --id <id> --answered-by operator --title "<Grow or Hand off>"` line that records the choice. fr verifies that the operator's answer to the newest question naming the id is exactly the label of the newest recorded title. `Grow` spends no operator authority (it only adds work), so where the transcript is unreadable it is accepted with an advisory line. `Hand off` spends it (it closes leftovers as answered by the operator), so where the transcript is unreadable it is refused, as the git-policy approval refuses. The request is bound to the set of findings it would carry: a changed set asks again. Re-running the same command then acts on the decision. |
| R13 | `Grow` generates the phase as R6–R10. `Hand off` files ONE follow-up issue listing every leftover the phase would have carried, then records each as `deferred`, with `tracked_by` set to that issue and `answered_by=operator`, and lets the step complete. Under `tracking: none`, `forge.issues: off` or `forge.labels: off` it files nothing and records each as `out-of-scope` with `answered_by=operator`. |
| R14 | Reviewers stay read-only. Neither `fr-spec-reviewer` nor `fr-phase-executor` changes, and neither do a review step's skills or evidence keys. Two exceptions: the lens return rule's numbering (R10a), and the reverse reviewer-return check (R1a). The generated phase is executed and reviewed by the unchanged agents. |
| R15 | The fr-goal skill (§6, §7, §7a, §8), the fr-debugging skill's deliver step, the workflow manifests' comments and the explainer pages that describe in/out of scope and reclassification all say this: a reclassification or a run-authored out-of-scope note is carried to the leftovers phase, the orchestrator's own notes take ids outside the reviewer grammars, and only the operator's answer lets a leftover stand. |

## Design shape

```text
packages/fr/src/fr/
  journal/model.py          ~ leftover_ids(entries) — R1, beside unauthorized_fixes
  run/review_return.py      ~ reverse check: a reviewer-grammar id no block names — R1a
  run/evidence/review.py    ~ calls it for phase / debug / spec returns — R1a
  run/evidence/lenses.py    ~ calls it for lens returns — R1a
  commands/journal_cmd.py   ~ check --require-reviews: spec + plan leftovers — R3
                            ~ file: refuse a leftover — R5
  archive_followups.py      ~ a leftover's issue body says so — R5
  record/pr_body.py         ~ unaccounted() and the out-of-scope section skip leftovers — R4
  run/deliver.py            ~ leftover gate, every shape — R4
  run/leftovers.py          + the one module: collect, budget, ask, generate phase,
                              marker, reopen, hand-off — R6–R9, R11–R13
  run/steps.py              ~ return_to_phases(state, manifest) — R10
  commands/run_cmd.py       ~ _advance_group, _resolve_member, whole-group resolve:
                              call leftovers before completing — R6
                            ~ flat resolve of the lenses step: after evidence +
                              close, call leftovers, maybe return — R10
  run/evidence/journals.py  ~ findings gate counts the marker's carried ids — R9
  run/adopt.py              ~ same count before inferring a review — R9
  lenses/review.py          ~ lens_review_rule: k continues — R10a
  proportionality.py        ~ size_figures() shared by _size and leftovers — R11
  git_policy/ask.py         ~ RequestKind "leftovers"; chose(answers, id, label) — R12
plugins/super-fr/skills/fr-goal/SKILL.md, fr-debugging/SKILL.md     ~ R15
plugins/super-fr/defaults/workflows/*.yaml (comments only)           ~ R15
docs/explainers/01-fr-goal.md (+ any page covering the touched code) ~ R15
```

```text
grouped phase step, about to complete (advance or last resolve)
  ├─ no leftovers ─────────────────────────────────→ complete
  ├─ leftovers, marker leftovers-phase exists ─────→ complete (R3 judges at journal-check)
  └─ leftovers, no marker
       ├─ diff ≤ 2× estimate ─→ generate phase N+1 ─→ dispatch it
       └─ diff > 2× or unreadable ─→ ask: refuse the command (exit 2)
              re-run after the decision:  Grow ─→ generate
                                          Hand off ─→ 1 issue, deferred+operator ─→ complete
lenses step resolve (done)
  1. evidence checks (reviewer returns, findings gate) — unchanged
  2. close the dispatch
  3. leftovers among lens findings?
       ├─ none ──────────────────────────────→ complete → deliver
       ├─ marker leftovers-lens exists ──────→ complete → deliver refuses (R4)
       └─ no marker ─→ budget / ask as above ─→ generate phase
              ─→ phase step running; every later step up to the lenses step pending
```

## Design

**One definition (R1, R1a).** `fr.journal.model.leftover_ids(entries)` is a projection of the
same fold as `effective_finding_states` and `unauthorized_fixes`. For each finding id it keeps
the finding entry's `review_scope`, the effective state, and whether the last record that set
`out-of-scope` carries `answered_by=operator`. The grammars are the four existing compiled
patterns. Today the review-return checks run in one direction only: every returned id must be
journaled, and the journal may hold more (`run/evidence/review.py:244-245`). R1a adds the other
direction for ids in the step's own grammar. That closes the route where the orchestrator mints
a `p3-r9` with `review_scope=out` that no reviewer returned.

**Recording the operator (R2).** Nothing changes. `_verify` in `fr/record/apply.py` already
verifies an `answered_by: operator` claim on any resolution, out-of-scope included. This spec
adds tests that pin it.

**Where it is judged (R3–R5).** `journal-check` reads the plan journal and the journal of the
spec named in the plan's `_meta.yaml`. `deliver`'s leftover gate sits beside the existing
unaccounted gate, which now skips leftovers, so the two never ask for contradictory fixes.
`fr journal file` refuses a leftover. At archive the run has merged and nothing can be fixed, so
refusing would only drop the finding from the backlog. Archive files it with a body that says
it is an unauthorized leftover, which is the "something is up" signal.

**The generated phase (R6–R9).** All of it lives in `fr/run/leftovers.py`. `run_cmd.py` only
calls it at the group-completion points and in the lenses step's resolve. The generator writes
the phase file, appends the marker and the reopen records, and returns the new phase number. The
run's write machinery (`RUN_WRITES` / `commit_run_writes_now`) commits it with the cursor change.
The plan gains no field, the marker is an ordinary `decision`, the rewind writes only existing
`StepRecord` fields, and the request store lives under the git directory. So no artifact kind
changes shape and no migration is owed. In the group case the cursor does not move: the group
sees a new expected unit and dispatches it in the same advance chain.

**The return (R10).** This is the one place a cursor moves backward. It is bounded to once per
run by the marker, and it is defined by the shape's structure, not by step ids, so a repo shape
with another step in between cannot end up with a `done` step ahead of the cursor.
`liveness.position` hashes the cursor and its step's state, so the idle guard reads the return
as movement. The step's dispatch is closed before the return, so no open attempt holds the run.
The step record file is transient and is deleted by the resolve that applied it, as always.
`complete_step`, `fr run status` and `adopt` read the cursor as they find it. Cost attribution
shifts: `fr run cost` and `fr usage` attribute turns to a step's window, which ends at its last
`at`. Once the phase step is `running` again, the first `journal-check` and lens-review turns fall
inside its window. The cost table says nothing wrong, but it reads that way, and the spec accepts
it.

**Budget and the ask (R11–R13).** The size is the number `fr plan proportionality`'s size section
prints, computed once in one function. The ask reuses the git-policy request mechanics with one
new request kind. A verified answer is required only where it spends authority: `Hand off`
fails closed on an unreadable transcript, `Grow` does not (lens review l-security-r1). The choice is the decision's title (`Grow` or `Hand off`). The transcript check
compares the operator's answer with `<title> <id>` exactly. The request id includes `HEAD`, so a
new commit produces a new question. The ask fires only above budget, so a run inside its estimate
stays unattended. As the operator noted, a run above budget is no longer fire-and-forget. That is
the price of not filing silently. The hand-off issue reuses the archive filer's labels and marker,
with one body that lists each carried finding's qualified id, title and body.

**In-flight runs.** The rule applies to every run from the first fr that has it. A run whose
group is still open gets the phase. A run already past it is refused at `journal-check` or
`deliver` until each leftover is fixed or answered. A run already merged files its leftovers at
archive, marked as such (R5).

## Out of scope

- The origins share of same-day leftover and new-feature issues. It is the expected outcome,
  measured later by `fr-origins` (a classification of the issues filed since 2026-11-14 is under
  way elsewhere and will be posted on #1893). It is not a requirement or a row.
- A fix by a reviewer (rejected in #1893: a reviewer that fixes grades its own work).
- More than one leftovers phase of each kind.
- A cost window per pass of a re-run step (R10 accepts the shifted attribution).
- `fr-debugging` gets no generated phase. It has no phase group, so R4's gate is its whole share.
- A finding that is truly out of scope (a reviewer's `out`) keeps being filed as today.

## Verification

strategy: candidate

The run is walked before merge. `tests/scenarios/run-leftovers.sh` builds a toy run in a fresh
fixture and drives it through each case: a reclassified in-scope finding and a run-authored
out-of-scope note at the end of `implement`, the generated phase and its dispatch, a lens
leftover and the return to `implement`, the second lens review, and the `deliver` refusal. Unit
tests in CI cover every requirement. No post-merge gate: nothing here depends on a released
build, so there is no Test Plan.

- run-leftovers-gate: none — CI unit tests verify it: the fold, the three gates and both filers; no install-time behaviour
- run-leftovers-phase: candidate — the scenario drives the generated phase end to end
- run-leftovers-lens-return: candidate — the scenario drives the lens leftovers phase and the rewind
- run-leftovers-budget-ask: none — CI unit tests verify it: the size comparison, the request, both answers and the tracking-off path

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-01-run-leftovers-phase | `derio-net/super-fr` | `2026-12-01-run-leftovers-phase` | — |
