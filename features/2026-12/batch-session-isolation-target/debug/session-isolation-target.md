<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-session-isolation-target--session-isolation-target

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-25T03:33:22+00:00 -->
### repro-1 · repro · Both members reproduce

#2069: a repo with no devcontainer profile, FR_ISOLATION_TARGET unset: fr isolation up refuses; no host or repo setting exists, and hc run gives a new terminal the hc server's environment. #2067: the exact eval form was run in interactive bash 5.3 and zsh 5.9 with stub harnesses: an alias added its flag and a function replaced the binary, for claude, opencode and omp.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-2067 created=2026-12-25T03:33:34+00:00 -->
### root-cause-2067 · root-cause · The launch line names the harness as a bare word

hc_session.shell_line builds the line run by an interactive shell, so alias and function lookup come before PATH. With 'command' before the harness word all 12 combinations (2 shells, 3 harnesses, alias and function) ran the PATH binary with fr's exact argv.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-2069 created=2026-12-25T03:33:45+00:00 -->
### root-cause-2069 · root-cause · The isolation mode can only come from the process environment

isolation_cmd._target and ops.placement._creation_mode read the external marker, FR_ISOLATION_TARGET, then the cloud default. No host file is read, so a session started by hc, which does not inherit the driver's environment, cannot learn the choice.

<!-- fr:journal kind=decision scope=debug id=scope-both-causes created=2026-12-25T06:21:32+00:00 decided_by=operator -->
### scope-both-causes · decision · Fix both causes in one PR

Two causes were found; the operator chose to fix both here.

<!-- fr:journal kind=decision scope=debug id=setting-in-hosts-yaml created=2026-12-25T06:22:19+00:00 -->
### setting-in-hosts-yaml · decision · The setting is isolation: in hosts.yaml

Chosen by the operator in the same form as scope-both-causes (fr counts one entry per answered form). isolation: worktree | devcontainer in the host file. FR_ISOLATION_TARGET wins over it. S4-D (#2188) reads the same key.

<!-- fr:journal kind=decision scope=debug id=named-profile-refused created=2026-12-25T06:22:29+00:00 -->
### named-profile-refused · decision · A host worktree default never answers a named profile

Chosen in the same form. With isolation: worktree on the host, fr isolation up --profile <p> is refused; with no profile named and profiles in the repo, the host worktree is used and stderr says no profile's access applies.

<!-- fr:journal kind=decision scope=debug id=followup-none created=2026-12-25T06:22:41+00:00 -->
### followup-none · decision · No step before merge or after landing

Chosen in the same form. Hosts without the key behave as before; tests run the launch line in real bash and zsh.

<!-- fr:journal kind=finding scope=debug id=fix-2069 created=2026-12-25T06:32:50+00:00 state=fixed -->
### fix-2069 · finding [fixed] · hosts.yaml's isolation: picks the mode of a new workspace

fr.isolation.mode.creation_mode is the one answer (variable, host file, cloud default, devcontainer) for fr isolation up, fr run start and the gates. Pinned by tests/unit/test_isolation_host_setting.py, red before the change.

<!-- fr:journal kind=finding scope=debug id=fix-2067 created=2026-12-25T06:33:03+00:00 state=fixed -->
### fix-2067 · finding [fixed] · The launch line runs the harness program

hc_session.shell_line puts command before the argv; the hand commands do too. Pinned by tests/unit/test_hc_command_resolution.py in real interactive bash and zsh, red before the change.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-25T06:56:16+00:00 state=open review_scope=out -->
### d-r6 · finding [open] (reviewer: out of scope) · The plain herdr restart still types a bare claude, and prints a bare omp

fr_herdr/restart.py:545,622 types claude ... --resume into the interactive shell when the pane has no name or the name is taken; omp.py:270 prints a bare omp command for the operator. Aliases and functions still change both. Raised by IsolationTargetReview, not caused by this change.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-25T06:56:44+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · batch adopt (isolation/adopt.py:37-43) ignores the recorded mode, so with `isolation: worktree` it silently turns an existing devcontainer workspace into a host worktree

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-25T06:57:28+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · on an existing host worktree, the refusal's advice `FR_ISOLATION_TARGET=devcontainer` with `--profile X` exits 0 with profile=host: a silent downgrade (hostworktree.py:94-103)

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-25T06:58:10+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · the `command` prefix in hc_restart.hand_command (hc_restart.py:184) is untested: removing it fails no test

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-25T06:58:53+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · docs/stations.md says a bad host file stops only `up` and `run start`; it also stops `gc`, `verify-merge` on a reaped branch and batch adopt

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-25T06:59:32+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · the fr-brainstorming skill's no-profile HARD STOP exemption, the .claude/rules mirror and AGENTS.md still name only FR_ISOLATION_TARGET, not the hosts.yaml setting

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-25T07:01:48+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: batch adopt (isolation/adopt.py:37-43) ignores the recorded mode, so with `isolation: worktree` it silently turns an existing devcontainer workspace into a host worktree

enter_workspace resumes a recorded workspace through the backend of its recorded mode. Test: test_adopt_resumes_a_workspace_in_the_mode_it_was_made_in.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-25T07:02:09+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: on an existing host worktree, the refusal's advice `FR_ISOLATION_TARGET=devcontainer` with `--profile X` exits 0 with profile=host: a silent downgrade (hostworktree.py:94-103)

A host worktree refuses a named profile unless this process chose worktree mode itself; on an existing one the message says to remove it first. Test: test_asking_for_a_devcontainer_never_resumes_a_host_worktree_as_one.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-25T07:02:31+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: the `command` prefix in hc_restart.hand_command (hc_restart.py:184) is untested: removing it fails no test

test_a_relaunch_that_stops_at_a_dialog_is_a_failure_with_the_hand_command now asserts the prefix.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-25T07:02:55+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: docs/stations.md says a bad host file stops only `up` and `run start`; it also stops `gc`, `verify-merge` on a reaped branch and batch adopt

The page names every command that must pick a mode; adopt now reads the file only for a new workspace.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-25T07:03:17+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: the fr-brainstorming skill's no-profile HARD STOP exemption, the .claude/rules mirror and AGENTS.md still name only FR_ISOLATION_TARGET, not the hosts.yaml setting

All three name the host file key; the mirrors are regenerated.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-25T07:07:24+00:00 state=fixed resolves=d-r6 answered_by=operator -->
### d-r6-resolved · finding [fixed] · resolves d-r6: The plain herdr restart still types a bare claude, and prints a bare omp

The operator chose to fix it here. The plain herdr restart types command claude ..., and the omp by-hand line starts with command.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-25T07:20:06+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · A host-worktree record whose directory is gone makes `up --profile` refuse with a false reason ("None says `isolation: worktree`", or blames a host file that says devcontainer), and its FR_ISOLATION_TARGET=devcontainer remedy loops; hosts without the key are affected, no test

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-25T07:20:27+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: A host-worktree record whose directory is gone makes `up --profile` refuse with a false reason ("None says `isolation: worktree`", or blames a host file that says devcontainer), and its FR_ISOLATION_TARGET=devcontainer remedy loops; hosts without the key are affected, no test

The guard judges by the record, whether or not its directory is there, and names `fr isolation down`; the host file is named only when it chose the mode. Tests: test_a_record_whose_worktree_is_gone_is_refused_for_what_it_is, test_a_host_that_says_devcontainer_is_not_said_to_leave_profiles_out.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-25T07:20:50+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · Hosts without the key do change: a named profile on an existing host worktree is now refused; the change fragment omits it and the "behave as before" reason is inaccurate (no follow-up action owed)

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-25T07:21:12+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: Hosts without the key do change: a named profile on an existing host worktree is now refused; the change fragment omits it and the "behave as before" reason is inaccurate (no follow-up action owed)

The change fragment and docs/explainers/fr-isolation.md say it. The followup's answer (nothing owed) stands; its reason is corrected here: hosts without the key change in this one refusal only.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-25T07:21:33+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · docs/herdr-control-sessions.md:282 still says the report names `claude attach <id>`; it now prints `command claude attach <id>`

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-25T07:21:52+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: docs/herdr-control-sessions.md:282 still says the report names `claude attach <id>`; it now prints `command claude attach <id>`

The page names the printed command.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-25T07:27:51+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · stale host-worktree refusal still advises "Omit --profile to go on in it", which fails with git's "missing but already registered worktree" when the directory was deleted; the test uses a path git never registered

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-25T07:28:14+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: stale host-worktree refusal still advises "Omit --profile to go on in it", which fails with git's "missing but already registered worktree" when the directory was deleted; the test uses a path git never registered

Only `down` is offered when the directory is gone; the test now deletes a worktree git really made.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-25T07:28:37+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · docstrings in run/workspace.py:70, isolation/routing.py:3, adopt.py:27 and external.py:76 still say FR_ISOLATION_TARGET alone selects the backend

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-25T07:28:59+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: docstrings in run/workspace.py:70, isolation/routing.py:3, adopt.py:27 and external.py:76 still say FR_ISOLATION_TARGET alone selects the backend

All four name fr.isolation.mode.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-25T07:29:22+00:00 state=open review_scope=out -->
### d-r12 · finding [open] (reviewer: out of scope) · after gc reaps the record of a deleted worktree, `up` fails on the leftover git registration and `down` finds no workspace, so the branch is stuck until `git worktree prune`

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-25T07:29:43+00:00 state=open resolves=d-r12 out_of_scope=true -->
### d-r12-resolved · finding [out-of-scope] · resolves d-r12: after gc reaps the record of a deleted worktree, `up` fails on the leftover git registration and `down` finds no workspace, so the branch is stuck until `git worktree prune`

True on main too: this change does not touch gc, reaping or the worktree add.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-25T07:35:13+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · docs/explainers/fr-isolation.md:40-42 and docs/stations.md:184-185 say a host worktree always refuses a named profile, but with FR_ISOLATION_TARGET=worktree (or the cloud default) it is accepted; state the exception

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-25T07:35:32+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: docs/explainers/fr-isolation.md:40-42 and docs/stations.md:184-185 say a host worktree always refuses a named profile, but with FR_ISOLATION_TARGET=worktree (or the cloud default) it is accepted; state the exception

Both pages state the exceptions.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-25T07:35:52+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · the vanished-worktree test claims the profile is entered after `down` but only checks _up_target's type, so it would pass if `down` left git's registration behind; assert the registration is gone

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-25T07:36:11+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: the vanished-worktree test claims the profile is entered after `down` but only checks _up_target's type, so it would pass if `down` left git's registration behind; assert the registration is gone

The test asserts git no longer lists the worktree after `down`.

<!-- fr:journal kind=review scope=debug id=review-debug created=2026-12-25T07:38:36+00:00 -->
### review-debug · review · Independent review of the final head: nothing raised

IsolationTargetReviewFive read origin/main...HEAD at f5e0c8fd97, the declaration included, and raised none. Four earlier reviews of earlier heads raised d-r1 to d-r14: d-r6 was fixed on the operator's word, d-r12 is out of scope, the rest are fixed.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved-2 created=2026-12-25T07:39:55+00:00 state=open resolves=d-r12 tracked_by=https://github.com/derio-net/super-fr/issues/2237 -->
### d-r12-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2237] · resolves d-r12: after gc reaps the record of a deleted worktree, `up` fails on the leftover git registration and `down` finds no workspace, so the branch is stuck until `git worktree prune`

Filed at deliver as https://github.com/derio-net/super-fr/issues/2237.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-25T08:21:36+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · docs/herdr-control-sessions.md:66 (last commit) says the launch line "starts with `command`", but it starts with `p=$(<brief) && command …` (hc_session.py:160); the wording it replaced was correct

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-25T08:21:58+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: docs/herdr-control-sessions.md:66 (last commit) says the launch line "starts with `command`", but it starts with `p=$(<brief) && command …` (hc_session.py:160); the wording it replaced was correct

The page says the line runs the harness through command.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-25T08:22:19+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · docs/stations.md:187-189 gives a closed list ("Those are") of commands that stop on a bad host file, but omits `fr triage batch adopt` (adopt.py:53) and the ops/tester gates, which also stop

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-25T08:22:39+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: docs/stations.md:187-189 gives a closed list ("Those are") of commands that stop on a bad host file, but omits `fr triage batch adopt` (adopt.py:53) and the ops/tester gates, which also stop

The page states the rule (each command that must pick a mode) and gives examples, adopt among them.

<!-- fr:journal kind=review scope=debug id=review-debug-final created=2026-12-25T08:26:34+00:00 -->
### review-debug-final · review · Independent review of the final head: nothing raised

IsolationTargetReviewSeven read origin/main...HEAD at 8eed3f4ef9, the declaration included, and raised none. Six earlier reviews of earlier heads raised d-r1 to d-r16: d-r6 was fixed on the operator's word, d-r12 is filed as derio-net/super-fr#2237, the rest are fixed.
