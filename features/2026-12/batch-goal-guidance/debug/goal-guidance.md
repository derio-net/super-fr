<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-goal-guidance--goal-guidance

<!-- fr:journal kind=repro scope=debug id=repro-members created=2026-12-26T11:56:23+00:00 -->
### repro-members · repro · All four member issues confirmed on main bcf91c3ff8 (11.7.9)

#2264: a scratch run resolved brainstorm with origin spec:no-such-spec#R1 (exit 0, row added, step done), and fr acceptance check then exited 1 on that row; origin <own spec>#R99 also resolved and check stayed silent. #2265: fr plan create --slug 2026-12-26-pages under quiet made folder pages and plan id 2026-12-book--pages; it prints only the folder. self-review then names phase-split-2026-12-book--pages-p2. #2263 and #2266: read from the source, not run.

<!-- fr:journal kind=root-cause scope=debug id=rc-2263 created=2026-12-26T11:56:46+00:00 -->
### rc-2263 · root-cause · The printed fr pr create commands omit --ticket and --revision because they predate ticketed delivery

fr.run.returns.before_pr refuses an open ticketed attempt without both. fr-goal section 8 (twice), fr-debugging, and the refusals in fr/run/deliver.py show the command without them; only section 5 mentions the pair, in general terms.

<!-- fr:journal kind=root-cause scope=debug id=rc-2264 created=2026-12-26T11:57:06+00:00 -->
### rc-2264 · root-cause · A step record parses a new row's origin but never resolves it

fr.record.apply._acceptance_writes calls parse_logical/split_ref (syntax only); resolution lives in fr.acceptance.check alone, which no gate of brainstorm runs. A spec anchor is checked nowhere.

<!-- fr:journal kind=root-cause scope=debug id=rc-2265 created=2026-12-26T11:57:28+00:00 -->
### rc-2265 · root-cause · Neither fr-plan nor fr plan create names the plan id a decision needs

The skill writes <plan> without a source. Under quiet the id (_meta.yaml plan:) is <feature>--<folder>, neither the --slug typed nor a path part. The skill also derives the spec-journal slug from the file stem, which under quiet is 'spec'.

<!-- fr:journal kind=root-cause scope=debug id=rc-2266 created=2026-12-26T11:57:50+00:00 -->
### rc-2266 · root-cause · The let-it-stand prompt never says an accepted finding still needs a tracking issue at deliver

fr.record.pr_body.unaccounted requires every out-of-scope finding that is not a leftover to be deferred to an issue wherever a tracker exists; an operator-answered leftover stops being a leftover and becomes one of those. leftover_lines and the skill ask for acceptance without saying so. Inferred from the source.

<!-- fr:journal kind=decision scope=debug id=four-causes created=2026-12-26T17:43:19+00:00 -->
### four-causes · decision · Operator: fix all four causes in this one PR; followup none

Asked because the batch rules stop on more than one root cause. Operator chose fix-all-four, and followup: nothing before merge or after landing, tests and CI are enough.

<!-- fr:journal kind=finding scope=debug id=fix-2263 created=2026-12-26T17:58:34+00:00 state=fixed review_scope=in -->
### fix-2263 · finding [fixed] (reviewer: in scope) · The draft PR commands name the ticket and revision

fr-goal section 8, fr-debugging, fr-execute and both deliver refusals show them, as placeholders from the brief the caller holds. Pinned by tests/unit/test_goal_guidance.py.

<!-- fr:journal kind=finding scope=debug id=fix-2264 created=2026-12-26T17:58:34+00:00 state=fixed review_scope=in -->
### fix-2264 · finding [fixed] (reviewer: in scope) · A run's step record refuses a new row with a wrong origin

fr.acceptance.origin judges only the record's new rows: a wrong spec, plan, epic, requirement or path refuses the record and writes nothing; an unreadable one warns. fr acceptance add is unchanged. Pinned by tests/unit/test_record_origins.py.

<!-- fr:journal kind=finding scope=debug id=fix-2265 created=2026-12-26T17:58:34+00:00 state=fixed review_scope=in -->
### fix-2265 · finding [fixed] (reviewer: in scope) · fr plan create prints the plan id, and self-review names a wrong one

fr-plan has a worked quiet and repo example. Pinned by a quiet two-phase test in tests/unit/test_goal_guidance.py.

<!-- fr:journal kind=finding scope=debug id=fix-2266 created=2026-12-26T17:58:34+00:00 state=fixed review_scope=in -->
### fix-2266 · finding [fixed] (reviewer: in scope) · The let-it-stand prompt says a tracking issue is still needed

leftover_lines and fr-goal section 8 separate accepting, tracking and opening an issue. Sections 6 to 7a are untouched. Pinned by tests/unit/test_goal_guidance.py.

<!-- fr:journal kind=review scope=debug id=review-goal-guidance created=2026-12-26T22:01:24+00:00 -->
### review-goal-guidance · review · Independent review of the merged head: no finding

The sixth reviewer read the merged head and raised none. Five earlier rounds, each by a fresh reviewer whose attempt was abandoned when the code changed, raised fifteen findings: review-note-1 to review-note-15, all fixed. Each reviewer read the followup declaration `none`.

<!-- fr:journal kind=finding scope=debug id=review-note-1 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-1 · finding [open] · The PR example and deliver refusal copy a revision that may be stale

A tester gate, fr journal resolve or fr journal file moves the revision within the attempt before the PR opens.

<!-- fr:journal kind=finding scope=debug id=review-note-2 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-2 · finding [open] · An origin that the same record creates is refused

Origins were judged on disk, not against the record's pending writes.

<!-- fr:journal kind=finding scope=debug id=review-note-3 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-3 · finding [open] · Unreadable inputs are reported as invalid origins

A corrupt feature.yaml, an unreachable artifact view and an unreadable directory all read as not found.

<!-- fr:journal kind=finding scope=debug id=review-note-4 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-4 · finding [open] · Misspelled requirement anchors pass brainstorm

#R09, #r9 and #R9,R10 were neither refused nor warned about.

<!-- fr:journal kind=finding scope=debug id=review-note-5 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-5 · finding [open] · The misnamed-id note lists other plans' valid decisions

Plans of one spec share its journal.

<!-- fr:journal kind=finding scope=debug id=review-note-6 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-6 · finding [open] · fr-debugging has none of the tracking guidance

It presented the operator's acceptance as enough.

<!-- fr:journal kind=decision scope=debug id=origin-rule created=2026-12-26T22:01:24+00:00 -->
### origin-rule · decision · Operator: refuse a wrong origin only in a complete checkout

Asked after the third fix of #2264. A requirement that the run's own spec does not list is always refused. Any other wrong reference is refused when the checkout is readable and lacks no fetched commit, else it is a warning. Accepted cost: a misspelled spec name only warns while the checkout is behind.

<!-- fr:journal kind=finding scope=debug id=review-note-7 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-7 · finding [open] · An origin the same record creates is still refused under quiet

The pending writes were compared by product path only.

<!-- fr:journal kind=finding scope=debug id=review-note-8 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-8 · finding [open] · More unreadable places read as a missing origin

An unreadable directory below a feature and a broken feature.yaml still refused a valid origin.

<!-- fr:journal kind=finding scope=debug id=review-note-9 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-9 · finding [open] · The misnamed-id note blames plans of other features

Several features may deliver one spec.

<!-- fr:journal kind=finding scope=debug id=review-note-10 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-10 · finding [open] · A spec, plan or epic that only the fetched branch holds is refused

The checkout was behind and the origin was right.

<!-- fr:journal kind=finding scope=debug id=review-note-11 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-11 · finding [open] · A decision that uses a plan folder name is blamed

The note knew full plan ids only.

<!-- fr:journal kind=finding scope=debug id=review-note-12 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-12 · finding [open] · An older pushed spec hides a wrong requirement

The lookup on the fetched branch did not ask whether the checkout was behind.

<!-- fr:journal kind=finding scope=debug id=review-note-13 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-13 · finding [open] · A fetched branch that cannot be read refuses a valid origin

It counted as holding nothing.

<!-- fr:journal kind=finding scope=debug id=review-note-14 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-14 · finding [open] · A link in another feature aborts plan self-review

The plans of every feature were listed outside the try.

<!-- fr:journal kind=finding scope=debug id=review-note-15 created=2026-12-26T22:01:24+00:00 state=open -->
### review-note-15 · finding [open] · fr-brainstorming says a wrong name is always refused

A checkout that lacks fetched commits only warns.

<!-- fr:journal kind=finding scope=debug id=review-note-1-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-1 -->
### review-note-1-resolved · finding [fixed] · resolves review-note-1: The PR example and deliver refusal copy a revision that may be stale

Skills and refusal: the ticket from the held brief, the live revision only while the ticket is the same. Test: test_a_moved_revision_opens_the_draft_as_the_skills_say.

<!-- fr:journal kind=finding scope=debug id=review-note-2-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-2 -->
### review-note-2-resolved · finding [fixed] · resolves review-note-2: An origin that the same record creates is refused

Path origins are no longer judged here; `fr acceptance check` judges them. Test: test_a_path_origin_is_left_to_the_check.

<!-- fr:journal kind=finding scope=debug id=review-note-3-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-3 -->
### review-note-3-resolved · finding [fixed] · resolves review-note-3: Unreadable inputs are reported as invalid origins

A miss counts as wrong only after every place it could be in was readable. Tests: two directory cases and a broken feature file.

<!-- fr:journal kind=finding scope=debug id=review-note-4-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-4 -->
### review-note-4-resolved · finding [fixed] · resolves review-note-4: Misspelled requirement anchors pass brainstorm

Any anchor that starts like a requirement must be a listed id. Three more cases in the brainstorm test.

<!-- fr:journal kind=finding scope=debug id=review-note-5-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-5 -->
### review-note-5-resolved · finding [fixed] · resolves review-note-5: The misnamed-id note lists other plans' valid decisions

Decisions that name another existing plan are left out. Same test as review-note-9.

<!-- fr:journal kind=finding scope=debug id=review-note-6-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-6 -->
### review-note-6-resolved · finding [fixed] · resolves review-note-6: fr-debugging has none of the tracking guidance

fr-debugging's deliver paragraph now says what accepting a finding still needs.

<!-- fr:journal kind=finding scope=debug id=review-note-7-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-7 -->
### review-note-7-resolved · finding [fixed] · resolves review-note-7: An origin the same record creates is still refused under quiet

Path origins are no longer judged here; `fr acceptance check` judges them. Test: test_a_path_origin_is_left_to_the_check.

<!-- fr:journal kind=finding scope=debug id=review-note-8-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-8 -->
### review-note-8-resolved · finding [fixed] · resolves review-note-8: More unreadable places read as a missing origin

Every place is walked before a miss counts as wrong. Tests: the directory and broken-feature cases in test_record_origins.

<!-- fr:journal kind=finding scope=debug id=review-note-9-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-9 -->
### review-note-9-resolved · finding [fixed] · resolves review-note-9: The misnamed-id note blames plans of other features

The plans of every feature count. Test: test_the_printed_plan_id_is_the_one_a_quiet_decision_needs.

<!-- fr:journal kind=finding scope=debug id=review-note-10-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-10 -->
### review-note-10-resolved · finding [fixed] · resolves review-note-10: A spec, plan or epic that only the fetched branch holds is refused

An origin is refused only in a complete checkout. Tests: the two behind-checkout tests in test_record_origins.

<!-- fr:journal kind=finding scope=debug id=review-note-11-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-11 -->
### review-note-11-resolved · finding [fixed] · resolves review-note-11: A decision that uses a plan folder name is blamed

Folder names and former names count too. Same test as review-note-9.

<!-- fr:journal kind=finding scope=debug id=review-note-12-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-12 -->
### review-note-12-resolved · finding [fixed] · resolves review-note-12: An older pushed spec hides a wrong requirement

The lookup is gone (operator decision origin-rule). Test: test_a_requirement_an_older_pushed_spec_lists_is_wrong_when_this_checkout_is_ahead.

<!-- fr:journal kind=finding scope=debug id=review-note-13-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-13 -->
### review-note-13-resolved · finding [fixed] · resolves review-note-13: A fetched branch that cannot be read refuses a valid origin

It is a warning now. Test: test_a_default_branch_that_was_never_fetched_is_said_and_never_refused.

<!-- fr:journal kind=finding scope=debug id=review-note-14-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-14 -->
### review-note-14-resolved · finding [fixed] · resolves review-note-14: A link in another feature aborts plan self-review

An unreadable feature drops the note only. Tested with a linked plans folder.

<!-- fr:journal kind=finding scope=debug id=review-note-15-resolved created=2026-12-26T22:01:24+00:00 state=fixed resolves=review-note-15 -->
### review-note-15-resolved · finding [fixed] · resolves review-note-15: fr-brainstorming says a wrong name is always refused

The skill states both cases and says to check the name when the resolve prints `origin not checked`.

<!-- fr:journal kind=review scope=debug id=review-goal-guidance-head created=2026-12-26T22:39:59+00:00 -->
### review-goal-guidance-head · review · Independent review of head 7858e613de: no finding

A fresh reviewer compared the reworded acceptance-matrix page with the code, confirmed that nothing else changed since the sixth round, and agreed that the followup declaration `none` still holds.
