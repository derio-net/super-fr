<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-forge-writes--forge-writes

<!-- fr:journal kind=discovery scope=plan id=fw-fake-read-file-at-ref created=2026-12-25T12:24:06+00:00 phase=1 -->
### fw-fake-read-file-at-ref · discovery · FakeGhClient gained read_file_at_ref so commands can read a repo's .fr/triage.yaml (phase 1)

trusted_accounts reads pr_authors through reviewed_config, which calls read_file_at_ref on any client that does not declare it unsupported. The fake lacked it, so every gate CLI test would crash. It now serves remote_tree at HEAD (404 for any other ref, so no fr-config switch is ever found) and does not log the call.

<!-- fr:journal kind=discovery scope=plan id=fw-move-lock-body-errors created=2026-12-25T12:24:06+00:00 phase=1 -->
### fw-move-lock-body-errors · discovery · _move_lock and replacement_scope_lock judged their body's errors as the take's (phase 1)

Both wrapped the yield in the try that turns lock errors into TriageError, so an OSError (now caught for R3) from the move or the replacement would read as a lock failure. Both now take the lock in an ExitStack first and yield outside the judging try.

<!-- fr:journal kind=discovery scope=plan id=fw-tests-updated created=2026-12-25T12:24:06+00:00 phase=1 -->
### fw-tests-updated · discovery · Existing tests updated where the behaviour is new (phase 1)

test_debt_render: `mytoken=3` is now masked (R9). test_triage_login_sites: a bare `GitHub-Actions` is no longer the debt bot (R10). test_acceptance_scaffold_publish: the bot's comment counts only by account type. test_triage_exit_gates_drive p3_r2: an unreadable driver policy now refuses the claim too (R1). test_gatebackfill_trackers / closes: owned_owed_key and holders_by_key take a set of logins, so ME became frozenset({ME}).

<!-- fr:journal kind=finding scope=plan id=fw-fragment-needs-origin-fr created=2026-12-25T12:24:06+00:00 phase=1 state=open review_scope=in -->
### fw-fragment-needs-origin-fr · finding [open] (reviewer: in scope) · check-change-fragment.py reads origin/fr, so it fails until the fr branch is pushed (phase 1)

change.yaml is written and committed on the local fr worktree (bump: patch). The check reads refs/remotes/origin/fr and still reports it missing; this executor may not push, so delivery must push fr before the check can pass.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a one-alternative regex change and its comment; nothing beside it to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

each reader now calls logins.matches; acceptance_cmd._login was removed in the green step

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

open_lock_file is the one opener; _move_lock and replacement_scope_lock were restructured in the green step so only the take is judged

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the policy choice lives once in claim_sync.checkout_policy and ClaimEnv.policy; callers only pass it

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

two RemoteWrite kinds and one mode lookup by setting; no duplication left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-25T12:24:06+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

pages, stamps, fragment and the quality gate only; the formatter's changes are committed
