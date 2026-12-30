# `queue-delivery-evidence` — the scenario's forge, derived from captures

`bin/gh` serves `tests/scenarios/queue-delivery-evidence.sh` from captures only, each one
derived at serve time for the scenario's own commits (its docstring names every field it
sets):

- PR 1088: `../ci-evidence/pull-1088.json` (captured 2026-10-08), with the scenario's head,
  branch and base, open and mergeable; its files page is the captured one of PR 1080
  (`tests/fixtures/github_rest/repo_pulls_1080_files-per_page-100-page-1.json`);
- a commit's check runs, status and Actions runs: the `green-head` moment
  (`tests/fixtures/github_rest/commit_checks/green-head/`), its runs naming PR 1088 at the
  scenario's head against `main`, created at `FAKE_RUN_CREATED`;
- the `ci-ok` check run's annotations: the captured `ci-lane` annotation
  (`tests/fixtures/github_rest/queue_enforcement/annotations-162815645434.json`) retitled
  `fr-tested-merge`, whose message is `FAKE_TESTED_MERGE`;
- `rules/branches/main` and `rulesets/<id>`: this repo's rules and rulesets captured
  2026-12-30 (`tests/fixtures/github_rest/queue_enforcement/`), with the one fact
  `FAKE_WEAKEN` names weakened.

Any other route fails the scenario.
