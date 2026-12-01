```
packages/fr/src/fr/triage/
  batch_drive.py          + cap_occupants()                  one in-flight occupant rule (R1)
                          + Pass.occupants                   the set before this pass's dispatches
                          ~ _member_reports -> handback_plan.red_actions        (R5)
                          ~ pending += owed_actions(...)                         (R10)
  handback_plan.py        + red_action / red_actions         red only after deliver; waits said once (R5)
                          + RED_WAIT, run_owns_red()         a mid-run red is no Need (review p2-r3)
                          + owed_actions()                   `eject-handback` per owed hand-back (R10)
  handback_rules.py       + TAKES_MESSAGE, takes_message()   idle | done take a message (R3)
                          ~ red_decision rule 3 reads it
                          + owed_handback()                  latest owed at the live head, matching-kind discharge (R9)
  batch_drive_types.py    ~ ActionKind + "eject-handback"
  wave_driver_execute.py  ~ in_flight = len(plan.occupants); cap refusal is a warn (R2)
                          + _eject_handback()                rebuild the eject, report what it did (R10, p3-r1)
  wave_driver_queue.py    + _owe()                           append handback_owed (R8)
                          + _queue_hand_back_did()           (line, did) for the retry
  wave_driver_recovery.py ~ _offer / probe / _hand_back: done is messaged, absent is "no session" (R3)
  wave_driver_export.py   ~ archive conflict: the same (R3)
  queue_exec.py           ~ _eject: ports.owe(action) BEFORE queue_eject, not on skip/operator (R8)
  readiness.py            ~ _whose_move: done is the session's move (R4)
  views.py                ~ next_up figure = plan.occupants + started (review p1-r2)
                          + `handback-owed` Need after 30 min (R10a); skips a mid-run red
  model.py                + HandbackOwedEvent; judgements schema 15 (R11)
packages/fr-herdr/src/fr_herdr/
  runner.py               + _agent_pane(); message -> `agent prompt <pane>` (R6)
  restart.py              ~ after resume: `agent rename <pane> <name>` (R7)
                          + PaneLine.note; summary counts names not restored (review p3-r2)
plugins/super-fr/skills/fr-triage/SKILL.md (+ 2 generated mirrors), AGENTS.md   ~ schema 15
docs/explainers/fr-wave-driver.md, docs/herdr-control-sessions.md               ~ the behaviour above

flow of an ejected entry (R8-R10a):
  queue eject (red|conflict, decision != skip)
    -> owe: handback_owed{pr, head, reason, ...}      written first
    -> queue_eject recorded
    -> hand-back now -- delivered/decided --> red_handback|conflict event at head => discharged
                     -- failed / working / unread --> still owed
  each pass: owed_handback(batch, live head) -> `eject-handback` (pending)
    -> same hand-back, budgets included; head moved => discharged
  owed > 30 min -> `handback-owed` Need on the board
```
