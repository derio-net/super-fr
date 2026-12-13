<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-quiet-ci-label

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-13T07:22:19+00:00 -->
### repro · repro · fr pr request-ci on a deferred draft in a quiet repo prints label: manual, rerun: none and nothing else

Run on a draft of this repo (placement quiet) without ci:run: no label is added, no run is re-run, no reason is printed. tests/unit/test_ci_request_quiet.py reproduces it on v9.2.5 (every test failed before the fix).

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-13T07:22:33+00:00 -->
### root-cause · root-cause · fr read the request label from the product checkout, where .fr/ci.yaml no longer is under quiet

request_label_for read checkout_label(repo_root) for every placement but repo, and declared_request_label (the CI witness and fr pr settle ask it directly) answered None for every configuration branch. The file moved to fr-config, so every caller read 'no label' and returned a manual report with no lines. ci_lane.py reads origin/fr-config, so CI deferred on a label fr could not see.

<!-- fr:journal kind=decision scope=debug id=trust created=2026-12-13T07:22:48+00:00 -->
### trust · decision · Under quiet fr writes the label only while fr-config is protected, and only as its fetched tip names it

The operator decided on 2026-12-13 that fr writes the label itself under quiet (not under stealth). fr trusts the label under the rule the rest of fr's configuration uses: the forge enforces an approved pull request on fr-config (fr.config.protection), and the label is read after a fetch of that branch. Unprotected: fr still reads the label to name it for a person, writes nothing and says why. Rules the forge does not answer for: a refusal. Reserved labels, forge.labels: off, a fork's PR and a forge that is not GitHub refuse or stay manual as under repo.
