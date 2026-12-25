<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-quiet-leftovers--quiet-leftovers

<!-- fr:journal kind=discovery scope=debug id=fetch-stderr-unproven created=2026-12-25T00:20:39+00:00 -->
### fetch-stderr-unproven · discovery · #2206: protection._fetch did not leak in the probe

It prints git's stderr unredacted, but git left the token out of its own connection error for an https URL. The missing redact() is plain in the code; a leak needs git or the remote to echo a credential.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-25T00:20:56+00:00 -->
### one-cause · ruled-out · The six members do not share one root cause

Three independent causes, in different code. (1) Absence is assumed, not established: _locate, usable_bytes, profiles_config and services _read_config take a path that is not there, or a clone that may lack fr-config, as no configuration (#2197, #2202, #2203). (2) ensure_artifacts_current runs the ordinary migration ahead of fr placement migrate-branch unless the marker says drifted; a fresh workspace's marker says quiet, so the cross-space profiles hop refuses before pre_split can carry the file (#2198). (3) Text from a repo file, a remote URL or git is printed without escaping or redaction (#2205, #2206). Fixing any one leaves the other two.

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-25T00:21:13+00:00 -->
### repro-1 · repro · All six members reproduce on main bbf7c89b (v11.5.2)

Throwaway probe on synthetic repos, run in the container. #2197: fresh quiet clone, located() gives absent paths for models, trackers and plan-config, load_models is {}, and an ENFORCED repo workflow is silently replaced by the shipped one. #2202: --single-branch clone of a quiet repo uses the product's workflow and whole profiles (secrets, ops, forge host), no refusal. #2203: stealth with no configuration clone, resolve_services answers the defaults with empty stderr. #2205: a dropped key holding ESC[2J reaches stderr raw. #2206: check_reachable, stealth _fetch and protection._check_origin print the token in the URL. #2198: the entry gate exits 2 before migrate-branch in case A (both exist) and case B (not on the default branch).

<!-- fr:journal kind=decision scope=debug id=fix-all-three created=2026-12-25T00:42:18+00:00 decided_by=operator -->
### fix-all-three · decision · Fix all three causes in this one PR

Asked because the batch was grouped as one root cause and has three. The operator chose: fix all three causes in this one PR, each with its own failing tests.

<!-- fr:journal kind=root-cause scope=debug id=cause-absence created=2026-12-25T06:23:54+00:00 -->
### cause-absence · root-cause · An absent file or worktree is taken as no configuration

Readers looked only at the working copy. With no fr-config checkout, no stealth clone, or a clone that lacks the fr-config ref, they answered the defaults (#2197, #2202, #2203). Fix: ConfigSpace.checked_out decides; without a checkout the fetched tip is read, and a repo clone that may be a quiet one refuses with the fetch to run. Pinned by tests/unit/test_config_never_reads_as_absent.py.

<!-- fr:journal kind=root-cause scope=debug id=cause-entry-hop created=2026-12-25T06:24:04+00:00 -->
### cause-entry-hop · root-cause · The entry migration runs before migrate-branch and refuses files it would carry

ensure_artifacts_current ran the ordinary migration on a branch from before quiet, and its cross-space hop refuses a product file that fr-config also holds or that main does not (#2198). Fix: the trigger leaves staleness to migrate-branch, an old file the branch only inherited is not its own, and an unchanged pipeline takes the default branch's text. Pinned by tests/unit/test_placement_pre_quiet_entry.py.

<!-- fr:journal kind=root-cause scope=debug id=cause-printed-text created=2026-12-25T06:24:13+00:00 -->
### cause-printed-text · root-cause · Text from a file, a remote URL or git is printed as it came

Dropped key names and validator values kept terminal controls (#2205); stealth and protection messages kept a credential of the tracking URL (#2206). Fix: escape_hidden and redact at the printing site; StealthRef.shown for messages, text for git. Pinned by tests/unit/test_printed_text_is_safe.py.

<!-- fr:journal kind=decision scope=debug id=followup-none created=2026-12-25T06:24:57+00:00 -->
### followup-none · decision · No manual work before or after the merge

Asked the operator what someone must change or check before the merge or after landing; the answer was: nothing, the tests and CI are enough. fr could not verify the claim, because the three root-cause entries were recorded between the answer and this entry, so it is not marked as answered by the operator.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · An inherited product .fr/ file that fr-config changed since blocks every command (#2198 case B)

An inherited product .fr/ file that fr-config changed since blocks every command (#2198 case B).

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Stealth with no configuration branch was refused by load_repo_models and validate-plans.sh

Stealth with no configuration branch was refused by load_repo_models and validate-plans.sh.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Lenient callers in a partial repo clone dropped tracking none and the declared forge

Lenient callers in a partial repo clone dropped tracking none and the declared forge.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · More messages printed the tracking URL's credentials

More messages printed the tracking URL's credentials.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · A harness, tier or model name could reach the terminal raw

A harness, tier or model name could reach the terminal raw.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · fr validate artifacts and _carried took a missing fr-config worktree for no file

fr validate artifacts and _carried took a missing fr-config worktree for no file.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · validate-plans.sh silently used the default format in a shallow clone or with no fr

validate-plans.sh silently used the default format in a shallow clone or with no fr.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · left_behind compared only the working tree

left_behind compared only the working tree.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · Every forge lookup under stealth with no clone asked the network

Every forge lookup under stealth with no clone asked the network.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · The refusal for a changed old file never named migrate-branch

The refusal for a changed old file never named migrate-branch.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · Two docs stamps were not true

Two docs stamps were not true.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · fr validate artifacts judged fetched profiles by a directory with no origin

fr validate artifacts judged fetched profiles by a directory with no origin.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · The refusal named migrate-branch for files that command does not propose

The refusal named migrate-branch for files that command does not propose.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · A fetched configuration file that is not UTF-8 crashed fr validate artifacts

A fetched configuration file that is not UTF-8 crashed fr validate artifacts.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · A kept forge type could send fr to another host

A kept forge type could send fr to another host.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · Five remedies named a tracking ref with the credentials cut out

Five remedies named a tracking ref with the credentials cut out.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r17 · finding [open] (reviewer: in scope) · drift._push_stealth printed git's push error unmasked

drift._push_stealth printed git's push error unmasked.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · The cache descriptions in degraded.py were on the wrong names

The cache descriptions in degraded.py were on the wrong names.

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · Git's could-not-read-Password error still printed the token at sibling sites

Git's could-not-read-Password error still printed the token at sibling sites.

<!-- fr:journal kind=finding scope=debug id=d-r20 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r20 · finding [open] (reviewer: in scope) · acceptance/amend.py fetch_default returned git's stderr unmasked

acceptance/amend.py fetch_default returned git's stderr unmasked.

<!-- fr:journal kind=finding scope=debug id=d-r21 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r21 · finding [open] (reviewer: in scope) · fr docs check failed: two pages covering amend.py had no stamp

fr docs check failed: two pages covering amend.py had no stamp.

<!-- fr:journal kind=finding scope=debug id=d-r22 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r22 · finding [open] (reviewer: in scope) · acceptance/pin.py printed a token that insteadOf adds

acceptance/pin.py printed a token that insteadOf adds.

<!-- fr:journal kind=finding scope=debug id=d-r23 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r23 · finding [open] (reviewer: in scope) · A git call that times out printed its URL with the token

A git call that times out printed its URL with the token.

<!-- fr:journal kind=finding scope=debug id=d-r24 created=2026-12-25T08:44:28+00:00 state=open review_scope=out -->
### d-r24 · finding [open] (reviewer: out of scope) · fr isolation status --push-check prints git remote -v with a token

fr isolation status --push-check prints git remote -v with a token.

<!-- fr:journal kind=finding scope=debug id=d-r25 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r25 · finding [open] (reviewer: in scope) · docs/stations.md still said a clone without the worktree checks no profiles

docs/stations.md still said a clone without the worktree checks no profiles.

<!-- fr:journal kind=finding scope=debug id=d-r26 created=2026-12-25T08:44:28+00:00 state=open review_scope=out -->
### d-r26 · finding [open] (reviewer: out of scope) · fr triage state fetch prints the --remote URL with its token

fr triage state fetch prints the --remote URL with its token.

<!-- fr:journal kind=finding scope=debug id=d-r27 created=2026-12-25T08:44:28+00:00 state=open review_scope=in -->
### d-r27 · finding [open] (reviewer: in scope) · Four more state-ref refusals printed the --remote URL with its token

Four more state-ref refusals printed the --remote URL with its token.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-25T08:44:28+00:00 -->
### review-1 · review · Eight review rounds: 27 findings, none left open

Each round was a new independent reviewer, because fr reissues the review when the code changes. Rounds one to seven raised d-r1 to d-r27: 25 in scope, all fixed, and d-r24 and d-r26 out of scope. Round eight (QuietLeftoversReviewEight, on e13cbf735a) raised nothing. The declared follow-up (none) was accepted in every round.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: An inherited product .fr/ file that fr-config changed since blocks every command (#2198 case B)

quiet_owns asks the same inherited-only question as the moved kinds. Pinned by test_a_config_file_the_configuration_branch_changed_since.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Stealth with no configuration branch was refused by load_repo_models and validate-plans.sh

A branch known to be absent declares nothing; only an unknown answer refuses. Pinned by test_stealth_with_no_configuration_branch_has_no_models and test_the_plan_validator_under_stealth_tells_no_branch_from_no_clone.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Lenient callers in a partial repo clone dropped tracking none and the declared forge

Services that are off, and a forge type for the origin's own host, are kept. Pinned by test_a_lenient_caller_keeps_what_only_restricts.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: More messages printed the tracking URL's credentials

shown_ref and command_ref at every named site; a command never holds a masked URL, for that names another clone. Pinned by the privacy, workspace, parse_ref, move-command and command_ref tests in test_printed_text_is_safe.py. The sites in isolation/local.py, isolation/types.py and artifacts/paths.py are changed the same way with no test of their own.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: A harness, tier or model name could reach the terminal raw

parse_models refuses a name that does not print, escaped. Pinned by test_a_models_name_that_does_not_print_is_refused_escaped.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: fr validate artifacts and _carried took a missing fr-config worktree for no file

Both read the fetched branch where there is no checkout. Pinned by test_a_fresh_clone_validates_the_fetched_configuration and test_a_fresh_clone_knows_a_file_that_was_carried.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: validate-plans.sh silently used the default format in a shallow clone or with no fr

It reads the fetched format when fr cannot name the placement, and says that a partial clone may lack it. Pinned by two test_the_plan_validator tests.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: left_behind compared only the working tree

HEAD must hold the merge base's bytes too. Pinned by test_a_committed_change_is_the_branchs_even_when_the_file_was_put_back.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: Every forge lookup under stealth with no clone asked the network

The answer is kept until forget() or a fetch. Pinned by test_the_tracking_repo_is_asked_once.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: The refusal for a changed old file never named migrate-branch

Both refusals name it under quiet. Pinned by test_a_changed_profiles_file_still_stops_every_other_command.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: Two docs stamps were not true

docs/reference/dispatch-lifecycle.md and docs/explainers/fr-triage.md are edited and their stamps removed.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: fr validate artifacts judged fetched profiles by a directory with no origin

The temporary copy gets the product's origin without credentials. Pinned by test_the_fetched_profiles_are_judged_by_the_products_origin.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: The refusal named migrate-branch for files that command does not propose

Only the profiles file names it; the others name a pull request to the configuration branch. Pinned by test_a_config_file_the_configuration_branch_changed_since[changed].

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: A fetched configuration file that is not UTF-8 crashed fr validate artifacts

It is reported like any other. Pinned by test_a_fetched_file_that_is_not_utf8_is_reported.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: A kept forge type could send fr to another host

For a known host only its own type is kept. Pinned by test_a_lenient_caller_takes_no_other_forge_for_a_known_host.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: Five remedies named a tracking ref with the credentials cut out

They use command_ref, and carried_state says when only the credentials differ. Pinned by test_two_refs_that_differ_in_credentials_are_not_told_apart_by_down; the five call sites are changed with no test of each.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r17 -->
### d-r17-resolved · finding [fixed] · resolves d-r17: drift._push_stealth printed git's push error unmasked

Pinned by test_a_failed_copy_to_the_tracking_repo_holds_no_credential.

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: The cache descriptions in degraded.py were on the wrong names

Moved.

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: Git's could-not-read-Password error still printed the token at sibling sites

URL credentials are masked at every git seam. Pinned by test_what_git_says_of_a_refused_token_never_holds_it, against a server that answers 401.

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r20 -->
### d-r20-resolved · finding [fixed] · resolves d-r20: acceptance/amend.py fetch_default returned git's stderr unmasked

Masked. Pinned by the acceptance case of the same test.

<!-- fr:journal kind=finding scope=debug id=d-r21-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r21 -->
### d-r21-resolved · finding [fixed] · resolves d-r21: fr docs check failed: two pages covering amend.py had no stamp

Both are stamped; the check is clean.

<!-- fr:journal kind=finding scope=debug id=d-r22-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r22 -->
### d-r22-resolved · finding [fixed] · resolves d-r22: acceptance/pin.py printed a token that insteadOf adds

Masked. Pinned by test_the_pin_lookup_holds_no_token_that_insteadof_adds.

<!-- fr:journal kind=finding scope=debug id=d-r23-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r23 -->
### d-r23-resolved · finding [fixed] · resolves d-r23: A git call that times out printed its URL with the token

Masked in git_answer, gitseam._run and git_ok. Pinned by test_a_git_call_that_times_out_is_named_without_the_credential.

<!-- fr:journal kind=finding scope=debug id=d-r24-resolved created=2026-12-25T08:44:28+00:00 state=open resolves=d-r24 out_of_scope=true -->
### d-r24-resolved · finding [out-of-scope] · resolves d-r24: fr isolation status --push-check prints git remote -v with a token

Older than this branch. The fix is in the branch already (one line, with a test), under the batch's instruction to fix small findings here; the operator is asked about it next.

<!-- fr:journal kind=finding scope=debug id=d-r25-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r25 -->
### d-r25-resolved · finding [fixed] · resolves d-r25: docs/stations.md still said a clone without the worktree checks no profiles

The page is edited and its stamp removed.

<!-- fr:journal kind=finding scope=debug id=d-r26-resolved created=2026-12-25T08:44:28+00:00 state=open resolves=d-r26 out_of_scope=true -->
### d-r26-resolved · finding [out-of-scope] · resolves d-r26: fr triage state fetch prints the --remote URL with its token

Older than this branch. The fix is in the branch already (one line, with a test), under the batch's instruction to fix small findings here; the operator is asked about it next.

<!-- fr:journal kind=finding scope=debug id=d-r27-resolved created=2026-12-25T08:44:28+00:00 state=fixed resolves=d-r27 -->
### d-r27-resolved · finding [fixed] · resolves d-r27: Four more state-ref refusals printed the --remote URL with its token

Masked in every message of state_ref.py. Pinned by test_no_refusal_holds_the_remotes_credential.

<!-- fr:journal kind=finding scope=debug id=d-r24-resolved-2 created=2026-12-25T09:02:25+00:00 state=fixed resolves=d-r24 answered_by=operator -->
### d-r24-resolved-2 · finding [fixed] · resolves d-r24: fr isolation status --push-check prints git remote -v with a token

The operator chose to keep the fix here: push_check masks URL credentials. Pinned by test_push_check_lists_the_remotes_without_a_credential.

<!-- fr:journal kind=finding scope=debug id=d-r26-resolved-2 created=2026-12-25T09:02:40+00:00 state=fixed resolves=d-r26 answered_by=operator -->
### d-r26-resolved-2 · finding [fixed] · resolves d-r26: fr triage state fetch prints the --remote URL with its token

The operator chose to keep the fix here: the command and state_ref.py name the remote without its credentials. Pinned by test_triage_state_fetch_names_the_remote_without_its_credential and test_the_state_refs_remote_is_named_without_its_credential.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-25T09:51:06+00:00 -->
### review-2 · review · Ninth review, on ab46ac6e41: no findings

CI found a fixture whose plan-config.yaml held only a comment; it was changed. QuietLeftoversReviewNine reviewed the new head and raised nothing: that file was already invalid wherever fr looked at it. The follow-up (none) was accepted.

<!-- fr:journal kind=review scope=debug id=review-3 created=2026-12-25T09:58:41+00:00 -->
### review-3 · review · Tenth review, on the merge of main (c333f0cb7a): no findings

QuietLeftoversReviewTen looked for semantic conflicts with v11.7.0 and raised nothing. The follow-up (none) was accepted.
