---
fr_schema: 3
---
# herdr restart truth: a restart verifies the session it resumed, and never touches running work

Issue: derio-net/super-fr#1763 (triage batch `herdr-restart-truth`).

## Background

On 2026-11-28 the wave driver's post-merge idle restart reported `restart: 7 ok, 10 skipped,
0 failed`. One of the "ok" panes came back showing a different Claude session (a stale
close-out session), while the batch's own session kept working in Claude Code's background
list. herdr now maps that pane to the wrong session, so a later hand-back would reach the
wrong session.

`fr_herdr.restart` (`packages/fr-herdr/src/fr_herdr/restart.py`) has three gaps that allow
this:

1. **Background work read too narrowly.** `has_background_work` (restart.py:221) counts
   `N shells`, `N monitors` and a panel row that starts with `◯`. It ignores `← 1 agent`
   because every idle Claude shows it. The incident pane showed `← 1 agent · ↓ to manage`
   with an `fr-phase-executor` row running.
2. **`/exit` is assumed to exit.** `_exit_state` (restart.py:357) reads "gone" when no
   foreground process has argv[0] `claude`, and recognises only the feedback-draft dialog.
3. **herdr's report is the only resume check.** `_same_session` (restart.py:367) accepts the
   first poll where a `claude` process is in the foreground and `herdr agent list` reports the
   planned id. `herdr agent start … -- --resume <id>` reports that id at once, taken from its
   own argv (`agent_session.source: herdr:claude`), before Claude has reported anything.

A live probe on 2026-11-30 (Claude Code 2.1.332, herdr, a scratch tab, a haiku session)
found:

- An idle session shows `← 1 agent` on its status line. The same session with a background
  shell and a subagent shows `1 shell · ← 1 agent · ↓ to manage`, then the agent panel
  (`⏺ main`, `◯ general-purpose  waiting on 1 shell · …`). After the work ended, the hint
  read `/tasks to see subagents · ← 1 agent`.
- `/exit` with work still running does not exit. Claude shows a dialog, "Background work is
  running / The following will stop when you exit: … / ❯ 1. Exit and stop tasks / 2. Move to
  background and exit / 3. Stay / Enter to confirm · Esc to cancel", and herdr reports the
  agent `blocked`. The default, Enter, stops the session's work.
- Choosing "Move to background and exit" prints `backgrounded · <short id>`, the
  `claude attach <short id>` commands and the shell prompt. The pane leaves `herdr agent list`,
  and the session keeps running outside the pane.
- The issue quotes a second Claude message, "Your session moved to the background · enter
  opens it · esc returns to it · ctrl+c twice exits and it keeps running", followed by the
  background-sessions list. In that list, Enter opens whichever session is selected. The
  probe could not reproduce this state (the probe environment's hooks block long foreground
  sleeps), so it is matched only by its quoted text.

`has_background_work` is also read by the board's background marks
(`fr_herdr.runner`, runner.py:245) and by session replacement (`replacement.py:123`).

## Requirements

| ID | Requirement |
|---|---|
| R1 | `has_background_work` reports work when, below the live prompt, the status line carries the `↓ to manage` hint, or any agent-panel row follows the `⏺ main` row (whatever its leading glyph), or the status line names `N shells` or `N monitors`. `← N agent` alone is still not evidence. |
| R2 | The board's background marks and session replacement read the same `has_background_work`, so the wider reading applies to all three callers. |
| R3 | After `/exit`, the exit counts as done only when no `claude` process is in the pane's foreground and the pane's shell (`shell_pid`) is a foreground process. |
| R4 | When `/exit` brings up Claude's "Background work is running" dialog, the restart sends one Esc (which cancels the dialog and leaves the session in front), sends nothing else, never picks an option and never presses Enter, and reports the pane `fail exit-background-work`. The feedback-draft dialog stays reported and unanswered, as before. |
| R5 | When the pane's screen after `/exit` shows that the session moved to the background (`moved to the background`, or `backgrounded · <id>`), the restart does not relaunch. If the screen offers "esc returns to it", it sends one Esc. It reports `fail moved-to-background`, and its by-hand line is `claude attach <id>` when the screen shows the id, else the `--resume` command. |
| R6 | A resume counts as ok only when the pane shows Claude's live input box and `herdr agent list` reports the planned session id for the pane on every poll across a hold of at least `RESUME_HOLD` seconds (5) that starts once the input box is shown. If any poll reports a different session id for the pane, the restart fails at once with `resumed <reported>, planned <planned>`, naming both ids. Running out of `RESUME_TIMEOUT` without a held match stays `resume-timeout`. |
| R7 | After `/exit` has been sent, every outcome other than a verified resume is `fail`, never `skip` and never `ok`, and carries a by-hand recovery command. The herdr runner's `RestartSummary` failure reason includes that command, so the wave driver's `restart failed <pane>: <reason>` line names it. |
| R8 | The new screens are recorded live from Claude Code 2.1.332 under `tests/fixtures/herdr/restart/` (redacted per the third-party-privacy rule), and the fixtures README names them and what they showed. |

## Design

All changes are in `packages/fr-herdr/src/fr_herdr/restart.py` and its runner adapter.

**R1, R2: background work.** Add `_MANAGE = re.compile(r"↓ to manage")`. Replace `_PANEL_ROW`
with a panel reader: after a line whose text (ANSI stripped) is `⏺ main`, any following
non-blank line is a panel row, so a row's glyph (`◯`, a spinner, `●`) no longer matters.
The `_SHELLS` and `_AGENTS` (> 1) rules stay. The other two callers already call this
function, so they need no change of their own. Their tests gain one case each for the new
evidence.

**R3: exit done.** `_exit_state` returns `("gone", cwd)` only when `_claude_process` is None
and a foreground process has `pid == shell_pid`. Otherwise it keeps polling until
`EXIT_TIMEOUT`.

**R4, R5: what the screen says after `/exit`.** `_exit_state` reads the visible screen when
claude is still in the foreground, and also once after "gone". It returns one of
`dialog` (feedback draft, unchanged), `background-dialog` (`Background work is running` and
`Move to background`), or `backgrounded` (`moved to the background` or
`backgrounded · (\w+)`, with the id captured). `restart` maps `background-dialog` to one
`send-keys esc` and `fail("exit-background-work")`. It maps `backgrounded` to one Esc when the
screen offers `esc returns to it`, then `fail("moved-to-background")` with the by-hand line
`claude attach <id>`, and never relaunches. These two fail outcomes are why `fail` may now
send a key after the decision: Esc is the cancel key of both screens, and it is the only key
sent.

**R6: held resume.** `_same_session` becomes `_resume_state(pane, planned)`. It returns
`("mismatch", reported)` when the pane's `agent list` entry reports another id,
`("match", None)` when a claude process is in the foreground, `has_prompt` is true for the
visible screen and the id equals the planned one, else None. `restart` polls it. On
`mismatch` it fails at once. On the first `match` it records the clock and keeps polling
until `RESUME_HOLD` has passed with every poll a `match`. A poll that is not a match
restarts the hold, and a mismatch fails. `RESUME_TIMEOUT` bounds the whole wait.

**R7: fail loud.** `Outcome.resume` is already set on every failure after `/exit`. Each new
failure path goes through `fail()`, so it inherits that. `HerdrRunner.restart_idle` folds the
line's `resume` into the failure reason (`<reason>; resume by hand: <command>`), so the
`RestartSummary` protocol is unchanged and the driver's existing per-pane line names it.

**R8: fixtures.** `screen-manage.json` (work running: `1 shell · ← 1 agent · ↓ to manage`
and a panel row), `screen-idle-agent.json` (`← 1 agent` only), `screen-exit-background.json`
(the dialog) and `screen-backgrounded.json` (the `backgrounded · <id>` output) are taken from
the 2026-11-30 probe captures. The home and scratch paths become `/home/user` and `/tmp`. The
"moved to the background" screen is not captured, so its test builds the quoted text and the
README says so.

## Design shape

```
packages/fr-herdr/src/fr_herdr/
  restart.py   ~ has_background_work: + "↓ to manage", any panel row after "⏺ main"   R1 R2
               ~ _exit_state: gone needs the shell in front;                           R3
                 + background-dialog, backgrounded(<id>) from the screen               R4 R5
               ~ restart: background-dialog -> Esc, fail exit-background-work          R4
                          backgrounded -> [Esc], fail moved-to-background, no relaunch R5
               - _same_session
               + _resume_state: match | mismatch(<id>) | None; held RESUME_HOLD        R6
               + RESUME_HOLD = 5.0
  runner.py    ~ restart_idle: failure reason += "; resume by hand: <cmd>"             R7
tests/fixtures/herdr/restart/
  + screen-manage.json, screen-idle-agent.json,
    screen-exit-background.json, screen-backgrounded.json; README rows               R8

restart(plan)
  /exit ─▶ poll _exit_state ─┬─ gone (shell in front) ─▶ relaunch --resume ─▶ poll _resume_state
                              ├─ dialog              ─▶ fail exit-dialog          (no key)
                              ├─ background-dialog   ─▶ Esc, fail exit-background-work
                              ├─ backgrounded(id)    ─▶ [Esc], fail moved-to-background
                              └─ timeout             ─▶ fail exit-timeout
  _resume_state ─┬─ mismatch(id) ─▶ fail "resumed <id>, planned <planned>"
                 ├─ match held ≥ RESUME_HOLD ─▶ ok
                 └─ timeout ─▶ fail resume-timeout
```

## Verification

strategy: candidate
gate: herdr-restart-truth-live=tester
settle.conflicts: report — batch herdr-restart-truth: the wave driver owns this PR's mergeability
settle.ci: report — batch herdr-restart-truth: the wave driver owns this PR's CI

- herdr-restart-background-work: none — (R1, R2) CI unit tests over the live-captured screens, through all three callers.
- herdr-restart-exit-truth: none — (R3, R4, R5) CI unit tests over `restart` with herdr's CLI faked: the dialog gets one Esc, a backgrounded session is never relaunched.
- herdr-restart-resumed-session: none — (R6, R7) CI unit tests over `restart` and the runner's summary with herdr's agent list faked to drift, mismatch and hold.
- herdr-restart-truth-live: live — (R1, R6) only a real Claude Code under herdr shows the skip on live background work and a held resumed id.

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

- [tester] (rows: herdr-restart-truth-live) post-merge — operator-driven: in a scratch herdr
  tab, start `claude` and give it a background shell (a `sleep 240` run in the background).
  Run `fr-herdr restart-idle` and see the pane `skip background-work`. With `--exclude` of
  every other pane, force a restart through `fr-herdr restart-idle --yes` once the work
  ended, and see `ok` with the same session id in `herdr agent list` and the pane's
  conversation unchanged. The dialog path (R4) cannot be reached on purpose, because the skip
  comes first; its unit tests use the live-captured screen. Record the walk on
  `herdr-restart-truth-live`.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-herdr-restart-truth | `derio-net/super-fr` | `2026-11-30-herdr-restart-truth` | — |
