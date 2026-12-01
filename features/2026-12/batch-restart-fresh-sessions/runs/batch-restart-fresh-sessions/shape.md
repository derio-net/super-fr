```text
packages/fr/src/fr/
  session_age.py            + FRESH_SESSION_GRACE = 10 min (read by fr.triage and fr_herdr)   (R2)
  triage/
    fresh_sessions.py       + fresh_handles(judgements, cutoff); restart_lines (unnamed, age)  (R1, R5)
    closeout_revive.py      + revived_actions(snap) → closeout-adopt | closeout-duplicate      (R8, R9)
    wave_driver_execute.py  ~ _pass_started; _restart_sessions(exclude=fresh handles);
                              _act: closeout-adopt reopens the marker, duplicate marks warned  (R1, R5, R8)
    wave_driver_snapshot.py ~ collected_revived (closed, PR-less marker + newest open trusted PR),
                              collected_revived_extra (the other open ones);
                              close-out check lookup via find_pr                              (R7, R11)
    batch_drive.py          ~ Snapshot.collected_revived; calls revived_actions;
                              no close-out start for an adopting repo                         (R7-R9)
    batch_drive_types.py    ~ ActionKind closeout-adopt, closeout-duplicate                   (R8, R9)
    views.py, kanban.py     ~ closeout-duplicate Need label; archive PRs via collected_prs     (R9, R11)
    model.py                ~ Facts.collected_prs / find_pr; Truncation "prs" sentence         (R10, R13)
    operator_entries.py     ~ entry lookup, pending closed set, carried heads,
                              housekeeping list via the accessors                              (R11)
    wave_driver_reads.py    ~ export orphans keyed by (repo, number); archive chain            (R11)
    check.py, snapshot.py, components.py, batch.py, probe.py ~ via the accessors              (R11)
    wave_driver.py, wave_driver_ports.py ~ _pass_started declared                             (R1)
packages/fr-dispatch/src/fr_dispatch/protocols.py ~ RestartSummary.unnamed, .age_unreadable  (R4)
packages/fr-herdr/src/fr_herdr/
  restart.py                ~ _process_age (ps etime); classify(age, grace) → fresh |
                              age unreadable; _restore_name reads the name back               (R3, R6)
  runner.py                 ~ restart_idle fills unnamed / age_unreadable                     (R4)
  cli.py                    ~ restart-idle --grace SECONDS (finite, ≥ 0; 0 = off)              (R3)
docs/herdr-control-sessions.md, docs/explainers/fr-wave-driver.md ~ grace, --grace, lost names
tests/unit/test_tripwire_collected_prs.py + raw PR-list reads only via accessors,
                              (module, function, attribute) allowlist with reasons             (R12)
tests/scenarios/fixtures/herdr-restart/ps + fake ps for the restart-idle scenario
```

```text
pass start ─ _pass_started ─► actions write events/markers ─► finally: _restart_sessions
  judgements ─► fresh_handles(cutoff = min(_pass_started, now − 10 min)) ─► restart_idle(exclude)
      herdr per idle claude pane: … process · AGE (None → age unreadable, < grace → fresh) …
  ◄─ RestartSummary(ok, skipped, failed, unnamed, age_unreadable)
      "restart: … N name(s) not restored" · "name not restored <pane>: …" · age line once

closed marker, pr None ── open trusted PR on its branch ─► collected_revived
   no open/merged marker shares a planned batch ─► closeout-adopt (reopen; repo's start skipped; names extra open PRs)
   one does                                     ─► closeout-duplicate (Need, once via warned)

operator entry #N ─► facts.find_pr(repo, N) over prs · issues[].prs · batch_prs · judged · gated
```
