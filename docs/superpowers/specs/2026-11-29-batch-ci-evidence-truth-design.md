---
fr_schema: 2
---
# Run and acceptance evidence read the right commit

Issues: derio-net/super-fr#1752, derio-net/super-fr#1773, derio-net/super-fr#1692,
derio-net/super-fr#1637, derio-net/super-fr#1599 (triage batch `ci-evidence-truth`).

## Background

Five gaps in what fr accepts as evidence. Each one makes a check give a false verdict, or
lets an unchecked claim through.

1. **`tests: ci` reads a superseded run as failing** (#1752). `fr.run.ci_evidence._ci_sha`
   (`packages/fr/src/fr/run/ci_evidence.py:424-448`) walks HEAD's first-parent ancestors
   that have HEAD's code tree. It stops at the first one that carries a gate check. A push
   that adds only fr's `chore(fr):` run commit keeps the code tree, so while HEAD's run has
   not reported `ci-ok` yet, the walk stops on the previous commit. That commit's run was
   cancelled by the push (`concurrency: cancel-in-progress`, ci-economy R1). `ci-ok` runs
   under `if: always()` (`.github/workflows/ci.yml`), and `scripts/ci_lane.py verdict`
   fails it when a job it needs was cancelled. So the check run concludes `failure`, not
   `cancelled`. `_superseded` (`ci_evidence.py:455`) recognises only a `cancelled`
   conclusion, so `verify_ci` refuses with "gate check(s) did not succeed". This was seen
   live on PR #1749. The workflow run's own conclusion (`cancelled`) is in the Actions runs
   that `RealGhRestClient.commit_checks` already reads (`real_ghrestclient.py:921-932`),
   but `_commit_check_records` (`real_ghrestclient.py:340`) drops it.
2. **`fr acceptance check` on a branch behind main** (#1773). The fold
   (`fr.acceptance.fold.fold`, `acceptance/fold.py:381`) adds every fragment at the default
   ref's tip. `fr.acceptance.check.check` (`acceptance/check.py:331`) then resolves every
   row's refs against the branch's working tree (`_resolve_ref`, `check.py:189`; logical
   refs through `fr.acceptance.logical.resolution_problem`). A row that another batch
   merged after this branch was cut names a spec and tests this tree does not have. Each
   such ref is an error, so the push-event `acceptance-report` run fails on every branch
   behind main, while the pull-request run (on the merge with main) passes.
3. **Returned review blocks are checked for phase reviews only** (#1692). `run_cmd`'s
   `findings_witness` (`commands/run_cmd.py:651-663`) calls `check_returned_findings`
   (`run/evidence/review.py:217`) only when `target.phase` is set. fr-debugging's `review`
   step tells its reviewer to end with a `review-findings` block of `d-r<k>` ids
   (`plugins/super-fr/skills/fr-debugging/SKILL.md:89`), but nothing reads it.
   `fr-spec-reviewer` (`plugins/super-fr/agents/fr-spec-reviewer.md:121-147`) returns its
   step record as YAML, findings `s<k>`, and no fenced block at all. So a spec reviewer's
   findings can be dropped between its return and the spec journal unnoticed.
4. **No limit on `fr pr settle` exit-75 re-runs** (#1637). The pr-readiness-wait spec §E
   chose "on exit 75, call it again", with no bound. `fr.settle.instructions.FIX_RULES`
   (`settle/instructions.py:17`), fr-goal and fr-debugging restate it. A PR whose CI never
   finishes therefore holds a driver in a loop forever.
5. **No honest trigger when a round-1 answer reopens the scope** (#1599).
   `QuestionRounds.trigger` (`record/model.py:353`) is `design-risk | operator-request`.
   A round 1 that did not forecast a second round, and whose free-text answer reopened the
   design, can only be recorded as `operator-request`, after the fact. `--round-two-trigger`
   (`commands/run_cmd.py:2605`) and `question_rounds_refusal`
   (`run/provenance.py:314`) share the same two values. The transcript's answers are
   already read (`fr.run.telemetry.Round.answer_pairs`, `run/telemetry.py:659`); the options
   each question offered are not.

## Requirements

| ID | Requirement |
|---|---|
| R1 | When a commit newer than the CI sha has HEAD's code tree and carries a check that has not finished, `tests: ci` holds the unit with exit 75 (pending). It never judges the older commit while a newer commit's CI is still running. |
| R2 | A gate check whose workflow run concluded `cancelled` is read as superseded, whatever the check's own conclusion. A failed `ci-ok` inside a cancelled run is never read as a failed gate. |
| R3 | A superseded gate on a commit older than HEAD, with nothing still running, holds the unit pending while HEAD is younger than the existing no-CI wait (`NO_CI_WAIT_SECONDS`), because HEAD's own run has not reported yet. After that wait it is refused as stranded, as today. |
| R4 | A gate that failed in a workflow run that was not cancelled is still refused as failed. HEAD's own green gate is still accepted. |
| R5 | When HEAD does not contain the default ref's tip, `fr acceptance check` does not resolve the refs of a row that no fragment in the branch's working tree defines. Every row that a working-tree fragment defines is resolved exactly as today. |
| R6 | Rows left out under R5 produce one warning, never an error: how many rows, the default ref, and that the branch is behind it and must merge it to check them. The check's exit code is unchanged by them. |
| R7 | A branch that is up to date with the default ref resolves every row's refs, as today. |
| R8 | Every review whose evidence names a dispatched reviewer owes a well-formed `review-findings` block in that reviewer's return: phase reviews (`p<N>-r<k>`, plan journal), the fr-debugging review (`d-r<k>`, debug journal) and the spec reviews `spec-review` and `spec-plan-review` (`s<k>`, spec journal). |
| R9 | Each id a reviewer returns must be journaled as a finding in that review's journal, with the reviewer's scope tag. A missing id or a changed tag is refused, naming it, as for phase reviews today. Where fr cannot read the reviewer's return, the check is warned as unobserved, never skipped silently. |
| R10 | `fr-spec-reviewer` ends its return with a fenced `review-findings` block of its `s<k>` ids (or `none`), after the record YAML. The `spec-review`, `spec-plan-review` and fr-debugging `review` briefs carry a `review_findings` rule naming that target's id grammar. |
| R11 | `fr pr settle` remembers, per repository, PR and head sha, when it first exited 75. A run that would exit 75 when that first pending result is more than 45 minutes old exits 2 instead, naming the concerns still pending, the head and how long it has waited. |
| R12 | Any result of `fr pr settle` other than exit 75 for a head clears its record. A new head sha starts a new count. The record lives in the host cache, outside the repository. |
| R13 | `FIX_RULES`, the deliver brief and the fr-goal and fr-debugging skills say that exit 2 after the pending cap means stop and report the PR blocked on what it names, not a fix round. |
| R14 | A round-2 declaration may name the trigger `answer-reopened-scope`, in the step record and in the flag form `--round-two-trigger`. |
| R15 | Where fr can pair each round-1 answer with the options its question offered, `answer-reopened-scope` is accepted only when at least one round-1 answer is free text: neither one offered option label nor a combination of them. Its reason must name that question's position (`question <i>`). Otherwise the resolve is refused, saying why. |
| R16 | Where fr cannot pair answers with options, `answer-reopened-scope` is accepted as claimed, and the spec journal and PR body show it as claimed. |
| R17 | The fr-goal skill names the third trigger and when to use it: a round-1 answer, not a round-1 forecast, reopened the scope. |

## Design

### A. `tests: ci` and superseded runs (R1-R4)

- `fr.real_ghrestclient._commit_check_records` adds `run_conclusion` to each check-run
  record: the conclusion of the Actions run whose `check_suite_id` matches the check's
  suite (`""` for a status context or when no run matches). The fake clients in the tests
  omit it, which reads as `""`.
- `fr.run.ci_evidence._superseded` is true for a finished check whose own conclusion is
  superseded (as today) **or** whose `run_conclusion` is superseded
  (`fr.checkstate.is_superseded`). So R2 applies wherever `_superseded` is read:
  `_unreplaced`, the failed loop, the stranded rule and the pending set.
- `_ci_sha` returns a third outcome. While walking, a same-tree commit that carries checks
  but no gate check, and at least one unfinished check, stops the walk as pending on that
  commit (`CiPending`, naming that commit's unfinished checks). The walk descends past a
  same-tree commit only when its checks have all finished without a gate, or it has none.
- In `verify_ci`, the stranded refusal (`ci_evidence.py:559-573`) is replaced by pending
  when `ci_sha` is not HEAD and HEAD is younger than `NO_CI_WAIT_SECONDS`.
  `_committed_at` already reads HEAD's commit time.
- Tests (`tests/unit/test_ci_evidence*.py`, through the existing fake client): HEAD with
  an in-progress non-gate check, parent with `ci-ok` `failure` in a cancelled run → 75;
  HEAD with no checks yet, parent the same → 75 while fresh, refused as stranded once
  old; parent `ci-ok` `failure` in a run that concluded `failure` → refused as failed;
  HEAD `ci-ok` `success` → accepted. A record test for `run_conclusion` from the REST
  payloads.

### B. Acceptance check on a behind branch (R5-R7)

- `fr.acceptance.check.check` gains a keyword `unheld: frozenset[str]`, the ids of rows
  whose refs it must not resolve. Their refs are skipped. If any were skipped, it adds one
  warning: `<N> rows from <ref> not resolved: this branch is behind it; merge <ref> to
  check them`. The staleness guard, the `walked`/`failing`/`local` reads and the summary
  still see every row.
- Its one caller, `fr acceptance check` (`commands/acceptance_cmd.py:174`, which every
  other path that checks the matrix runs), computes `unheld` through one new helper in `fr.acceptance.fold`,
  `rows_not_in_tree(root) -> tuple[frozenset[str], str | None]`. It returns empty when HEAD
  contains the default ref's tip (`git merge-base --is-ancestor`), when there is no default
  ref, or under quiet or stealth placement. Otherwise it returns the effective rows whose
  id no working-tree fragment defines (`_working_fragments`, parsed with `parse_fragment`),
  plus the default ref's name.
- Tests (`tests/unit/test_acceptance_check*.py`, real git repos as the existing fold tests
  build them): branch cut before batch A merged, check on the branch's tree → no ref
  error for A's rows, one warning; the same branch after merging main → A's broken ref is
  an error again; a branch's own row with a bad ref → still an error while behind.

### C. Returned review blocks for every reviewer (R8-R10)

- `fr.run.review_return` gains the id grammars `DEBUG_FINDING_ID_RE` (`d-r<k>`) and
  `SPEC_FINDING_ID_RE` (`s<k>`), and a `review_findings_rule_for(target)` that renders the
  rule for a phase, debug or spec target (the phase text is unchanged).
- `run_cmd`'s `findings_witness` runs `check_returned_findings` for any target whose step
  names a dispatched reviewer (`"reviewer" in step.evidence`, not historical), not only a
  phase. `check_returned_findings` takes the target instead of a phase: the id grammar,
  the journal and the "phase N or later" filter (phase targets only) come from it. A spec or
  debug target matches findings with no phase in its own journal.
- `fr.run.brief.review_findings_brief` emits `review_findings` for the spec, debug and
  phase targets.
- `plugins/super-fr/agents/fr-spec-reviewer.md` adds the block to its return format,
  after the YAML record, with the same ids and tags. This changes an agent file, so the
  PR follows `AGENTS.md`'s agent recipe: `scripts/sync-agents-data.py`, the `agents` kind's
  `current_version` and its rerender migration, `fr.agents.CANONICAL_SHA256` and
  `PINNED_AT_VERSION`, `fr migrate artifacts --yes`, `scripts/sync-opencode.py`.
- Tests: a debug review whose named reviewer returned `d-r1 | in | …` not in the debug
  journal → refused; journaled with the other tag → refused; a spec review likewise with
  `s1`; an unreadable return → warned unobserved; a historical review → not checked; the
  existing phase tests unchanged.

### D. A cap on `fr pr settle` exit-75 re-runs (R11-R13)

- A new module `fr.settle.pending` keeps one JSON file per repository under
  `$HOME/.cache/fr/settle/<owner--repo>.json`: `{"<pr>": {"head": <sha>, "since": <ISO>}}`.
  `note(repo, pr, head, now) -> float` records the first exit-75 time for that head (a
  different head replaces it) and returns the seconds waited. `clear(repo, pr)` removes it.
  An unreadable file reads as empty and is rewritten. It is written atomically
  (`fr.artifacts.atomic.write_text_atomic`).
- `pr_cmd.settle_cmd` calls `note` when the verdict's exit code is 75, and `clear`
  otherwise. When `note` returns more than `PENDING_CAP_SECONDS = 45 * 60`, it prints
  `pending for <m> minutes on <head>: <concerns still pending> — stop and report the PR
  blocked` and exits 2. The cap covers only the `fr pr settle` verb. The `deliver`
  resolve's own exit 75 is unchanged, because the skills already bound that wait.
- `FIX_RULES` adds the sentence of R13. The fr-goal and fr-debugging skills say the
  same in their settle clauses.
- Tests: the first 75 records the head; a 75 46 minutes later exits 2 with the message;
  a new head restarts the count; an exit 0 clears it; a corrupt cache file is treated as
  empty.

### E. The `answer-reopened-scope` trigger (R14-R17)

- `fr.run.telemetry.Round` gains `option_labels: tuple[tuple[str, tuple[str, ...]], ...]
  | None` (question text → offered labels), read where `answer_pairs` is read: Claude
  Code's `input.questions[].options[].label`, and OpenCode's `input.questions` options.
  It is `None` where the reader cannot read them.
- `fr.run.provenance.question_rounds_refusal` adds the `answer-reopened-scope` row. Where
  round 1's `answer_pairs` and `option_labels` are both present, it finds the free-text
  answers: an answer that is not one offered label and not the labels of a multi-select
  joined by `, `. With none, the resolve is refused ("no round-1 answer was free text, so
  no answer reopened the scope: use design-risk or operator-request"). With some, the
  reason must contain `question <i>` for one of them (its 1-based position in round 1).
  Without pairs or labels, the declaration stands as claimed, and the gate decision's body
  says `claimed (fr cannot read the offered options)`.
- `QuestionRounds.trigger` (`record/model.py`) and the flag's help accept the third
  value. This is a shape change of the `record` kind: `current_version` 12 → 13 in
  `fr.artifacts.registry`, a stamp-only `SchemaMigration` registered through a module
  imported by `fr/artifacts/__init__.py`, and the chain test extended to 13.
  `record/legacy.py`'s frozen copy is not edited. The record template's comment lists the
  three triggers.
- `plugins/super-fr/skills/fr-goal/SKILL.md` names the trigger in §1; then
  `scripts/sync-opencode.py` and `scripts/sync-hermes.py`.
- Tests: a free-text answer, reason naming its position → accepted; every answer an
  offered label → refused; a reason naming no free-text question → refused; no labels
  readable → accepted as claimed; the migration hops 12 → 13.

## Design shape

```diff
  packages/fr/src/fr/
    real_ghrestclient.py          # commit checks from REST
+     _commit_check_records       # + run_conclusion per check run
    run/ci_evidence.py            # the tests: ci witness
+     _superseded                 # + a cancelled workflow run supersedes its checks
+     _ci_sha                     # + pending on a newer same-tree commit still running
    acceptance/fold.py            # the effective matrix
+     rows_not_in_tree            # rows a behind branch's tree does not define
    acceptance/check.py           # the gate: + unheld rows skipped, one warning
    run/review_return.py          # + d-r<k> and s<k> grammars, rule per target
    run/evidence/review.py        # check_returned_findings: target, not phase
    run/brief.py                  # review_findings for spec, debug and phase briefs
    commands/run_cmd.py           # findings_witness: every dispatched reviewer
+   settle/pending.py             # first exit-75 time per repo, PR and head
    settle/instructions.py        # FIX_RULES: + exit 2 after the cap
    commands/pr_cmd.py            # settle_cmd: note / clear / cap
    run/telemetry.py              # Round: + option_labels
    run/provenance.py             # + answer-reopened-scope verdict
    record/model.py               # trigger: + answer-reopened-scope
    artifacts/registry.py         # record kind 12 -> 13
  plugins/super-fr/agents/fr-spec-reviewer.md   # + review-findings block
  plugins/super-fr/skills/{fr-goal,fr-debugging}/SKILL.md
```

## Verification

strategy: none
settle.conflicts: report — batch ci-evidence-truth: the wave driver owns this PR's mergeability
settle.ci: report — batch ci-evidence-truth: the wave driver owns this PR's CI

- ci-evidence-superseded-run: none — (R1-R4) CI unit tests over fake commit checks and REST payloads
- acceptance-check-behind-branch: none — (R5-R7) CI unit tests over real git repos with a behind branch
- review-block-every-reviewer: none — (R8-R10) CI unit tests over recorded reviewer returns
- settle-pending-cap: none — (R11-R13) CI unit tests with an injected clock and a temporary cache
- round-two-reopened-scope: none — (R14-R17) CI unit tests over built rounds and the record migration chain

No walk and no post-merge gate: every row is engine logic that CI's tests exercise
(operator decision, round 1 question 6).

## Decisions left to the builder

These are the spec author's calls, not the operator's: the 45-minute cap (R11), chosen
to equal the existing `tests: ci` wait; the cache path and its format (Design D); the
`s<k>` grammar, taken from the spec reviewer's existing ids; and the free-text rule's
handling of multi-select answers (Design E).
