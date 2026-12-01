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
| R1 | A **leftover** is a finding in a run's spec, plan or debug journal whose effective state is `out-of-scope`, whose last out-of-scope record does not carry `answered_by=operator`, and which is either tagged `review_scope=in` or **run-authored**. Run-authored means its id is outside every reviewer grammar (`p<N>[a-z]?-r<k>`, `l-<lens>-r<k>`, `s<k>`). A finding with a reviewer-grammar id and `review_scope=out` is not a leftover. One function in `fr.journal` owns this definition, and every check below reads it. |
| R2 | A resolution record moving a finding to `out-of-scope` may carry `answered_by: operator` (the verb flags and the step record's `resolves:` entry). fr verifies that claim the way it verifies an out-of-scope → fixed claim: refused when the transcript shows no operator answer since the finding's last record; advisory where fr cannot read one. |
| R3 | `fr journal check --require-reviews` (the `journal-check` step of `fr-goal` and `fr-goal-light`) fails while the plan journal or its spec's journal holds a leftover. It prints each leftover with its two ways out: fix it, or get the operator's answer recorded on the out-of-scope record. |
| R4 | `deliver` refuses while any journal of the run (spec, plan, or the debug journal for `fr-debugging`) holds a leftover, and prints the same lines as R3. This applies to every shipped shape, `fr-debugging` included. |
| R5 | `fr journal file` and `fr archive --issues` refuse to file a leftover and name it. Every other open end files as today. |
| R6 | When the `implement` group has no pending unit and the run holds leftovers, and no **phase leftovers marker** exists, fr generates the leftovers phase instead of completing the group. It appends one agentic phase file to the plan, writes the marker, reopens each carried finding, and commits all of it in one commit. The group then dispatches the new phase's `implement-phase` and `review-phase` like any other phase. |
| R7 | The marker is a plan-journal `decision` that fr writes itself: id `leftovers-phase` for the phase leftovers phase, `leftovers-lens` for the lens leftovers phase. Its body names the generated phase's number and the qualified ids of the findings it carries. A run gets at most one of each. Once a marker exists, fr never generates that kind of phase again, and the leftovers left after it are judged by R3–R5 alone. |
| R8 | The generated phase file passes `fr plan self-review`'s phase checks and carries the next phase number, `tag: agentic`, `depends_on` every earlier agentic phase, the highest `tier` among the plan's agentic phases, and one task per carried finding. The task's title is the finding's id and title, its body is the finding's body, and its steps are red → green → refactor. |
| R9 | "Reopens" means fr appends an `open` resolution record for each carried finding whose body names the leftovers phase. The executor's fix then resolves it `fixed` from `open`, which needs no operator answer. The leftovers phase's `review-phase` findings gate counts the carried findings as filed against that phase, so the phase cannot close while one is still open. |
| R10 | When `lens-review` resolves `done` and its lens findings include leftovers, and no `leftovers-lens` marker exists, fr generates the lens leftovers phase (R6–R9) and returns the run to `implement`. `implement` goes back to `running`, `journal-check` and `lens-review` go back to `pending`, and nothing else on the cursor changes. The first lens review stays in the plan journal. After the phase, `journal-check` and `lens-review` run again. If the second `lens-review` returns leftovers, R4 refuses `deliver`. |
| R11 | Before generating either phase, fr compares the run's diff (merge-base with the local default ref, to `HEAD`) with 2× the plan's summed `estimate_lines`, using `fr plan proportionality`'s own size computation. At or below the budget, it generates the phase without asking. Above the budget, or when the size or the estimate cannot be read, it asks the operator once per marker id and generates nothing. |
| R12 | The ask uses the git-policy request pattern. `advance` (or the resolve that reached the point) exits 2 with a request id and two exact options, `Grow <id>` and `Hand off <id>`, plus the `fr journal add --scope spec --kind decision --id <id> --answered-by operator` line that records the choice. fr verifies the answer against the transcript (advisory where unreadable) and acts on the recorded decision at the next advance. |
| R13 | `Grow` generates the phase as R6–R10. `Hand off` files ONE follow-up issue listing every leftover the phase would have carried. It records each as `deferred`, with `tracked_by` set to that issue and `answered_by=operator`, and then lets the step complete. Under `tracking: none`, `forge.issues: off` or `forge.labels: off` it files nothing and records each as `out-of-scope` with `answered_by=operator`. |
| R14 | Reviewers stay read-only: no change to `fr-spec-reviewer`, `fr-phase-executor`, or a review step's skills or evidence. The generated phase is executed and reviewed by the unchanged agents. |
| R15 | The fr-goal skill (§6, §7, §7a, §8), the fr-debugging skill's deliver step, the workflow manifests' comments and the explainer pages that describe in/out of scope and reclassification all say this. A reclassification or a run-authored out-of-scope note is now carried to the leftovers phase, and only the operator's answer lets one stand. |

## Design shape

```text
packages/fr/src/fr/
  journal/model.py          ~ leftover_ids(entries) — R1, beside unauthorized_fixes
  journal/operator.py       ~ verify the claim on an out-of-scope record too — R2
  record/apply.py           ~ resolves: {answered_by} accepted on out-of-scope — R2
  commands/journal_cmd.py   ~ check --require-reviews: spec+plan leftovers — R3
                            ~ file: refuse a leftover — R5
  archive_followups.py      ~ select(): refuse a leftover — R5
  run/leftovers.py          + the one module: collect, budget, generate phase,
                              marker, reopen, ask, hand-off — R6–R13
  run/deliver.py            ~ leftover gate, every shape — R4
  commands/run_cmd.py       ~ _advance_group: at "pending is None", call leftovers — R6
                            ~ lens-review resolve: lens leftovers → rewind — R10
  run/steps.py / units      ~ rewind helper: implement running, journal-check
                              + lens-review pending — R10
  run/evidence/…            ~ review-phase findings gate counts carried ids — R9
plugins/super-fr/skills/fr-goal/SKILL.md, fr-debugging/SKILL.md   ~ R15
plugins/super-fr/defaults/workflows/*.yaml (comments only)         ~ R15
docs/explainers/01-fr-goal.md (+ any page covering the touched code) ~ R15
```

```text
implement group (per phase: implement-phase → review-phase)
  └─ no pending unit
       ├─ no leftovers ──────────────────────────────→ complete → journal-check
       ├─ leftovers, marker leftovers-phase exists ──→ complete → journal-check (R3 judges)
       └─ leftovers, no marker
            ├─ diff ≤ 2× estimate ─→ generate phase N+1 ─→ dispatch it
            └─ diff > 2× / unreadable ─→ ask once (Grow | Hand off)
                    Grow ─→ generate      Hand off ─→ 1 issue, deferred+operator → complete
lens-review resolve done
  ├─ no lens leftovers ─────────────────────────────→ deliver
  ├─ lens leftovers, marker leftovers-lens exists ──→ deliver refuses (R4)
  └─ lens leftovers, no marker ─→ (budget/ask as above) ─→ generate phase
          ─→ implement running; journal-check, lens-review pending (R10)
```

## Design

**One definition (R1).** `fr.journal.model.leftover_ids(entries)` is a projection of the same
fold as `effective_finding_states` and `unauthorized_fixes`. For each finding id it keeps the
finding entry's `review_scope`, the effective state, and whether the last record that set
`out-of-scope` carries `answered_by=operator`. The reviewer grammars are the existing compiled
patterns, imported (phase, lens) or added beside them (`s<k>`), never re-spelled. A
reviewer-grammar id is trusted as reviewer-returned. Where fr reads the reviewer's return, the
review-return checks already tie those ids to the reviewer's block.

**Recording the operator (R2).** `answered_by` is already valid on any resolution record.
What changes is the verification. `verify_operator_claim` runs for an `out-of-scope` record that
claims `operator`, not only for a `fixed` one, and it uses the same window (since the finding's
last record).

**Where it is judged (R3–R5).** `journal-check` reads the plan journal and the journal of the
spec named in the plan's `_meta.yaml`. `deliver`'s new leftover gate sits beside its existing
"leftovers, before the body" checks (out-of-scope findings must be filed). A leftover can never
be filed, so these two gates never ask for contradictory fixes. `archive_followups.select` and
`fr journal file` refuse a leftover by qualified id, so no route files one.

**The generated phase (R6–R9).** All of it lives in `fr/run/leftovers.py`. `run_cmd.py` only
calls it at the two decision points: `_advance_group`'s "nothing pending" branch, and the
`lens-review` resolve after its record is applied and before its open-finding refusal. The
generator writes the phase file, appends the marker and the reopen records to the plan and
spec journals, and returns the new phase number. The run's write machinery
(`_RUN_WRITES` / `_commit_run_writes_now`) commits it with the cursor change. The plan has no
new field, and the marker is an ordinary `decision`, so no artifact kind changes shape and no
migration is owed. In the `implement` case the cursor does not move. The group sees a new
expected unit and dispatches it in the same advance chain.

**The lens return (R10).** This is the one place a run's cursor moves backward, and it moves
only to `implement` and only once per run (the marker bounds it). The rewind is one function in
`fr.run.steps`. It rewrites three step records and keeps every unit and attempt `implement`
already holds. `liveness.position` hashes the cursor and its step's state, so the idle guard
sees the move as progress. `journal-check` then runs again over the new phase, and `lens-review`
runs again over the whole diff, with fresh dispatches and evidence.

**Budget and the ask (R11–R13).** The size is the `_size` input that `fr plan proportionality`
computes. It is read locally (no fetch) from the merge-base with the remote default ref. The
request id is derived from the run, the marker id and `HEAD`, so a new commit produces a new
question. The ask fires only above budget, so a run inside its estimate stays unattended. The
operator noted that a run above budget is no longer fire-and-forget. That is the price of not
filing silently. The hand-off issue reuses the archive filer's labels and marker, with one body
that lists each carried finding's qualified id, title and body.

**In-flight runs.** The rule applies to every run from the first fr that has it. A run whose
group is still open gets the phase. A run already past it is refused at `journal-check` or
`deliver` until each leftover is fixed or answered.

## Out of scope

- The origins share of same-day leftover and new-feature issues. It is the expected outcome,
  measured later by `fr-origins` (a classification of the issues filed since 2026-11-14 is under
  way elsewhere and will be posted on #1893). It is not a requirement or a row.
- A fix by a reviewer (rejected in #1893: a reviewer that fixes grades its own work).
- More than one leftovers phase of each kind.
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
