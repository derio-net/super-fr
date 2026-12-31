<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-omp-command-visibility--omp-pin-env

<!-- fr:journal kind=discovery scope=plan id=scenario-fails-on-main created=2026-12-31T19:40:55+00:00 phase=1 -->
### scenario-fails-on-main · discovery · Against origin/main's bundle the scenario's points 1 and 2 fail; against this branch all ten pass (phase 1)

P1.T4.S2. The scenario and its helper ran against origin/main's committed fr-omp.js
(f9cd5e287d, exported with `git archive`, the checks of points 1 and 2 made non-fatal).
Point 1: `git status --short` reached omp as
`export FR_HARNESS_FR='9.9.9 /opt/fr-standin' FR_HARNESS=omp; git status --short` and raised a
card under the rule `git status*: allow`. Point 2: the card for `fr probe` had that export as
its title and input. Against this branch's bundle all ten points pass
(tests/integration/test_scenarios.py::test_omp_command_visibility, about 20 s, no process left).

<!-- fr:journal kind=discovery scope=plan id=reading-the-pin-re-pins created=2026-12-31T19:40:55+00:00 phase=1 -->
### reading-the-pin-re-pins · discovery · A command that only reads FR_HARNESS_FR counts as naming it and re-pins the next calls (phase 1)

`namesPin` matches the variable as a whole word, so `echo "$FR_HARNESS_FR"` marks the session,
as the spec's whole-word rule says. The first probe walk showed it: every call after such an
echo carried the prefix until one ran. The scenario therefore never names a pin variable in a
command that should stay unchanged: a stand-in fr prints the pin it sees instead. docs/omp.md
says that reading counts.

<!-- fr:journal kind=discovery scope=plan id=omp-extension-stop-unbound created=2026-12-31T19:40:55+00:00 phase=1 -->
### omp-extension-stop-unbound · discovery · test_omp_extension already failed on origin/main: its idle-stop check never bound the session (phase 1)

tests/scenarios/omp-extension.sh drove session_stop for `s1` with no binding, and since
super-fr#2041 the idle guard asks only about a bound session, so the stop was allowed and the
scenario failed (reproduced on origin/main's tree). The scenario now writes `s1`'s binding into
its own FR_SESSIONS_DIR (inside its throwaway world, never the caller's index), and also checks
that after session_start an allowed workspace call returns null, and without one carries the
prefix.

<!-- fr:journal kind=decision scope=plan id=mark-by-call-order created=2026-12-31T19:40:55+00:00 phase=1 -->
### mark-by-call-order · decision · The re-pin mark compares call order numbers, so a denied or blocked naming call changes nothing (phase 1)

shell-pin.ts `PinMarks` numbers each call at its tool_call. A restoring call's integer
`trace.status` removes the mark only when it is numbered after the last naming call that ran
and no naming call is open at that moment. A naming call that joined while a restoring call was
in flight and was then denied or blocked is forgotten without voiding that restoring call. A
naming call whose tool_call has no id can never be ended, so it stays open (prefix for the rest
of the session); omp always gives an id. Calls are tracked by tool call id, so a subagent's
result and one with no session id reach their own record.

<!-- fr:journal kind=decision scope=plan id=fr-pin-module-cycle created=2026-12-31T19:40:55+00:00 phase=1 -->
### fr-pin-module-cycle · decision · fr.ts imports the names from pin.ts, which imports runFr from fr.ts (phase 1)

The spec puts `withoutPin` and `writePin` in fr.ts and keeps pin.ts the one place for the two
variable names, while pin.ts's `frIdentify` (imported by both adapters) needs `runFr`. The two
modules use each other only inside functions, so the ES module cycle is safe unbundled and in
the bun bundles; fr.ts says so in its header. Moving `frIdentify` would have touched the
OpenCode plugin's sources, which the phase does not list.

<!-- fr:journal kind=discovery scope=plan id=early-call-waits-for-identity created=2026-12-31T19:40:55+00:00 phase=1 -->
### early-call-waits-for-identity · discovery · A call judged before session_start ended waits for the identity, as the old rewrite did (phase 1)

Such a call carries the prefix, and the prefix still awaits `fr --identity` within the call's
budget. A bun test that resolved the identity while the call was in its gates was racy: the
session could finish first and the call then correctly went out unchanged. The test now uses an
identity that never answers and a 1 s budget, and expects `export FR_HARNESS=omp; ls`.

<!-- fr:journal kind=discovery scope=plan id=omp-store-already-strips created=2026-12-31T19:40:55+00:00 phase=1 -->
### omp-store-already-strips · discovery · R9 needed no product change: strip_pin already reads plain and prefixed commands (phase 1)

tests/unit/test_run_observed_omp.py gains a session file with one prefixed and one plain
`fr verification walk --run r1` (the captured call, duplicated); both are witnessed and read
without the prefix. It passed before any product change, so it guards R9 rather than driving
it. Scenario point 10 checks the same on the session file the real omp wrote in the walk.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-31T19:40:55+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

generated files and tests only

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T19:40:55+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario is evidence; S2 shows it can fail

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T19:58:00+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A naming call that timed out or ran as a service, or any with omp's shell visualization off, never counts as ended, so the prefix stays for the rest of the session (phase 1)

Returned by PhaseOneReviewer to a review that was abandoned (ticket e0df80979ce7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T19:58:00+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The direnv walk uses the path as written while omp uses the real path, so an .envrc above a symlink's target replaces the pin with no prefix (phase 1)

Returned by PhaseOneReviewer to a review that was abandoned (ticket e0df80979ce7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T19:58:00+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · LEADING_CD misses escaped or mixed-quoted cd targets that omp reads, so an .envrc there replaces the pin with no prefix (phase 1)

Returned by PhaseOneReviewer to a review that was abandoned (ticket e0df80979ce7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T19:58:00+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · operator_fr_fingerprint reads the identity string in FR_HARNESS_FR as a path, so a walk in a pinned shell cannot notice that the operator's fr changed (phase 1)

Returned by PhaseOneReviewer to a review that was abandoned (ticket e0df80979ce7); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · Spec R4 and "The mark" still say a backgrounded or status-less naming call stays open for the session, which the code and docs no longer do (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=out same-as=p1-r4 -->
### p1-r11 · finding [open] (reviewer: out of scope) (same as p1-r4) · operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a walk in a pinned shell cannot notice a changed operator fr (same as p1-r4) (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A prefixed call with a shell syntax error never runs the export but clears the re-pin mark, so every later call is unprefixed and unpinned (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · A call judged unchanged that waits on its approval card runs without pin or prefix when a naming call of the same turn runs first (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · /reload drops the re-pin marks and the remembered absolute fr path while omp keeps the shell, so a lost pin is never restored and fr's children start another fr (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · leadingCd skips omp's path normalisation (file://, leading ":" or "@", Unicode spaces), so an .envrc there replaces the pin with no prefix (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-31T20:17:52+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · A backgrounded naming call collected with omp's wait tool never counts as ended, so the prefix stays for the rest of the session (phase 1)

Returned by PhaseOneReviewerB to a review that was abandoned (ticket a05468d5e490); kept by fr at the abandon.
