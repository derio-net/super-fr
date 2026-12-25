<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-placement-text

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T13:34:01+00:00 input=true -->
### operator-brief · discovery · The batch placement-text, as dispatched

batch placement-text of derio-net/super-fr: 14 issues, delivered as ONE pull request.
Batch title: Messages and pages name the right place.

Members: super-fr#1919, #1921, #1930, #1931, #2090, #2148, #2149, #2150, #2166, #1819, #1895, #2241, #2246, #2247.

Why these belong together: owns placement/move.py, quiet.py, convert_check.py, artifacts/pipeline_text.py,
consumer_pipeline.py, run/closeout.py, and the status, acceptance and closeout commands. Confirm each defect on
main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of filing them. Ask
the operator only for a real product decision, in one round. The other wave 37 batches own the other areas, so
stay in these files. pytest -n 2 at most in the container, one run at a time; CI is the suite evidence. New
sessions on Opus only. Leave the PR draft; never approve or merge.

Delivery rules: branch feat/batch-placement-text; a draft PR as soon as the spec is committed, with one closing
line per member; name no member issue as a phase tracking_issue; run no `fr pr settle` loop (the wave driver owns
the PR's mergeability and CI); never add `approved-fr`.

<!-- fr:journal kind=decision scope=spec id=verification-ci-tests created=2026-12-25T13:34:01+00:00 decided_by=operator -->
### verification-ci-tests · decision · Regression tests in CI verify every row, with no walk and no post-merge step

Round 1, question 1: how is this verified before it merges? Answer: regression tests in CI, one per defect,
that run the printed commands where there are any; no walk, no post-merge step, gate developer.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed created=2026-12-25T13:34:01+00:00 -->
### defects-confirmed · discovery · All 14 defects are in the source at v11.7.3

Read in the source, not run. placement/move.py:1362,1381 and placement/quiet.py:661,1507 name origin/fr as the
switch. pipeline_text.py UNPINNED_INSTALL takes no flags and nothing after the URL; _gitlab_jobs reads only a
job's own and the top-level GIT_DEPTH. convert_check._debts compares names and "has a date", not the branch or
the date. run/closeout.py branch_closeout_brief prints manual filing and `fr archive --branch` outside repo.
cli.py registers `fr status` with a help= that hides the docstring; acceptance_cmd.py's --out and --feature
help lead with repo paths. scaffold._update_profiles_yaml uses setdefault, which leaves an empty `profiles:`
as None, after devcontainer.json was written. journal/model.open_owed_ids lists every unresolved owed entry of a
step. ops/prose.spec_prose_refusal returns None on OSError and UnicodeDecodeError. hostworktree._profile_guard
prints directory names raw. labels.walker_command answers `fr ops gate --run` for every ops instance, and
gate_cmd._refuse_on_blockers names closeout outcome and set-status for every tester instance.

<!-- fr:journal kind=decision scope=spec id=builds-on-2248 created=2026-12-25T13:34:01+00:00 decided_by=operator -->
### builds-on-2248 · decision · The planless messages build on super-fr#2248, which is approved and open

decider: agent. #2248 edits the same lines of gate_cmd.py and tester/post.py and adds
run/followup.after_merge_route. main is merged into this branch once it has landed; until then this branch
writes the same wording in one place, so that the conflict is a choice of one side.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Widening PIN_RE makes repin delete the command after the URL, on every `fr run start`

check: codebase
target: spec|plan
evidence: acceptance/pin.py:24 (PIN_RE), pin.py:279-288 (repin replaces body[m.start():m.end()] with a fixed `super-fr@<sha>#subdirectory=packages/fr"  # <tag>`), run/repin.py:105,112 (`fr run start` calls repin); spec R14 and § Consumer pipelines; plan P1.T5.S1/S3
scope: the PIN_RE change this spec makes is what lets the match span cover `&& fr --version`
R14 names three PIN_RE readers (the version reader pipeline_text.py:164, the validator structure.py:1068, the stale-pin warning pin.py:138) but misses the fourth, `repin`. Once PIN_RE allows "the rest of a command between the quote and `# <tag>`", a line pinned by this migration with a rest has a match covering the rest. The next repin (run automatically by `fr run start`) rewrites the span as `…packages/fr"  # vNEW` and deletes the rest. To fix: give PIN_RE named groups for the sha and the tag, make repin replace only those two spans and keep the rest and the spacing, name repin in R14, and add a repin test to P1.T5.S1 for a flagged line with a rest (`&& fr --version`).

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · "Quotes pair on the line" does not stop a `#` inside a YAML-quoted scalar from being taken as the comment

check: codebase
target: spec|plan
evidence: spec R13, R14, § Consumer pipelines ("a line whose quotes do not pair, does not match"); pipeline_text.py:36-39 (current UNPINNED_INSTALL); consumer_pipeline.py:156-167 (the rebuild); plan P1.T5.S1 ("A line in single YAML quotes around the whole command keeps them")
scope: R14's safety claim is new in this change; the rule as written breaks the YAML it promises to keep
Take `- 'uv tool install "git+…@main#subdirectory=packages/fr" # note'`. The quotes pair on the whole line, so the line matches. But the ` #` sits inside the YAML single-quoted scalar, so the comment group takes `# note'`. Swapping in `# <tag>` drops the closing `'` and leaves invalid YAML, which breaks "keeps every other byte". To fix: the comment starts at the first ` #` outside any quote; the quotes in the text before it must pair; the comment must hold no quote character. Otherwise refuse. Add this line to the refused-byte-identical tests in P1.T5.S1.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A step owed again after its owed entry was discharged inherits the closed issue

check: codebase
target: spec|plan
evidence: spec R10 and § Owed entries of one step ("owed_filed_as gives the latest one the filing of the nearest earlier one"); journal/model.py:1025-1032 (owed_filed_as); closeout_cmd.py:176-186,215 (each re-owe gets id test-plan-step-<n>-<k> and the same key spec:<slug>#step<n>); journal_cmd.py:774-783 (discharge_filed closes that issue); journal/file.py:133-138 (plan_filing refuses "already filed"); debt/engine.py:314-322 (debt ref from filed)
scope: the inheritance rule is this change's
Sequence: owe step 3 (E1), file it (#10), `--ran --supersede` (E1 fixed, #10 closed), then owe step 3 again (E3). The spec maps every earlier owed entry of the key to E3, so E3 inherits #10. `fr journal file` then refuses E3 ("already filed as #10"), `fr debt` shows it tracked by a closed issue, and it is never filed again. To fix: an earlier entry is superseded, and passes its filing on, only while it is still open when the later owed entry is written. A discharged entry, or a non-owed outcome in between, ends the chain. Extend P1.T4.S1's "owed entry after a ran one is open" test so it also checks that the entry has no inherited `filed_as`.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Dropping `help=` from `fr status` does change the generated command list

check: consistency
target: spec|plan
evidence: cli.py:150 (help="Read-only plan report (allowlist-safe; never mutates).") vs status_cmd.py:331 (docstring first line "Read-only plan report: tick counts, dispatch state, drift, archive hint."); scripts/sync-readme.py:173-174 (reads cmd.help's first paragraph); README.md:90 and docs/reference/cli.md:96 print the help= text; artifacts/trigger.py:122 and tests/unit/test_migration_trigger.py:96 quote the registered text; plan P1.T1.S2 expects `sync-readme.py --check` to pass
scope: the claim and the plan step are this change's
The spec says "The docstring's first line stays as it is, so the generated command list does not change". It will change: without `help=`, the list shows the docstring's first paragraph, so `sync-readme.py --check` fails in P1.T1.S2. To fix, either make the docstring's first line the current help text, or regenerate README.md and docs/reference/cli.md and say so. Either way, fix the two docstrings (trigger.py:122, test_migration_trigger.py:96) that quote the registration.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The pure-move explanation never fires for the conversion's own commits, and it can explain away a real change

check: codebase
target: spec|plan
evidence: spec R18 and § The conversion check ("skips a commit that only put there content its parent already held somewhere"); placement/convert.py:1-12 (the conversion writes an orphan chain "that starts from nothing", then a merge whose first parent is the old tip); debt/engine.py:350-370,605-612 (last activity is `git log -1 -- <rel>`); convert_check.py:830-837
scope: the explanation rule is new in this change; a false "expected" here lets a broken conversion through, and a false difference stops a good one
(a) A chain commit's parent is the previous chain commit, which never held this plan's content: that content is on the old tip's line. So the rule never skips the commits that move the plan, and the false difference R18 wants to list as expected stays. (b) Read literally, a commit that only deletes plan files "put there" nothing, so it is skipped. A commit that copies another plan's identical file (for example an untouched 01.yaml) is skipped too. Both are real changes. To fix: a commit counts as a move only when every change under the plan's directory adds a blob the old tip held at this plan's old path (through the conversion's old-to-new map), with no deletion or modification. Add tests to P1.T6.S1 for a delete-only commit and for a commit copying another plan's file.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · "`quiet._SOURCE` already is origin/fr-config:.fr/settings.yaml" is wrong

check: codebase
target: spec
evidence: placement/quiet.py:75 (_SOURCE = f"{paths.SWITCH_REF}:{paths.SWITCH_SETTINGS}"), artifacts/paths.py:69 (SWITCH_REF = "refs/remotes/origin/fr-config"); quiet.py:492,497 (_SOURCE is the blob address `_blob` reads) and 244 (the parse source); plan P1.T1.S2 ("the name without `refs/remotes/`")
scope: the Design text of this spec states the code wrongly
`_SOURCE` is `refs/remotes/origin/fr-config:.fr/settings.yaml` and is used as a git object address. The plan has it right; the spec's § The switch says otherwise, which invites renaming `_SOURCE` itself. Say that `SWITCH_SOURCE` is a new display name without `refs/remotes/` and that `_SOURCE` stays as it is.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The Design shape leaves out files the Design changes

check: design shape
target: spec
evidence: spec § Design ("the words tester/post.py prints … from one function in run/followup.py"; "`plan_filing` says 'superseded by'"; "The explainer of fr-goal … is corrected"); tester/post.py:356-363, journal/file.py:86-155 (plan_filing), docs/explainers/01-fr-goal.md:1434-1446; the plan's files list tester/post.py and journal/file.py
scope: this spec's own picture
The shape has no `tester/post.py` (its inline wording moves to the shared function), no `journal/file.py` (plan_filing's message) and no `docs/explainers/01-fr-goal.md`. Add the three entries.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · At brainstorm and spec-review, an unreadable spec is refused as a missing Design shape

check: consistency
target: spec
evidence: commands/run_cmd.py:1134 (spec_shape_refusal runs before spec_prose_refusal); shape.py:135-140 (spec_shape_refusal wraps any problem as "<spec> has no valid `## Design shape`: <problem>. <TWO_FORMS>"); spec R12 and § An unreadable spec
scope: R12's refusal is new in this change; how it reads is part of "with the reason"
With `spec_shape_problem` returning the read error, the first refusal printed at brainstorm and spec-review says the spec "has no valid `## Design shape`" and lists the two shape forms. That points the author at the wrong fix. To fix: spec_shape_refusal (or one read check before both) says the spec cannot be read, names the error, and leaves out TWO_FORMS. Assert that wording in P1.T4.S2.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-25T13:52:38+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · A GitLab job with `inherit: variables: false` does not get the top-level GIT_DEPTH

check: codebase
target: spec
evidence: spec R15 ("full history when the GIT_DEPTH it gets is 0"); pipeline_text.py:139-140 (job_full falls back to top_depth); pipeline_text.py:302-312 (the top-level variables read)
scope: unsure whether this counts as pre-existing; tagged in because R15 defines "the depth a job gets" and the new parsed resolver is where it would be honoured
In GitLab, `inherit: {variables: false}` or `inherit: {variables: [..]}` without GIT_DEPTH keeps the global variables out of the job. Today, and under the spec's resolver, such a job counts as full from the top-level `GIT_DEPTH: "0"`, and the migration adds nothing. Resolve `inherit:variables` in the per-job lookup, then fall back to the top level, and add a case to P1.T5.S2.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-25T13:52:38+00:00 -->
### spec-plan-review-1 · review · independent spec review: 9 findings

Findings raised: s1, s2, s3, s4, s5, s6, s7, s8, s9 (all in scope).
Brief checks: every caller of open_owed_ids and owed_filed_as was read and stays right under the supersede map, apart from the inheritance gap in s3. The PIN_RE and UNPINNED_INSTALL change fails at repin (s1) and on YAML-quoted comments (s2). The extends and merge-key semantics are stated correctly (extends deep-merges `variables:`, later parent and nearer parent win; `<<:` is shallow, so an own `variables:` replaces the merged mapping); the one gap is `inherit:` (s9). `fr closeout feature` accepts a branch and works from the base clone (quiet) and the stealth workspace. The pure-move explanation can hide changes and also misses the conversion's commits (s5). The unreadable-spec refusal breaks no reader; only its wording at brainstorm and spec-review is off (s8).
verified:
- packages/fr/src/fr/journal/model.py:1009-1032 — open_owed_ids, owed_filed_as
- packages/fr/src/fr/archive_followups.py:419-445; debt/engine.py:294-322; gatebackfill/trackers.py:208-221; gatebackfill/close.py:80-93; journal/file.py:105-138; commands/journal_cmd.py:774-783,1156-1164; commands/closeout_cmd.py:663-668; record/pr_body.py:692-746,946-977; run/dod.py:226-255 — every owed reader goes through the two functions or reads only fixed entries
- packages/fr/src/fr/placement/clean_read.py:208,245 — under quiet and stealth the debt read joins a journal's parts
- packages/fr/src/fr/ops/holds.py:57-97 — step outcome ids test-plan-step-<n>(-<k>); effective_step_entries
- packages/fr/src/fr/commands/closeout_cmd.py:176-186,215 — the owed key spec:<slug>#step<n>; re-owed ids
- packages/fr/src/fr/ops/prose.py:147-174; shape.py:121-140; run/deliver.py:259-276; commands/run_cmd.py:1094-1137; settings/__init__.py:51-63; plan_review/checks.py:255 — unreadable-spec readers
- packages/fr/src/fr/acceptance/pin.py:22-24,138,232,282; artifacts/structure.py:1057-1074; artifacts/pipeline_text.py:31-39,160-170,272-326; artifacts/consumer_pipeline.py:87-178 — pin readers and writers, GitLab job facts
- packages/fr/src/fr/yamlio.py:38-67 — load_foreign, which takes a loader argument
- packages/fr/src/fr/closeout.py:796-827,1680-1733; commands/closeout_cmd.py:307-357 — `fr closeout feature --feature` takes a branch (feature_of_branch); quiet and stealth only
- packages/fr/src/fr/run/closeout.py:276-433 — branch_closeout_brief, its external block, closeout_checkout lines
- packages/fr/src/fr/verification/labels.py:412-463,466-513; commands/gate_cmd.py:179-229,694,710; run/followup.py:38-42 (is_planless); tester/post.py:356-363; commands/ops_cmd.py:517-528 (`fr ops apply <op> --run --yes`)
- git origin/fix/batch-ops-gate-host — run/followup.py:46 after_merge_route; tester/post.py:360; gate_cmd.py:208-221
- packages/fr/src/fr/cli.py:150; commands/status_cmd.py:134,331-345
- packages/fr/src/fr/commands/acceptance_cmd.py:250-255,1199-1203
- packages/fr/src/fr/placement/quiet.py:75,660,1498-1546; placement/move.py:1061-1095,1362,1381; artifacts/paths.py:69-77
- packages/fr/src/fr/placement/convert_check.py:810-837; debt/engine.py:400-430,522-627
- packages/fr/src/fr/isolation/scaffold.py:480-494,639-670,720-735,987-1012
- packages/fr/src/fr/isolation/types.py:668-692; isolation/hostworktree.py:84-118; ops/mask.py:105-115 (strip_control)
- tests/unit: all 30 test files the plan names exist; test_tripwire_module_budget.py:21-71 (only run_cmd.py of the touched area is budgeted, and it is untouched)
- plan: exactly one agentic phase; tasks run RED then GREEN, with a refactor step (P1.T8); all 10 Verification rows are in the phase's acceptance list

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Widening PIN_RE makes repin delete the command after the URL, on every `fr run start`

R14 names repin, which now replaces only the commit and the tag; its test is listed.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: "Quotes pair on the line" does not stop a `#` inside a YAML-quoted scalar from being taken as the comment

The comment is the first # after a blank outside every quote, read from the line's start; a line that fails this is refused byte-identically.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A step owed again after its owed entry was discharged inherits the closed issue

R10 and the design: an entry takes over a filing only while the entry it replaces is still open.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Dropping `help=` from `fr status` does change the generated command list

The docstring's first line becomes the registered text, so the generated list and the two quoting docstrings stay right.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The pure-move explanation never fires for the conversion's own commits, and it can explain away a real change

The rule is replaced: the expected date is read from the old branch alone, from the files the plan still has.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: "`quiet._SOURCE` already is origin/fr-config:.fr/settings.yaml" is wrong

The design says that _SOURCE is a git address and stays, and SWITCH_SOURCE is the new printed name.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The Design shape leaves out files the Design changes

tester/post.py, journal/file.py and the explainer are in the shape.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: At brainstorm and spec-review, an unreadable spec is refused as a missing Design shape

shape.py is not changed: spec_prose_refusal alone refuses, naming the read error.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-25T13:52:38+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: A GitLab job with `inherit: variables: false` does not get the top-level GIT_DEPTH

R15 and the design cover inherit: variables, with a test for it.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-25T13:53:00+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  conversion-check-sees-lost-provenance: none
  hand-written-pipelines-are-pinned: none
  help-names-the-placements-own-place: none
  planless-gate-refusals-name-working-commands: none
  profile-names-print-clean: none
  quiet-brief-hands-over-to-closeout-feature: none
  reowed-step-is-one-debt: none
  scaffold-leaves-nothing-half-made: none
  switch-is-named-where-it-is: none
  unreadable-spec-is-refused: none
row_kinds:
  conversion-check-sees-lost-provenance: none
  hand-written-pipelines-are-pinned: none
  help-names-the-placements-own-place: none
  planless-gate-refusals-name-working-commands: none
  profile-names-print-clean: none
  quiet-brief-hands-over-to-closeout-feature: none
  reowed-step-is-one-debt: none
  scaffold-leaves-nothing-half-made: none
  switch-is-named-where-it-is: none
  unreadable-spec-is-refused: none
run_gate: developer
run_kind: candidate
```
