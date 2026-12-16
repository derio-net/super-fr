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

<!-- fr:journal kind=decision scope=debug id=d-2057-variant created=2026-12-16T14:23:17+00:00 decided_by=agent -->
### d-2057-variant · decision · t8's 'a write publishes only what it made' cannot work as stated; a push publishes only what fr can vouch for, else refuses

Why the decision as stated cannot work: (1) a session's own commits stay local across commands (fr run start's cursor commit, every fr journal add, step records and specs that executors commit by hand) and are published by fr push, which makes at most one commit itself, so 'this command's commits' would refuse every routine push; (2) every session on a host commits to ONE linear local fr branch, and in every sample taken over ~5 minutes on 2026-12-16 it held other sessions' unpushed commits interleaved with new ones: pushing mine pushes their ancestors, leaving them out needs a rebuilt chain (a rebase, which the decision forbids), and refusing makes A wait on B and B on A, so no quiet run on a busy host could ever push. Nearest safe variant, chosen: before it pushes, _atomic_push fetches origin/fr and vets every commit above it. A commit fr made (Fr-Commit trailer) passed fr's one-feature-path and frozen guards when it was made. A commit fr did not make must change files of exactly one feature and nothing a merged feature froze (fr.placement.frozen.refuse), and must not be a merge. Any other commit refuses the push: nothing is pushed, nothing is rebased, reset or dropped, the writer's own commit stays local, and the refusal names each commit, why, and how to publish or drop it. This catches the incident (6d2fce8a1) and leaves routine hand-committed records and specs publishable. Kept as before, stated: another session's unmerged-feature commits that pass the vetting still ride along (their owner's own push would publish them unchanged), and the existing replay (a rebase of local unpushed commits onto a moved origin/fr) still runs when another CLONE moved origin/fr; it runs only after the vetting, so it never carries a refused commit, it is content-preserving and aborts with the worktree put back on conflict, and refusing instead would strand every write on the host after any other clone's push. A command whose own earlier push failed retries unchanged: its commits are fr-made, so they are vouched for.

<!-- fr:journal kind=finding scope=debug id=f-2057 created=2026-12-16T14:37:12+00:00 state=fixed -->
### f-2057 · finding [fixed] · A quiet push of fr fetches origin/fr first and refuses, pushing and moving nothing, while it carries a commit fr cannot vouch for

fr.git_policy.vouch, called by _atomic_push (the one funnel of every quiet fr push: fr push,
close-out, ledger, archive, ops, claim, begin, change add, drift): fetch origin/fr, then vet each
commit above it. A commit with the Fr-Commit trailer passed fr's guards when committed; any other
must change files of exactly one feature and nothing a merged feature froze
(fr.placement.frozen.refuse), and must not be a merge. Otherwise PushRefusedError names each
commit (sha, subject, why) and how its author publishes or drops it; nothing is rebased, reset or
dropped, and the writer's own commit stays local for the next push. Vetting runs again after a
replay. Pinned by tests/unit/test_quiet_push_vouches.py (frozen, two features, no feature, hand
merge all refuse with nothing pushed and both commits in place; a hand-committed record of one
unmerged feature is published; a commit origin already holds is not vetted because the push
fetches first; a write never stages other runs' modified, deleted, untracked or staged files).
The existing quiet push tests (replay, conflict, bounded retries, lock, head records) pass unchanged.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T14:43:25+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · plain settings paths can name a worktree/feature directory that does not exist, and its note wrongly says fr isolation up creates the feature

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T14:44:02+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · vouch._why asks home_of with absolute fr-worktree paths of a reader layout whose top may be a temp conversion copy: hand commits falsely refused as of no feature; the old-layout fallback is dead

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-16T14:44:38+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · the refusal says the writer's own commit stays local, but atomic_push's _take_back drops a record-callback commit

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-16T14:45:14+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · no test covers atomic_push with root == fr_root (ops Recording.send, placement_writes)

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T14:48:10+00:00 -->
### review-1 · review · One reviewer over the fix (diff origin/main...HEAD, journal): d-2057-variant sound; four in-scope findings d-r1..d-r4, all fixed with tests

The reviewer judged the vetting's mechanics correct (rev-list base, merges, diff-tree flags, fetch
failure, fr change add's hand commit) and raised d-r1..d-r4. Also noted, not findings: a cheaper
variant would push the longest vouched prefix so one stuck hand commit does not block the host
(a design cost, left to t8's adversarial review); the Fr-Commit trailer can be reused by a hand
amend; fr ops commits with non-chore(fr) subjects carry no trailer and are vetted as hand commits.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T14:48:10+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: plain settings paths can name a worktree/feature directory that does not exist, and its note wrongly says fr isolation up creates the feature

The note says the paths do not exist and that `fr run start` (the branch's first fr write) makes them; isolation up is no longer named, as it starts no feature. --no-create prints no note. fr-brainstorming and fr-goal start the run before writing $FR_SPEC_FILE. Pinned in test_paths_prints_where_the_feature_would_go_and_says_it_is_not_there.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T14:48:10+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: vouch._why asks home_of with absolute fr-worktree paths of a reader layout whose top may be a temp conversion copy: hand commits falsely refused as of no feature; the old-layout fallback is dead

vouch._why passes the commit's names below the placement root to home_of and frozen.refuse, so a reader layout over a converted copy judges them; a non-clean layout refuses rather than passing a commit unjudged. Pinned by the two read-through-a-copy tests (an untracked ledger/ entry).

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-16T14:48:10+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: the refusal says the writer's own commit stays local, but atomic_push's _take_back drops a record-callback commit

The refusal no longer says the writer's own commit stays local; it says nothing was pushed and no commit of anyone else's was moved.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-16T14:48:10+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: no test covers atomic_push with root == fr_root (ops Recording.send, placement_writes)

test_a_push_from_the_fr_worktree_itself_vets_too: atomic_push(fr_root, fr_root, ...) refuses a frozen hand commit with nothing pushed, and publishes a vouchable one.

<!-- fr:journal kind=finding scope=debug id=ci-1 created=2026-12-16T15:09:46+00:00 state=fixed -->
### ci-1 · finding [fixed] · fr placement migrate-branch committed its own removal on fr without the Fr-Commit trailer, so the push vetted it as a hand commit and refused

placement/drift.py _into_repo now builds that message with fr_message(of_run=False), as _carry already did; 5 drift/move tests that pushed it pass. test_placement_branch_names' 'chore: there' fixture stood for another clone's change to a shared file but left it local; it now pushes it, as that clone would.

<!-- fr:journal kind=finding scope=debug id=ci-2 created=2026-12-16T15:10:08+00:00 state=fixed -->
### ci-2 · finding [fixed] · the quiet-closeout scenario started a feature by asking for its paths; and a caller that evals paths' stdout and stderr together would run the note

The scenario's start() now calls the layout's starter (the first fr write's), and the note is a shell comment ('# fr settings paths: ...'), pinned in test_paths_prints_where_the_feature_would_go_and_says_it_is_not_there.

<!-- fr:journal kind=finding scope=debug id=t8-1 created=2026-12-16T15:49:00+00:00 state=open -->
### t8-1 · finding [open] · A hand commit deleting a whole merged feature was pushed

t8's independent review of #2064 at 6bc98c654b, P1: frozen.refuse asked only about features in the index read at the local tip, after the deletion. Red: test_damage_to_a_merged_feature_is_never_published[p1-delete-merged-feature].

<!-- fr:journal kind=finding scope=debug id=t8-2 created=2026-12-16T15:49:31+00:00 state=open -->
### t8-2 · finding [open] · Frozen was judged from the local tip and the shared worktree's files, not origin/fr

t8's independent review of #2064 at 6bc98c654b, P2/P3/P4/P6/P7: removing after-merge/merged.yaml (committed, or uncommitted by another session) unfroze the feature. Red: the damage cases p2, p3, p6, p7, record-removed, and test_another_sessions_uncommitted_files_do_not_unfreeze_a_feature.

<!-- fr:journal kind=finding scope=debug id=t8-3 created=2026-12-16T15:49:53+00:00 state=open -->
### t8-3 · finding [open] · The Fr-Commit trailer is self-declared: amend, --trailer, -C and cherry-pick keep it

t8's independent review of #2064 at 6bc98c654b, P5 (and item 8: raw fr commits without the trailer, e.g. change/write.py, ops, epics, were vetted as hand commits). Red: damage cases p5-amended-fr-commit, p5-forged-trailer; test_a_commit_fr_made_is_published_whatever_it_touches.

<!-- fr:journal kind=finding scope=debug id=t8-4 created=2026-12-16T15:50:14+00:00 state=open -->
### t8-4 · finding [open] · TOCTOU: the push sent refs/heads/fr by name after vetting, and hand commits take no lock

t8's independent review of #2064 at 6bc98c654b. Red: test_what_lands_after_the_vetting_is_not_pushed.

<!-- fr:journal kind=finding scope=debug id=t8-5 created=2026-12-16T15:50:35+00:00 state=open -->
### t8-5 · finding [open] · Compute-only paths named FR_SPEC_FILE/FR_FEATURE_DIR for a feature (and on a fresh host a worktree) that does not exist

t8's independent review of #2064 at 6bc98c654b: an agent writing there makes a plain directory that wedges later fr writes, or orphans a spec in q/ while start() picks q-2. Red: test_paths_prints_where_the_feature_would_go_and_says_it_is_not_there, test_paths_names_no_feature_on_a_host_with_no_fr_worktree.

<!-- fr:journal kind=finding scope=debug id=t8-6 created=2026-12-16T15:50:57+00:00 state=open -->
### t8-6 · finding [open] · One stuck hand commit blocks every session on the host and the refusal gave no usable way out

t8's independent review of #2064 at 6bc98c654b. Red: the three set_aside tests.

<!-- fr:journal kind=finding scope=debug id=t8-7 created=2026-12-16T15:51:17+00:00 state=open -->
### t8-7 · finding [open] · The protection holds only once every fr on the host has it, and nothing said so

t8's independent review of #2064 at 6bc98c654b. To fix in the change fragment and the PR body.

<!-- fr:journal kind=finding scope=debug id=t8-9 created=2026-12-16T15:51:35+00:00 state=open -->
### t8-9 · finding [open] · A replay could rebase the branch before a later vetting refused

t8's independent review of #2064 at 6bc98c654b, nit. Red: test_a_refusal_after_origin_moved_leaves_the_branch_as_it_was.

<!-- fr:journal kind=finding scope=debug id=t8-10 created=2026-12-16T15:51:57+00:00 state=open -->
### t8-10 · finding [open] · The reads test accepted exit 2, run status was a usage error, and no fresh-host or deletion/record/forgery/race case existed

t8's independent review of #2064 at 6bc98c654b. The reads now pass a real run id and require exit 0 or 1 on a host with and without the fr worktree (both pass before any code change: no read wrote); the other cases are the red tests above.

<!-- fr:journal kind=decision scope=debug id=d-t8-frozen created=2026-12-16T16:00:08+00:00 decided_by=agent -->
### d-t8-frozen · decision · Frozen is judged from git objects alone: merge records at origin/fr and at the local tip

t8's decision (items 1, 2). vouch._merged reads read_git at refs/remotes/origin/fr (fetched) and at the vetted tip; names map to features with tree_of(QUIET), never the worktree. A hand commit is refused when it touches any merge record (add, edit or delete: only fr writes one), deletes anything of a merged feature, changes a merged feature outside after-merge/, touches no feature or several, or is a merge. Variant: the tip's records are added to origin's so a record fr committed but has not pushed yet also freezes. Limit: a feature whose PR merged but whose merge is not yet recorded is not frozen at the push (fr's own writes are still refused by frozen.refuse in commit_paths).

<!-- fr:journal kind=decision scope=debug id=d-t8-made created=2026-12-16T16:00:34+00:00 decided_by=agent -->
### d-t8-made · decision · fr vouches by the shas it recorded (refs/fr/made/<sha>); the trailer proves nothing

t8's decision (items 3, 8). vouch.made records the sha after commit_paths (every journal, record, cursor, ops, ledger and close-out write), change/write.py, drift migrate-branch and the epic root commit; rebuilt commits inherit it (carry_made); records are pruned after a push lands and when their commit left local fr. Variant: trailer trust is dropped entirely, so a commit an older fr on the host made is vetted as a hand commit: a routine one-feature write still passes, and a multi-feature one is refused until its author pushes it or sets it aside. Placement moves (fr placement move, settings sync before 9.2) push a branch they built themselves by name, not through the vet: one-time, operator-run, left as they are.

<!-- fr:journal kind=decision scope=debug id=d-t8-sha-push created=2026-12-16T16:01:00+00:00 decided_by=agent -->
### d-t8-sha-push · decision · The push sends the vetted sha without a lease

t8's item 4. _atomic_push pushes <vetted sha>:refs/heads/fr. Variant: no --force-with-lease, which is a force flag fr refuses on every push (FORCE_FLAGS); an unforced push of a sha that descends from the fetched origin/fr lands only as a fast-forward, which is what the lease would have guarded. The tracking ref is set to the sha after the push.

<!-- fr:journal kind=decision scope=debug id=d-t8-replay created=2026-12-16T16:01:27+00:00 decided_by=agent -->
### d-t8-replay · decision · Vet against the freshly fetched origin before any replay; the replay builds objects first

t8's item 9, its first option. On a rejection the pusher fetches, vets the commits it would carry against the new origin/fr, and only then replays; a refusal leaves the branch exactly as it was. The replay now builds the commits with merge-tree and commit-tree (nothing moves when one does not apply), moves fr by compare-and-swap and read-tree -m -u, and keeps fr's made-records. It refuses only over uncommitted changes in paths it changes (git rebase refused over any).

<!-- fr:journal kind=decision scope=debug id=d-t8-paths created=2026-12-16T16:01:54+00:00 decided_by=agent -->
### d-t8-paths · decision · Per-feature paths are empty while the feature is not there; the configuration keys stay

t8's item 5. A feature is there when the index holds it with a valid feature.yaml, never because a directory exists. FR_FEATURE, FR_FEATURE_DIR, FR_SPEC_FILE and the plan, run and debug directories are empty until then, and the stderr note names fr run start. Variant: FR_ARTIFACT_ROOT, the epic root and the configuration keys are still named on a fresh host: they are not per-feature, and hooks and validate-plans.sh read them. The four skills' shared paragraph now says what an empty answer means.

<!-- fr:journal kind=decision scope=debug id=d-t8-set-aside created=2026-12-16T16:02:18+00:00 decided_by=agent -->
### d-t8-set-aside · decision · fr push --set-aside <sha> parks a commit and rebuilds fr without it; it pushes nothing

t8's item 6. Under the fr worktree lock: fetch, park the commit at refs/fr/quarantine/<sha> and the old tip at refs/fr/quarantine-was/<sha> (nothing becomes unreachable), rebuild the commits after it onto its parent, then move fr. Refused with nothing changed when a later commit does not apply without it, or when the worktree has uncommitted changes in a path the rebuild changes. Each refusal of the push names the command with every refused sha.

<!-- fr:journal kind=finding scope=debug id=t8-7-resolved created=2026-12-16T16:20:48+00:00 state=fixed resolves=t8-7 -->
### t8-7-resolved · finding [fixed] · resolves t8-7: The protection holds only once every fr on the host has it, and nothing said so

The change fragment and the PR body say the protection holds only once every fr on the host is this version; so does vouch.py's docstring.

<!-- fr:journal kind=finding scope=debug id=t8-1-resolved created=2026-12-16T16:21:11+00:00 state=fixed resolves=t8-1 -->
### t8-1-resolved · finding [fixed] · resolves t8-1: A hand commit deleting a whole merged feature was pushed

e5a9f0c9a6: vouch._why judges names with tree_of(QUIET) against merged features read from git (origin/fr and the tip); a deletion of any part of a merged feature is refused. Green: damage case p1.

<!-- fr:journal kind=finding scope=debug id=t8-2-resolved created=2026-12-16T16:21:27+00:00 state=fixed resolves=t8-2 -->
### t8-2-resolved · finding [fixed] · resolves t8-2: Frozen was judged from the local tip and the shared worktree's files, not origin/fr

e5a9f0c9a6: merge records come from read_git at origin/fr and the tip, never the worktree; any change to a merge record is refused (d-t8-frozen). Green: damage cases p2, p3, p6, p7, record-removed; test_another_sessions_uncommitted_files_do_not_unfreeze_a_feature.

<!-- fr:journal kind=finding scope=debug id=t8-3-resolved created=2026-12-16T16:21:46+00:00 state=fixed resolves=t8-3 -->
### t8-3-resolved · finding [fixed] · resolves t8-3: The Fr-Commit trailer is self-declared: amend, --trailer, -C and cherry-pick keep it

e5a9f0c9a6: fr vouches by refs/fr/made/<sha>, recorded after commit_paths, the change fragment, migrate-branch and the epic root commit, carried through replays and set-aside (d-t8-made). Green: p5-amended-fr-commit, p5-forged-trailer, test_a_commit_fr_made_is_published_whatever_it_touches.

<!-- fr:journal kind=finding scope=debug id=t8-4-resolved created=2026-12-16T16:22:04+00:00 state=fixed resolves=t8-4 -->
### t8-4-resolved · finding [fixed] · resolves t8-4: TOCTOU: the push sent refs/heads/fr by name after vetting, and hand commits take no lock

e5a9f0c9a6: _atomic_push sends <vetted sha>:refs/heads/fr, unforced (d-t8-sha-push). Green: test_what_lands_after_the_vetting_is_not_pushed; test_push_quiet pins the argv.

<!-- fr:journal kind=finding scope=debug id=t8-5-resolved created=2026-12-16T16:22:20+00:00 state=fixed resolves=t8-5 -->
### t8-5-resolved · finding [fixed] · resolves t8-5: Compute-only paths named FR_SPEC_FILE/FR_FEATURE_DIR for a feature (and on a fresh host a worktree) that does not exist

e5a9f0c9a6: per-feature answers are empty until the index holds the feature with a valid feature.yaml; the note names fr run start; the four skills and the fr-isolation explainer say what an empty answer means (d-t8-paths). Green: the three paths tests in test_quiet_reads_write_nothing.

<!-- fr:journal kind=finding scope=debug id=t8-6-resolved created=2026-12-16T16:22:34+00:00 state=fixed resolves=t8-6 -->
### t8-6-resolved · finding [fixed] · resolves t8-6: One stuck hand commit blocks every session on the host and the refusal gave no usable way out

e5a9f0c9a6: fr push --set-aside <sha> (vouch.set_aside), named with every refused sha in the refusal (d-t8-set-aside). Green: the three set_aside tests.

<!-- fr:journal kind=finding scope=debug id=t8-9-resolved created=2026-12-16T16:22:50+00:00 state=fixed resolves=t8-9 -->
### t8-9-resolved · finding [fixed] · resolves t8-9: A replay could rebase the branch before a later vetting refused

e5a9f0c9a6: on a rejection the pusher fetches and vets before any replay; the replay builds objects first and moves fr by compare-and-swap (d-t8-replay). Green: test_a_refusal_after_origin_moved_leaves_the_branch_as_it_was.

<!-- fr:journal kind=finding scope=debug id=t8-10-resolved created=2026-12-16T16:23:04+00:00 state=fixed resolves=t8-10 -->
### t8-10-resolved · finding [fixed] · resolves t8-10: The reads test accepted exit 2, run status was a usage error, and no fresh-host or deletion/record/forgery/race case existed

e5a9f0c9a6: the reads pass a real run id and require exit 0 or 1, on a host with and without the fr worktree (32 cases); deletion, record removal, forged trailer and the race are covered by the tests named above.

<!-- fr:journal kind=finding scope=debug id=ci-3 created=2026-12-16T16:31:25+00:00 state=fixed -->
### ci-3 · finding [fixed] · push_cmd's --set-aside default was typer's OptionInfo when called directly, and one quiet paths test still expected the would-be feature id

Caught by the bounded fast tier after e5a9f0c9a6: test_placement_drift.py::test_fr_push_refuses_a_drifted_branch and test_placement_quiet.py::test_settings_paths_prints_the_quiet_answers. Fixed with an Annotated option and the test's expectation; the five quiet push/paths files (120 tests) and the 8 scenarios that call settings paths pass locally.

<!-- fr:journal kind=finding scope=debug id=ci-4 created=2026-12-16T17:04:59+00:00 state=fixed -->
### ci-4 · finding [fixed] · CI after round 2: migrate-branch's carry commit was not recorded as fr's, and an empty FR_PLANS_DIR sent validate-plans.sh to the product's docs/fr/plans

Fixed in 9a07c43957: drift._carry records the sha it fast-forwards to; validate-plans.sh reads no plans directory under quiet or stealth when the answer is empty (test_under_quiet_the_validator_creates_no_fr_branch_or_worktree now plants a broken plan at the literal path and requires it unread). test_closeout_quiet's retry test records the commit it stands in for. Local: the four placement/closeout/vouch files (138) and the validator tests (35) pass.

<!-- fr:journal kind=finding scope=debug id=ci-5 created=2026-12-16T17:21:35+00:00 state=fixed -->
### ci-5 · finding [fixed] · CI: the bundled validator copy drifted, the validator test spelled docs/fr, dispatch-lifecycle.md needed its stamp

Fixed in 251bb34d95: packages/fr/src/fr/data/validate-plans.sh copied from scripts/, the test names ARTIFACT_ROOT, the page stamped (still true). test_closeout_run_clean, test_validate_plans_paths_read and the artifact-path tripwire pass locally.

<!-- fr:journal kind=finding scope=debug id=t8b-F1 created=2026-12-16T18:06:00+00:00 state=fixed -->
### t8b-F1 · finding [fixed] · made() vouched whatever HEAD was after fr's commit, so a hand commit landing in between was published

vouch.made now needs the exact sha. Committers that run git commit read fr_head before committing and call made_since(root, before), which records HEAD only when its one parent is that head. A hand commit landing just after (it sits at HEAD) or just before (it is fr's commit's parent) gets nothing recorded, and fr's commit is then vetted as a hand commit. Callers: artifacts/commit.py commit_paths, change/write.py, epic/root.py, placement/drift.py migrate-branch. drift's carry (move_branch.into) and the replay keep made(root, sha) with the sha they built. Tests: test_a_hand_commit_right_after_fr_commits_is_never_vouched (a post-commit hook commits in the window, through commit_paths), test_the_change_fragment_writer_vouches_for_no_one_elses_commit, test_made_since_records_only_the_commit_on_the_head_fr_read. Limit: a hand session that resets fr's commit away and commits onto the same parent is taken for fr's; that needs a rewind, not just a race.

<!-- fr:journal kind=finding scope=debug id=t8b-F2 created=2026-12-16T18:06:38+00:00 state=fixed -->
### t8b-F2 · finding [fixed] · set_aside ignored update-ref results: a second set-aside of one sha kept the old quarantine-was, and a failed move's rollback deleted an earlier set-aside's refs

vouch._quarantine plans checked writes and exact undos. quarantine/<sha> is created only when absent. quarantine-was/<sha> moves on to the new tip only when the new tip reaches the old one; otherwise the new tip goes under the first free quarantine-was/<sha>-<n>. _transaction applies them atomically with expected values and raises on failure. The rollback undoes only what this call wrote. Tests: test_setting_the_same_commit_aside_twice_keeps_every_tip_reachable, test_a_failed_set_aside_keeps_an_earlier_set_asides_refs.

<!-- fr:journal kind=finding scope=debug id=t8b-F3 created=2026-12-16T18:07:18+00:00 state=fixed -->
### t8b-F3 · finding [fixed] · prune dropped made refs a quarantine-was tip still reaches, so restoring it asked the operator to set aside fr's own commits

prune keeps every MADE ref that any refs/fr/quarantine-was/* reaches. Test: test_restoring_a_set_aside_tip_keeps_fr_s_own_commits_vouched (set aside, push and prune, reset to quarantine-was: only the hand commit is unvouched).

<!-- fr:journal kind=finding scope=debug id=t8b-F4 created=2026-12-16T18:07:56+00:00 state=fixed -->
### t8b-F4 · finding [fixed] · a hand commit adding a feature with no or an invalid feature.yaml, or one claiming a merged feature's branch, was published

_why reads the features at the pushed tip once (_seen, read_git per ref, cached per commit). A hand commit's feature must have a valid feature.yaml there, and its (branch, fork) must not be a merged feature's. Tests: test_a_hand_commit_needs_a_valid_feature_of_its_own[no-feature-yaml|unparseable|claims-a-merged-branch], test_an_unparseable_feature_yaml_in_an_unmerged_feature_is_refused, test_a_hand_commit_adding_a_valid_feature_is_published. Consequence: deleting an unmerged feature entirely by hand is now refused too (no feature.yaml at the tip).

<!-- fr:journal kind=finding scope=debug id=t8b-F6 created=2026-12-16T18:08:37+00:00 state=fixed -->
### t8b-F6 · finding [fixed] · say that an unforced push is fast-forward only, and differs from a lease only after a force-move backwards or a deletion

Stated in vouch.py's module docstring and in the fr-isolation explainer's push paragraph.

<!-- fr:journal kind=finding scope=debug id=t8b-F5 created=2026-12-16T18:11:00+00:00 state=open -->
### t8b-F5 · finding [open] · validate-plans.sh falls back to the product's docs/fr/plans when the placement is unknown

Pre-existing (t8 F5): with no answer from fr and a configuration branch present, FR_PLACEMENT_SEEN is unknown and the fallback stays.

<!-- fr:journal kind=finding scope=debug id=t8b-F5-resolved created=2026-12-16T18:12:08+00:00 state=open resolves=t8b-F5 tracked_by=derio-net/super-fr#2071 -->
### t8b-F5-resolved · finding [deferred → derio-net/super-fr#2071] · resolves t8b-F5: validate-plans.sh falls back to the product's docs/fr/plans when the placement is unknown

Deferred by t8, the orchestrator, in its hc review message of #2064 (F5: pre-existing, leave it, file it): #2071, Part of #1934.

<!-- fr:journal kind=finding scope=debug id=ci-6 created=2026-12-16T18:38:12+00:00 state=fixed -->
### ci-6 · finding [fixed] · the head read for made_since shadowed commit_paths' index snapshot, so a failed commit stopped restoring the index

Fixed in 1bc6bd87c1: the variable is fr_tip in all four committers. test_records_commit (21) and test_quiet_push_vouches (37) pass locally.
