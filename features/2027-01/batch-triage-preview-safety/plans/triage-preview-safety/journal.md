<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-triage-preview-safety--triage-preview-safety

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2027-01-02T12:48:36+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · The fix is a guard, so the tests must prove that each path to the state branch is refused and a real writer still works

<!-- fr:journal kind=discovery scope=plan id=plan-review-interrupted created=2027-01-02T15:37:18+00:00 -->
### plan-review-interrupted · discovery · plan-review was killed by a caller timeout; its open unit was closed by a git revert

The orchestrator's 290 s shell timeout killed the chained plan-review command. fr holds such a unit for inspection and has no verb to close it. Inspected: fr plan self-review writes nothing, passed by hand, and the only commit was the running mark (3550cd36f8). That commit was reverted on the fr branch (08a70e47f9) and fr run advance ran the check again: exit 0.

<!-- fr:journal kind=decision scope=plan id=push-checks-pushed-scope-id created=2027-01-02T15:37:18+00:00 phase=1 -->
### push-checks-pushed-scope-id · decision · push_state checks the writer against the scope id it pushes, like release_lease_ref (phase 1)

writer_refusal takes an optional sid; push_state passes its scope_id argument, so the record is checked against the branch actually written. In production this equals scope_id(scope).

<!-- fr:journal kind=decision scope=plan id=writer-verb-exit-codes created=2027-01-02T15:37:18+00:00 phase=1 -->
### writer-verb-exit-codes · decision · fr triage state writer exits 0 confirmed, 1 not confirmed, 2 a missing directory (phase 1)

The read form of the verb reports like a check; the default directory that would confirm itself exits 0 and says so.

<!-- fr:journal kind=decision scope=plan id=drive-pass-makes-empty-dir created=2027-01-02T15:37:18+00:00 phase=1 -->
### drive-pass-makes-empty-dir · decision · drive pass creates a missing --dir before confirming it (phase 1)

A missing directory is empty; the fetch would create it anyway. writer_refusal itself never creates one.

<!-- fr:journal kind=discovery scope=plan id=acting-list-complete created=2027-01-02T15:37:18+00:00 phase=1 -->
### acting-list-complete · discovery · every command reaching resolve_state_dir was read; the spec's acting list is complete (phase 1)

admit writes the forge but has no state directory; waive, export, collect, origins, overview, batches edit or read local files only. No acting command added or dropped.

<!-- fr:journal kind=discovery scope=plan id=skill-line-budget created=2027-01-02T15:37:18+00:00 phase=1 -->
### skill-line-budget · discovery · the fr-triage skill has a 120-line budget (test_triage_skill_docs) (phase 1)

The writer note was folded into an existing paragraph to stay within it.

<!-- fr:journal kind=finding scope=plan id=tests-not-all-migrated created=2027-01-02T15:37:18+00:00 phase=1 state=fixed review_scope=in -->
### tests-not-all-migrated · finding [fixed] (reviewer: in scope) · some existing unit tests still need their custom --dir confirmed (phase 1)

After the helper migration the last run still failed in test_triage_state_repo.py, test_triage_state_repo_s1.py, test_triage_state_lock_writers.py (end-push lock tests), test_triage_quota_passes.py, test_triage_quota_loop.py, test_triage_batch_drive_restart.py (3) and possibly test_triage_login_sites.py / test_triage_claim_*.py / test_triage_driver_failures.py / test_triage_prerequisite_dispatch.py (helpers changed, not yet re-run). Non-triage-named test files were not run. The fast tier was not run. Fixed in the continuation: every listed file now confirms its directory through tests/unit/triage_writer.confirm_writer; tests/unit/test_triage*.py, test_queue*, test_release_train*, test_reconcile_closeout.py, test_debug_cutover.py and test_placement_move_blockers.py pass, as do the 20 touched scenarios; the fast tier passed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2027-01-02T15:37:18+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario is new test code only; its one shared piece, confirm_writer in _common.sh, was added as it was written

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2027-01-02T15:37:18+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

docs, skill, fragment and checks only: no code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · batch replace --yes refuses a default directory that does not exist yet, so older clone-held state is not moved (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · the refusal for a default directory whose .state-ref names another scope says only that .state-writer is missing (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · state writer without --yes on a missing directory exits 1 with an unusable command (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · collect in an unconfirmed directory with a pending debug cutover prints the writer message twice (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · no test covers drive pass on a filled directory without .state-writer (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · the dry-run test passes when the command crashes or prints no plan (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · state_writer.recorded() is dead code (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · the triage page says a stopped driver goes on after the confirm command (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-02T16:25:31+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · drive pass refuses an empty directory holding a stale .state-writer (phase 1)

Raised by PhaseOneReviewer: this change is wrong or incomplete here.

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2027-01-02T16:25:31+00:00 phase=1 -->
### p1-review-1 · review · independent phase review: 9 findings, all in scope, all fixed (phase 1)

Findings p1-r1 to p1-r9. No route from an unconfirmed directory to the state branch, the forge, a runner, the lease, publish or alert was found. Fixed in bb9a8deb6c; FixChecker confirmed each and raised nothing new.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: batch replace --yes refuses a default directory that does not exist yet, so older clone-held state is not moved (phase 1)

batch replace refuses early only for --dir; the preparing call inside the lock carries acts. test_replace_yes_first_moves_clone_held_state_and_goes_on. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: the refusal for a default directory whose .state-ref names another scope says only that .state-writer is missing (phase 1)

base_refusal names the other branch and says that confirming starts a new one. test_triage_state_writer.py. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: state writer without --yes on a missing directory exits 1 with an unusable command (phase 1)

Both forms exit 2 and print no confirm command. test_the_verb_refuses_a_directory_that_does_not_exist. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: collect in an unconfirmed directory with a pending debug cutover prints the writer message twice (phase 1)

collect_into skips the cutover there. test_a_first_collect_in_an_unconfirmed_directory_pushes_nothing. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: no test covers drive pass on a filled directory without .state-writer (phase 1)

Two cases; removing either emptiness check fails one. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: the dry-run test passes when the command crashes or prints no plan (phase 1)

test_triage_writer_dry_runs.py checks the exit code and the plan of each of the 17 commands. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: state_writer.recorded() is dead code (phase 1)

Deleted. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: the triage page says a stopped driver goes on after the confirm command (phase 1)

The page says to start the driver again. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-02T16:25:31+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: drive pass refuses an empty directory holding a stale .state-writer (phase 1)

The record check is dropped; an empty directory is confirmed as R9 says. Test added. Commit bb9a8deb6c, checked by FixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · the preview recipe's cp -R into a fixed /tmp/preview nests when it exists, so a second preview silently renders the old state

the preview recipe's cp -R into a fixed /tmp/preview nests when it exists, so a second preview silently renders the old state

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · "Only one directory writes the state branch" is false: confirming a second directory leaves the first confirmed and both push

"Only one directory writes the state branch" is false: confirming a second directory leaves the first confirmed and both push

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · page, skill and shape say the default directory confirms itself without the exceptions for a moved or copied home or another scope's .state-ref

page, skill and shape say the default directory confirms itself without the exceptions for a moved or copied home or another scope's .state-ref

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · "fetches and pushes nothing" and "says so once" are too broad: explicit state fetch restores into a copy, and queue list or a scope with no state repo prints no notice

"fetches and pushes nothing" and "says so once" are too broad: explicit state fetch restores into a copy, and queue list or a scope with no state repo prints no notice

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · the close-out recovery section tells the reader to use --dir and --yes without the writer confirmation that push_state now requires

the close-out recovery section tells the reader to use --dir and --yes without the writer confirmation that push_state now requires

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr triage state writer --help says exit 0 means confirmed, but an unconfirmed default directory that will confirm itself also exits 0

fr triage state writer --help says exit 0 means confirmed, but an unconfirmed default directory that will confirm itself also exits 0

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The documented `cp -R <scope> /tmp/preview` copies a symlinked default directory as a link, so the "preview" is the confirmed writer and pushes and publishes live; copy `<scope>/.` instead

The documented `cp -R <scope> /tmp/preview` copies a symlinked default directory as a link, so the "preview" is the confirmed writer and pushes and publishes live; copy `<scope>/.` instead

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · The preview recipe puts scope.yaml (publish/alert arguments, possibly secrets) and private issue facts in a predictable, world-readable /tmp/preview; use `mktemp -d`

The preview recipe puts scope.yaml (publish/alert arguments, possibly secrets) and private issue facts in a predictable, world-readable /tmp/preview; use `mktemp -d`

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · AGENTS.md and the triage page say a copy is never the writer, but a home cloned to the same path with its host id is confirmed and pushes; state the limit or record the inode

AGENTS.md and the triage page say a copy is never the writer, but a home cloned to the same path with its host id is confirmed and pushes; state the limit or record the inode

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · shape.md says a read or edit in an unconfirmed directory always prints one notice; the code prints it only when the directory records a state repo and lies in a clone

shape.md says a read or edit in an unconfirmed directory always prints one notice; the code prints it only when the directory records a state repo and lies in a clone

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The dry-run test misses issue comments (so claim markers), started runner sessions and local judgements writes; three such injected writes passed all 17 tests

The dry-run test misses issue comments (so claim markers), started runner sessions and local judgements writes; three such injected writes passed all 17 tests

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The cancel --orphaned test from a copy exits 2 on "not left-scope" and writes no event, so it does not prove a local-only command runs there

The cancel --orphaned test from a copy exits 2 on "not left-scope" and writes no event, so it does not prove a local-only command runs there

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test checks that the R4 notice goes to stderr; sending it to stdout at either place passes and would break check --json output

No test checks that the R4 notice goes to stderr; sending it to stdout at either place passes and would break check --json output

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · Untested R1/R2 branches: legacy ref in .state-ref, malformed .state-ref, OSError while confirming (writer_refusal and drive pass), and samefile versus path-string comparison

Untested R1/R2 branches: legacy ref in .state-ref, malformed .state-ref, OSError while confirming (writer_refusal and drive pass), and samefile versus path-string comparison

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · shape.md says a default directory with no record always confirms itself, but the code refuses when .state-ref names another scope's branch, is malformed or is unreadable

shape.md says a default directory with no record always confirms itself, but the code refuses when .state-ref names another scope's branch, is malformed or is unreadable

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2027-01-02T16:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · docs/explainers/fr-triage.md:225-226 says to confirm the directory with a command that, without --dir and --yes, only reports

docs/explainers/fr-triage.md:225-226 says to confirm the directory with a command that, without --dir and --yes, only reports

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2027-01-02T16:53:01+00:00 state=open review_scope=out -->
### l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · the fr-triage skill's Privacy section says the state lives in the scope's workspace, but it lives in ~/.cache/fr/triage/<scope>/

The sentence is older than this change and this change does not touch it. Fix: say 'its state directory on this host'.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2027-01-02T16:53:01+00:00 state=open review_scope=out -->
### l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · AGENTS.md points to docs/triage/ and docs/triage/README.md, which do not exist in the repo

The pointer was already dead at the merge base. Fix: drop it, or name where the durable copy lives now.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2027-01-02T16:53:01+00:00 -->
### lens-review-1 · review · lens review (docs-accuracy, security, tests): 16 findings in scope, all fixed; 2 out of scope

No route from an unconfirmed directory to the state branch, the forge, a runner or the lease was found. The findings were the preview recipe, exact wording on the page, weak tests and the shape file. LensFixChecker and LensFixCheckerTwo confirmed each fix, in two rounds.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: the preview recipe's cp -R into a fixed /tmp/preview nests when it exists, so a second preview silently renders the old state

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: "Only one directory writes the state branch" is false: confirming a second directory leaves the first confirmed and both push

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: page, skill and shape say the default directory confirms itself without the exceptions for a moved or copied home or another scope's .state-ref

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: "fetches and pushes nothing" and "says so once" are too broad: explicit state fetch restores into a copy, and queue list or a scope with no state repo prints no notice

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: the close-out recovery section tells the reader to use --dir and --yes without the writer confirmation that push_state now requires

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr triage state writer --help says exit 0 means confirmed, but an unconfirmed default directory that will confirm itself also exits 0

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The documented `cp -R <scope> /tmp/preview` copies a symlinked default directory as a link, so the "preview" is the confirmed writer and pushes and publishes live; copy `<scope>/.` instead

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: The preview recipe puts scope.yaml (publish/alert arguments, possibly secrets) and private issue facts in a predictable, world-readable /tmp/preview; use `mktemp -d`

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: AGENTS.md and the triage page say a copy is never the writer, but a home cloned to the same path with its host id is confirmed and pushes; state the limit or record the inode

Fixed in 778b0da9d3, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: shape.md says a read or edit in an unconfirmed directory always prints one notice; the code prints it only when the directory records a state repo and lies in a clone

Fixed in the shape file, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The dry-run test misses issue comments (so claim markers), started runner sessions and local judgements writes; three such injected writes passed all 17 tests

Fixed in 4e9179cc11, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The cancel --orphaned test from a copy exits 2 on "not left-scope" and writes no event, so it does not prove a local-only command runs there

Fixed in 4e9179cc11, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test checks that the R4 notice goes to stderr; sending it to stdout at either place passes and would break check --json output

Fixed in 4e9179cc11, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: Untested R1/R2 branches: legacy ref in .state-ref, malformed .state-ref, OSError while confirming (writer_refusal and drive pass), and samefile versus path-string comparison

Fixed in 4e9179cc11, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: shape.md says a default directory with no record always confirms itself, but the code refuses when .state-ref names another scope's branch, is malformed or is unreadable

Fixed in the shape file, checked in round 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2027-01-02T16:53:01+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: docs/explainers/fr-triage.md:225-226 says to confirm the directory with a command that, without --dir and --yes, only reports

Fixed in 9a571ed9fe, checked in round 2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2027-01-02T16:53:01+00:00 state=open resolves=l-docs-accuracy-r7 out_of_scope=true -->
### l-docs-accuracy-r7-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r7: the fr-triage skill's Privacy section says the state lives in the scope's workspace, but it lives in ~/.cache/fr/triage/<scope>/

The sentence is older than this change and this change does not touch it. Fix: say 'its state directory on this host'.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2027-01-02T16:53:01+00:00 state=open resolves=l-docs-accuracy-r8 out_of_scope=true -->
### l-docs-accuracy-r8-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r8: AGENTS.md points to docs/triage/ and docs/triage/README.md, which do not exist in the repo

The pointer was already dead at the merge base. Fix: drop it, or name where the durable copy lives now.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved-2 created=2027-01-02T16:55:11+00:00 state=open resolves=l-docs-accuracy-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2424 -->
### l-docs-accuracy-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2424] · resolves l-docs-accuracy-r7: the fr-triage skill's Privacy section says the state lives in the scope's workspace, but it lives in ~/.cache/fr/triage/<scope>/

Filed at deliver as https://github.com/derio-net/super-fr/issues/2424.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved-2 created=2027-01-02T16:55:32+00:00 state=open resolves=l-docs-accuracy-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2425 -->
### l-docs-accuracy-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2425] · resolves l-docs-accuracy-r8: AGENTS.md points to docs/triage/ and docs/triage/README.md, which do not exist in the repo

Filed at deliver as https://github.com/derio-net/super-fr/issues/2425.
