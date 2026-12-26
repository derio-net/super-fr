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
