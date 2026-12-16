<!-- fr:journal-schema=5 -->
# Journal: 2026-12-hc-opencode-prompt-dispatch--hc-opencode-prompt-dispatch

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T20:52:16+00:00 -->
### repro-1 · repro · OpenCode v2.4.4 submits --prompt at launch; dispatch waits for a prefilled box that never appears

Issue #2072: herdr-core dispatch of an OpenCode batch fails with 'did not report ready within 120s (status idle)', kills the terminal and records no dispatch, while the session had already started its run, pushed and opened a PR. Reproduced live on this host (hc 0.1.23, opencode v2.4.4) in a scratch directory, no repo: a fresh hc terminal sent `p=$(<brief) && opencode --session <id> --auto --prompt "$p"`, polled every 0.3 s: shell -> working turn 0 (records present) -> idle turn 1 with an empty input box. No read ever shows idle with the brief in the box, so hc_session.wait_ready(prefilled=True) can never pass.
