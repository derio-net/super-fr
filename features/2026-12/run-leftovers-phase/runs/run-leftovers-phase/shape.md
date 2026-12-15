# Shape of the change — 2026-12-01-feat-run-leftovers-phase

What was delivered (not what was planned):

```text
packages/fr/src/fr/
  journal/model.py          ~ _fold_full keeps review_scope + operator-on-out-of-scope;
                              leftover_ids() — the ONE definition (R1)
  journal/leftovers.py      + leftover_lines, qualified_id, reopen_id, names_id,
                              reserved_marker_id — the refusal text and id helpers
  run/review_return.py      ~ LEGACY_SPEC_FINDING_ID_RE (s-r<k>[-<n>]), reviewer_id_grammars(),
                              owned_id_grammars(), the reverse-check message (R1, R1a)
  run/evidence/review.py    ~ reverse check: a reviewer-grammar id no observed block names (R1a)
  run/evidence/lenses.py    ~ the same for lens returns (R1a)
  run/evidence/target.py    ~ review_target(): which step owns which grammar
  record/apply.py           ~ write-time: only the owning review writes its grammar;
                              leftovers-phase / leftovers-lens ids reserved (R1a, R7)
  commands/journal_cmd.py   ~ check --require-reviews: spec + plan leftovers (R3);
                              journal add judges the running review's grammars
  journal/file.py           ~ fr journal file refuses a leftover (R5)
  archive_followups.py      ~ OpenEnd.leftover; archive files it marked as one (R5)
  record/pr_body.py         ~ unaccounted() / out-of-scope section skip leftovers (R4)
  run/deliver.py            ~ deliver_run_leftovers_gate, every shape (R4)
  proportionality.py        ~ size_figures(), over_budget() — one size, one comparison (R11)
  git_policy/ask.py         ~ RequestKind "leftovers"; chose(answers, id, label) (R12)
  run/leftovers.py          + decide / generate / hand_off / carried_states /
                              units_done_before / before_step_completes (R6-R13)
  run/steps.py              ~ return_target() + return_to_phases() — structural (R10)
  run/evidence/journals.py  ~ findings gate counts the marker's carried qids (R9)
  run/adopt.py              ~ same count before inferring a review (R9)
  run/running.py            + runs_on_branch, running_review_targets — the one walk of
                              running review units (journal add's ownership check)
  run/liveness.py           ~ stalled-attempt formatters moved here (run_cmd budget)
  lenses/review.py          ~ lens ids continue after the highest (R10a)
  plan_review/sizing.py     ~ digest-bound waiver for an fr-generated phase (R8)
  plan_ops.py               ~ phase writer reused by generate
  commands/run_cmd.py       ~ one call at each group-completion path and the lens step
plugins/super-fr/skills/fr-goal/SKILL.md, fr-debugging/SKILL.md   ~ R15 (+ mirrors)
plugins/super-fr/defaults/workflows/fr-goal*.yaml                ~ comments only
docs/explainers/01-fr-goal.md, fr-debugging.md, docs/review-lenses.md,
docs/reference/workflow-shapes.md                                ~ R15
tests/scenarios/run-leftovers.sh                                  + candidate walk
```

```text
grouped phase step completes (advance / last unit resolve / whole-group resolve)
  └─ before_step_completes
       ├─ no leftovers, or marker leftovers-phase ──→ complete
       ├─ diff ≤ 2× estimate ──→ generate N+1 (reopen carried) ──→ dispatch phase/N+1
       └─ over / unreadable ──→ Ask (exit 2, bytes restored)
              Grow ──→ generate        Hand off ──→ 1 issue, deferred+operator ──→ complete
lens step resolve
  evidence checks ─→ close dispatch ─→ before_step_completes
       ├─ no return target in the shape ──→ complete (deliver refuses, R4)
       ├─ no leftovers, or marker leftovers-lens ──→ complete
       └─ generate ─→ return_to_phases: phase step running, later steps pending
```
