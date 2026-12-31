# `queue-delivery-evidence` — the scenario's forge, derived from captures

`bin/gh` serves `tests/scenarios/queue-delivery-evidence.sh`. It is the forge of
`../merge-train-label-gate/bin/gh` (issue 1074 and the batch's PR 1080, its head read from the
scenario's bare remote; the world in `$FAKE_FORGE`), with the CI and the rules served here
from captures, each one derived at serve time for the scenario's own commits:

- a commit's check runs, status and Actions runs: the `green-head` moment
  (`tests/fixtures/github_rest/commit_checks/green-head/`), its runs naming PR 1080 at that
  commit against `main`, created just after the scenario's merge commit was written;
- the `ci-ok` check run's annotations: the captured `ci-lane` annotation
  (`tests/fixtures/github_rest/queue_enforcement/annotations-162815645434.json`), then the
  same one retitled `fr-tested-merge`, whose message is `FAKE_TESTED_MERGE` (only the first
  when it is empty);
- `rules/branches/main` and `rulesets/<id>`: this repo's rules and rulesets captured
  2026-12-30 (`tests/fixtures/github_rest/queue_enforcement/`), with the one fact
  `FAKE_WEAKEN` names weakened; `outage` answers HTTP 502 for every ruleset;
- `rules/branches/fr-config`: the rules reply fr reads as protected
  (`tests/fixtures/github_rest/rules/pull-request-approved-dismiss-stale.json`).

Any other route fails the call.
