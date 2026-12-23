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
