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

<!-- fr:journal kind=finding scope=plan id=fw-rev-1 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-1 · finding [open] (reviewer: in scope) · Dropping the bare bot login breaks test_triage_origins_redaction, and origins, issue_show and _comment_needs ignore is_bot (R10) (phase 1)

triage/origins.py:329, triage/issue_show.py:77 and triage/collect.py:1579 gave intake the login without its account type, so a bare github-actions with is_bot true was refused.

<!-- fr:journal kind=finding scope=plan id=fw-rev-2 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-2 · finding [open] (reviewer: in scope) · Another user's unwritable lock file gives a PermissionError, not FileLockUnsafe with "remove it" (R2); the test fakes hide it (phase 1)

file_lock.py:91-96: the open for writing fails with EACCES before the file is judged, and the triage commands then advise a directory the user already owns.

<!-- fr:journal kind=finding scope=plan id=fw-rev-3 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-3 · finding [open] (reviewer: in scope) · read_own_file leaks a descriptor each time the holder note path is a directory (phase 1)

file_lock.py:119-124: os.fdopen raises on a directory and does not close the descriptor.

<!-- fr:journal kind=finding scope=plan id=fw-rev-4 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-4 · finding [open] (reviewer: in scope) · A forge outage while reading pr_authors is reported as a configuration problem, and reviewed_config's docstring is false (phase 1)

triage/config_trust.py:243-275: ClientForge makes a ForgeError, a TriageError, of a forge failure, and reviewed_config rewrapped it as a ConfigError.

<!-- fr:journal kind=finding scope=plan id=fw-rev-5 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-5 · finding [open] (reviewer: in scope) · A triage.yaml that is not UTF-8 escapes trusted_accounts as a traceback (R8) (phase 1)

triage/config_trust.py:289-292: UnicodeDecodeError is a ValueError and neither function caught it.

<!-- fr:journal kind=finding scope=plan id=fw-rev-6 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-6 · finding [open] (reviewer: in scope) · Two gate backfill texts still say "this account" though any pr_authors login now counts (phase 1)

gatebackfill/apply.py:452 and gatebackfill/close.py:533.

<!-- fr:journal kind=finding scope=plan id=fw-move-lock-flock created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=out -->
### fw-move-lock-flock · finding [open] (reviewer: out of scope) · hold_shared turns only BlockingIOError from flock into its own error, so a filesystem without locks gives a traceback (phase 1)

triage/state_home.py:272, before this change too.

<!-- fr:journal kind=finding scope=plan id=fw-rev-8 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-8 · finding [open] (reviewer: in scope) · reviewed_config still tells an outage of the branch-rules read (or a failed tip fetch) as a configuration to fix; p1-r4 is incomplete (phase 1)

triage/config_trust.py:272-281: ProtectionReadError and UncheckedTipError were converted to the generic ConfigError; a 502 on the rules of fr-config never reached the operator.

<!-- fr:journal kind=finding scope=plan id=fw-rev-9 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-9 · finding [open] (reviewer: in scope) · docs/gate-backfill.md's Trust section still says only fr's own account wrote the trackers it rewrites and closes, which R7 made false (phase 1)

docs/gate-backfill.md:189 and :283, and the docstring at gatebackfill/forge.py:36.

<!-- fr:journal kind=finding scope=plan id=fw-rev-10 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-10 · finding [open] (reviewer: in scope) · On macOS a socket at the lock path raises a bare OSError (EOPNOTSUPP), not FileLockUnsafe, so the message never says to remove the file (phase 1)

file_lock.py:43, reproduced on macOS.

<!-- fr:journal kind=finding scope=plan id=fw-rev-11 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-11 · finding [open] (reviewer: in scope) · fr-wave-driver.md describes an adopt question about close and delete that no adoption can reach today, while fr-triage.md, the page that owns adopt, is stale and stamped as still true (phase 1)

docs/explainers/fr-wave-driver.md:423 and docs/explainers/fr-triage.md:349.

<!-- fr:journal kind=finding scope=plan id=fw-rev-12 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-12 · finding [open] (reviewer: in scope) · The failed-tip-fetch half of the p1-r8 fix has no test, so removing it would go unnoticed (phase 1)

UncheckedTipError in config_trust._failed_read, on the plain-forge path.

<!-- fr:journal kind=finding scope=plan id=fw-rev-13 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-13 · finding [open] (reviewer: in scope) · An owed issue by a pr_authors login without a gate marker that was already adopted by comment now counts as owned, so its adopt comment is ignored (phase 1)

gatebackfill/close.py (_one, held_keys, list_closes) and gatebackfill/apply.py (_target): the gate pass says nothing, --keep is refused and the backfill skips the entry.

<!-- fr:journal kind=finding scope=plan id=fw-rev-14 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-14 · finding [open] (reviewer: in scope) · The same adoption is ignored when the body carries a gate marker, and _own rewrites an adopted issue, so a retried pass closes a tracker kept with --keep (phase 1)

gatebackfill/trackers.by_comment, the first fix of p1-r13, looked at bodies with no gate only.

<!-- fr:journal kind=finding scope=plan id=fw-rev-15 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-15 · finding [open] (reviewer: in scope) · An adopt comment for another key hides the tracker's own body key: --yes files a second tracker, a gate pass leaves it open unmentioned, --keep refuses it (phase 1)

gatebackfill/trackers.adoptions returned the comment states alone.

<!-- fr:journal kind=finding scope=plan id=fw-rev-16 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-16 · finding [open] (reviewer: in scope) · A plain owed entry closes fr's own tracker as a duplicate of an adopted issue and skips the gate and PR mismatch check (phase 1)

gatebackfill/apply.py: adopted_own was asked before fr's own tracker.

<!-- fr:journal kind=finding scope=plan id=fw-rev-17 created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=in -->
### fw-rev-17 · finding [open] (reviewer: in scope) · owners mixes the viewer's case with lower-cased pr_authors, so one capitalised account counts as two and a failed comment read blocks its closes (phase 1)

archive_followups.owners, read by trackers.adoptions and close.list_closes.

<!-- fr:journal kind=finding scope=plan id=fw-shared-own-directory created=2026-12-25T14:45:42+00:00 phase=1 state=open review_scope=out -->
### fw-shared-own-directory · finding [open] (reviewer: out of scope) · A lock directory of the user's own that is shared on purpose (mode 1777) loses other users' write (phase 1)

R3 as decided removes group and other write from a directory the user owns. With root and FR_TRIAGE_LOCK_DIR=/tmp that would make /tmp unwritable for everyone else. Two reviewers declined to judge it, because the operator's answer asks for it literally.

<!-- fr:journal kind=discovery scope=plan id=fw-merged-main created=2026-12-25T14:45:42+00:00 phase=1 -->
### fw-merged-main · discovery · origin/main (batch triage-board-fixes) is merged in, with two conflicts resolved by hand (phase 1)

The imports of commands/triage_batch_cmd.py, and _TOKEN_PARAM in debt/render.py, which keeps this branch's name pattern and main's value pattern. 7,292 tests over the changed modules passed on the merged tree.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-25T14:45:42+00:00 phase=1 -->
### review-p1 · review · Eight independent reviews of phase 1: 17 findings, the last review raised none (phase 1)

Each review read the tree the fixes before it left: a finding of an earlier attempt is journaled here as fw-rev-<n>, its number in the p1-r<n> the reviewer gave it (p1-r7 is fw-move-lock-flock). ForgeWritesPhaseReview (p1-r1 to p1-r7), Review2 (p1-r8 to p1-r10), Review3 (p1-r11, p1-r12), Review4 (none, but dispatched before its unit opened, so not counted), Review5 (p1-r13), Review6 (p1-r14), Review7 (p1-r15 to p1-r17) and ForgeWritesPhaseReview8 over the final tree with origin/main merged: ready, no finding. Sixteen in scope, all fixed; p1-r7 out of scope.

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-25T14:45:42+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-1 · lens · A faked file owner hid p1-r2, and a broken test outside the diff went unnoticed (phase 1)

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-25T14:45:42+00:00 phase=1 lens=errors step=review-phase -->
### lens-errors-1 · lens · p1-r2, p1-r4, p1-r5 and p1-r8 are failures told wrongly or not caught (phase 1)

<!-- fr:journal kind=finding scope=plan id=fw-fragment-needs-origin-fr-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-fragment-needs-origin-fr -->
### fw-fragment-needs-origin-fr-resolved · finding [fixed] · resolves fw-fragment-needs-origin-fr: check-change-fragment.py reads origin/fr, so it fails until the fr branch is pushed (phase 1)

The fr branch is pushed; check-change-fragment.py origin/main passes.

<!-- fr:journal kind=finding scope=plan id=fw-rev-1-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-1 -->
### fw-rev-1-resolved · finding [fixed] · resolves fw-rev-1: Dropping the bare bot login breaks test_triage_origins_redaction, and origins, issue_show and _comment_needs ignore is_bot (R10) (phase 1)

logins.typed_login keeps a bot's type in the spelling; the three readers pass it. Tests in test_triage_origins_redaction, test_triage_issue_show and test_triage_login_sites, a person of that name included.

<!-- fr:journal kind=finding scope=plan id=fw-rev-2-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-2 -->
### fw-rev-2-resolved · finding [fixed] · resolves fw-rev-2: Another user's unwritable lock file gives a PermissionError, not FileLockUnsafe with "remove it" (R2); the test fakes hide it (phase 1)

A PermissionError with something at the path is FileLockUnsafe naming the file; with nothing there it stays the OSError. Tested with a 0444 file and an unwritable directory, no fake.

<!-- fr:journal kind=finding scope=plan id=fw-rev-3-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-3 -->
### fw-rev-3-resolved · finding [fixed] · resolves fw-rev-3: read_own_file leaks a descriptor each time the holder note path is a directory (phase 1)

Judged before fdopen and closed in a finally; the test counts the descriptors.

<!-- fr:journal kind=finding scope=plan id=fw-rev-4-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-4 -->
### fw-rev-4-resolved · finding [fixed] · resolves fw-rev-4: A forge outage while reading pr_authors is reported as a configuration problem, and reviewed_config's docstring is false (phase 1)

A failed read is a ForgeError with its own text, printed redacted; completed by p1-r8.

<!-- fr:journal kind=finding scope=plan id=fw-rev-5-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-5 -->
### fw-rev-5-resolved · finding [fixed] · resolves fw-rev-5: A triage.yaml that is not UTF-8 escapes trusted_accounts as a traceback (R8) (phase 1)

UnicodeDecodeError is a ConfigError now; tested through trusted_accounts.

<!-- fr:journal kind=finding scope=plan id=fw-rev-6-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-6 -->
### fw-rev-6-resolved · finding [fixed] · resolves fw-rev-6: Two gate backfill texts still say "this account" though any pr_authors login now counts (phase 1)

Both name a trusted or pr_authors login.

<!-- fr:journal kind=finding scope=plan id=fw-move-lock-flock-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=open resolves=fw-move-lock-flock out_of_scope=true -->
### fw-move-lock-flock-resolved · finding [out-of-scope] · resolves fw-move-lock-flock: hold_shared turns only BlockingIOError from flock into its own error, so a filesystem without locks gives a traceback (phase 1)

hold_shared's flock handled only contention before this change, which touches how the file is opened, not how it is locked.

<!-- fr:journal kind=finding scope=plan id=fw-rev-8-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-8 -->
### fw-rev-8-resolved · finding [fixed] · resolves fw-rev-8: reviewed_config still tells an outage of the branch-rules read (or a failed tip fetch) as a configuration to fix; p1-r4 is incomplete (phase 1)

_failed_read finds the failed read in the chain of causes, and its text reaches the line; tested with a 502 on the rules of fr-config.

<!-- fr:journal kind=finding scope=plan id=fw-rev-9-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-9 -->
### fw-rev-9-resolved · finding [fixed] · resolves fw-rev-9: docs/gate-backfill.md's Trust section still says only fr's own account wrote the trackers it rewrites and closes, which R7 made false (phase 1)

The page and the docstring name pr_authors, and the page says that a listed login's trackers may be rewritten and closed.

<!-- fr:journal kind=finding scope=plan id=fw-rev-10-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-10 -->
### fw-rev-10-resolved · finding [fixed] · resolves fw-rev-10: On macOS a socket at the lock path raises a bare OSError (EOPNOTSUPP), not FileLockUnsafe, so the message never says to remove the file (phase 1)

EOPNOTSUPP counts and the message names a socket; tested with a real socket and with every errno.

<!-- fr:journal kind=finding scope=plan id=fw-rev-11-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-11 -->
### fw-rev-11-resolved · finding [fixed] · resolves fw-rev-11: fr-wave-driver.md describes an adopt question about close and delete that no adoption can reach today, while fr-triage.md, the page that owns adopt, is stale and stamped as still true (phase 1)

The sentence moved to fr-triage.md, which says that both writes belong to the rename that is not built yet.

<!-- fr:journal kind=finding scope=plan id=fw-rev-12-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-12 -->
### fw-rev-12-resolved · finding [fixed] · resolves fw-rev-12: The failed-tip-fetch half of the p1-r8 fix has no test, so removing it would go unnoticed (phase 1)

test_a_failed_fetch_of_the_configuration_tip_is_told_as_one.

<!-- fr:journal kind=finding scope=plan id=fw-rev-13-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-13 -->
### fw-rev-13-resolved · finding [fixed] · resolves fw-rev-13: An owed issue by a pr_authors login without a gate marker that was already adopted by comment now counts as owned, so its adopt comment is ignored (phase 1)

Replaced by the rule of p1-r14.

<!-- fr:journal kind=finding scope=plan id=fw-rev-14-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-14 -->
### fw-rev-14-resolved · finding [fixed] · resolves fw-rev-14: The same adoption is ignored when the body carries a gate marker, and _own rewrites an adopted issue, so a retried pass closes a tracker kept with --keep (phase 1)

trackers.adoptions: an issue by a trusted login that carries a trusted adopt comment is decided by its comments, whatever its body says, and fr never rewrites or closes it. Used by the gate pass, --keep, the dry run and --yes; tested for four bodies, held and kept.

<!-- fr:journal kind=finding scope=plan id=fw-rev-15-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-15 -->
### fw-rev-15-resolved · finding [fixed] · resolves fw-rev-15: An adopt comment for another key hides the tracker's own body key: --yes files a second tracker, a gate pass leaves it open unmentioned, --keep refuses it (phase 1)

The gate and PR the body names for its own key are one more state when no comment covers that key; tested for the pass, --keep and --yes with two keys.

<!-- fr:journal kind=finding scope=plan id=fw-rev-16-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-16 -->
### fw-rev-16-resolved · finding [fixed] · resolves fw-rev-16: A plain owed entry closes fr's own tracker as a duplicate of an adopted issue and skips the gate and PR mismatch check (phase 1)

An adopted issue is used only when fr has no tracker of its own; tested with both present, the mismatch skip included.

<!-- fr:journal kind=finding scope=plan id=fw-rev-17-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=fixed resolves=fw-rev-17 -->
### fw-rev-17-resolved · finding [fixed] · resolves fw-rev-17: owners mixes the viewer's case with lower-cased pr_authors, so one capitalised account counts as two and a failed comment read blocks its closes (phase 1)

owners lower-cases every login; tested with a capitalised viewer listed in lower case.

<!-- fr:journal kind=finding scope=plan id=fw-shared-own-directory-resolved created=2026-12-25T14:45:42+00:00 phase=1 state=open resolves=fw-shared-own-directory out_of_scope=true -->
### fw-shared-own-directory-resolved · finding [out-of-scope] · resolves fw-shared-own-directory: A lock directory of the user's own that is shared on purpose (mode 1777) loses other users' write (phase 1)

R3 is built as the operator decided it; whether a directory with the sticky bit is an exception is the operator's question.

<!-- fr:journal kind=decision scope=plan id=leftovers-phase created=2026-12-25T14:46:19+00:00 phase=2 -->
### leftovers-phase · decision · phase 2 carries the run's 2 leftover(s) (phase 2)

Phase 2 carries:

- plan/2026-12-batch-forge-writes--forge-writes/fw-move-lock-flock
- plan/2026-12-batch-forge-writes--forge-writes/fw-shared-own-directory

phase file digest: sha256:842ecc86a5cd427f0f6bf5eecff5155a0cfd046a080a897e0343c6c03faa62eb

<!-- fr:journal kind=finding scope=plan id=fw-move-lock-flock-reopen-1 created=2026-12-25T14:46:17+00:00 phase=2 state=open resolves=fw-move-lock-flock -->
### fw-move-lock-flock-reopen-1 · finding [open] · resolves fw-move-lock-flock: hold_shared turns only BlockingIOError from flock into its own error, so a filesystem without locks gives a traceback (phase 2)

Reopened: carried to the leftovers phase 2, which fixes it.

<!-- fr:journal kind=finding scope=plan id=fw-shared-own-directory-reopen-1 created=2026-12-25T14:46:19+00:00 phase=2 state=open resolves=fw-shared-own-directory -->
### fw-shared-own-directory-reopen-1 · finding [open] · resolves fw-shared-own-directory: A lock directory of the user's own that is shared on purpose (mode 1777) loses other users' write (phase 2)

Reopened: carried to the leftovers phase 2, which fixes it.

<!-- fr:journal kind=discovery scope=plan id=fw-p2-exclusive-side-already-refuses created=2026-12-25T14:54:52+00:00 phase=2 -->
### fw-p2-exclusive-side-already-refuses · discovery · Every exclusive_file_lock caller already ends a non-contention flock OSError in a refusal (phase 2)

`exclusive_file_lock` lets an `OSError` other than `BlockingIOError` from `flock`
propagate, and every caller catches `OSError` into its own refusal: `_move_lock`
(TriageError), `replacement_scope_lock` (TriageError), `state_write_lock`
(StateLockUnenforced) and the capacity ledger (CapacityError). Only `hold_shared`,
which calls `flock` itself, tracebacked. `open_lock_file` has no other caller.

<!-- fr:journal kind=finding scope=plan id=fw-move-lock-flock-resolved-2 created=2026-12-25T14:54:52+00:00 phase=2 state=fixed resolves=fw-move-lock-flock -->
### fw-move-lock-flock-resolved-2 · finding [fixed] · resolves fw-move-lock-flock: hold_shared turns only BlockingIOError from flock into its own error, so a filesystem without locks gives a traceback (phase 2)

`triage/state_home.py` `hold_shared` now catches any other `OSError` from `flock`
(ENOLCK, ENOTSUP), closes the handle and raises `TriageError` in the words of its
failed open (`cannot take the move lock <path>: <exc>; <LOCK_DIR_HINT>`) at once,
with no wait. Pinned by `tests/unit/test_triage_state_write_lock.py::
test_a_filesystem_that_cannot_lock_is_a_refusal_at_once`, which patches `flock` to
raise `OSError(errno.ENOTSUP, ...)` for hold_shared, `_move_lock`, the replacement
lock and the state-write lock, fails any sleep, and checks no descriptor leaks.

<!-- fr:journal kind=finding scope=plan id=fw-shared-own-directory-resolved-2 created=2026-12-25T14:54:52+00:00 phase=2 state=fixed resolves=fw-shared-own-directory -->
### fw-shared-own-directory-resolved-2 · finding [fixed] · resolves fw-shared-own-directory: A lock directory of the user's own that is shared on purpose (mode 1777) loses other users' write (phase 2)

`file_lock._open_dir` refuses (FileLockUnsafe) an existing directory of the user's own
that has the sticky bit and group or other write, before anything is created in it and
with its mode unchanged: "the lock directory <dir> is shared with other users; use a
directory you own that is not shared". A sticky directory nobody else writes is
accepted; a loose one without the sticky bit is still tightened. Docstrings of
`_open_dir` and `FileLockUnsafe` and docs/herdr-control-sessions.md updated. Pinned by
`tests/unit/test_file_lock.py::test_the_user_s_own_shared_sticky_directory_is_refused_and_left_as_it_is`
(1777, 1770), `::test_the_user_s_own_sticky_directory_nobody_else_writes_is_accepted`
(1700) and the existing `::test_the_user_s_own_loose_directory_loses_group_and_other_write`
(0777 → 0755).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-25T14:54:52+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the fix is one except arm and a local helper that gives both refusals of hold_shared the same words; nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-25T14:54:52+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the fix is one guard before the tighten in _open_dir; docstrings and the doc passage were updated with it, nothing else to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-25T14:58:04+00:00 phase=2 state=open review_scope=out -->
### p2-r1 · finding [open] (reviewer: out of scope) · The lock file is opened write-only, so on Linux NFSv4 the shared move lock always fails with EBADF and triage commands refuse on a filesystem that can lock (phase 2)

file_lock._OPEN_FLAGS has O_WRONLY; state_home.hold_shared takes LOCK_SH on it. main opened the file write-only too. Fix: O_RDWR; a FIFO that then opens is still refused by the S_ISREG check. Read from the kernel source, not seen on a live mount.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-25T14:58:04+00:00 phase=2 -->
### review-p2 · review · Independent review of phase 2: ready, one finding outside the change (p2-r1) (phase 2)

ForgeWritesPhase2Review read both fixes and every caller of the lock helper, and ran 111 tests in the container.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-25T14:58:04+00:00 phase=2 state=open resolves=p2-r1 out_of_scope=true -->
### p2-r1-resolved · finding [out-of-scope] · resolves p2-r1: The lock file is opened write-only, so on Linux NFSv4 the shared move lock always fails with EBADF and triage commands refuse on a filesystem that can lock (phase 2)

main opens the lock file write-only too; this change only turned the traceback into a refusal.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e1 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e1 · finding [open] (reviewer: in scope) · A held or unconfirmed replacement or move lock advises another FR_TRIAGE_LOCK_DIR, which would let two replacements run at once

<!-- fr:journal kind=finding scope=plan id=fw-lens-e2 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e2 · finding [open] (reviewer: in scope) · The replacement lock's refusal of a failed open names a hashed file name, not its path

<!-- fr:journal kind=finding scope=plan id=fw-lens-e3 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e3 · finding [open] (reviewer: in scope) · A failed read of .fr/triage.yaml during epic admission blames the children and the index, and hides the file, the cause and the remedy

<!-- fr:journal kind=finding scope=plan id=fw-lens-d1 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-d1 · finding [open] (reviewer: in scope) · herdr-control-sessions.md says every lock file is checked, but the pane locks are not

<!-- fr:journal kind=finding scope=plan id=fw-lens-d2 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-d2 · finding [open] (reviewer: in scope) · fr-triage.md says only the close and the delete belong to the unbuilt rename; the push and the new PR do too

<!-- fr:journal kind=finding scope=plan id=fw-lens-d3 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-d3 · finding [open] (reviewer: in scope) · host-capacity.md and the ledger's refusal advise any local directory, but a shared or foreign one is refused now

<!-- fr:journal kind=finding scope=plan id=fw-lens-d4 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-d4 · finding [open] (reviewer: in scope) · gate-backfill.md does not say where pr_authors is read under quiet, and that it needs a protected branch or a grant

<!-- fr:journal kind=finding scope=plan id=fw-lens-d5 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-d5 · finding [open] (reviewer: out of scope) · gate-backfill.md never says that fr gate backfill --yes and fr gate pass are refused under stealth

<!-- fr:journal kind=finding scope=plan id=fw-lens-d6 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-d6 · finding [open] (reviewer: in scope) · The first fix of fw-lens-d5 promises a preview of fr gate pass under stealth, which exits 2 too

<!-- fr:journal kind=finding scope=plan id=fw-lens-d7 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-d7 · finding [open] (reviewer: out of scope) · fr-triage.md leaves out adopt --branch <default>, and herdr-control-sessions.md implies that a branch you named yourself can be adopted

<!-- fr:journal kind=finding scope=plan id=fw-lens-t1 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t1 · finding [open] (reviewer: in scope) · No test fails when execute drops the command's policy for refresh or settle, or when an unreadable checkout policy is not refused

<!-- fr:journal kind=finding scope=plan id=fw-lens-t2 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t2 · finding [open] (reviewer: in scope) · No test covers a failed comment read on a trusted login's tracker

<!-- fr:journal kind=finding scope=plan id=fw-lens-t3 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t3 · finding [open] (reviewer: in scope) · pr_authors is untested through fr gate pass --keep and the backfill's candidate list

<!-- fr:journal kind=finding scope=plan id=fw-lens-t4 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t4 · finding [open] (reviewer: in scope) · The fr debt issue tests replace the configuration read and ignore which repo and checkout it is asked for

<!-- fr:journal kind=finding scope=plan id=fw-lens-t5 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t5 · finding [open] (reviewer: in scope) · No test keeps the error of the work under a lock from being told as the lock's

<!-- fr:journal kind=finding scope=plan id=fw-lens-t6 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t6 · finding [open] (reviewer: in scope) · The empty-viewer guards are untested with pr_authors set

<!-- fr:journal kind=finding scope=plan id=fw-lens-t7 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t7 · finding [open] (reviewer: in scope) · read_own_file has no FIFO test

<!-- fr:journal kind=finding scope=plan id=fw-lens-t8 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t8 · finding [open] (reviewer: in scope) · The shape file says the holder note is judged as the lock file is

<!-- fr:journal kind=finding scope=plan id=fw-lens-t9 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t9 · finding [open] (reviewer: in scope) · No test that backfill --yes spares a tracker adopted after the dry run

<!-- fr:journal kind=finding scope=plan id=fw-lens-t10 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t10 · finding [open] (reviewer: in scope) · --keep on a retried pass is untested for another listed login's tracker

<!-- fr:journal kind=finding scope=plan id=fw-lens-t11 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t11 · finding [open] (reviewer: in scope) · No test has two trusted logins' trackers for one key

<!-- fr:journal kind=finding scope=plan id=fw-lens-t12 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t12 · finding [open] (reviewer: in scope) · fr debt issue with an unreadable viewer and a pr_authors issue is untested

<!-- fr:journal kind=finding scope=plan id=fw-lens-t13 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t13 · finding [open] (reviewer: in scope) · An issue adopted for another key is untested with a tracked-only body

<!-- fr:journal kind=finding scope=plan id=fw-lens-t14 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t14 · finding [open] (reviewer: in scope) · An adopt decision for the comment's key, not the body's, is untested

<!-- fr:journal kind=finding scope=plan id=fw-lens-t15 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t15 · finding [open] (reviewer: in scope) · A lock directory reached through a link is untested

<!-- fr:journal kind=finding scope=plan id=fw-lens-t16 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t16 · finding [open] (reviewer: in scope) · The errno test takes its cases from the constant it checks

<!-- fr:journal kind=finding scope=plan id=fw-lens-t17 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t17 · finding [open] (reviewer: in scope) · No adopt test asks for the old branch's deletion when there is no old PR

<!-- fr:journal kind=finding scope=plan id=fw-lens-s1 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-s1 · finding [open] (reviewer: in scope) · The wider token mask replaces only the scheme word of giteaToken: token <hex>, so a credential that was masked before is printed

<!-- fr:journal kind=finding scope=plan id=fw-lens-e4 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e4 · finding [open] (reviewer: in scope) · A protection refusal of .fr/triage.yaml is told as a configuration to check, never with its reason

<!-- fr:journal kind=finding scope=plan id=fw-lens-t18 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t18 · finding [open] (reviewer: in scope) · No test covers a failed comment read in gate backfill --yes

<!-- fr:journal kind=finding scope=plan id=fw-lens-t19 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t19 · finding [open] (reviewer: in scope) · No test runs --keep on a trusted login's issue that was adopted earlier

<!-- fr:journal kind=finding scope=plan id=fw-lens-t20 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t20 · finding [open] (reviewer: in scope) · The test that evidence is not posted twice never reaches the apply step's own check

<!-- fr:journal kind=finding scope=plan id=fw-lens-d8 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-d8 · finding [open] (reviewer: out of scope) · adopt's refusal hint sends the operator to a rename that is always refused, and its help denies the default-branch case

<!-- fr:journal kind=finding scope=plan id=fw-lens-s2 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-s2 · finding [open] (reviewer: in scope) · A colour code or a bracket before the scheme still leaves the credential of a *token parameter in clear

<!-- fr:journal kind=finding scope=plan id=fw-lens-e5 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e5 · finding [open] (reviewer: in scope) · fr debt issue cuts the pr_authors-not-read line at 300 characters, so the remedy and the consequence are lost

<!-- fr:journal kind=finding scope=plan id=fw-lens-e6 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-e6 · finding [open] (reviewer: in scope) · On GitHub a refusal of the quiet switch (a grant to renew, a malformed settings file) loses its text

<!-- fr:journal kind=finding scope=plan id=fw-lens-d9 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-d9 · finding [open] (reviewer: out of scope) · The fr-triage skill still says that batch adopt renames the branch and supersedes an open PR

<!-- fr:journal kind=finding scope=plan id=fw-lens-s3 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-s3 · finding [open] (reviewer: in scope) · The fix of fw-lens-s2 takes exponential time on repeated terminal sequences after token:, so a crafted text hangs fr

<!-- fr:journal kind=finding scope=plan id=fw-lens-t21 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t21 · finding [open] (reviewer: in scope) · No test holds the order of the two token masks

<!-- fr:journal kind=finding scope=plan id=fw-lens-d10 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-d10 · finding [open] (reviewer: out of scope) · fr-debugging.md and 01-fr-goal.md list batch adopt and the removed batch closeout among the commands that ask under git.push or git.pr: ask

<!-- fr:journal kind=finding scope=plan id=fw-lens-s4 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-s4 · finding [open] (reviewer: in scope) · The wider token mask takes a nested parameter name for a value (InvalidToken: access_token: x), so a credential that was masked before is printed

<!-- fr:journal kind=finding scope=plan id=fw-lens-t22 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t22 · finding [open] (reviewer: in scope) · No test fails when --yes stops checking an adoption's key or state before it posts evidence

<!-- fr:journal kind=finding scope=plan id=fw-lens-t23 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t23 · finding [open] (reviewer: in scope) · No test refuses an adopt decision for a key the issue does not hold

<!-- fr:journal kind=finding scope=plan id=fw-lens-t24 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t24 · finding [open] (reviewer: in scope) · The timing rows for token names inside a value pass with the quadratic reading they guard against

<!-- fr:journal kind=finding scope=plan id=fw-lens-t25 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t25 · finding [open] (reviewer: in scope) · No test covers a gate comment by a listed bot, so its account type could be ignored or invented

<!-- fr:journal kind=finding scope=plan id=fw-lens-t26 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t26 · finding [open] (reviewer: in scope) · No test runs batch adopt under ask for a session already on the batch's branch

<!-- fr:journal kind=finding scope=plan id=fw-lens-t27 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t27 · finding [open] (reviewer: in scope) · No test stops gate backfill --yes from closing a tracker that holds another key since the dry run

<!-- fr:journal kind=finding scope=plan id=fw-lens-t28 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t28 · finding [open] (reviewer: in scope) · On a plain forge a missing, empty or malformed .fr/triage.yaml is untested

<!-- fr:journal kind=finding scope=plan id=fw-lens-t29 created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-lens-t29 · finding [open] (reviewer: out of scope) · No command test checks that gate backfill --yes obeys forge.comments: off

<!-- fr:journal kind=finding scope=plan id=fw-lens-t30 created=2026-12-25T21:00:21+00:00 state=open review_scope=in -->
### fw-lens-t30 · finding [open] (reviewer: in scope) · The test of a session already on the batch's branch has no open PR, so its claim that nothing is closed checks nothing

<!-- fr:journal kind=finding scope=plan id=fw-omp-batch-dispatch created=2026-12-25T21:00:21+00:00 state=open review_scope=out -->
### fw-omp-batch-dispatch · finding [open] (reviewer: out of scope) · On omp fr sees only a reviewer dispatched alone: a task call with several tasks prints another line than _SPAWNED in run/omp_store.py reads, so their review is refused as never dispatched

<!-- fr:journal kind=decision scope=plan id=fw-later-out-findings created=2026-12-25T21:00:21+00:00 -->
### fw-later-out-findings · decision · A later lens finding outside this change goes to a follow-up issue without a question

The operator's answer, given with the one on fw-lens-d9.

<!-- fr:journal kind=review scope=plan id=review-lens created=2026-12-25T21:00:21+00:00 -->
### review-lens · review · Thirteen lens rounds; security, tests, errors and docs-accuracy raise nothing on 868db41d06

<!-- fr:journal kind=finding scope=plan id=fw-lens-e1-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e1 -->
### fw-lens-e1-resolved · finding [fixed] · resolves fw-lens-e1: A held or unconfirmed replacement or move lock advises another FR_TRIAGE_LOCK_DIR, which would let two replacements run at once

Held, unconfirmed and unusable are three messages; only the last names FR_TRIAGE_LOCK_DIR. Tested for both locks.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e2-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e2 -->
### fw-lens-e2-resolved · finding [fixed] · resolves fw-lens-e2: The replacement lock's refusal of a failed open names a hashed file name, not its path

The refusal names the lock's full path; tested.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e3-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e3 -->
### fw-lens-e3-resolved · finding [fixed] · resolves fw-lens-e3: A failed read of .fr/triage.yaml during epic admission blames the children and the index, and hides the file, the cause and the remedy

guards._author_config names .fr/triage.yaml and the redacted cause; tested for four kinds of failed read.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d1-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d1 -->
### fw-lens-d1-resolved · finding [fixed] · resolves fw-lens-d1: herdr-control-sessions.md says every lock file is checked, but the pane locks are not

The sentences name the triage locks, and the page says that the pane locks are not checked.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d2-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d2 -->
### fw-lens-d2-resolved · finding [fixed] · resolves fw-lens-d2: fr-triage.md says only the close and the delete belong to the unbuilt rename; the push and the new PR do too

All four writes are named as the rename's.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d3-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d3 -->
### fw-lens-d3-resolved · finding [fixed] · resolves fw-lens-d3: host-capacity.md and the ledger's refusal advise any local directory, but a shared or foreign one is refused now

Both ask for a directory you own that is not shared.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d4-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d4 -->
### fw-lens-d4-resolved · finding [fixed] · resolves fw-lens-d4: gate-backfill.md does not say where pr_authors is read under quiet, and that it needs a protected branch or a grant

The page names the default branch, or fr-config and its guard.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d6-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d6 -->
### fw-lens-d6-resolved · finding [fixed] · resolves fw-lens-d6: The first fix of fw-lens-d5 promises a preview of fr gate pass under stealth, which exits 2 too

The sentence says that fr gate pass exits 2 with or without --yes.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t1-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t1 -->
### fw-lens-t1-resolved · finding [fixed] · resolves fw-lens-t1: No test fails when execute drops the command's policy for refresh or settle, or when an unreadable checkout policy is not refused

test_every_kind_of_write_obeys_the_policy_of_the_command and test_an_unreadable_checkout_policy_is_a_reason_never_no_policy.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t2-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t2 -->
### fw-lens-t2-resolved · finding [fixed] · resolves fw-lens-t2: No test covers a failed comment read on a trusted login's tracker

test_a_failed_comment_read_closes_nothing_and_says_so and test_a_tracker_whose_comments_are_not_read_is_not_listed_to_close.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t3-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t3 -->
### fw-lens-t3-resolved · finding [fixed] · resolves fw-lens-t3: pr_authors is untested through fr gate pass --keep and the backfill's candidate list

test_keep_takes_a_tracker_by_another_pr_authors_login and test_a_held_tracker_of_another_pr_authors_login_is_the_entry_s_tracker.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t4-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t4 -->
### fw-lens-t4-resolved · finding [fixed] · resolves fw-lens-t4: The fr debt issue tests replace the configuration read and ignore which repo and checkout it is asked for

One test makes the real read, and the double checks the repo and the checkout it gets.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t5-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t5 -->
### fw-lens-t5-resolved · finding [fixed] · resolves fw-lens-t5: No test keeps the error of the work under a lock from being told as the lock's

test_an_error_of_the_work_under_the_lock_is_not_told_as_the_lock_s, both locks.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t6-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t6 -->
### fw-lens-t6-resolved · finding [fixed] · resolves fw-lens-t6: The empty-viewer guards are untested with pr_authors set

One test for the gate pass and one for the listing.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t7-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t7 -->
### fw-lens-t7-resolved · finding [fixed] · resolves fw-lens-t7: read_own_file has no FIFO test

test_reading_a_fifo_as_a_note_is_refused_without_blocking.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t8-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t8 -->
### fw-lens-t8-resolved · finding [fixed] · resolves fw-lens-t8: The shape file says the holder note is judged as the lock file is

The shape line says what read_own_file checks.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t9-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t9 -->
### fw-lens-t9-resolved · finding [fixed] · resolves fw-lens-t9: No test that backfill --yes spares a tracker adopted after the dry run

test_a_tracker_adopted_after_the_dry_run_is_not_closed.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t10-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t10 -->
### fw-lens-t10-resolved · finding [fixed] · resolves fw-lens-t10: --keep on a retried pass is untested for another listed login's tracker

The --keep test runs on the first pass and on a retry.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t11-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t11 -->
### fw-lens-t11-resolved · finding [fixed] · resolves fw-lens-t11: No test has two trusted logins' trackers for one key

test_two_trusted_logins_trackers_for_one_key_both_close.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t12-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t12 -->
### fw-lens-t12-resolved · finding [fixed] · resolves fw-lens-t12: fr debt issue with an unreadable viewer and a pr_authors issue is untested

test_a_pr_authors_login_counts_where_the_viewer_cannot_be_read.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t13-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t13 -->
### fw-lens-t13-resolved · finding [fixed] · resolves fw-lens-t13: An issue adopted for another key is untested with a tracked-only body

test_an_adoption_for_another_key_leaves_the_discharged_one_listed.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t14-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t14 -->
### fw-lens-t14-resolved · finding [fixed] · resolves fw-lens-t14: An adopt decision for the comment's key, not the body's, is untested

test_an_adopt_decision_for_the_comment_s_key_still_applies.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t15-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t15 -->
### fw-lens-t15-resolved · finding [fixed] · resolves fw-lens-t15: A lock directory reached through a link is untested

test_a_directory_reached_through_a_link_is_judged_by_its_target.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t16-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t16 -->
### fw-lens-t16-resolved · finding [fixed] · resolves fw-lens-t16: The errno test takes its cases from the constant it checks

The four errnos are written out.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t17-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t17 -->
### fw-lens-t17-resolved · finding [fixed] · resolves fw-lens-t17: No adopt test asks for the old branch's deletion when there is no old PR

test_a_deletion_left_over_with_no_old_pr_asks_before_it.

<!-- fr:journal kind=finding scope=plan id=fw-lens-s1-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-s1 -->
### fw-lens-s1-resolved · finding [fixed] · resolves fw-lens-s1: The wider token mask replaces only the scheme word of giteaToken: token <hex>, so a credential that was masked before is printed

A known scheme before the value is masked with it; tested for token, quoted, = and Bearer.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e4-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e4 -->
### fw-lens-e4-resolved · finding [fixed] · resolves fw-lens-e4: A protection refusal of .fr/triage.yaml is told as a configuration to check, never with its reason

The line and the epic refusal carry the protection's own text; tested on a plain forge.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t18-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t18 -->
### fw-lens-t18-resolved · finding [fixed] · resolves fw-lens-t18: No test covers a failed comment read in gate backfill --yes

One test for a close and one for an owed entry.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t19-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t19 -->
### fw-lens-t19-resolved · finding [fixed] · resolves fw-lens-t19: No test runs --keep on a trusted login's issue that was adopted earlier

test_keep_on_an_adopted_issue_of_a_trusted_login_comments_and_never_rewrites_it.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t20-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t20 -->
### fw-lens-t20-resolved · finding [fixed] · resolves fw-lens-t20: The test that evidence is not posted twice never reaches the apply step's own check

test_evidence_posted_by_the_other_host_after_the_dry_run_is_not_posted_again.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d5-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d5 -->
### fw-lens-d5-resolved · finding [fixed] · resolves fw-lens-d5: gate-backfill.md never says that fr gate backfill --yes and fr gate pass are refused under stealth

The operator asked for it here; the page says what each command does under stealth.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d7-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d7 -->
### fw-lens-d7-resolved · finding [fixed] · resolves fw-lens-d7: fr-triage.md leaves out adopt --branch <default>, and herdr-control-sessions.md implies that a branch you named yourself can be adopted

The operator asked for it here; both pages say which sessions adopt takes.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d8-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d8 -->
### fw-lens-d8-resolved · finding [fixed] · resolves fw-lens-d8: adopt's refusal hint sends the operator to a rename that is always refused, and its help denies the default-branch case

The operator asked for it here; the hint and the help name the two sessions adopt takes, and a test holds the hint.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved-2 created=2026-12-25T21:00:21+00:00 state=fixed resolves=p2-r1 -->
### p2-r1-resolved-2 · finding [fixed] · resolves p2-r1: The lock file is opened write-only, so on Linux NFSv4 the shared move lock always fails with EBADF and triage commands refuse on a filesystem that can lock

The operator asked for it here; the lock file is opened O_RDWR, and test_the_lock_file_is_open_for_reading_too holds it.

<!-- fr:journal kind=finding scope=plan id=fw-lens-s2-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-s2 -->
### fw-lens-s2-resolved · finding [fixed] · resolves fw-lens-s2: A colour code or a bracket before the scheme still leaves the credential of a *token parameter in clear

Any punctuation or colour code before the scheme is masked with it, and the Gitea word is masked first; tested for six forms.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e5-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e5 -->
### fw-lens-e5-resolved · finding [fixed] · resolves fw-lens-e5: fr debt issue cuts the pr_authors-not-read line at 300 characters, so the remedy and the consequence are lost

The line is printed whole; tested through the command with the real refusal text.

<!-- fr:journal kind=finding scope=plan id=fw-lens-e6-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-e6 -->
### fw-lens-e6-resolved · finding [fixed] · resolves fw-lens-e6: On GitHub a refusal of the quiet switch (a grant to renew, a malformed settings file) loses its text

SwitchError keeps its text through reviewed_config; tested for both cases.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d9-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d9 -->
### fw-lens-d9-resolved · finding [fixed] · resolves fw-lens-d9: The fr-triage skill still says that batch adopt renames the branch and supersedes an open PR

The operator asked for it here; the skill and fr-isolation.md name the two sessions adopt takes.

<!-- fr:journal kind=finding scope=plan id=fw-lens-s3-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-s3 -->
### fw-lens-s3-resolved · finding [fixed] · resolves fw-lens-s3: The fix of fw-lens-s2 takes exponential time on repeated terminal sequences after token:, so a crafted text hangs fr

Each sequence has one reading; a timing test over seven repeated units and four endings.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t21-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t21 -->
### fw-lens-t21-resolved · finding [fixed] · resolves fw-lens-t21: No test holds the order of the two token masks

A row with a word before the scheme fails under the old order.

<!-- fr:journal kind=finding scope=plan id=fw-lens-d10-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-d10 -->
### fw-lens-d10-resolved · finding [fixed] · resolves fw-lens-d10: fr-debugging.md and 01-fr-goal.md list batch adopt and the removed batch closeout among the commands that ask under git.push or git.pr: ask

Not by this change: main took both commands off both lists in v11.7.7, and this branch has merged it.

<!-- fr:journal kind=finding scope=plan id=fw-lens-s4-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-s4 -->
### fw-lens-s4-resolved · finding [fixed] · resolves fw-lens-s4: The wider token mask takes a nested parameter name for a value (InvalidToken: access_token: x), so a credential that was masked before is printed

The names are found first and each masks what follows it, so no value can hide a name; a property test over names, separators and prefixes, and timing rows.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t22-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t22 -->
### fw-lens-t22-resolved · finding [fixed] · resolves fw-lens-t22: No test fails when --yes stops checking an adoption's key or state before it posts evidence

test_an_adoption_changed_after_the_dry_run_gets_no_evidence, both halves.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t23-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t23 -->
### fw-lens-t23-resolved · finding [fixed] · resolves fw-lens-t23: No test refuses an adopt decision for a key the issue does not hold

test_an_adopt_decision_for_a_key_the_issue_does_not_hold_is_refused.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t24-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t24 -->
### fw-lens-t24-resolved · finding [fixed] · resolves fw-lens-t24: The timing rows for token names inside a value pass with the quadratic reading they guard against

Four times the size under the same limit; the quadratic reading fails it.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t25-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t25 -->
### fw-lens-t25-resolved · finding [fixed] · resolves fw-lens-t25: No test covers a gate comment by a listed bot, so its account type could be ignored or invented

test_a_listed_bot_owns_only_a_bots_comments; ten more tests for lines the lens listed as unguarded, each checked by breaking the line.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t26-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t26 -->
### fw-lens-t26-resolved · finding [fixed] · resolves fw-lens-t26: No test runs batch adopt under ask for a session already on the batch's branch

test_a_session_already_on_the_batch_s_branch_asks_and_writes_nothing, preview and --yes.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t30-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t30 -->
### fw-lens-t30-resolved · finding [fixed] · resolves fw-lens-t30: The test of a session already on the batch's branch has no open PR, so its claim that nothing is closed checks nothing

The branch has an open PR that must stay open, under ask and auto; checked by breaking each of the three guards.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t27-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t27 -->
### fw-lens-t27-resolved · finding [fixed] · resolves fw-lens-t27: No test stops gate backfill --yes from closing a tracker that holds another key since the dry run

test_a_tracker_of_another_key_since_the_dry_run_is_not_closed.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t28-resolved created=2026-12-25T21:00:21+00:00 state=fixed resolves=fw-lens-t28 -->
### fw-lens-t28-resolved · finding [fixed] · resolves fw-lens-t28: On a plain forge a missing, empty or malformed .fr/triage.yaml is untested

test_a_plain_forge_s_configuration_file_as_it_may_stand, three cases.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t29-resolved created=2026-12-25T21:00:21+00:00 state=open resolves=fw-lens-t29 out_of_scope=true -->
### fw-lens-t29-resolved · finding [out-of-scope] · resolves fw-lens-t29: No command test checks that gate backfill --yes obeys forge.comments: off

The gap is older than this change, which only re-wrapped the line; to a follow-up issue (fw-later-out-findings).

<!-- fr:journal kind=finding scope=plan id=fw-omp-batch-dispatch-resolved created=2026-12-25T21:00:21+00:00 state=open resolves=fw-omp-batch-dispatch out_of_scope=true -->
### fw-omp-batch-dispatch-resolved · finding [out-of-scope] · resolves fw-omp-batch-dispatch: On omp fr sees only a reviewer dispatched alone: a task call with several tasks prints another line than _SPAWNED in run/omp_store.py reads, so their review is refused as never dispatched

Same on main, and no part of this change; found when this step was refused. To a follow-up issue (fw-later-out-findings). Worked with one dispatch per call.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved-3 created=2026-12-25T21:02:31+00:00 state=fixed resolves=p2-r1 answered_by=operator -->
### p2-r1-resolved-3 · finding [fixed] · resolves p2-r1: The lock file is opened write-only, so on Linux NFSv4 the shared move lock always fails with EBADF and triage commands refuse on a filesystem that can lock

The operator asked for the fix in this PR: the lock file is opened for reading and writing.

<!-- fr:journal kind=finding scope=plan id=fw-omp-batch-dispatch-resolved-2 created=2026-12-26T06:51:00+00:00 state=open resolves=fw-omp-batch-dispatch out_of_scope=true answered_by=operator -->
### fw-omp-batch-dispatch-resolved-2 · finding [out-of-scope] · resolves fw-omp-batch-dispatch: On omp fr sees only a reviewer dispatched alone: a task call with several tasks prints another line than _SPAWNED in run/omp_store.py reads, so their review is refused as never dispatched

The operator: file a follow-up issue, leave this PR as it is.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t29-resolved-2 created=2026-12-26T06:51:11+00:00 state=open resolves=fw-lens-t29 out_of_scope=true answered_by=operator -->
### fw-lens-t29-resolved-2 · finding [out-of-scope] · resolves fw-lens-t29: No command test checks that gate backfill --yes obeys forge.comments: off

The operator's standing answer (fw-later-out-findings), not a question of its own: a later lens finding outside this change goes to a follow-up issue.

<!-- fr:journal kind=finding scope=plan id=fw-lens-t29-resolved-3 created=2026-12-26T06:51:34+00:00 state=open resolves=fw-lens-t29 tracked_by=https://github.com/derio-net/super-fr/issues/2258 -->
### fw-lens-t29-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2258] · resolves fw-lens-t29: No command test checks that gate backfill --yes obeys forge.comments: off

Filed at deliver as https://github.com/derio-net/super-fr/issues/2258.

<!-- fr:journal kind=finding scope=plan id=fw-omp-batch-dispatch-resolved-3 created=2026-12-26T06:51:34+00:00 state=open resolves=fw-omp-batch-dispatch tracked_by=https://github.com/derio-net/super-fr/issues/2259 -->
### fw-omp-batch-dispatch-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2259] · resolves fw-omp-batch-dispatch: On omp fr sees only a reviewer dispatched alone: a task call with several tasks prints another line than _SPAWNED in run/omp_store.py reads, so their review is refused as never dispatched

Filed at deliver as https://github.com/derio-net/super-fr/issues/2259.
