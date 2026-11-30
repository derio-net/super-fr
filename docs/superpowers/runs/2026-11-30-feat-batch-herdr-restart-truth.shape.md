```
packages/fr-herdr/src/fr_herdr/
  restart.py   ~ has_background_work: + "↓ to manage", any panel row after "⏺ main",
                 still N shells/monitors and "← N agents" > 1; read from the live prompt down
               + ExitState(kind, value, esc)
               ~ _exit_state: claude in front -> exit screens only with no input box
                                 (feedback dialog | background dialog: both lines | moved)
                              shell in front -> last exit report decides
                                 ("Resume this session with" = gone | "backgrounded · id")
               ~ restart: background-dialog -> one Esc, fail exit-background-work (no command)
                          backgrounded      -> [one Esc], fail moved-to-background, no relaunch
                          a failed Esc keeps the state's own recovery
               - _same_session
               + _resume_state: match | mismatch(id) | None;  held RESUME_HOLD = 5 s
               ~ Outcome + hint (a failure with no command to type)
               ~ exit-timeout says (claude still in front) -> no command | (shell not in front)
               ~ a failed Esc -> no command, "press Esc in pane <p> (never Enter)"
               ~ restart_idle: a fail line's detail = "<reason>; <hint>" when hinted
  runner.py    ~ restart_idle: summary reason += "; recover with: <cmd>" when a command is set
tests/fixtures/herdr/restart/
  + screen-manage, screen-idle-agent, screen-finished, screen-exit-background,
    screen-backgrounded (.json), process-info-exited.json; README rows
tests/unit/
  ~ test_fr_herdr_restart.py, test_fr_herdr_runner.py,
    test_session_activity.py, test_herdr_replacement_observer.py
docs/herdr-control-sessions.md  ~ restart paragraph: subagent skip, the two Esc cases,
                                  held resume, per-failure recovery
docs/explainers/fr-dispatch.md, docs/reference/dispatch-lifecycle.md  ~ reviewed stamps only
packages/fr-herdr/README.md     ~ restart-idle skips panes with running subagents
.changes/feat-batch-herdr-restart-truth.yaml  + patch

restart(plan)
  /exit ─▶ _exit_state ─┬─ gone            ─▶ relaunch --resume ─▶ _resume_state held ─▶ ok
                        │                                        ├─ mismatch ─▶ fail "resumed X, planned Y"
                        │                                        └─ timeout  ─▶ fail resume-timeout
                        ├─ dialog          ─▶ fail exit-dialog            (no key)
                        ├─ background-dialog ─▶ Esc, fail exit-background-work
                        ├─ backgrounded    ─▶ [Esc], fail moved-to-background
                        └─ timeout         ─▶ fail exit-timeout
```
