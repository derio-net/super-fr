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
