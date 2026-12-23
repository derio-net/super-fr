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
