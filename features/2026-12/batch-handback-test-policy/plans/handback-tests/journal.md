<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-handback-test-policy--handback-tests

<!-- fr:journal kind=decision scope=plan id=p1-red-eject-reason created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-red-eject-reason · decision · A red ejection whose policy cannot be read gives the reason on its eject line (phase 1)

The Design's table catches the unread policy in `QueueExecutor._eject` ("ejected; its
hand-back is held") and in `_red_hand_back`. A conflict ejection reaches `_hand_back`,
which raises, so `_eject` says only that the hand-back is held and the owed retry gives
the reason. A red ejection reaches `_red_hand_back` through `_recover`, which catches it
itself as the table says: its eject line carries the reason once (`_said_once`, keyed by
head and reason) and the owed retry of the next pass then says nothing new. The reason
is still said once and nothing is sent or recorded; only the line it is said on differs.

<!-- fr:journal kind=decision scope=plan id=p1-held-handback-name created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-held-handback-name · decision · The held line's helper is `held_handback`, not `held_line` (phase 1)

`fr.triage.claims.held_line` already exists and `wave_driver_execute` imports it, so the
one helper that words a held hand-back (P1.T3.S3) is `recovery_tests.held_handback`.

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-redispatch-created-at created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-scenario-redispatch-created-at · discovery · A dispatch after the PR was opened detaches the PR, so the scenario's forge serves its created_at (phase 1)

`batch.of_dispatch` reads a PR opened before the latest dispatch as an earlier one's, so
a new dispatch event per phase (the fresh budget the spec asks for) left the batch with
no PR. The base fake of merge-train-label-gate now writes the world's `pr.created_at`
over the captured one, and the scenario sets it to the new dispatch's time. It also
gained `pr.conflicting` (`mergeable: false`, `dirty`).

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-once-per-driver created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-scenario-once-per-driver · discovery · Once per head and reason is per driver process, so the unread phase runs the loop (phase 1)

The driver's once-memory (`reported`, the queue's `warned`) lives in the process, so two
`--once` passes each say the reason. The scenario's unread phase runs `drive --yes
--interval 1` until two passes printed their summary, then stops it, and counts the
reason once per hand-back over both.

<!-- fr:journal kind=discovery scope=plan id=p1-patch-target-moved created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-patch-target-moved · discovery · test_run_verdict_brief patches remote_default_ref where suite_policy reads it (phase 1)

`suite_policy` imports `remote_default_ref` into `fr.run.ci_evidence`, so the three
patches of `fr.git.remote_default_ref` in tests/unit/test_run_verdict_brief.py now name
`fr.run.ci_evidence.remote_default_ref`; nothing else in those tests changed. The shared
`DriveCheckout` fixture clone got one empty commit, as P1.T3.S1 says.

<!-- fr:journal kind=discovery scope=plan id=p1-acceptance-by-verb created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-acceptance-by-verb · discovery · This step's record may not carry acceptance rows, so both moved by fr acceptance set-status (phase 1)

`implement-phase` of fr-goal-light@2 emits `journal:plan` and `plan:ticks`, so its
record's allowed sections are ticks, refactor, journal, resolves, evidence and outcome
(`fr.record.model.allowed_sections`): an `acceptance:` section would refuse the resolve.
handback-test-policy-brief and handback-test-policy-unread were moved to `ci` with their
unit and int levels by `fr acceptance set-status` on the fr branch instead, after the
scenario passed on the installed candidate
(`pytest -m "" tests/integration/test_scenarios.py -k handback_test_policy`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T19:33:20+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario is the phase's outer test and the page and change file are data: nothing of code to clean beyond what tasks 1 to 3 refactored

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T19:55:05+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · GitUnavailableError from remote_default_ref escapes suite_policy and PolicyUnreadError, so a git timeout aborts the whole pass instead of holding one hand-back (phase 1)

packages/fr/src/fr/run/ci_evidence.py: suite_policy handled a returned GitRefusal or None only. Reproduced by the reviewer: drive --once --yes exited 1 with a raw GitUnavailableError.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T19:55:05+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A held red ejection whose reason was already said at that head prints "ejected; handed to the red recovery"; red ejections with an unread policy are untested (phase 1)

_red_hand_back caught the error itself and returned an empty line once the reason was said; _queue_hand_back words an empty line as a hand-over.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T19:55:05+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md says a held eject's line omits the reason and the retry gives it; for red ejections the code does the opposite (phase 1)

The page described the conflict ejection only.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T19:55:05+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A held hand-back never adds its repo to _queue_again, so a transient unread policy can wait up to 15 minutes for the next full pass (phase 1)

Similar failed reads mark the repo to be read again on the next paced pass.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T19:55:05+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · _hand_back reads the policy before the adapter.carries check, so a session on another driver's runner is reported as held here instead of left to that driver (phase 1)

Building a brief used to be pure; now it reads the forge and git and can refuse, so its order matters.

<!-- fr:journal kind=decision scope=plan id=p1-red-hold-raises created=2026-12-31T19:55:05+00:00 phase=1 -->
### p1-red-hold-raises · decision · A held red hand-back raises like a held conflict one (replaces p1-red-eject-reason) (phase 1)

_red_hand_back no longer catches the unread policy. The red warning (_act), the owed retry
(_eject_handback) and the queue's eject each report it, so a red ejection reads "ejected;
its hand-back is held" and the retry gives the reason. The spec's table names
_red_hand_back as the place of the catch; what the pass says is the same. One helper,
_policy_held, gives the reason once per kind (conflict or red), head and reason, because
one head may owe both hand-backs.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-31T19:55:05+00:00 phase=1 -->
### p1-review · review · Independent code review of phase 1: 5 findings, all in scope, all fixed and checked (phase 1)

Reviewer PhaseOneReview raised p1-r1 (Important) and p1-r2 to p1-r5 (Minor) over the whole
diff. Fixed in 54c9ae748c. Checker FixCheckOne, a fresh agent, read that change and found
all five fixed and nothing new.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T19:55:05+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: GitUnavailableError from remote_default_ref escapes suite_policy and PolicyUnreadError, so a git timeout aborts the whole pass instead of holding one hand-back (phase 1)

suite_policy turns it into FastTierBaseError; tests of the reader, the early conflict and the red path.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T19:55:05+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A held red ejection whose reason was already said at that head prints "ejected; handed to the red recovery"; red ejections with an unread policy are untested (phase 1)

The error leaves _red_hand_back; a test ejects a red PR whose reason was already said.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T19:55:05+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: fr-wave-driver.md says a held eject's line omits the reason and the retry gives it; for red ejections the code does the opposite (phase 1)

The fix of p1-r2 makes the page true for both kinds.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T19:55:05+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A held hand-back never adds its repo to _queue_again, so a transient unread policy can wait up to 15 minutes for the next full pass (phase 1)

_suite_policy adds the repo to _queue_again; a test asserts only the held repo is there.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T19:55:05+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: _hand_back reads the policy before the adapter.carries check, so a session on another driver's runner is reported as held here instead of left to that driver (phase 1)

The runner check comes first and the carry brief is built after it; tests for reissue and carry.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The page says tests: ci counts only on a protected configuration branch, but a current quiet owner grant counts too

docs/explainers/fr-wave-driver.md against ci_evidence._at_tip.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · Two sections of the page disagree on when a tests: ci worker gives a local full-suite log

The delivery section named the log first; the new section names the newer pull-request run first.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The page says a hold needs a fast tier that needs a default branch, but suite_policy resolved it for every fast tier

A tier without {base} needs no default branch, yet its hand-back was held.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The page's covers list omits queue_handback.py and recovery_tests.py

Later changes to the wording it describes would not flag it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · The page's placement statement lists two .fr files and the new text names a third

The statement now covers every .fr file the page names.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · fr triage batch merge never gives the reason of a held ejection

The eject line left the reason to the owed retry, which that command filters out.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · The driver's hold for a base git cannot name omits the fix and the clone that was read

The fix stood only in the phase brief.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Said-once is keyed on the full error text, which can hold request ids and times

A failed protection read could be said again on every pass.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · The Hand-back owed row shows only the session's status for a hand-back held by an unread policy

The board hid the configuration fault that blocks it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · policy_unread is cleared only by a later successful read, so the row keeps an old error while the session is working

Raised by the first fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · The said-once key is the error's class alone, so a second failure of the same class is never said

Raised by the first fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-31T20:15:21+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The key keeps a status only as HTTP NNN, so git's returned error 403 and 503 are one failure

Raised by the second fix check.

<!-- fr:journal kind=decision scope=plan id=eject-line-gives-the-reason created=2026-12-31T20:15:21+00:00 -->
### eject-line-gives-the-reason · decision · A held ejection gives its reason on its own line (differs from one row of the spec's table)

The spec's table says that the ejection's line carries no reason and the owed retry of the
next pass gives it. `fr triage batch merge` makes no owed retry, so the reason was never
given there (l-errors-r1). The line now carries it, and the retry of the same driver does not
repeat it. R6 holds as written: once per head and reason. The error is caught in
`_queue_hand_back`, not in `QueueExecutor._eject`, so every path but reissue and carry
shares one helper and one key. The red hold is reported by `_act` (p1-red-hold-raises).
The delivered shape file shows this.

<!-- fr:journal kind=decision scope=plan id=tier-without-base-needs-none created=2026-12-31T20:15:21+00:00 -->
### tier-without-base-needs-none · decision · A fast tier that does not name {base} needs no default branch, in phase briefs too

suite_policy is the one reader, so the phase and deliver briefs no longer refuse such a tier
in a clone whose default ref git cannot name (l-docs-accuracy-r3). A tier that names {base}
is refused as before, with the same words.

<!-- fr:journal kind=review scope=plan id=lens-review-r1 created=2026-12-31T20:15:21+00:00 -->
### lens-review-r1 · review · Lens review: docs-accuracy and errors, 12 findings, all in scope, all fixed and checked

LensDocs raised l-docs-accuracy-r1 to r5 and LensErrors l-errors-r1 to r4. Three fix checks
by fresh agents: FixCheckLens found the nine fixed and raised l-errors-r5 and r6,
FixCheckLensTwo found those fixed and raised l-errors-r7, FixCheckLensThree found it fixed
and nothing new.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The page says tests: ci counts only on a protected configuration branch, but a current quiet owner grant counts too

The page names both authorities, with the link.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: Two sections of the page disagree on when a tests: ci worker gives a local full-suite log

Both sections name the newer pull-request run first under tests: ci.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The page says a hold needs a fast tier that needs a default branch, but suite_policy resolved it for every fast tier

suite_policy resolves the base only for a tier that names it; test added.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The page's covers list omits queue_handback.py and recovery_tests.py

Both modules are in covers.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: The page's placement statement lists two .fr files and the new text names a third

The statement covers every .fr file the page names.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: fr triage batch merge never gives the reason of a held ejection

The eject line carries the reason.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: The driver's hold for a base git cannot name omits the fix and the clone that was read

The error itself carries the fix; the driver adds the clone's path.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Said-once is keyed on the full error text, which can hold request ids and times

The key is a stable cause; test with a varying request id over two passes.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: The Hand-back owed row shows only the session's status for a hand-back held by an unread policy

The row names the unread policy in place of the session's status.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: policy_unread is cleared only by a later successful read, so the row keeps an old error while the session is working

A pass over the repo that meets no hold drops the entry; test added.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: The said-once key is the error's class alone, so a second failure of the same class is never said

The key is the message without ids, times and countdowns; test added.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-31T20:15:21+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The key keeps a status only as HTTP NNN, so git's returned error 403 and 503 are one failure

git's wording of a status is kept too; test added.
