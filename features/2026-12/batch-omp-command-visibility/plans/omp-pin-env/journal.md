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

<!-- fr:journal kind=review scope=plan id=review-p1-final created=2026-12-31T21:17:01+00:00 phase=1 -->
### review-p1-final · review · independent review of the final design, with two fix checks (phase 1)

Reviewers: PhaseOneReviewer and PhaseOneReviewerB (first design, p1-r1 to p1-r11), PhaseOneReviewerC (final design, p1-r12 to p1-r16). Fix checks: FixCheckerOne (p1-r13, p1-r14, p1-r15 fixed), FixCheckerTwo (p1-r12 fixed; raised p1-r17).

<!-- fr:journal kind=decision scope=plan id=design-prefix created=2026-12-31T21:17:01+00:00 phase=1 -->
### design-prefix · decision · The pin moved from omp's environment plus tracking to omp's own command prefix (phase 1)

Two reviews found ten gaps in tracking what may have changed omp's kept shell. PI_SHELL_PREFIX is a documented omp variable that omp applies when it runs a command, below approval, so each run sets the pin afresh and no state is kept. The spec was rewritten for it and reviewed by PhaseOneReviewerC with the code. The answer to design question 1 (visible prefix on the call after a naming command) is not needed any more: no prefix is visible and the pin returns with every command.

<!-- fr:journal kind=decision scope=plan id=review-round-provenance created=2026-12-31T21:17:01+00:00 phase=1 -->
### review-round-provenance · decision · The extra review round was granted by an orchestrator under the operator's delegation (phase 1)

Request review-rounds-feat-batch-omp-command-visibility-1543ca1ba064, answer "One more round". Orchestrator agent 9165 stated that it selected this option, not a person typing, under the operator's delegation to decide such review-limit questions (its session 01a284a2-1579-7650-952d-a69d7cd8c7b6, user message #1609; read and confirmed). It stated that it did not answer the two design questions of the brainstorm; those are recorded as received through this session's form.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · LONE_CD accepts command substitution, so `!cd $(fr …)` runs fr without the pin, though omp does not treat it as a lone cd (phase 1)

LONE_CD accepts command substitution, so `!cd $(fr …)` runs fr without the pin, though omp does not treat it as a lone cd

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · The prefix lifted for a lone cd stays off until the next holds(), so a model call already judged and waiting on its card runs with no pin and no prefix (phase 1)

The prefix lifted for a lone cd stays off until the next holds(), so a model call already judged and waiting on its card runs with no pin and no prefix

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · docs/omp.md, parity.yaml and the spec say eval cells carry no pin, but an eval cell's sh() commands now do (phase 1)

docs/omp.md, parity.yaml and the spec say eval cells carry no pin, but an eval cell's sh() commands now do

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · The scenario's "nothing still running" check and its cleanup cannot see the omp worker daemon it leaves behind (phase 1)

The scenario's "nothing still running" check and its cleanup cannot see the omp worker daemon it leaves behind

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=out same-as=p1-r11 -->
### p1-r16 · finding [open] (reviewer: out of scope) (same as p1-r11) · operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a changed operator fr goes unnoticed (same as p1-r11) (phase 1)

operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a changed operator fr goes unnoticed (same as p1-r11)

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-31T21:17:01+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · LONE_CD accepts a backslash inside single quotes, so under a fish login shell `!cd '\''(fr x)\'` runs fr without the pin (phase 1)

LONE_CD accepts a backslash inside single quotes, so under a fish login shell `!cd '\''(fr x)\'` runs fr without the pin

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A naming call that timed out or ran as a service, or any with omp's shell visualization off, never counts as ended, so the prefix stays for the rest of the session (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The direnv walk uses the path as written while omp uses the real path, so an .envrc above a symlink's target replaces the pin with no prefix (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: LEADING_CD misses escaped or mixed-quoted cd targets that omp reads, so an .envrc there replaces the pin with no prefix (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A prefixed call with a shell syntax error never runs the export but clears the re-pin mark, so every later call is unprefixed and unpinned (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: A call judged unchanged that waits on its approval card runs without pin or prefix when a naming call of the same turn runs first (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: /reload drops the re-pin marks and the remembered absolute fr path while omp keeps the shell, so a lost pin is never restored and fr's children start another fr (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: leadingCd skips omp's path normalisation (file://, leading ":" or "@", Unicode spaces), so an .envrc there replaces the pin with no prefix (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: A backgrounded naming call collected with omp's wait tool never counts as ended, so the prefix stays for the rest of the session (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: Spec R4 and "The mark" still say a backgrounded or status-less naming call stays open for the session, which the code and docs no longer do (phase 1)

The code that this finding is about no longer exists: the pin is in omp's PI_SHELL_PREFIX, which omp adds to every run. Confirmed fixed by PhaseOneReviewerC.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: LONE_CD accepts command substitution, so `!cd $(fr …)` runs fr without the pin, though omp does not treat it as a lone cd (phase 1)

The pattern takes only plain, escaped and simply quoted words. FixCheckerTwo: fixed (6,000 fuzzed commands, bash and zsh).

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: The prefix lifted for a lone cd stays off until the next holds(), so a model call already judged and waiting on its card runs with no pin and no prefix (phase 1)

The lift lasts for one read of the prefix. FixCheckerOne reproduced the race before and not after.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: docs/omp.md, parity.yaml and the spec say eval cells carry no pin, but an eval cell's sh() commands now do (phase 1)

docs/omp.md, parity.yaml and the spec text tell the cell's process from its sh() commands. FixCheckerOne: fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: The scenario's "nothing still running" check and its cleanup cannot see the omp worker daemon it leaves behind (phase 1)

The check and the cleanup find the daemon by its open files. FixCheckerOne: fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: operator_fr_fingerprint reads the identity string in FR_HARNESS_FR as a path, so a walk in a pinned shell cannot notice that the operator's fr changed (phase 1)

Not caused by this change: walk.py is untouched, and the old command prefix exported the same identity string.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=open resolves=p1-r11 out_of_scope=true -->
### p1-r11-resolved · finding [out-of-scope] · resolves p1-r11: operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a walk in a pinned shell cannot notice a changed operator fr (same as p1-r4) (phase 1)

Not caused by this change: walk.py is untouched, and the old command prefix exported the same identity string.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-31T21:17:01+00:00 phase=1 state=open resolves=p1-r16 out_of_scope=true -->
### p1-r16-resolved · finding [out-of-scope] · resolves p1-r16: operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a changed operator fr goes unnoticed (same as p1-r11) (phase 1)

Not caused by this change: walk.py is untouched, and the old command prefix exported the same identity string.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-omp-command-visibility-1543ca1ba064 created=2026-12-31T21:17:04+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-omp-command-visibility-1543ca1ba064 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r17

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-31T21:17:04+00:00 phase=1 state=open resolves=p1-r17 out_of_scope=true answered_by=operator -->
### p1-r17-resolved · finding [out-of-scope] · resolves p1-r17: LONE_CD accepts a backslash inside single quotes, so under a fish login shell `!cd '\''(fr x)\'` runs fr without the pin (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-omp-command-visibility-1543ca1ba064.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-31T21:45:46+00:00 -->
### review-lenses · review · lens review: docs-accuracy, security, tests

Reviewers: LensDocsAccuracy (6 findings, 1 out of scope), LensSecurity (1), LensTests (5). Fix check: LensFixChecker, all 11 in-scope findings fixed, nothing new.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · `!` commands and eval `sh()` commands run unpinned on an omp without the prefix, and docs/omp.md does not say so

`!` commands and eval `sh()` commands run unpinned on an omp without the prefix, and docs/omp.md does not say so

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/omp.md never says that with no `fr --identity` answer no other fr is refused for the session

docs/omp.md never says that with no `fr --identity` answer no other fr is refused for the session

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · docs/omp.md says the pin selects the harness's fr, but it only makes a different PATH fr refuse and a venv fr warn

docs/omp.md says the pin selects the harness's fr, but it only makes a different PATH fr refuse and a venv fr warn

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/omp.md says only older sessions store pinned commands, but the fallback still stores them

docs/omp.md says only older sessions store pinned commands, but the fallback still stores them

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · docs/omp.md and parity.yaml say no live omp has shown the sentinel arming, but the scenario does

docs/omp.md and parity.yaml say no live omp has shown the sentinel arming, but the scenario does

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A model bash call with `pty: true` gets no prefix from omp and can run unpinned without notice

A model bash call with `pty: true` gets no prefix from omp and can run unpinned without notice

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test or scenario step uses `pty: true`, where the pin can be lost

No test or scenario step uses `pty: true`, where the pin can be lost

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The subagent test reuses the main agent's extension instance, and the scenario starts no subagent

The subagent test reuses the main agent's extension instance, and the scenario starts no subagent

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The tests compare only input.command, so a rewrite that drops name, ready or timeout passes

The tests compare only input.command, so a rewrite that drops name, ready or timeout passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · When another extension answers a lone !cd, the lifted prefix can reach another command

When another extension answers a lone !cd, the lifted prefix can reach another command

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T21:45:46+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · Scenario point 10 accepts 3 of the 4 stored fr probe commands

Scenario point 10 accepts 3 of the 4 stored fr probe commands

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T21:45:46+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · docs/omp.md says two gaps wait for a live walk, but other lines and the parity notes name more

docs/omp.md says two gaps wait for a live walk, but other lines and the parity notes name more

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: `!` commands and eval `sh()` commands run unpinned on an omp without the prefix, and docs/omp.md does not say so

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/omp.md never says that with no `fr --identity` answer no other fr is refused for the session

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: docs/omp.md says the pin selects the harness's fr, but it only makes a different PATH fr refuse and a venv fr warn

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/omp.md says only older sessions store pinned commands, but the fallback still stores them

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: docs/omp.md and parity.yaml say no live omp has shown the sentinel arming, but the scenario does

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A model bash call with `pty: true` gets no prefix from omp and can run unpinned without notice

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test or scenario step uses `pty: true`, where the pin can be lost

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The subagent test reuses the main agent's extension instance, and the scenario starts no subagent

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The tests compare only input.command, so a rewrite that drops name, ready or timeout passes

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: When another extension answers a lone !cd, the lifted prefix can reach another command

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T21:45:46+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: Scenario point 10 accepts 3 of the 4 stored fr probe commands

Fixed in 5c7b60827e, confirmed by LensFixChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T21:45:46+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: docs/omp.md says two gaps wait for a live walk, but other lines and the parity notes name more

The text was there before this change, and the other gaps it leaves out are not about the pin.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2026-12-31T21:56:35+00:00 state=open resolves=l-docs-accuracy-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2399 -->
### l-docs-accuracy-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2399] · resolves l-docs-accuracy-r6: docs/omp.md says two gaps wait for a live walk, but other lines and the parity notes name more

Filed at deliver as https://github.com/derio-net/super-fr/issues/2399.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved-2 created=2026-12-31T21:56:58+00:00 phase=1 state=open resolves=p1-r16 tracked_by=https://github.com/derio-net/super-fr/issues/2400 -->
### p1-r16-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2400] · resolves p1-r16: operator_fr_fingerprint still reads the identity string in FR_HARNESS_FR as a path, so a changed operator fr goes unnoticed (same as p1-r11) (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2400.
