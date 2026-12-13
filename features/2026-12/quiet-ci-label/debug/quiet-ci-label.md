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

<!-- fr:journal kind=review scope=debug id=review-quiet-ci-label created=2026-12-13T07:40:09+00:00 -->
### review-quiet-ci-label · review · Adversarial review of the quiet request label: no way found to write a wrong label; six findings in scope, all fixed

One independent reviewer read origin/main...HEAD and attacked the guard (a branch's own .fr/ci.yaml, a moved local ref, an unprotected or unreadable fr-config, reserved labels, stealth, other forges). None made fr write. Findings d-r1 to d-r6 concern what fr prints, one duplicated helper and one link.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Where fr may not write, settle and the witness sent the reader back to `fr pr request-ci`

Under an unprotected fr-config `fr pr request-ci` re-runs nothing, and settle left out the `gh run rerun` line.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The witness printed the reason fr wrote nothing twice

It came once from RequestReport.summary() and once from the manual lines.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · A label from an unprotected fr-config was printed unchecked inside fr's own steps

A multi-line value read as an extra step, and fr told the reader to add a label it does not trust.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · A .fr/ci.yaml on fr-config that is not YAML was reported as declaring no request_label

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · _unprotected repeated what fr.config.protection already offers

The reviewer proposed refusal_at.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-13T07:40:09+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · The docs link led to the app setup though only the ruleset is needed

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Where fr may not write, settle and the witness sent the reader back to `fr pr request-ci`

Settle and the witness now print the manual steps themselves. Pinned by test_the_witness_names_why_fr_wrote_nothing, test_settle_requests_ci_or_says_why_not and test_settles_manual_line_never_sends_the_reader_back_to_request_ci.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The witness printed the reason fr wrote nothing twice

The `why` field and the summary() branch are gone; the manual lines carry the reason once. Pinned by test_the_witness_names_why_fr_wrote_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: A label from an unprotected fr-config was printed unchecked inside fr's own steps

request_label_of takes one printable line only, and the unprotected reason says to check the label before adding it. Pinned by test_a_label_of_more_than_one_line_is_never_printed and test_an_unprotected_label_is_to_be_checked_before_it_is_added.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: A .fr/ci.yaml on fr-config that is not YAML was reported as declaring no request_label

That file is now refused as not valid YAML, and a value that is no label reads as `no usable request_label`. Pinned by test_a_broken_ci_yaml_on_fr_config_is_named.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: _unprotected repeated what fr.config.protection already offers

It now calls require_protected, the guard refusal_at wraps. refusal_at itself would turn rules fr could not read into a manual report; those stay a refusal, pinned by test_an_unreadable_rules_answer_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-13T07:40:09+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: The docs link led to the app setup though only the ruleset is needed

docs/merge-protection.md now names step 6 of the script and says the ruleset does not need the app.
