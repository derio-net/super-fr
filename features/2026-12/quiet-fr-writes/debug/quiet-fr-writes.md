<!-- fr:journal-schema=5 -->
# Journal: 2026-12-quiet-fr-writes--quiet-fr-writes

<!-- fr:journal kind=repro scope=debug id=repro-2056 created=2026-12-16T14:10:35+00:00 -->
### repro-2056 · repro · fr settings paths --shell/--json starts the branch's feature on fr, commits it and pushes the fr branch

Reproduced in a throwaway quiet repo (local bare origin, tests/unit/test_quiet_reads_write_nothing.py). On a quiet branch with no feature yet, `fr settings paths --shell` and `--json` move the fr worktree's HEAD, the local branches and the ORIGIN: paths_answers(create=True) -> _clean_answers -> layout.start() -> fr.placement.own.begin -> _begin_quiet, which commits feature.yaml and calls atomic_push. So a read also publishes every unpushed commit in the shared fr worktree (#2057). The 13 other documented reads (settings show/check, status, acceptance status [--brief], run status, pickup --branch, debt --offline, lenses list, docs status, validate artifacts, services, isolation status, and paths --no-create) write nothing on the same fixture.

<!-- fr:journal kind=root-cause scope=debug id=rc-2056 created=2026-12-16T14:13:54+00:00 -->
### rc-2056 · root-cause · settings paths starts the feature because paths_answers defaulted to create=True and _clean_answers called layout.start()

Deliberate in spec 2026-12-12-fr-branch-layout B ('With create the feature's directory is there when this returns'), so a skill could write to FR_SPEC_FILE at once. layout.start() runs fr.placement.own.begin, which commits feature.yaml and pushes fr through atomic_push. space_for(create=True) also ensures the worktree, may create and push an empty orphan fr, fast-forwards a straggler (own.refusal move=True) and, under stealth, syncs the tracking clone: every one is a write.

<!-- fr:journal kind=finding scope=debug id=f-2056 created=2026-12-16T14:14:54+00:00 state=fixed -->
### f-2056 · finding [fixed] · fr settings paths is compute-only: no worktree, branch, feature, move, sync or push

paths_answers always computes the space with create=False and never calls layout.start(). A branch whose feature is not there yet gets the paths that feature would take (own._own_id's would-be id) plus a stderr note that names the branch and the commands that create it (fr run start, fr isolation up); stdout stays parseable. Plain paths still exits 2 on a placement refusal; --no-create (the hooks' form) answers the configuration alone, as before. Pinned by tests/unit/test_quiet_reads_write_nothing.py, which runs 16 documented reads (READ_ONLY_COMMANDS forms, settings, status, acceptance status, run status, pickup) on a quiet branch with no feature and asserts the fr worktree, the product, the local branches and the origin do not move. Only settings paths wrote; the others already wrote nothing.

<!-- fr:journal kind=repro scope=debug id=repro-2057 created=2026-12-16T14:19:37+00:00 -->
### repro-2057 · repro · A push of fr publishes every commit above origin/fr in the shared worktree, a hand commit to a merged feature's frozen files included

tests/unit/test_quiet_push_vouches.py: in a quiet repo over a local bare origin, a trailer-less hand commit to a merged feature's spec.md, one spanning two features, one outside every feature and a hand-made merge commit are each pushed by an unrelated fr write's atomic_push (fr.git_policy.push._atomic_push pushes refs/heads/fr whole whenever fr_pending). Live evidence: 6d2fce8a1 (#2045's data fix to features/2026-11/claude-vigilant-hopper-sfd7vk-2/runs/.../run.yaml) reached origin/fr through another session's write.

<!-- fr:journal kind=root-cause scope=debug id=rc-2057 created=2026-12-16T14:21:20+00:00 -->
### rc-2057 · root-cause · Every quiet push of fr goes through _atomic_push, which pushes the whole local branch and never looks at what it carries

fr's own committers (fr.artifacts.commit.commit_paths: one feature's path, _refuse_frozen) guard what fr commits, but a hand commit in the shared worktree bypasses them, and the push (the only gate on an unreviewed branch) did not look. It also judged 'pending' against origin/fr as last fetched. Staging is not at fault: commit_paths stages and commits by exact pathspec (add -- <paths>; commit -- <paths>), so other runs' modified, deleted, untracked and staged files are never swept in (pinned by test_a_write_never_stages_another_runs_uncommitted_files); the only add -A/--all sites run in fresh private checkouts (triage gitseam) or are pathspec-scoped (epic root).
