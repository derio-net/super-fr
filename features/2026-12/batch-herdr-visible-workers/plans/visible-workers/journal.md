<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-herdr-visible-workers--visible-workers

<!-- fr:journal kind=decision scope=plan id=draft-pr-timing created=2026-12-29T08:18:07+00:00 -->
### draft-pr-timing · decision · The draft PR opens at deliver, not after the spec

The dispatch brief asks for a draft PR once the spec is committed. fr pr create refuses before deliver (open the draft during delivery after publication), and fr is the only allowed way to open it. The branch is pushed.

<!-- fr:journal kind=decision scope=plan id=visible-dispatch-through-runner-class created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-dispatch-through-runner-class · decision · Both scenarios dispatch through the installed runner class; every driver pass is the real `fr triage batch drive` (phase 1)

`fr triage batch dispatch` needs forge reads and writes (claims, approval label, member
comments) that no scenario fixture serves for more than one issue, so herdr-core-visible.sh and
herdr-visible-live.sh dispatch through the installed `load_runner("herdr-core")`: its
`dispatch`, then `show_sessions`, which is what the command calls once its event is saved.
Every driver pass in both is the installed `fr triage batch drive --once --yes --keep-sessions`
against the fake REST forge of merge-train-label-gate (shared setup in
tests/scenarios/_visible_forge.sh). The command paths (dispatch, adopt, replace, recover,
repair) are covered by tests/unit/test_session_tabs.py and test_triage_batch_replace.py.

<!-- fr:journal kind=decision scope=plan id=visible-tests-never-reach-a-window created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-tests-never-reach-a-window · decision · No test or stub scenario can reach the operator's Herdr window (phase 1)

`tests/conftest.py` gains an autouse fixture that points `fr_herdr._app.PROGRAM` at a name on
no PATH, so every unit test reads "herdr-app is not on PATH" unless it fakes the seam. The
four existing herdr-core scenarios put a stub `herdr-app` (no window) first on PATH: dispatch
and replace now read the window, and without the stub a local run would have run the
operator's real `herdr-app ls`.

<!-- fr:journal kind=decision scope=plan id=visible-view-warnings created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-view-warnings · decision · SessionView carries `warnings` beside the spec's fields, and the `hc attach` hint is in the herdr-core reason (phase 1)

A worker that is visible can still need a word: its tab could not be named or confirmed, or
hc's keep could not be turned off (R6a). Those go in `SessionView.warnings`; the reason stays
the reason it is not visible. `hc attach <address>` is hc's command, so `hc_visible` appends it
to the reason; `fr.triage.session_tabs` stays runner-neutral and says each reason and warning
once per worker until the worker is seen visible.

<!-- fr:journal kind=decision scope=plan id=visible-live-walk-safety created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-live-walk-safety · decision · The live walk proves its core new and empty instead of reading the operator's (phase 1)

herdr-visible-live.sh never calls hc in the inherited environment. It switches to its own
HC_SESSION, scratch XDG_* folders and HERDR_APP_HOME under /tmp, then refuses unless the core
it reaches has been up under 60 seconds with no live or finished terminal, and, when
FRHV_OPERATOR_CORE is given, has another id. Only a core so proven is stopped at exit; its
terminals are killed first, its app is stopped by pid, the scratch folders are removed. It
owes the walk (exit 3) with no herdr-app, hc or omp on PATH or no display.

<!-- fr:journal kind=discovery scope=plan id=herdr-window-reopen created=2026-12-29T09:45:07+00:00 phase=1 -->
### herdr-window-reopen · discovery · After `window.close` a second `herdr-app` does not bring the window back within 20 seconds (phase 1)

Measured on herdr-app 0.1.21 with the walk's own HERDR_APP_HOME: `herdr-app do window.close`
leaves the app running (`herdr-app ls` answers "the window did not answer"), and starting
`herdr-app` again did not make `ls` answer within 20 seconds. The live walk reopens the window
as a person restarting Herdr does: its own app is stopped by pid and started anew; the hc
terminals live on and the next driver pass shows the worker dispatched while it was closed.

<!-- fr:journal kind=discovery scope=plan id=herdr-labels-measured created=2026-12-29T09:45:07+00:00 phase=1 -->
### herdr-labels-measured · discovery · Herdr's own terminals carry herdr.space and herdr.tab, and hc rewrites `where` with the tab name (phase 1)

Captured 2026-12-29 (tests/fixtures/herdr-app/): a terminal Herdr opened has labels
`herdr.space`, `herdr.tab` and `herdr.seen`, so a driver started from a Herdr tab passes R1's
label test. A labelled worker's `where` follows its tab (`ctl / 6`, then `ctl / batch-a #1`
after the rename); fr never reads it to find a worker. A hidden helper is listed only in its
parent's `sub_agents`, never as a pane.

<!-- fr:journal kind=discovery scope=plan id=visible-step-after-failed-collect created=2026-12-29T09:45:07+00:00 phase=1 -->
### visible-step-after-failed-collect · discovery · A pass that fails before its first collect makes the show step warn once that facts.json is missing (phase 1)

The show step reads facts.json and judgements.yaml from the state directory. When a pass
ends before any collect wrote facts.json (seen once in the stub scenario while its fake gh
ran on a system Python 3.9), the step says once "no worker was shown in a tab this pass" with
the missing file; the pass's own error is unchanged.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · OSError and undecodable output from herdr-app escape WindowError, so dispatch fails and the board loses every status (phase 1)

**p1-r1 · in scope · high: some `herdr-app` failures escape `WindowError`, so they fail the dispatch and blank the board**
- **Where:** `_app.py:59-66` catches only `FileNotFoundError` and `TimeoutExpired`. `hc_visible.dispatch_space` (lines 114-122 of the file) catches only `WindowError` and `HcError`, although `hc_runner.py:420` says "never raises".
- **Reproduced:** `dispatch_space()` raised in three cases:
  - a non-executable `herdr-app`: `PermissionError`
  - a file in a wrong format: `OSError: Exec format error`
  - output that is not UTF-8: `UnicodeDecodeError`
- **Effect:**
  - Dispatch aborts before `hc run`, against R6 and R12.
  - `session_notes` raises for a blocked worker. `triage_kanban_cmd.py:352-362` then discards the statuses it already read, so every session of that runner shows `unknown`.
  - `show()` loses the whole call instead of giving each worker its reason and `hc attach`.
- **Fix:** in `_run_app`, turn `OSError` and `UnicodeDecodeError` into `WindowError`. Add those cases to the seam's failure test.
- **Why in scope:** this change adds the seam and puts it in front of dispatch and the board.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The finally shows workers after SIGTERM or Ctrl-C and can outlast the supervisor's 10 s grace, so the lease is never released (phase 1)

**p1-r2 · in scope · high: an interrupted pass still runs the full show step, which can outlast the supervisor's grace period**
- **Where:** the `finally` in `wave_driver_execute.py`, `run_pass`.
- **Failing case:**
  1. SIGTERM becomes `KeyboardInterrupt` (`triage_drive_loop.py:231-248`), and `_show_workers` then runs.
  2. With one hidden or parked worker, it can wait 10 seconds, plus window reads of up to 5 seconds and the hc calls.
  3. `supervise.py:36` sends SIGKILL after `GRACE_S = 10.0`.
  4. `driver.release_lease()` (`triage_drive_loop.py`, the `except KeyboardInterrupt` in `_run_driver`) never runs. The lease stays held until it expires, and `replace --recover` refuses while it is live.
- **Ctrl-C:** it also starts new label writes and a wait of 10 seconds or more.
- **Fix:** show after a normal return and after an `Exception`, but not after `KeyboardInterrupt` or `SystemExit`. R8 names restarts, quiet passes, essential-only passes and forge errors, not a stop request. Add a `KeyboardInterrupt` case to `test_every_way_out_of_a_yes_pass…`, which has none.
- **Why in scope:** the new `finally` causes the delay.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Tab naming decides from a listing up to 10 s old and overwrites a name the operator just gave (phase 1)

**p1-r3 · in scope · medium: fr can overwrite a name the operator just gave a tab**
- **Where:** `hc_visible._name` and `_unnamed` decide from `w.where`. For a worker already in a pane, that is the listing read at the start of `show()`. `_wait` (up to 10 seconds for other workers) and the `keep` calls run before the rename.
- **Reproduced:** A sat in unnamed tab `6` while B was being waited for. I renamed A's tab to `mine` one second in. fr then renamed it to `batch-a #1`.
- **Effect:** this breaks R4's "never renames a tab that a person named".
- **Fix:** when any tab looks unnamed, read the window again just before renaming and re-check `_unnamed` on that listing. Add this case as a test.
- **Why in scope:** the naming rule is new here.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A kept fr_tab after a park leaves the new tab numbered forever when its pane is late or the rename fails once (phase 1)

**p1-r4 · in scope · medium: a parked worker's new tab can stay numbered forever**
- **Where:** `hc_visible._unnamed` requires `w.labelled or "fr_tab" not in labels`. `fr_tab` survives a park, and `labelled` is true only during the call that set `herdr.space`.
- **Reproduced, two ways** for a worker that already had `fr_tab`:
  - The pane appears after the 10-second deadline. The next pass reports it visible in tab `7`, with no rename and no warning.
  - The rename fails once. The next pass also leaves it at `7`.
- **Effect:** R4 allows this name, because fr put the worker there.
- **Fix:** when fr sets `herdr.space` on a hidden worker, clear the old `fr_tab` too. A later pass then still sees the tab as never named. Test both cases.
- **Why in scope:** `fr_tab` and its rule are new.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A recorded dispatch is not shown when a forge write fails, nor after dispatch --repair --handle (phase 1)

**p1-r5 · in scope · medium: a recorded dispatch is not shown when a forge write fails, nor after `--repair --handle`**
- **Where:** in `batch_dispatch.py`, `dispatch_batch` saves the event, then calls `_report_forge_writes`, which exits with code 1 on any failed label or comment (lines 606-613). `show_batch` comes after it. `_record_missing` saves a dispatch event and never calls `show_batch`.
- **Failing case:** a GitHub error on one member label leaves a live, recorded worker that is never checked or named, with its `keep` left on. The operator gets no `hc attach` line. The suggested `--repair` does not show it either.
- **Adopt:** it has the same gap when a step after "record the dispatch event" fails (`_run_adopt_steps`), though its re-run does show the worker.
- **Effect:** R9 ties showing to the saved event, not to the forge writes.
- **Fix:** call `show_batch` right after the save in `dispatch_batch`, or in a `finally` around the forge writes. Call it in `_record_missing` as well.
- **Why in scope:** this change chose where the call goes.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The live walk's cleanup can rm -rf a folder named by an inherited `world` variable (phase 1)

**p1-r6 · in scope · medium: the live walk can delete a folder named by an inherited `world` variable**
- **Where:** `herdr-visible-live.sh:68` runs `rm -rf "$root" "${world:-}"`. The trap is set at line 70, but `world` is first assigned at line 94.
- **Failing case:** the caller's environment has `world=/some/dir` exported and the script stops at any check in between, for example "the core reached is not new and empty". Cleanup then deletes `/some/dir`.
- **Fix:** set `world=""` beside `APP=""` and `OURS=""`, before the trap.
- **Why in scope:** this is a new script whose contract is to touch nothing of the operator's.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · A drive limited to named batches also shows and labels other batches' workers (phase 1)

**p1-r7 · in scope · low: a drive limited to named batches shows and labels other batches' workers**
- **Where:** `_show_workers` passes every batch in `judgements.yaml` to `show_pass` and ignores `self.named`. The rest of the driver selects with `_chosen`.
- **Failing case:** `fr triage batch drive b1 --yes` puts a parked worker of `b2` back in a tab, in `b1`'s driver's space. R8 and the operator page both say "its batches".
- **Fix:** when `self.named` is set, filter to those batches. Otherwise keep the whole scope, so dispatched batches without a wave are still shown.
- **Why in scope:** the item set is new.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · placement() counts hits by address alone, so the same address under another name makes a shown terminal read as hidden (phase 1)

**p1-r8 · in scope · low: an address shared with another machine's space makes a shown terminal read as hidden**
- **Where:** `hc_visible.placement` collects hits by address alone, requires exactly one, and only then compares the name. R1 says "lists it once, by address and by hc name".
- **Reproduced:** I added a second pane with address `t13` and another name. `driver_space` then returned no space for the real `t13`.
- **Effect:** new workers start hidden, and workers in tabs are reported as hidden.
- **Inference:** the captures have a `machine` field on each space, but none shows a remote space. That a remote core's `t13` is listed under that same bare address is my assumption.
- **Fix:** match on address and name together, then require one hit. Test the collision.
- **Why in scope:** the rule is new and stricter than R1.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Live workers of abandoned batches are never shown or reported, against R8 and the operator page (phase 1)

**p1-r9 · in scope · low: batches whose PR was closed unmerged are left out, and no page says so**
- **Where:** `session_tabs._GONE` includes `abandoned` and `left-scope`. The plan (P1.T3.S1) excludes only cancelled, archived and never dispatched batches. R8 and `docs/herdr-control-sessions.md` ("Every driver pass") promise every live worker of the driver's batches.
- **Failing case:** a worker closes its PR to open another, then waits on a form in no tab. The batch reads `abandoned`, so no pass shows it or reports it. That is the stall in #2290.
- **Merged batches:** a live worker of a merged, unarchived batch is still shown, which is right.
- **Fix:** drop `abandoned` from `_GONE`; workers that are not live are already skipped. State the remaining exclusions on the page.
- **Why in scope:** the set is defined by this change.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-29T10:10:13+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · session_tabs.py is not covered by the driver layering test its docstring relies on (phase 1)

**p1-r10 · in scope · low: the layering test does not cover the new module**
- **Where:** `session_tabs.py` says it imports no `fr.commands`, `fr_dispatch` or `typer`. `test_triage_driver_layering.py:20` checks only `wave_driver*.py` and the four files in `NAMED`.
- **Failing case:** an `fr_dispatch` import added to `session_tabs.py` passes CI, although the driver modules import that file.
- **Fix:** add `session_tabs.py` to `NAMED` and assert that it is checked.
- **Why in scope:** the module and its promise are new.

<!-- fr:journal kind=decision scope=plan id=show-not-after-stop created=2026-12-29T10:10:13+00:00 phase=1 -->
### show-not-after-stop · decision · A pass stopped by Ctrl-C or SIGTERM shows no worker (phase 1)

The spec's Design says the show step runs in a finally around the whole pass. After review p1-r2 it runs after a normal return and after an error, not after KeyboardInterrupt or SystemExit: a wait of 10 seconds could outlast the supervisor's grace and keep the lease held. R8 names no stop request, and the first pass of the next driver shows the worker.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-29T10:10:13+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: ten findings, all in scope, all fixed (phase 1)

PhaseOneReviewer reviewed 8e007dcbd4..ae76ce38b1 and raised p1-r1 to p1-r10. Fixed in ae76ce38b1..7fdea9c595, each with a test. FixCheckerOne checked the fix: ten fixed, nothing unrelated, nothing new.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: OSError and undecodable output from herdr-app escape WindowError, so dispatch fails and the board loses every status (phase 1)

Fixed in 97bdff2802; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The finally shows workers after SIGTERM or Ctrl-C and can outlast the supervisor's 10 s grace, so the lease is never released (phase 1)

Fixed in a491333d13; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Tab naming decides from a listing up to 10 s old and overwrites a name the operator just gave (phase 1)

Fixed in 2d59eafa73; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A kept fr_tab after a park leaves the new tab numbered forever when its pane is late or the rename fails once (phase 1)

Fixed in f24d537c80; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A recorded dispatch is not shown when a forge write fails, nor after dispatch --repair --handle (phase 1)

Fixed in 907dcbecfc; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The live walk's cleanup can rm -rf a folder named by an inherited `world` variable (phase 1)

Fixed in 5b4ff453aa; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: A drive limited to named batches also shows and labels other batches' workers (phase 1)

Fixed in 5620c2e1aa; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: placement() counts hits by address alone, so the same address under another name makes a shown terminal read as hidden (phase 1)

Fixed in 6c61b05991; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Live workers of abandoned batches are never shown or reported, against R8 and the operator page (phase 1)

Fixed in 8763504cd3; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-29T10:10:13+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: session_tabs.py is not covered by the driver layering test its docstring relies on (phase 1)

Fixed in 477fe52234; confirmed by the fix check.
