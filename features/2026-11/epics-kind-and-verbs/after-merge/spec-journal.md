<!-- fr:journal-schema=6 -->
# Journal: 2026-11-epics-kind-and-verbs

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-23T22:56:29+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: pre-merge — CI: unit tests for the epic model and validator (each refusal of R3), the registry entry, the paths table and the quiet and stealth refusals (R1 to R4) (row `epic-artifact-kind`).

Evidence: CI run 47135782429 green on the merged head of #1820 (714249eecb): test_epic_model, test_epic_validate and test_epic_paths. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-23T22:57:12+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: pre-merge — CI: journal scope, the 4 to 5 hop asserted hop by hop from version 1, the `input`, `supersedes` and `imported` tokens, and the decision linkage refusals (R5 to R7) (row `epic-decisions-journal`).

Evidence: CI run 47135782429 green on the merged head of #1820 (714249eecb): test_journal_epic_scope and test_epic_check. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-12-23T22:57:43+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: pre-merge — CI: logical references with checked anchors, the spec `epic:` key and the three readers that accept it, and the ready check with and without issues (R8 to R10) (row `epic-spec-link`).

Evidence: CI run 47135782429 green on the merged head of #1820 (714249eecb): test_epic_logical, test_epic_speclink and test_epic_ready. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-12-23T22:58:11+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: ran

Step: pre-merge — CI: the six verbs, the artifact-trigger gating and the import rule (R26); status, publish (plan, apply, idempotence, default-branch refusal, `forge.issues: off`), index render and round trip, the two-sided drift check, the three port operations on both GitHub clients and the unsupported-forge path (R11 to R15) (rows `epic-issue-index`, `epic-sub-issues`).

Evidence: Verbs and layering: CI run 47135782429 on #1820 (714249eecb). Publication, index and forge port: CI run 50310295264 on #2101 (c163b9ae92). All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-12-23T22:58:48+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: ran

Step: pre-merge — CI: each of the three closing-line writers on a parent, the close-out trust rule, `deliver`'s refusal, the port's refusal to close a parent, the member and `--issue` refusals, `fr epic close` (R16, R17, R19) (row `epic-close-invariant`).

Evidence: CI run 50310295264 green on the merged head of #2101 (c163b9ae92): closing keywords, close-out and fr epic close. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-12-23T22:59:19+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: pre-merge — CI: facts 23 (and a file below it), judgements 15 (and an `epic` key below it), the index trust gate, the bounded sub-issue read, the three check sets, the derived feature members and the order warning on the board (R18, R20, R21) (row `epic-triage`).

Evidence: CI run 50670858850 green on the merged head of #2140 (e8d5c0b73e): test_triage_epics. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-7 created=2026-12-23T22:59:48+00:00 -->
### test-plan-step-7 · discovery · Test Plan step 7: ran

Step: pre-merge — CI: the skill's prose (neutrality tripwire, attribution, the hand-off sentences), the mirrors, the installer and the README table (R22 to R24) (row `epic-wayfinding-skill`).

Evidence: CI run 51087128130 green on the merged head of #2165 (9aa286cb44): neutrality, mirrors, installer and README table. This step is CI only. The harness walks belong to the row epic-wayfinding-skill, which stays open. All tests passed again on the release tree of v11.1.3 (a27c3a9263), CI run 51270952324.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-8 created=2026-12-23T23:00:19+00:00 -->
### test-plan-step-8 · discovery · Test Plan step 8: ran

Step: pre-merge — CI: `fr validate artifacts` and `fr epic check --offline` pass over this repo's own epic and its imported decisions (R25) (row `epic-forge-live`).

Evidence: fr epic check event-driven-a-la-carte --offline passed with fr 11.1.3 on the fr branch after the chart was saved (b87675e919). The validate-artifacts job passed in CI run 51270952324. A local fr validate artifacts exits 1 and names only old stamps in merged, frozen features; none is in the epic.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-9 created=2026-12-23T23:00:50+00:00 -->
### test-plan-step-9 · discovery · Test Plan step 9: ran

Step: pre-merge — candidate: `tests/scenarios/epics.sh` installs the candidate and, in a fixture repo with a fake forge, creates an epic, records decisions, checks, publishes, starts a sub-feature spec, sees the ready check and a `Closes` on the epic refused, and closes the epic (all rows but `epic-forge-live`).

Evidence: tests/scenarios/epics.sh, epics-quiet.sh and wayfinding.sh passed against an installed candidate in CI run 51270952324, on the release tree of v11.1.3 (a27c3a9263).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-10 created=2026-12-23T23:01:33+00:00 -->
### test-plan-step-10 · discovery · Test Plan step 10: ran

Step: post-merge — operator-driven, once the last of the four plans (Design H) has merged: on this repo with the released build, `fr epic publish event-driven-a-la-carte --yes` renders the index into #1652 and keeps the text outside the markers; `fr epic check` passes against the live forge, including the sub-issue links of #1653 to #1656; `fr triage collect` then shows the epic in the facts.

Evidence: 2026-12-23, operator-approved, fr 11.1.2. fr epic publish event-driven-a-la-carte --yes put the index into #1652 at 07:07:48Z; the text outside the markers is unchanged. fr epic check passed online, links of #1653 to #1656 included. Collection at 07:10:56Z shows the epic. Full record: aacd6c6a2d.
