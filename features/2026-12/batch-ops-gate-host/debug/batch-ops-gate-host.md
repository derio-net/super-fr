<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ops-gate-host--batch-ops-gate-host

<!-- fr:journal kind=repro scope=debug id=repro-all created=2026-12-25T10:39:09+00:00 -->
### repro-all · repro · All six defects reproduce at d4de945588

Throwaway script against the worktree. #2094: a checkout declaring forge gitlab at gitlab.example.invalid, origin group/sub/project: ops_gate_cmd._forge gives RealGhClient, client_for(root) gives RealGlabClient. #2204: with profiles_config raising, ops_profiles answers [] and in_ops_profile False with container evidence. #2211: ops.yaml of 300,000 list items took 3.5 s before the 1,000,000 character refusal. #2225: a file added only in a hand merge commit is gone after Worktree.rebase_onto, which reports success. #1899 and #2195: read in the source (Gate.remote defaults to None and approve_remote returns; run_cmd and closeout print no --gate).

<!-- fr:journal kind=root-cause scope=debug id=rc-2094 created=2026-12-25T10:39:25+00:00 -->
### rc-2094 · root-cause · #2094: the client is chosen from a rebuilt bare URL, not from the checkout

ops_gate_cmd._forge(https://host/repo) calls client_for_url, which has no MR path to read and answers github for a self-hosted GitLab. tester_cmd and ops_cmd._post_merge_forge do the same. The checkout is in hand, and client_for reads its declared forge. After selection, RealGlabClient.pr_view and the other gate reads raise UnsupportedForgeOperation, which is not in FORGE_ERRORS, so the command would still end in a traceback.

<!-- fr:journal kind=root-cause scope=debug id=rc-1899 created=2026-12-25T10:39:41+00:00 -->
### rc-1899 · root-cause · #1899: Gate.remote is optional and None means no question

approve_remote returns when remote is None. batch_closeout.execute is gone on main, so only the Gate half remains. Both commands pass a gate today.

<!-- fr:journal kind=root-cause scope=debug id=rc-2195 created=2026-12-25T10:40:02+00:00 -->
### rc-2195 · root-cause · #2195: two printers build the command by hand

_closeout_handoff_lines (run_cmd) and devops_brief (run/closeout) print fr ops gate --run <id> with no unit; a planless run is served only --gate ops-pre.

<!-- fr:journal kind=root-cause scope=debug id=rc-2204 created=2026-12-25T10:40:19+00:00 -->
### rc-2204 · root-cause · #2204: ops_profiles turns any read error into an empty list

Its callers cannot tell no ops profile from an unread file, so _require_ops_profile and _profile give the wrong remedy.

<!-- fr:journal kind=root-cause scope=debug id=rc-2211 created=2026-12-25T10:40:36+00:00 -->
### rc-2211 · root-cause · #2211: _compose parses the text before load_foreign bounds it

_ops_yaml_data, _step_blocks and _runbook call plain yaml.compose first (or only), so the size and node limits come after the cost.

<!-- fr:journal kind=root-cause scope=debug id=rc-2225 created=2026-12-25T10:40:55+00:00 -->
### rc-2225 · root-cause · #2225: the replay drops merge commits without looking at their own content

rebase_onto runs git rebase --no-rebase-merges: a merge commit's change against its automatic merge is replayed nowhere and nothing reports it.

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting created=2026-12-25T10:41:12+00:00 state=open review_scope=out -->
### gitlab-gate-acting · finding [open] (reviewer: out of scope) · GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

RealGlabClient declares pr_checks, pr_required_checks, edit_pr_labels, viewer_login, list_issue_comments, comment_pr, edit_issue_comment, label_events, repo_permission, open_pr_for_head and pr_create unsupported. Selecting the right client does not add them. #2094 asks for the whole GitLab delivery lifecycle; proving it needs a live GitLab.

<!-- fr:journal kind=finding scope=debug id=bare-url-callers created=2026-12-25T10:41:33+00:00 state=open review_scope=out -->
### bare-url-callers · finding [open] (reviewer: out of scope) · gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

fr gate pass, fr gate backfill, fr release status and the planless Definition of Done call client_for_url(https://host/repo) with a checkout in hand, so a self-hosted GitLab reads as GitHub there too. Those files are outside this batch's area.

<!-- fr:journal kind=decision scope=debug id=scope-answers created=2026-12-25T10:48:38+00:00 decided_by=operator -->
### scope-answers · decision · Fix all six causes in one PR; #2094 is client selection, the MR read and an early refusal

The operator answered one form: fix all six in one PR; #2094 covers selection, the merge request read for the preview, and a refusal by name before --yes acts; file gitlab-gate-acting and bare-url-callers as follow-ups; no manual step before the merge or after landing.

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting-resolved created=2026-12-25T10:52:20+00:00 state=open resolves=gitlab-gate-acting out_of_scope=true answered_by=operator -->
### gitlab-gate-acting-resolved · finding [out-of-scope] · resolves gitlab-gate-acting: GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

The operator chose to file it as a follow-up issue (scope-answers).

<!-- fr:journal kind=finding scope=debug id=bare-url-callers-resolved created=2026-12-25T10:52:35+00:00 state=open resolves=bare-url-callers out_of_scope=true answered_by=operator -->
### bare-url-callers-resolved · finding [out-of-scope] · resolves bare-url-callers: gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

The operator chose to file it as a follow-up issue (scope-answers).

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting-resolved-2 created=2026-12-25T10:53:02+00:00 state=open resolves=gitlab-gate-acting tracked_by=https://github.com/derio-net/super-fr/issues/2242 -->
### gitlab-gate-acting-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2242] · resolves gitlab-gate-acting: GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

Filed at deliver as https://github.com/derio-net/super-fr/issues/2242.

<!-- fr:journal kind=finding scope=debug id=bare-url-callers-resolved-2 created=2026-12-25T10:53:02+00:00 state=open resolves=bare-url-callers tracked_by=https://github.com/derio-net/super-fr/issues/2243 -->
### bare-url-callers-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2243] · resolves bare-url-callers: gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

Filed at deliver as https://github.com/derio-net/super-fr/issues/2243.

<!-- fr:journal kind=decision scope=debug id=six-causes-one-pr created=2026-12-25T11:09:42+00:00 -->
### six-causes-one-pr · decision · Six independent causes, fixed together on the operator's answer

The batch assumed one cause; the investigation found six (rc-2094, rc-1899, rc-2195, rc-2204, rc-2211, rc-2225). The operator chose to fix all six in one PR (scope-answers).

<!-- fr:journal kind=finding scope=debug id=fix-2094 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2094 · finding [fixed] (reviewer: in scope) · fr ops gate, fr tester gate and the post-merge ops check use the checkout's forge

hostclient.client_for_repo chooses the client from the checkout and keeps a GitHub Enterprise host. RealGlabClient.pr_view reads one merge request with its exact head. --yes refuses before the first stage, naming the operations the adapter lacks, taken from the gate's own protocol. Writes that relied on pr_view failing on GitLab now ask for edit_pr_labels first. Tests: test_ops_gate_host.py, test_real_glabclient.py.

<!-- fr:journal kind=finding scope=debug id=fix-1899 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-1899 · finding [fixed] (reviewer: in scope) · Gate.remote is required

A caller that passes no remote-write gate is a TypeError. Test: test_a_gate_cannot_be_built_without_its_remote_write_gate.

<!-- fr:journal kind=finding scope=debug id=fix-2195 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2195 · finding [fixed] (reviewer: in scope) · The hand-off and the brief print a command the run is served

run/closeout.ops_commands is the one place the commands are written; fr gate pass's refusal uses it too. A planless run with only post-merge ops is handed fr pickup, whose brief names its post-merge commands. Tests: test_ops_gate_host.py.

<!-- fr:journal kind=finding scope=debug id=fix-2204 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2204 · finding [fixed] (reviewer: in scope) · A failed profile read is named

ops_profiles raises ProfilesUnreadError; apply, attest, prove, seal and the gate refuse with it, status warns with it. Tests: test_ops_gate_host.py.

<!-- fr:journal kind=finding scope=debug id=fix-2211 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2211 · finding [fixed] (reviewer: in scope) · Every op carrier is bounded before it is parsed

yamlio.compose_foreign applies load_foreign's limits to the node tree; ops.yaml, phase files and the runbook use it. Tests: test_ops_load.py.

<!-- fr:journal kind=finding scope=debug id=fix-2225 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2225 · finding [fixed] (reviewer: in scope) · Stage 3 refuses a merge commit with a change of its own

rebase_onto compares each merge commit in the replay range with git's own merge (git show --remerge-diff) and refuses before the rebase, naming the commit, the files and the remedy. Tests: test_ops_gate_records.py.
