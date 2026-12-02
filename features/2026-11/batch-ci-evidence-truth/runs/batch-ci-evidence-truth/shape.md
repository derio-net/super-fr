#1752 and #1773 — evidence reads the right commit (phase 1):

```diff
  packages/fr/src/fr/
    ghclient.py                   # commit_checks protocol: + run_status, run_conclusion
    real_ghrestclient.py          # _commit_check_records: + the Actions run's status/conclusion
    run/ci_evidence.py            # the tests: ci witness
+     _run_going                  # a check whose Actions run has not completed
      _superseded                 # + a non-green check inside a cancelled run
      _ci_sha                     # + pending on a newer same-tree commit whose check RUN is going
      verify_ci                   # + fresh HEAD over a superseded older gate: pending
    acceptance/fold.py            # + Held, held_refs: the refs a behind branch's own fragments give
    acceptance/check.py           # check(held=): refs not held skipped, one warning
    commands/acceptance_cmd.py    # fr acceptance check passes held_refs(root)
```

#1692 — every dispatched reviewer's block is checked (phase 2):

```diff
  packages/fr/src/fr/
    run/review_return.py          # + d-r<k>, s<k> grammars; rule per target, numbering on
    run/evidence/review.py        # check_returned_findings(target): phase, debug, spec
+     _foreign_block              # an unnamed child's block of another review: skipped, warned
    run/brief.py                  # review_findings on member and flat review briefs
    commands/run_cmd.py           # findings_witness: every reviewer but the lens review
    agents/__init__.py            # agents kind 8: CANONICAL_SHA256, PINNED_AT_VERSION
    artifacts/registry.py         # agents kind 7 -> 8 (rerender hop)
  plugins/super-fr/agents/fr-spec-reviewer.md   # return ends with a review-findings block
  plugins/super-fr/skills/fr-debugging/SKILL.md # fr checks the d-r<k> block
```

#1637 and #1599 — settle cap and the reopened-scope trigger (phase 3):

```diff
  packages/fr/src/fr/
+   settle/pending.py             # first pending time per repo, branch, head; OSError -> no cap
    settle/instructions.py        # FIX_RULES: exit 2 after 45 minutes pending is stop-and-report
    commands/pr_cmd.py            # settle_cmd: note on 75, clear on 0/4, exit 2 past the cap
    run/telemetry.py              # RoundEvent, Round: + option_labels from the call input
    run/observed.py               # OpenCode: offered options per question
    run/provenance.py             # + answer-reopened-scope: a free-text round-1 answer
    record/model.py               # trigger + answer-reopened-scope; RECORD_SCHEMA_VERSION 13
    record/template.py            # the three triggers
    artifacts/registry.py         # record kind 12 -> 13
+   artifacts/record_reopened.py  # 12 -> 13 hop, guard_v12_record
    artifacts/__init__.py         # imports it
  plugins/super-fr/skills/{fr-goal,fr-debugging}/SKILL.md  # trigger, cap clause (+ mirrors)
```
