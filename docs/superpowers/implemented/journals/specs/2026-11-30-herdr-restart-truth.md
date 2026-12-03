<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-herdr-restart-truth

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-30T20:48:34+00:00 input=true -->
### operator-brief · discovery · Batch herdr-restart-truth: super-fr#1763, fr-herdr restart: a pane with background work comes back on a different Claude session, reported ok

## What happened

On 2026-11-28 the driver ran its post-merge idle restart after #1747 landed. The drive log reads `restart: 7 ok, 10 skipped, 0 failed`. One of the panes it counted as ok was the ops-gate-truth batch pane. That pane came back showing a different Claude Code session: a closeout session last active on 2026-11-24 ("Run-durability batch closeout", id `784e65f5…`).

The batch's own session (`64e2d633…`) was never resumed in front. Claude Code had moved it to its background-sessions list, where it kept working: it was handling the conflict hand-back the driver had sent it one pass earlier. The pane's foreground showed the other session's "done" screen, so:
- the watcher read the pane as idle;
- herdr now reports the pane's agent session as `784e65f5…`, under the batch agent name `b-ops-gate-truth-d167`. A later restart or hand-back would target the wrong session.

I recovered by hand: in the background list, selected the batch session and pressed Enter. herdr's recorded session id is still the wrong one.

## Observed facts

- Claude Code v2.1.332. Typing `/exit` in a session with running work prints "Your session moved to the background · enter opens it · esc returns to it · ctrl+c twice exits and it keeps running". It then shows the background-sessions list ("Needs input / Working / Completed"), with the most recent completed session selected.
- `has_background_work` (`packages/fr-herdr/src/fr_herdr/restart.py:221`) treats `← 1 agent` as present on every idle Claude, and counts only a number above one. Shortly before, the same pane showed `← 1 agent · ↓ to manage` with an `fr-phase-executor` row running for 9 minutes.
- The restart reported the pane ok. `classify` and the "same session id" wait did not catch the swap.

## Cause (unverified)

Two possibilities, not yet confirmed:
- `/exit` no longer ends a session that has background work. It moves the session to the background, and the relaunch or its Enter then lands in the background-sessions list, which opens whatever is selected.
- The idle check missed the running subagent, so a busy session was restarted at all.

## Ask

- Restart must refuse a pane whose session has any running work, including Claude Code's backgrounded sessions and subagents.
- Treat "moved to the background" after `/exit` as a failure, never as ok.
- Check after the relaunch that the session id in the pane equals the id the restart planned. On a mismatch, report it as a failure that names both ids.
- Re-read `← N agent`: in this Claude Code version it may count background sessions, not subagents.

Related: #1731 (session state on the board), #1730 (Orchestrator resilience).

<!-- fr:journal kind=discovery scope=spec id=probe-2026-11-30 created=2026-11-30T20:48:34+00:00 -->
### probe-2026-11-30 · discovery · Live probe on Claude Code 2.1.332: /exit with running work opens a dialog defaulting to Exit and stop tasks; herdr reports the --resume id from its own argv

Scratch herdr tab, haiku session. Idle shows `← 1 agent`; with work `1 shell · ← 1 agent · ↓ to manage` plus panel rows. `/exit` with a running shell opens "Background work is running" (1. Exit and stop tasks / 2. Move to background and exit / 3. Stay), herdr status `blocked`. Option 2 prints `backgrounded · <id>`, the shell returns, and the session runs on outside the pane. `herdr agent start … -- --resume <id>` returns agent_session.value = <id> immediately (source herdr:claude). `claude agents --json` maps pid to sessionId (kind interactive/background), offered and declined in favour of herdr (decision q1).

<!-- fr:journal kind=decision scope=spec id=q1-session-truth created=2026-11-30T20:48:34+00:00 decided_by=operator -->
### q1-session-truth · decision · herdr stays the session source, held steady (R6)

Operator chose "herdr, held steady" over `claude agents --json`: a resume is ok only when herdr reports the planned id on every poll across a hold, with the live input box shown; a different id fails at once naming both.

<!-- fr:journal kind=decision scope=spec id=q2-fail-loud created=2026-11-30T20:48:34+00:00 decided_by=operator -->
### q2-fail-loud · decision · An unverifiable restart fails loud, never a quiet skip (R7)

Operator: "this means that a working session gets ghosted from the driver because of a failed restart? This should fail loud." With q1 dropping `claude agents`, this settles that every outcome after /exit that is not a verified resume is `fail` with a by-hand recovery command, and the driver line names it.

<!-- fr:journal kind=decision scope=spec id=q3-exit-dialog created=2026-11-30T20:48:34+00:00 decided_by=operator -->
### q3-exit-dialog · decision · Background-work exit dialog: one Esc, report fail (R4)

Operator chose to press Esc (cancel, the session stays in front) and report `fail exit-background-work`; never pick an option or press Enter. Amends merged row herdr-restart-idle-live, scoped to this dialog.

<!-- fr:journal kind=decision scope=spec id=q4-shared-read created=2026-11-30T20:48:34+00:00 decided_by=operator -->
### q4-shared-read · decision · The wider background-work reading applies to restart, the board and replacement (R1, R2)

Operator chose all three callers of has_background_work.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-11-30T20:48:34+00:00 decided_by=operator -->
### q5-verification · decision · Strategy candidate; post-merge live walk gated tester

Operator chose candidate pre-merge and a tester-gated live walk row herdr-restart-truth-live.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T20:48:34+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · restart failure paths must fail loud and never send an unintended key

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R1 says "← N agent" is never evidence, while the Design keeps the "← N agents > 1" rule, and the brief's request to re-read it goes unanswered

R1 reads as no count being evidence while the Design keeps `← 2+ agents` as evidence (restart.py:217, :233-235); the brief asked for N to be re-read. Pick one and write it in both places.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The panel reader treats any row after "⏺ main" as work, but no captured screen shows the panel after work ends, so a finished row could read as work for good

With the glyph ignored, a row that lingers after its work ends would mark a pane busy for good in all three callers. Add a negative capture, and match `↓ to manage` only below the live prompt, since the hint also appears in the conversation above it (screen-subagent.json:2).

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R3's "shell is a foreground process" test rests on no captured process-info from after /exit; if herdr does not list the shell, every restart becomes exit-timeout

R3 makes `pid == shell_pid` among the foreground processes the condition for "gone", which no fixture shows (restart.py:343-351 falls back today). Capture process-info after a clean exit.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The by-hand command R7 requires is wrong where the session is still running (exit-background-work; moved-to-background with no id)

After R4's Esc, Claude is still in front with its work running, so the `--resume` line that fail() attaches (restart.py:431-436) is wrong; the same goes for R5's fallback.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R6's hold watches herdr's own argv-derived id, and the spec gives no evidence that herdr's report moves within RESUME_HOLD when Claude opens another session

The 5 s hold proves something only if herdr's report changes within it; state the evidence or call R6 defence in depth. Also check the send-text fallback for a transient other id.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-30T20:54:53+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The live walk's background work is a `sleep` shell, which the old `_SHELLS` rule already caught; it does not exercise the new R1 evidence or the incident's subagent case

With a background shell the walk passes on unchanged code; use a background subagent with no shell.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-30T20:54:53+00:00 -->
### spec-review · review · independent spec review: 6 findings, all in scope

fr-spec-reviewer checked the spec against decisions q1-q5 (honoured), against the code (restart.py:221/357/367/422-472, runner.py:245/344-355, replacement.py:123, protocols.py:210-216, wave_driver_execute.py:384-396) and against itself. It raised s1-s6, all in scope; each is fixed in the spec.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R1 says "← N agent" is never evidence, while the Design keeps the "← N agents > 1" rule, and the brief's request to re-read it goes unanswered

R1 and the Design now agree: a count above one stays evidence, and the spec gives the reason (a wrong skip leaves a session as it is; a wrong restart can stop its work). `← 1 agent` alone, and the finished screen, are not.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The panel reader treats any row after "⏺ main" as work, but no captured screen shows the panel after work ends, so a finished row could read as work for good

Probe capture s5 (work ended) shows the panel gone, with only `/tasks to see subagents · ← 1 agent`. It is added as negative fixture screen-finished.json, and R1 and the Design now say every rule, the hint included, reads only from the live prompt down.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R3's "shell is a foreground process" test rests on no captured process-info from after /exit; if herdr does not list the shell, every restart becomes exit-timeout

Probe capture pi3, taken after Claude left the pane, lists one foreground process, the shell (`-zsh`, pid == shell_pid). It is cited in the Background and added to R8 as process-info-exited.json, which R3 is tested against.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The by-hand command R7 requires is wrong where the session is still running (exit-background-work; moved-to-background with no id)

R7 and the Design now give each outcome its own recovery line: none for exit-background-work (wait, then rerun), `claude attach <id>` or the `claude agents` hint for moved-to-background, the `--resume` command otherwise. fail() takes the line per outcome.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R6's hold watches herdr's own argv-derived id, and the spec gives no evidence that herdr's report moves within RESUME_HOLD when Claude opens another session

The Background now says how #1763 read ok and that R3 and R5 close that path, with R6 as defence in depth and RESUME_HOLD a chosen bound, not a measured one. The Design explains why the send-text fallback cannot read as a false mismatch.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-30T20:54:53+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The live walk's background work is a `sleep` shell, which the old `_SHELLS` rule already caught; it does not exercise the new R1 evidence or the incident's subagent case

The live walk now uses a background subagent with no shell (`← 1 agent · ↓ to manage`), so the skip it sees comes from the new reading.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T20:54:59+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  herdr-restart-background-work: none
  herdr-restart-exit-truth: none
  herdr-restart-resumed-session: none
  herdr-restart-truth-live: tester
row_kinds:
  herdr-restart-background-work: none
  herdr-restart-exit-truth: none
  herdr-restart-resumed-session: none
  herdr-restart-truth-live: live
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T10:57:57+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: post-merge — operator-driven: in a scratch herdr tab, start `claude` and give it a background subagent with a long task and no background shell, so the status line shows `← 1 agent · ↓ to manage` and an agent row with no `N shells`. Run `fr-herdr restart-idle` and see the pane `skip background-work` (the old reading would have restarted it). With `--exclude` of every other pane, force a restart through `fr-herdr restart-idle --yes` once the work ended, and see `ok` with the same session id in `herdr agent list` and the pane's conversation unchanged. The dialog path (R4) cannot be reached on purpose, because the skip comes first; its unit tests use the live-captured screen. Record the walk on `herdr-restart-truth-live`.

Evidence: deviation: walked with main's fr-herdr at 962f407bb (post-merge, pre-rc.13). Scratch Claude pane w38:p22 with one background subagent and no shells (status "← 1 agent · ↓ to manage"): restart-idle skipped it, but as "status working", not "background-work", because herdr itself now reads a pane with a running subagent as working. "skip background-work" was seen live on w45:p8 (1 shell + agent) and w3G:p13 (3 shells + 2 agents). After the subagent finished, restart-idle --yes with every other pane excluded: "1 restarted", same session 53ffe817-486e-4a8f-81ad-3b35552500ad, name kept, conversation tail unchanged.
