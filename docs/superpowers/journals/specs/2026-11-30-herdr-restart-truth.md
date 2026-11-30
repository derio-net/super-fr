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
