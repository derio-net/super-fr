<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-host-capacity--batch-host-capacity

<!-- fr:journal kind=decision scope=plan id=d-answer-states created=2026-12-23T07:10:32+00:00 phase=1 -->
### d-answer-states · decision · An answer is present, absent, silent, elsewhere or server-gone, as the spec says (phase 1)

Built the spec's five states, not the plan's "can never answer" flag. `elsewhere` is a
preflight refusal, another terminal server's absent, an absent asked outside any server,
and a runner this fr lacks while the holder's server runs; it proposes nothing and leaves
`silent_since` alone. A serverless runner this fr lacks is `silent`. An absent for a
server runner whose slot was reserved outside any server is `silent` too: no server can
ever say it ended, so the hour applies. `server-gone` is checked first (a 2 s connect to
the holder's socket) and proposes the release at once.

<!-- fr:journal kind=decision scope=plan id=d-answer-applies-to-what-was-asked created=2026-12-23T07:10:32+00:00 phase=1 -->
### d-answer-applies-to-what-was-asked · decision · An answer applies only to the same token and the same launched_at it was asked about (phase 1)

`settle` reads the ledger, asks the runners with the lock free, then applies each answer
only to a holder whose token and `launched_at` are unchanged since the asking began. An
absent frees it when `launched_at` was set then, or when the asking began 15 minutes or
more after the reservation (the time is taken before the runners are asked). So an answer
asked before `launch_over` ran, or about a token released and reserved again meanwhile,
frees nothing; both interleavings are driven from inside the fake runner.

<!-- fr:journal kind=decision scope=plan id=d-launch-over-lapsed created=2026-12-23T07:10:32+00:00 phase=1 -->
### d-launch-over-lapsed · decision · launch_over records a lapsed slot again under its own token and never raises (phase 1)

`launch_over(holder)` returns `LaunchOver(holder, note)`. Same token: sets `launched_at`
once. Another token of the same session: left as it is, the note says so. Neither:
recorded again (same token, launched now, the session's waiter dropped), and the note
says it lapsed and, when it puts the host above `slots`, by how much. A `hosts.yaml` that
cannot be read does not stop it: the note names it instead.

<!-- fr:journal kind=decision scope=plan id=d-release-by-token created=2026-12-23T07:10:32+00:00 phase=1 -->
### d-release-by-token · decision · The port's release takes the session and the token the operator was shown (phase 1)

`release(session, token)` drops only the reservation the command asked about, so a slot
reserved again after `fr hosts release` settled is never released by it. An unknown one
raises `NoSlot` (a `CapacityError`), which the command maps to exit 1; every other
`CapacityError` is exit 2.

<!-- fr:journal kind=decision scope=plan id=d-reserve-settles created=2026-12-23T07:10:32+00:00 phase=1 -->
### d-reserve-settles · decision · reserve settles and decides again on held and on a wait for a slot, never on busy (phase 1)

A `held` or a wait whose cause is `slots` or `container` settles and decides once more,
so a retry after a failed launch (launch_over, then the runner's absent) is reserved again
while slots are free. A busy host (load or memory) asks no runner: freeing a slot cannot
let anyone through.

<!-- fr:journal kind=discovery scope=plan id=disc-herdr-probe-payload created=2026-12-23T07:10:32+00:00 phase=1 -->
### disc-herdr-probe-payload · discovery · herdr's preflight wants HERDR_WORKSPACE_ID or a payload group, even to read statuses (phase 1)

`HerdrRunner.preflight` refuses items without `payload.group` when `HERDR_WORKSPACE_ID`
is unset. `fr hosts` builds its probe work items with no payload, so asked from a herdr
pane without a workspace id a herdr holder reads `elsewhere` (the refusal's words shown),
never absent. The scenario sets `HERDR_WORKSPACE_ID`.

<!-- fr:journal kind=discovery scope=plan id=disc-hosts-group-merge created=2026-12-23T07:10:32+00:00 phase=1 -->
### disc-hosts-group-merge · discovery · The hosts group help line is this branch's; S4-A's branch adds the same group (phase 1)

`commands/hosts_cmd.py` holds only the group (`This host: its sessions' capacity.`) and
the two registrations. The second of this PR and station-bindings to land merges the
registrations and the help line, and regenerates README.md and docs/reference/cli.md.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-23T07:10:32+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

decide and queue were written over one shared walk (_walk) and one live-waiter filter from the start; nothing was duplicated to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-23T07:10:32+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

each reader is one short function over an injected clock, file or process runner, and the one bounded process runner is shared; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-23T07:10:32+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the per-runner asking and the per-holder judgement are already two small methods; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-23T07:10:32+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the commands render the port's Snapshot and reuse the admission module's limits and labels; nothing duplicated to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-23T07:10:32+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

a scenario, its helper, a page and generated tables: no product code to clean

<!-- fr:journal kind=finding scope=plan id=earlier-round-1 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-1 · finding [open] (reviewer: in scope) · fr hosts release --yes acts on an answer that no longer applies (phase 1)

Raised by PhaseReview as p1-r1. An answer ignored because launch_over or a new reservation landed while the runner was asked was still reported, and release freed a running session's slot.

<!-- fr:journal kind=finding scope=plan id=earlier-round-2 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-2 · finding [open] (reviewer: in scope) · File and decoding errors escape as tracebacks (phase 1)

Raised by PhaseReview as p1-r2. OSError from the lock, its directory and the write, ValueError from an impossible date in hosts.yaml, and undecodable command output were not caught.

<!-- fr:journal kind=finding scope=plan id=earlier-round-3 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-3 · finding [open] (reviewer: in scope) · fr hosts release without --yes frees absent sessions' slots (phase 1)

Raised by PhaseReview as p1-r3. R10, the help and the page say it changes nothing.

<!-- fr:journal kind=finding scope=plan id=earlier-round-4 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-4 · finding [open] (reviewer: in scope) · A preflight refusal does not name the server to ask from, and a holder with no known server can never be released (phase 1)

Raised by PhaseReview as p1-r4. The hour never starts for it and release refuses it.

<!-- fr:journal kind=finding scope=plan id=earlier-round-5 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-5 · finding [open] (reviewer: in scope) · No unit test covers reserve settling on a container-limit wait (phase 1)

Raised by PhaseReview as p1-r5. A mutant that settles only for slots passed every test.

<!-- fr:journal kind=finding scope=plan id=earlier-round-6 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-6 · finding [open] (reviewer: in scope) · A runner failure asked from another terminal server counts as silence (phase 1)

Raised by PhaseReview2 as p1-r6. It starts the hour, proposes a release, and release --yes frees a live session's slot.

<!-- fr:journal kind=finding scope=plan id=earlier-round-7 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-7 · finding [open] (reviewer: in scope) · A preflight refusal seen from the slot's own server is `elsewhere` (phase 1)

Raised by PhaseReview3 as p1-r7. The hour never starts, release refuses, and fr points at the terminal the operator is in.

<!-- fr:journal kind=finding scope=plan id=earlier-round-8 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-8 · finding [open] (reviewer: in scope) · A broken ledger or an unusable lock stops everything and nothing says how to recover (phase 1)

Raised by PhaseReview4 as p1-r8. Neither the message nor the operator page names a way out.

<!-- fr:journal kind=finding scope=plan id=earlier-round-9 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-9 · finding [open] (reviewer: in scope) · No test fails if an `elsewhere` answer starts the hour (phase 1)

Raised by PhaseReview5 as p1-r9. The rule was right and unguarded.

<!-- fr:journal kind=finding scope=plan id=earlier-round-10 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-10 · finding [open] (reviewer: in scope) · No test covers a capacity.json that is not readable text (phase 1)

Raised by PhaseReview5 as p1-r10. Its error also lacked the recovery advice.

<!-- fr:journal kind=finding scope=plan id=earlier-round-11 created=2026-12-23T07:45:20+00:00 phase=1 state=open review_scope=in -->
### earlier-round-11 · finding [open] (reviewer: in scope) · No test fails if a waiter that left keeps its old place, or if a wait drops the sample notes (phase 1)

Raised by PhaseReview5 as p1-r11. Both rules were right and unguarded.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-23T07:45:20+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 11 findings all fixed; the last three rounds raised none (phase 1)

This round raised none. Earlier rounds raised eleven, journaled as earlier-round-1 to earlier-round-11, all in scope and fixed. A fix changes the code a review ticket covers, so each round was reissued to a fresh reviewer (PhaseReview, PhaseReview2 to PhaseReview8). The last three read the final code and raised none.

<!-- fr:journal kind=decision scope=plan id=d-port-look-release created=2026-12-23T07:45:20+00:00 phase=1 -->
### d-port-look-release · decision · The port gains look() and release takes the holder (phase 1)

The spec sketches release(session). An operator release must name the reservation it was shown, at the launch state it was shown in, so it takes the Holder; look() is settle() without the write.

<!-- fr:journal kind=finding scope=plan id=earlier-round-1-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-1 -->
### earlier-round-1-resolved · finding [fixed] · resolves earlier-round-1: fr hosts release --yes acts on an answer that no longer applies (phase 1)

The snapshot carries only answers that still apply, a changed holder is refused with `ask again`, and release compares the launch state under the lock. Tests: test_release_refuses_a_slot_whose_launch_ended_since_it_was_read, test_release_refuses_a_slot_whose_launch_ended_while_it_was_asked.

<!-- fr:journal kind=finding scope=plan id=earlier-round-2-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-2 -->
### earlier-round-2-resolved · finding [fixed] · resolves earlier-round-2: File and decoding errors escape as tracebacks (phase 1)

Each is a CapacityError (exit 2) or an unread sample now, with a test each.

<!-- fr:journal kind=finding scope=plan id=earlier-round-3-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-3 -->
### earlier-round-3-resolved · finding [fixed] · resolves earlier-round-3: fr hosts release without --yes frees absent sessions' slots (phase 1)

It asks through the new `look`, which leaves the file as it is. Test: test_release_without_yes_frees_nobody_else_either compares the bytes.

<!-- fr:journal kind=finding scope=plan id=earlier-round-4-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-4 -->
### earlier-round-4-resolved · finding [fixed] · resolves earlier-round-4: A preflight refusal does not name the server to ask from, and a holder with no known server can never be released (phase 1)

The refusal names the holder's server; without one the answer is `silent`, as for a missing runner.

<!-- fr:journal kind=finding scope=plan id=earlier-round-5-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-5 -->
### earlier-round-5-resolved · finding [fixed] · resolves earlier-round-5: No unit test covers reserve settling on a container-limit wait (phase 1)

test_reserve_takes_the_container_place_of_an_ended_session.

<!-- fr:journal kind=finding scope=plan id=earlier-round-6-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-6 -->
### earlier-round-6-resolved · finding [fixed] · resolves earlier-round-6: A runner failure asked from another terminal server counts as silence (phase 1)

Every answer passes one rule for the asker's server: `absent` and failures from another server, or none, are `elsewhere`.

<!-- fr:journal kind=finding scope=plan id=earlier-round-7-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-7 -->
### earlier-round-7-resolved · finding [fixed] · resolves earlier-round-7: A preflight refusal seen from the slot's own server is `elsewhere` (phase 1)

It is `silent` from the slot's own server and `elsewhere` from another.

<!-- fr:journal kind=finding scope=plan id=earlier-round-8-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-8 -->
### earlier-round-8-resolved · finding [fixed] · resolves earlier-round-8: A broken ledger or an unusable lock stops everything and nothing says how to recover (phase 1)

Each message names the remedy, and docs/host-capacity.md has a section on it.

<!-- fr:journal kind=finding scope=plan id=earlier-round-9-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-9 -->
### earlier-round-9-resolved · finding [fixed] · resolves earlier-round-9: No test fails if an `elsewhere` answer starts the hour (phase 1)

test_elsewhere_never_starts_the_hour.

<!-- fr:journal kind=finding scope=plan id=earlier-round-10-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-10 -->
### earlier-round-10-resolved · finding [fixed] · resolves earlier-round-10: No test covers a capacity.json that is not readable text (phase 1)

test_a_ledger_that_cannot_be_read_is_not_an_empty_one, and the advice is in the message.

<!-- fr:journal kind=finding scope=plan id=earlier-round-11-resolved created=2026-12-23T07:45:20+00:00 phase=1 state=fixed resolves=earlier-round-11 -->
### earlier-round-11-resolved · finding [fixed] · resolves earlier-round-11: No test fails if a waiter that left keeps its old place, or if a wait drops the sample notes (phase 1)

test_a_waiter_that_left_and_asks_again_joins_at_the_back, and test_a_missing_sample_limits_nothing_and_is_named checks a wait too.

<!-- fr:journal kind=finding scope=plan id=lens-round-1 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-1 · finding [open] (reviewer: in scope) · A caller blocked by a slot whose runner cannot answer gets a plain held or wait

reserve dropped what the runners had just said (raised by LensErrors, LensErrors5 and LensErrors6).

<!-- fr:journal kind=finding scope=plan id=lens-round-2 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-2 · finding [open] (reviewer: in scope) · An empty or unreadable `herdr tab list` answer reads as absent and frees a running session's slot

The listing is older code, but this change is the first to end a reservation on it (LensErrors).

<!-- fr:journal kind=finding scope=plan id=lens-round-3 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-3 · finding [open] (reviewer: in scope) · A capacity.json that lost a key reads as an empty host

`{}` validated, and reserve granted a slot over running sessions (LensErrors4).

<!-- fr:journal kind=finding scope=plan id=lens-round-4 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-4 · finding [open] (reviewer: in scope) · A runner whose status answer is no mapping crashes every ledger command

LensErrors4.

<!-- fr:journal kind=finding scope=plan id=lens-round-5 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-5 · finding [open] (reviewer: in scope) · A terminal server that could not be checked is reported as running

The cause was lost and release refused the slot for good (LensErrors5).

<!-- fr:journal kind=finding scope=plan id=lens-round-6 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-6 · finding [open] (reviewer: in scope) · docker's own cause is lost when its CLI exits 0 without a daemon

Docker CLIs from 23.0.6 to 28.0.0 print `0 0` and the error on stderr (LensErrors6, LensErrors7).

<!-- fr:journal kind=finding scope=plan id=lens-round-7 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-7 · finding [open] (reviewer: in scope) · docs/host-capacity.md was wrong or incomplete in seven places

The opening said sessions are counted today; the advice for a missing runner, the `changed` state, the refusals of release, the exceptions of the queue rule, the case of a runner with no terminal server and the `--json` state names were missing or wrong (LensDocs, LensDocs2, LensDocs4).

<!-- fr:journal kind=finding scope=plan id=lens-round-8 created=2026-12-23T08:29:06+00:00 state=open review_scope=in -->
### lens-round-8 · finding [open] (reviewer: in scope) · Three pages that cover the herdr runner were not re-stamped

LensDocs2.

<!-- fr:journal kind=finding scope=plan id=older-doc-statements created=2026-12-23T08:29:06+00:00 state=open review_scope=out -->
### older-doc-statements · finding [open] (reviewer: out of scope) · Older statements in five pages are out of date

AGENTS.md: the fr/epic entry says every verb refuses outside `repo` and that render and publish are to come; it says judgements writers stamp 17 (18 now); it points at docs/fr/plans and docs/fr/implemented, which are on the `fr` branch. docs/herdr-control-sessions.md: judgements schema 16. .claude/rules/artifact-versioning.md and its mirror: `lenses` writes nothing (`reset` does), and `settings init` commits nothing (it pushes fr-config and fr). README.md: the path of `fr acceptance report --open` holds under `repo` only. Raised by LensDocs, LensDocs4 and LensDocs7.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-23T08:29:06+00:00 state=open review_scope=out -->
### l-docs-accuracy-r1 · finding [open] (reviewer: out of scope) · AGENTS.md says a PR checkout is still fr 9.1, that plain pytest runs the pre-9.2 side, and names an artifact-tests job

AGENTS.md:884-895. fr is 11.1.2, unmarked tests already run past the gate (tests/conftest.py), and ci.yml has no such job.

<!-- fr:journal kind=finding scope=plan id=omp-batched-reviewers-unseen created=2026-12-23T08:29:06+00:00 state=open review_scope=out -->
### omp-batched-reviewers-unseen · finding [open] (reviewer: out of scope) · fr does not see reviewers that omp spawned in one batched `task` call

fr.run.omp_store `_SPAWNED` matches only "Spawned agent `X`", the text of a one-item call. A call with several items prints "Spawned N background agents" and a list, so the review gate refuses each as never dispatched, although the progress entries it already reads name them.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-23T08:29:06+00:00 -->
### lens-review-1 · review · Lens review, docs-accuracy and errors: one out-of-scope finding on the final code

findings: l-docs-accuracy-r1 (out). A fix changes the code a lens ticket covers, so each fix was reviewed again by fresh reviewers. Their in-scope findings are journaled as lens-round-1 to lens-round-8, all fixed. LensDocs8 and LensErrors8 read the final code.

<!-- fr:journal kind=decision scope=plan id=d-herdr-listing created=2026-12-23T08:29:06+00:00 -->
### d-herdr-listing · decision · One function of the herdr runner is edited

d-existing-files kept this change to new files and registrations. An unreadable tab listing read as absent would free a running session's slot, and only the runner can tell the two apart.

<!-- fr:journal kind=finding scope=plan id=lens-round-1-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-1 -->
### lens-round-1-resolved · finding [fixed] · resolves lens-round-1: A caller blocked by a slot whose runner cannot answer gets a plain held or wait

The answer names the slot, the cause or where to ask, and the release command once it is proposed. Tests: test_a_caller_blocked_by_a_stuck_slot_is_told_why_and_how_to_free_it, test_a_caller_is_told_at_once_that_a_runner_cannot_answer.

<!-- fr:journal kind=finding scope=plan id=lens-round-2-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-2 -->
### lens-round-2-resolved · finding [fixed] · resolves lens-round-2: An empty or unreadable `herdr tab list` answer reads as absent and frees a running session's slot

The herdr runner refuses an answer without a list of tabs, as the herdr-core runner does. Test: test_an_answer_without_a_list_of_tabs_is_refused_not_absent.

<!-- fr:journal kind=finding scope=plan id=lens-round-3-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-3 -->
### lens-round-3-resolved · finding [fixed] · resolves lens-round-3: A capacity.json that lost a key reads as an empty host

A missing key is a broken ledger. Cases added to test_a_broken_ledger_is_refused_and_left_as_it_is.

<!-- fr:journal kind=finding scope=plan id=lens-round-4-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-4 -->
### lens-round-4-resolved · finding [fixed] · resolves lens-round-4: A runner whose status answer is no mapping crashes every ledger command

It is `silent`, with the runner named.

<!-- fr:journal kind=finding scope=plan id=lens-round-5-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-5 -->
### lens-round-5-resolved · finding [fixed] · resolves lens-round-5: A terminal server that could not be checked is reported as running

The answer is `silent` with the cause, so the hour runs and the operator can release. Test: test_a_server_that_could_not_be_checked_is_silent_with_the_cause.

<!-- fr:journal kind=finding scope=plan id=lens-round-6-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-6 -->
### lens-round-6-resolved · finding [fixed] · resolves lens-round-6: docker's own cause is lost when its CLI exits 0 without a daemon

The reason is the last stderr line. Test: test_a_docker_that_exits_0_without_a_daemon_gives_its_own_cause.

<!-- fr:journal kind=finding scope=plan id=lens-round-7-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-7 -->
### lens-round-7-resolved · finding [fixed] · resolves lens-round-7: docs/host-capacity.md was wrong or incomplete in seven places

Each is corrected on the page.

<!-- fr:journal kind=finding scope=plan id=lens-round-8-resolved created=2026-12-23T08:29:06+00:00 state=fixed resolves=lens-round-8 -->
### lens-round-8-resolved · finding [fixed] · resolves lens-round-8: Three pages that cover the herdr runner were not re-stamped

Stamped; they are still true.

<!-- fr:journal kind=finding scope=plan id=older-doc-statements-resolved created=2026-12-23T08:29:06+00:00 state=open resolves=older-doc-statements out_of_scope=true -->
### older-doc-statements-resolved · finding [out-of-scope] · resolves older-doc-statements: Older statements in five pages are out of date

All predate this change, which only added its own lines to these pages.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-23T08:29:06+00:00 state=open resolves=l-docs-accuracy-r1 out_of_scope=true -->
### l-docs-accuracy-r1-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r1: AGENTS.md says a PR checkout is still fr 9.1, that plain pytest runs the pre-9.2 side, and names an artifact-tests job

The paragraph predates this change.

<!-- fr:journal kind=finding scope=plan id=omp-batched-reviewers-unseen-resolved created=2026-12-23T08:29:06+00:00 state=open resolves=omp-batched-reviewers-unseen out_of_scope=true -->
### omp-batched-reviewers-unseen-resolved · finding [out-of-scope] · resolves omp-batched-reviewers-unseen: fr does not see reviewers that omp spawned in one batched `task` call

The omp session reader is not part of this change. Each reviewer was dispatched again in a call of its own.

<!-- fr:journal kind=finding scope=plan id=older-doc-statements-reopen-1 created=2026-12-24T10:24:32+00:00 state=open resolves=older-doc-statements answered_by=operator -->
### older-doc-statements-reopen-1 · finding [open] · reopen older-doc-statements: the operator asked for the fix in this PR

<!-- fr:journal kind=finding scope=plan id=older-doc-statements-resolved-2 created=2026-12-24T10:24:46+00:00 state=fixed resolves=older-doc-statements answered_by=operator -->
### older-doc-statements-resolved-2 · finding [fixed] · resolves older-doc-statements: Older statements in five pages are out of date

Operator: fix in this PR. AGENTS.md, README.md, docs/herdr-control-sessions.md and artifact-versioning.md with its mirror now say what the code does; the same statement in artifacts/trigger.py too.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-reopen-1 created=2026-12-24T10:24:58+00:00 state=open resolves=l-docs-accuracy-r1 answered_by=operator -->
### l-docs-accuracy-r1-reopen-1 · finding [open] · reopen l-docs-accuracy-r1: the operator asked for the fix in this PR

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved-2 created=2026-12-24T10:25:10+00:00 state=fixed resolves=l-docs-accuracy-r1 answered_by=operator -->
### l-docs-accuracy-r1-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r1: AGENTS.md says a PR checkout is still fr 9.1, that plain pytest runs the pre-9.2 side, and names an artifact-tests job

Covered by the operator's answer to fix the older statements in AGENTS.md in this PR: the paragraph now says that tests run past S1's gate with or without the flag, and names no artifact-tests job.

<!-- fr:journal kind=review scope=plan id=merge-main-11-2-0 created=2026-12-24T10:25:29+00:00 -->
### merge-main-11-2-0 · review · Review of the merge with main 11.2.0

MergeReview1 read the merge, host_slots on load_host, and the corrected statements. findings: merge-r1, merge-r2, merge-r3 (in), merge-r4 (out, same class as older-doc-statements, corrected with it).

<!-- fr:journal kind=finding scope=plan id=merge-r1 created=2026-12-24T10:25:41+00:00 state=open review_scope=in -->
### merge-r1 · finding [open] (reviewer: in scope) · A schema_version too long to print in hosts.yaml ends in a traceback

load_host raised a plain ValueError, which host_slots did not catch.

<!-- fr:journal kind=finding scope=plan id=merge-r1-resolved created=2026-12-24T10:25:51+00:00 state=fixed resolves=merge-r1 -->
### merge-r1-resolved · finding [fixed] · resolves merge-r1: A schema_version too long to print in hosts.yaml ends in a traceback

host_slots turns every ValueError of the reader into a CapacityError. Test: test_a_version_too_long_to_print_is_refused.

<!-- fr:journal kind=finding scope=plan id=merge-r2 created=2026-12-24T10:26:03+00:00 state=open review_scope=in -->
### merge-r2 · finding [open] (reviewer: in scope) · A slots value of more than 4300 digits crashes the output

<!-- fr:journal kind=finding scope=plan id=merge-r2-resolved created=2026-12-24T10:26:14+00:00 state=refuted resolves=merge-r2 -->
### merge-r2-resolved · finding [refuted] · resolves merge-r2: A slots value of more than 4300 digits crashes the output

Reachable only by a hexadecimal number of thousands of digits in the operator's own file. Nothing is granted and no real host file holds one, so a bound would guard a state that does not occur.

<!-- fr:journal kind=finding scope=plan id=merge-r3 created=2026-12-24T10:26:25+00:00 state=open review_scope=in -->
### merge-r3 · finding [open] (reviewer: in scope) · docs/host-capacity.md said fr asks from the terminal server the slot was reserved from

<!-- fr:journal kind=finding scope=plan id=merge-r3-resolved created=2026-12-24T10:26:37+00:00 state=fixed resolves=merge-r3 -->
### merge-r3-resolved · finding [fixed] · resolves merge-r3: docs/host-capacity.md said fr asks from the terminal server the slot was reserved from

The page says the answer counts only from that server.

<!-- fr:journal kind=decision scope=plan id=d-slots-load-host created=2026-12-24T10:26:48+00:00 -->
### d-slots-load-host · decision · host_slots reads hosts.yaml through S4-A's load_host

The spec asks for it once load_host is on main, and it landed with v11.2.0. The file now needs schema_version: 1, and a mistake in any key stops a reservation.

<!-- fr:journal kind=finding scope=plan id=omp-batched-reviewers-unseen-resolved-2 created=2026-12-24T10:27:13+00:00 state=open resolves=omp-batched-reviewers-unseen tracked_by=derio-net/super-fr#2207 answered_by=operator -->
### omp-batched-reviewers-unseen-resolved-2 · finding [deferred → derio-net/super-fr#2207] · resolves omp-batched-reviewers-unseen: fr does not see reviewers that omp spawned in one batched `task` call

Operator: already filed as #2207.
