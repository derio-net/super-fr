# Shape of the change

```
.github/workflows/ci.yml
  ~ on.pull_request.types: [opened, synchronize, reopened, ready_for_review]   (no labeled)
  ~ classify    reads the PR live (gh api, checks/pull-requests/actions: read)
                 --pr --repo --head-ref --head-sha --merge-sha → lane
  + defer       deferred lane only: actions: write, no checkout,
                 force-cancel own run, ≤3 min wait, else exit 1
  + artifact-tests   bookkeeping lane only: pytest -m own_artifacts
  ~ every heavy job  skipped on deferred (and on bookkeeping)
  ~ ci-ok       needs defer + artifact-tests; contents: read;
                 `ci_lane.py record` → ::notice title=ci-lane::<lane> <tree>

scripts/ci_lane.py                      (stdlib, py3.10)
  + DEFERRED      same-repo draft, request_label declared, PR lacks it (casefold)
  + BOOKKEEPING   an earlier green full|light ci.yml run of this PR whose
                  ci-lane notice tree == this merge tree AND whose
                  GitHub-reported head code tree == this head's code tree
  + code_tree     mirror of fr.run.code_tree (None for \r / non-UTF-8 paths)
  ~ verdict       LANE_RULES table; deferred never passes

packages/fr/src/fr/
  + ci_request.py           request_ci: add label (ensure, never remove) → re-run the
                            head's cancelled pull_request ci.yml run; reserved_label
                            refuses fr's own labels; branch/default label mismatch refuses
  ~ run/ci_evidence.py      declared_request_label (origin/<default>), branch_request_label;
                            verify_ci: stranded gate (cancelled, or absent on a deferred
                            run) → request_ci → 75 only if a re-run started | refuse
  ~ settle/{evaluate,poll,read,model}.py   same request, at most once per call; the
                                             gate stays pending (75), the hint names the
                                             label and fr pr request-ci when no re-run started
  ~ ghclient / real clients / fakes        + rerun_workflow_run; check records carry
                                             run_id, run_event, run_path, run_conclusion
  ~ commands/push_cmd.py    at deliver+: request (label only when the push moves the head)
  ~ commands/pr_cmd.py      pr create requests; + fr pr request-ci [--pr N]
  ~ commands/debt_cmd.py    the sweep's PR requests on open and refresh
  ~ run/code_tree.py        docstring only (R15)

.fr/ci.yaml                + request_label: "ci:run"
skills fr-goal, fr-debugging (+ mirrors) · docs/merge-protection.md · AGENTS.md
.changes/feat-run-state-ci-cost.yaml (minor)
```

Flow on a draft PR:

```
push ─▶ classify ─▶ deferred? ──yes──▶ defer cancels run (ci-ok absent: not passed)
                        │
                        no ─▶ bookkeeping? ──yes──▶ artifact checks only, ci-ok trusts run N
                                 │
                                 no ─▶ light | full
fr push at deliver / CI witness / fr pr request-ci
   ─▶ add ci:run ─▶ re-run the cancelled ci.yml run ─▶ full run
```
