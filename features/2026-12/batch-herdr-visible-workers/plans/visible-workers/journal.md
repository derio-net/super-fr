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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · herdr-control-sessions.md:283 puts the hidden-worker note in a "Needs you" row of the Batches page; it is the card hint there and a Backlog "Needs you now" row, and conflict sessions are never read

**l-docs-accuracy-r1 · in · medium: the page puts the hidden-worker note in a row the Batches page does not have, and promises it for sessions the board never reads**
- **Page:** `docs/herdr-control-sessions.md:283-284`: "its note in the 'Needs you' row of the Batches page says so".
- **Code, place:**
  - On the Batches page the note is the hint on the batch's card (`packages/fr/src/fr/triage/kanban.py:775-779`).
  - The row is "Needs you now" on the **Backlog** page (`views.py:735-747`, `render.py:1021`). `docs/explainers/fr-wave-driver.md:914-916` also puts "Needs you now" on the Backlog.
- **Code, coverage:** `_probes` (`packages/fr/src/fr/commands/triage_kanban_cmd.py`) asks only for the batch session and its own close-out. This section counts conflict and archive-conflict sessions as workers too (lines 235-238).
- **Failing case:** a fresh conflict session waits on a form in no tab. The page says the board shows it. Neither page does.
- **Fix:** "When a batch's session or its close-out session waits for an answer and has no pane, or fr cannot tell, the hint on its card in the Batches page and its row under **Needs you now** on the Backlog page say so and give `hc attach <address>`. The board does not read conflict sessions."
- **Why in:** this change adds the paragraph. Spec R11 has the same wrong wording.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · herdr-control-sessions.md:55 and fr-herdr README:24 still list only the fr_item and where labels, though fr now also sets herdr.space and fr_tab

**l-docs-accuracy-r2 · in · low: "fr puts two labels on it" is no longer true**
- **Page:** `docs/herdr-control-sessions.md:54-61` lists `fr_item` and `where` as the two labels. Lines 215 onward of the same page say dispatch also sets `herdr.space` and later `fr_tab`. `packages/fr-herdr/README.md:24-26` has the same two-label list, and its new paragraph contradicts it.
- **Code:** `hc_runner.py:103-105` adds `herdr.space` to `hc run`. `hc_visible.py:315` sets `fr_tab`.
- **Failing case:** an operator who runs `hc get` on a worker sees labels the opening says fr does not set.
- **Fix:** change the opening to "fr puts these labels on it", and add `herdr.space` and `fr_tab` with a link to "Workers in Herdr tabs". Do the same in the README.
- **Why in:** this change adds the labels and left the lists as they were.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The pages say every --yes pass shows workers, also one a forge error or refusal cut short, but a pass that fails in take_lease never reaches the show step

**l-docs-accuracy-r3 · in · medium: a pass that fails before `run_pass` shows no worker, but the pages say every `--yes` pass does**
- **Page:** `docs/explainers/fr-wave-driver.md:578-580`: "At the end of every `--yes` pass, also … one that a forge error or a refusal cut short". Also `docs/herdr-control-sessions.md:235`, `docs/reference/dispatch-lifecycle.md:249` and `packages/fr-herdr/README.md:59`.
- **Code:** the show step is inside `WaveDriver.run_pass` (`wave_driver_execute.py:145-159`). `one_pass` calls `driver.take_lease()` first (`packages/fr/src/fr/commands/triage_batch_cmd.py`, `one_pass`). That call fetches and pushes the state ref and raises on failure (`wave_driver_reach.py:349-364`).
- **Failing case:** in a scope with a state repo, the remote is unreachable. Each pass ends in `take_lease`, so a parked worker stays hidden with no warning for as long as the outage lasts. A pass refused because another driver holds the lease also shows nothing, which is right but contradicts "a refusal".
- **Fix:** say "once the driver holds its lease", and add: "A pass that cannot fetch the state or take the lease shows nothing." If R8 is meant to cover a state-ref failure, the code has to change instead: show on a transient `take_lease` failure, never on a lease held elsewhere.
- **Why in:** the claim and the placement of the step are both new.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md:426 still says a quiet pass does nothing, while line 578 and the code show workers on it

**l-docs-accuracy-r4 · in · low: the wave-driver page still says a quiet pass "does nothing"**
- **Page:** `docs/explainers/fr-wave-driver.md:426`: "A pass that finds none of this is quiet: it does nothing." Line 578 of the same page now says a quiet pass shows workers.
- **Code:** `_run_pass` returns `_quiet_pass`, then `run_pass` calls `_show_workers()` (`wave_driver_execute.py:152-158, 192-194`). That can label a terminal, turn `keep` off and rename a tab.
- **Fix:** "is quiet: it reads no repo and acts on no batch. With `--yes` it still shows workers that have no tab (see step 3)."
- **Why in:** this change made the sentence false.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · The pages promise a tab to every worker without a pane, but fr only reports one that already carries herdr.space

**l-docs-accuracy-r5 · in · low: the pages promise a tab to every worker without one, but fr leaves a worker that already has `herdr.space`**
- **Page:** `docs/herdr-control-sessions.md:235-236` ("shows every live worker of its batches that has no pane") and `docs/explainers/fr-wave-driver.md:580-581` ("a worker with no Herdr tab gets one").
- **Code:** `hc_visible.py:188-192`. When the label is present and no pane is listed, fr does not write the label again. For a worker older than a minute it only reports "it carries herdr.space=…, but the Herdr window lists no pane for it".
- **Failing case:** a worker keeps its label while the open window lists no pane for it. Every pass leaves it hidden, and the page gives no reason or way out beyond the warning line.
- **Fix:** add to "Every driver pass": "When the worker already has a `herdr.space` label but no pane, fr does not change the label. It says so and gives `hc attach <address>`." In the explainer, write "a worker with no Herdr tab and no `herdr.space` label gets one".
- **Why in:** the rule and both sentences are new.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · "Its batches" hides that a drive with no batch ids also shows workers of wave-less batches it does not drive

**l-docs-accuracy-r6 · in · low: "its batches" is not the set the driver shows when no batch is named**
- **Page:** `docs/herdr-control-sessions.md:235-245` and `docs/explainers/fr-wave-driver.md:580` say "its batches". `fr-wave-driver.md:78-79` defines those, with no ids given, as the batches that have a wave.
- **Code:** `_show_workers` filters only when `self.named` is set, otherwise it takes every batch in `judgements.yaml` (`wave_driver_execute.py:171-173`). `_chosen` limits driving to waved batches (`wave_driver_snapshot.py:81-84`). The plan journal (p1-r7) records the wider set as deliberate.
- **Failing case:** an operator dispatches a batch without a wave by hand and parks it. A plain `drive --yes` for the waved batches puts it back in a tab on each pass, although the page says that driver does not take it.
- **Fix:** add "With no batch ids, the driver shows the workers of every dispatched batch of the scope, also a batch with no wave that it does not drive."
- **Why in:** new behaviour that the new section leaves out.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · session_tabs.py holds the documented tab names and left-out stages but is in the covers list of neither page that describes them

**l-docs-accuracy-r7 · in · low: no page that documents the tab rules covers `session_tabs.py`**
- **Page:** the `covers:` list of `docs/herdr-control-sessions.md:6-10` has `triage/batch*.py` and `triage/wave_driver*.py`. The list in `docs/explainers/fr-wave-driver.md:11-25` does not name the new module either. Only `fr-triage.md` matches it, through `triage/**`, and that page does not describe tabs.
- **Code:** `packages/fr/src/fr/triage/session_tabs.py:30-73` holds the tab names and the left-out stages that `herdr-control-sessions.md:242-251` states.
- **Failing case:** a later change to `_GONE` or `tab_title` makes that section false, and the docs check asks for a review of `fr-triage.md` only.
- **Fix:** add `packages/fr/src/fr/triage/session_tabs.py` to the `covers:` of both pages.
- **Why in:** the module and the text that depends on it are both new.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · dispatch, adopt and replace print nothing when the worker they just recorded has no live terminal

**l-errors-r1 · in · medium: a command says nothing when its worker is already gone**
- **Where:** `packages/fr/src/fr/triage/session_tabs.py:165-182` (`show_batch`), fed by `continue` for an item with no live terminal in `hc_visible.show`.
- **Failing case:**
  1. `batch dispatch` saves its event.
  2. The worker's shell dies, or its terminal is removed, before the check.
  3. `show_sessions` returns `{}`, confirmed by running it. `show_batch` then prints neither `shown:` nor a warning.
  4. The command goes on to "dispatched batch …" and exits 0. `adopt` and `replace` behave the same way.
- **Effect:** R7 says fr must say when it cannot confirm a worker. This case is the worst one, and it is silent.
- **Fix:** when the runner is a presenter and the item has no view, warn that the runner reports no live session for it. Name the item, the recorded handle and `--recover`. The driver can stay silent, because it reports absent sessions elsewhere.
- **Why in:** this change adds the check and its silent branch.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · One hc get answer without an address raises KeyError, loses every worker's view, and is reported once as just 'address'

**l-errors-r2 · in · medium: one hc answer without an address hides every worker, and the warning reads `'address'`**
- **Where:**
  - `packages/fr-herdr/src/fr_herdr/hc_visible.py:151` (`self.info["address"]`)
  - the `except (HcError, WindowError)` in `show()`, about line 205
  - `session_tabs.py:149-152` and `171-172`, and `wave_driver_execute.py:179-180`, which print only `{exc}`
- **Failing case:** `_run_hc` returns `{}` when hc exits 0 with empty output. I gave `show()` two workers and an empty `hc get` for one of them. It raised `KeyError: 'address'`, so the healthy worker got no view either.
- **Effect:** the driver says ``runner `herdr-core` could not show its workers: 'address'`` once, then stays quiet for the rest of its life. No worker, address or `hc attach` is named.
- **Fix:**
  - Keep the address already read from `hc ls` on `_Worker`.
  - Turn a `get` answer with no address into `HcError(..., "unreadable")` for that item only.
  - In the three broad handlers, include the exception's type name.
- **Why in:** the code and the handlers are new.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · live_terminals drops a live hc ls entry with no address, so an unreadable listing reads as no session

**l-errors-r3 · in · low: an unreadable `hc ls` entry is read as "no live session"**
- **Where:** `hc_visible.py:131-135` (`live_terminals`), the filter `and entry.get("address")`.
- **Failing case:** hc lists a live terminal for the item with no `address`. `show()` returned `{}`, so neither the driver nor the command says anything. `find_terminal` in `hc_runner.py:124-125` raises `unreadable` for the same entry, so the new code departs from the existing rule. The filter could also hide one of two duplicate terminals from the R10 check.
- **Fix:** raise the same `HcError(..., "unreadable")` for a non-finished entry with no address. `show()` already turns that into the item's reason.
- **Why in:** the function is new.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · The no-space reason says the driver is in no pane when its herdr.space label is missing or stale

**l-errors-r4 · in · low: the "no space" reason is false when the driver is in a pane with a missing or stale label**
- **Where:** `hc_visible.py:74-81` (`_pane_space`) and `106-109` (the reason in `driver_space`).
- **Failing case:** the driver's terminal t13 is in a pane, but its `herdr.space` label names a space the window no longer lists. This can happen when the tab was moved and its old space closed. fr then says "neither terminal t13 nor a terminal it was started from is in a pane of this Herdr window".
- **Effect:** the operator is looking at t13 in its tab, so the message is wrong. Every new worker stays hidden, and nothing points at the label.
- **Fix:** have `_pane_space` return why it refused: no pane, no `herdr.space` label, or a label naming an unlisted space. Put that in the final reason with the terminal and the label value.
- **Why in:** the rule and its message are new.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · A worker whose pane is gone at the re-read before the rename is still reported visible, with no warning

**l-errors-r5 · in · low: a worker whose pane has gone is still reported as shown**
- **Where:** `hc_visible.py:288-290` (`_name`), `if fresh is None: continue`.
- **Failing case:** the worker is in an unnamed tab at the first read. It is then parked, or its shell dies, before the re-read. The latest listing has no pane for it, but `w.where` keeps the old one. I got `visible=True, tab='6'` with no reason and no warning, and `batch dispatch` would print `shown: … in tab '6'`.
- **Fix:** set `w.where = None` and a reason such as "its pane went away while fr checked it", so `show()` reports it with `hc attach`. The confirming read after the rename needs the same treatment when `where is None`.
- **Why in:** R3 allows "visible" only from the window's listing, and the newest listing disagrees.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · "no Herdr window is open" drops herdr-app's socket path and OS error, hiding a HERDR_APP_HOME mismatch

**l-errors-r6 · in · low: "no Herdr window is open" drops the socket and the OS error**
- **Where:** `packages/fr-herdr/src/fr_herdr/_app.py:82-83`.
- **Failing case:** the driver runs with another `HERDR_APP_HOME` than the operator's window. `herdr-app` prints `no Herdr window at <socket>: Connection refused (os error 61)`. fr replaces that with "no Herdr window is open", while the operator has a window open.
- **Effect:** the one detail that explains the mismatch is lost from the driver's warning, the command output and the board note.
- **Fix:** keep the `no-window` kind, but put `detail` in the message, for example `no Herdr window is open ({detail})`.
- **Why in:** the seam is new.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · Ctrl-C during the new show wait skips the dispatch's forge writes and never prints the --repair command

**l-errors-r7 · in · low: Ctrl-C during the new wait leaves the dispatch's forge writes undone, with no repair hint**
- **Where:** `packages/fr/src/fr/triage/batch_dispatch.py:984-992`; the same order is in `_record_missing`, line 725.
- **Failing case:**
  1. The dispatch event is saved, and `show_batch` waits silently for a tab for 10 seconds or more.
  2. The operator presses Ctrl-C. `KeyboardInterrupt` passes the `except Exception` in `show_batch`, so `_forge_writes` never runs.
  3. The members get no in-progress label or marker comment. The `--repair --yes` line is never printed, because it is only in `_report_forge_writes`.
- **Fix:** run the forge writes first and call `show_batch` in a `finally` around the report. The worker is then still shown when a forge write fails, which keeps the p1-r5 fix. Otherwise, catch the interrupt, print the `--repair` command and re-raise.
- **Why in:** this change put the wait between the save and the forge writes.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · The live walk ignores driver exit codes and deletes app.log and fr's output when it fails

**l-errors-r8 · in · low: the live walk discards the evidence of its own failures**
- **Where:** `tests/scenarios/herdr-visible-live.sh:69`, `92`, `227-236`, `243-244` and `279-280`.
- **Failing cases:**
  - The window does not start. Line 92 says it "did not answer", and `cleanup` then deletes `$root/app.log`, the only record of why.
  - A driver pass fails in check 5 or 7. `RC` is never read and `$out` is never printed, so the script reports only that the tab is missing. fr's own reason is deleted with the scratch folder.
  - A pass that exits at once with a refusal satisfies every assertion of check 4, because "nothing changed" is then trivially true. The script prints "check 4" as passed, and only check 5 fails later.
- **Fix:** after each driver pass, accept only the expected exit codes (0 or 3) and print `$out` otherwise. On a non-zero exit, print the end of `app.log` and of the last `run.N` before removing `$root`.
- **Why in:** the script is new, and it is the evidence for the live row.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test has a finished terminal with the item's fr_item label, so dropping the finished filter (a recovered worker reads as ambiguous) passes; the stub hc ls hides finished terminals too

**l-tests-r1 · in · P2: no test has a finished terminal carrying the item's `fr_item` label**
- **Where:** `live_terminals`, `packages/fr-herdr/src/fr_herdr/hc_visible.py:129-135`. The nearest test is `tests/unit/test_hc_visible.py:346`, which uses an item with no terminal at all.
- **Failing case:** remove `entry.get("state") != "finished"`. After a crash and recovery, a finished old terminal and a live new one share the label. `show()` would then call the item ambiguous (R10) and never show the live worker.
- **Why nothing catches it:** every worker in `test_hc_visible.py` is live. The scenario's stub `hc ls` drops finished terminals itself (`tests/scenarios/fixtures/herdr-core.py:317`), so its crash step can't catch it either.
- **Fix:** add two unit cases. A finished terminal alone gives `{}`. A finished one plus a live one shows the live one and writes nothing to the finished one.
- **Reason for scope:** the filter and the ambiguity rule are new here.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The runner-without-the-protocol test asserts only that "tab" is absent, so it passes when the driver warns with an AttributeError about show_sessions

**l-tests-r2 · in · P2: the "runner without the protocol is silent" test passes when the runner is not silent**
- **Where:** `tests/unit/test_session_tabs.py:275-283`, which asserts `"tab" not in out`.
- **Failing case:** drop the `session_supports(runner, "presenter")` check in `session_tabs.show`. `FakeRunner` then raises `AttributeError`, and `show_pass` prints ``runner `fake` could not show its workers: 'FakeRunner' object has no attribute 'show_sessions'``. That line does not contain "tab" and the exit code stays 0, so the test passes. Users of the classic `herdr` runner would get this warning from the driver.
- **Fix:** also assert that `"could not show"` and `"show_sessions"` are absent. Add the same check for `batch dispatch`.
- **Reason for scope:** the test is new and does not test what its name says.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The adopt and --repair --handle tests do not check that the event is saved before the worker is shown (R9)

**l-tests-r3 · in · P2: adopt and `--repair --handle` do not check that the event is saved before the worker is shown**
- **Where:** `tests/unit/test_session_tabs.py:391`, `:404` and `:429`. The code is `batch_adopt.py` `_record` and `batch_dispatch.py:724-725`.
- **Failing case:** swap `ports.save` or `ports.write` with `show_batch`. The runner is still asked once with the same item, so all three tests pass. The worker could then be shown for up to 10 seconds before its event exists, and a refused save would leave a shown but unrecorded worker. R9 says "after the event that records it is saved".
- **Fix:** use the existing `on_show` hook, as the dispatch test at line 348 does, to read `judgements.yaml` during the show and assert the event is there.
- **Reason for scope:** R9 ordering is a requirement of this change.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No test covers a driver pass that dispatches: the yes-pass test's conditional assertion never takes that branch, so the read_errors guard and same-pass showing are unpinned

**l-tests-r4 · in · P2: no test covers a driver pass that itself dispatches a batch**
- **Where:** `tests/unit/test_session_tabs.py:144-155`. The guard is `if not read_errors` at `batch_dispatch.py:984`.
- **Problem:** the test branches on its own result: `... in shown if dispatched else len(shown) == 1`. Batch b3 is in wave 2 while b1's PR is still open, so it is not dispatched and only the `else` side runs.
- **Failing case:** remove the `read_errors` guard. Each dispatch in a pass then runs its own show and wait (up to 10 seconds) in the middle of the pass, and no test fails. A pass that omits the worker it just started would also go unnoticed.
- **Fix:** add a world where the pass must dispatch. Assert unconditionally that there is one `show_sessions` call, that it comes after `dispatch`, and that it includes the new batch. Drop the conditional assertion.
- **Reason for scope:** both the guard and the test are new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · Neither visible scenario checks a driver pass's exit code, so a pass that fails after its collect still prints ok

**l-tests-r5 · in · P2: neither scenario checks the exit code of its driver passes**
- **Where:** `tests/scenarios/herdr-core-visible.sh:61,67,77,82` and `tests/scenarios/herdr-visible-live.sh:227,243,279`. `RC` is set each time and never read after a drive.
- **Failing case:** the pass writes its facts and then fails on a forge error or a crash. `run_pass` shows workers after an `Exception` too, so the tabs are still correct and the scenario prints `ok`. R6 and R8 say showing never changes the pass's result, and these are the only end-to-end checks of that.
- **Fix:** require the documented code after each drive (0, or 3 for "nothing to do but wait") and refuse a traceback or `no worker was shown` in the output.
- **Reason for scope:** both scripts are new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The outer guard in _show_workers has no test: a missing or corrupt facts.json could replace the pass's own error unnoticed

**l-tests-r6 · in · P2: the outer guard in `_show_workers` has no test**
- **Where:** `packages/fr/src/fr/triage/wave_driver_execute.py:161-180`. `test_every_way_out…` (`test_session_tabs.py:215`) only makes the runner raise, and `show_pass` catches that earlier.
- **Failing case:** `judgements.yaml` exists but `facts.json` is missing or unreadable, and the pass raises `ForgeReadError`. The plan journal records this state happening (`visible-step-after-failed-collect`). Without the outer `except`, the file error would replace the forge error and change how the drive loop handles it. No test would fail.
- **Fix:** add a case that deletes `facts.json` and one that corrupts it. Assert the pass's own error comes out unchanged, with one warning over two passes. Also cover a missing `judgements.yaml`, which should be silent.
- **Reason for scope:** this is a new failure path with a stated contract.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · Failure isolation is tested with one worker and one runner only, so one failure stopping every later worker or runner would pass

**l-tests-r7 · in · P2: failure isolation is tested with only one item and one runner**
- **Where:** `tests/unit/test_hc_visible.py:501` and `tests/unit/test_session_tabs.py:167-190`.
- **Failing cases:**
  - Move the `try` in `show()` outside the item loop, or stop at the first error. One worker's `hc` failure then hides every later worker.
  - Change `continue` to `return` in `show_pass` (after a runner error or an unloadable runner). One broken runner then stops all the others.
- **Why nothing catches it:** the `hc` error test has one worker, and every driver world uses the single runner `fake`.
- **Fix:** add a two-worker test where only the first worker's `hc label` fails and the second is still shown. Add a two-runner `show_pass` test where the first raises, or loads as `None`, and the second is still asked.
- **Reason for scope:** the loops and their soft-failure rule are new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · The recorded live walk ran at ae76ce38b1, before the label, rename and run_pass fixes, so the final code has no live evidence

**l-tests-r8 · in · P2: the recorded live walk ran on code older than the current showing logic**
- **Where:** `acceptance.yaml`, row `visible-worker-live`, records a pass at `ae76ce38b1`. Later commits changed `hc_visible.py:202` (one `hc label` call now sets `herdr.space` and clears `fr_tab`), `:264-317` (a new window read before each rename), `placement`, and when `run_pass` shows workers.
- **Failing case:** if real Herdr handles the new label-and-clear call or the rename timing differently, only the live walk would show it. The unit fake and the scenario stub were both written to match the new code. The README records a separate measurement of the label call, but not the whole flow in a window.
- **Fix:** run `herdr-visible-live.sh` again on the final commit and record that walk.
- **Reason for scope:** the later fixes in this change made the evidence out of date.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-29T10:53:01+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · The live walk's exit-1 exception checks only ": failed: " lines, so a "stopped:" merge stop or a failed forge read beside the expected refresh failures is accepted as a good pass

**New: l-tests-r9 (low, confidence 0.8)**
- **Where:** `tests/scenarios/herdr-visible-live.sh`, `walk_drive`.
- **Problem:** the walk accepts exit 1 when every `: failed: ` line is one of the expected `#1075`-`#1077` refresh failures. Its comment says any other failure fails the walk, but not every failure prints that text. `_stopped_line` (`wave_driver_execute.py:910-925`) also causes exit 1 and prints `stopped: …`. A `ForgeReadError` can exit 1 with `a forge read failed: …`.
- **Effect:** if either happens alongside the expected refresh failures, the walk resets the code to 0 and passes.
- **Fix:** also refuse `stopped: ` and `forge read failed`, and require the pass's closing `in flight …` summary line.
- **This walk:** the log prints only the end of the first pass's output and none of the later two. It shows no sign of this, but can't rule it out.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-29T10:53:01+00:00 -->
### lens-review-1 · review · Lens review: 24 findings, all in scope, all fixed

One reviewer per lens over 8e007dcbd4..7fdea9c595: docs-accuracy raised 7, errors 8, tests 8. The first fix check confirmed 22 and raised l-tests-r9; the second confirmed l-tests-r8 and l-tests-r9 and raised nothing.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: herdr-control-sessions.md:283 puts the hidden-worker note in a "Needs you" row of the Batches page; it is the card hint there and a Backlog "Needs you now" row, and conflict sessions are never read

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: herdr-control-sessions.md:55 and fr-herdr README:24 still list only the fr_item and where labels, though fr now also sets herdr.space and fr_tab

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The pages say every --yes pass shows workers, also one a forge error or refusal cut short, but a pass that fails in take_lease never reaches the show step

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md:426 still says a quiet pass does nothing, while line 578 and the code show workers on it

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: The pages promise a tab to every worker without a pane, but fr only reports one that already carries herdr.space

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: "Its batches" hides that a drive with no batch ids also shows workers of wave-less batches it does not drive

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: session_tabs.py holds the documented tab names and left-out stages but is in the covers list of neither page that describes them

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: dispatch, adopt and replace print nothing when the worker they just recorded has no live terminal

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: One hc get answer without an address raises KeyError, loses every worker's view, and is reported once as just 'address'

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: live_terminals drops a live hc ls entry with no address, so an unreadable listing reads as no session

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: The no-space reason says the driver is in no pane when its herdr.space label is missing or stale

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: A worker whose pane is gone at the re-read before the rename is still reported visible, with no warning

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: "no Herdr window is open" drops herdr-app's socket path and OS error, hiding a HERDR_APP_HOME mismatch

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: Ctrl-C during the new show wait skips the dispatch's forge writes and never prints the --repair command

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: The live walk ignores driver exit codes and deletes app.log and fr's output when it fails

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test has a finished terminal with the item's fr_item label, so dropping the finished filter (a recovered worker reads as ambiguous) passes; the stub hc ls hides finished terminals too

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The runner-without-the-protocol test asserts only that "tab" is absent, so it passes when the driver warns with an AttributeError about show_sessions

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The adopt and --repair --handle tests do not check that the event is saved before the worker is shown (R9)

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No test covers a driver pass that dispatches: the yes-pass test's conditional assertion never takes that branch, so the read_errors guard and same-pass showing are unpinned

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: Neither visible scenario checks a driver pass's exit code, so a pass that fails after its collect still prints ok

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The outer guard in _show_workers has no test: a missing or corrupt facts.json could replace the pass's own error unnoticed

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: Failure isolation is tested with one worker and one runner only, so one failure stopping every later worker or runner would pass

Fixed in 7fdea9c595..4bc55298df; confirmed by the fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: The recorded live walk ran at ae76ce38b1, before the label, rename and run_pass fixes, so the final code has no live evidence

The live walk passed all 7 checks at d9f355fd36 and is recorded on row visible-worker-live; confirmed by the second fix check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-29T10:53:01+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: The live walk's exit-1 exception checks only ": failed: " lines, so a "stopped:" merge stop or a failed forge read beside the expected refresh failures is accepted as a good pass

Fixed in 4bc55298df..d9f355fd36; confirmed by the fix check.
