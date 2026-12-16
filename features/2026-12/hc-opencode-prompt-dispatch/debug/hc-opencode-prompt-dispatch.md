<!-- fr:journal-schema=5 -->
# Journal: 2026-12-hc-opencode-prompt-dispatch--hc-opencode-prompt-dispatch

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T20:52:16+00:00 -->
### repro-1 · repro · OpenCode v2.4.4 submits --prompt at launch; dispatch waits for a prefilled box that never appears

Issue #2072: herdr-core dispatch of an OpenCode batch fails with 'did not report ready within 120s (status idle)', kills the terminal and records no dispatch, while the session had already started its run, pushed and opened a PR. Reproduced live on this host (hc 0.1.23, opencode v2.4.4) in a scratch directory, no repo: a fresh hc terminal sent `p=$(<brief) && opencode --session <id> --auto --prompt "$p"`, polled every 0.3 s: shell -> working turn 0 (records present) -> idle turn 1 with an empty input box. No read ever shows idle with the brief in the box, so hc_session.wait_ready(prefilled=True) can never pass.

<!-- fr:journal kind=hypothesis scope=debug id=h-1 created=2026-12-16T20:52:32+00:00 -->
### h-1 · hypothesis · The prefilled-box wait was never measured: the captures had no --prompt

tests/fixtures/hc/opencode-*.json have foreground argv 'opencode --session <id> --auto' (no --prompt), and FakeHc models --prompt as fill-only (ready_seen/entered). Verdict: confirmed; the 'fills the box' assumption in hc_runner.py:361, hc_restart.py:310 and hc_replacement.py:334/731 has no capture behind it.

<!-- fr:journal kind=discovery scope=debug id=d-turn-carries created=2026-12-16T21:07:51+00:00 -->
### d-turn-carries · discovery · hc's turn count carries over a relaunch in the same terminal

Measured on hc 0.1.23: a terminal at turn 1, OpenCode exited, a second OpenCode launched with --prompt in it read working at turn 1, then idle at turn 2. So 'turn > 0' is true in a reused terminal (restart, replacement) before the new harness did anything; the wait for a launch's turn must compare with the count read before the launch.

<!-- fr:journal kind=root-cause scope=debug id=rc-1 created=2026-12-16T21:08:12+00:00 -->
### rc-1 · root-cause · The hc runner waits for OpenCode's box to hold the --prompt brief, but OpenCode v2.4.4 submits --prompt at launch

hc_runner.dispatch (and hc_restart._restart, hc_replacement._take) launched OpenCode with --prompt, then hc_session.wait_ready(prefilled=True), which passes only on an idle OpenCode whose box holds text, and only then pressed enter. OpenCode v2.4.4 runs --prompt at launch (working within a second, idle a turn later, box empty), so that state never appears: the wait times out at 120 s ('did not report ready', status idle). The assumption had no capture behind it: the hc fixtures were taken without --prompt. The dispatch's failure path then killed and removed the terminal unconditionally, with no look at whether the harness had already taken the brief, so a session that had started its run, pushed and opened a PR was killed and no dispatch was recorded (#2072 half 2).
