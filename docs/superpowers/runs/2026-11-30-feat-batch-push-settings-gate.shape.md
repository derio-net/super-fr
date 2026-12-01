```
packages/fr/src/fr/git_policy/
  writer.py         + RemoteWrite(kind, target), RemoteWriteRefused, Skipped
                    + RemoteWriteGate(push, pr, prompt, *, on_no_terminal)  .modes  .approve(writes, may=)
                        auto -> pass | ask + terminal -> one /dev/tty question per invocation
                        ask + no terminal -> refuse (exit 2) | Skipped (debt sweep, exit 0)
                    + gate_for(root, ...)                       settings read once
                    + refuse_unattended_under_ask(root)         reason | None (unreadable -> held)
  sites.py          + WRITE_SITES {(module, qualname): Posture}
                        run-ask | terminal-ask | unattended-refused | exempt(reason) | shared(callers)
packages/fr/src/fr/placement/
  move.py           ~ gate built once; modes kept in the move's state (a resume keeps them)
                    ~ stealth at either end -> ask; _push_product asks, naming every product push
                      (_push_fr_branch / tracking-repo commits: never gated)
  drift.py          ~ migrate-branch asks before a product push (never for an fr-only push)
packages/fr/src/fr/triage/
  batch_adopt.py    ~ one question before publish + create_pr; preview names the asks
  batch_closeout.py ~ execute(gate=) asks before push + pr_create (driver passes none)
  wave_driver_reach.py   + unattended_hold(repo): fetch once, then refuse_unattended_under_ask
  wave_driver_queue.py   ~ queue-held / close-out owed under ask (slot push, landing, merge)
  wave_driver_export.py  ~ export skipped with a warning under ask (before the visibility guard)
  wave_driver_ports.py   + DriverPorts.remote_gate
packages/fr/src/fr/commands/
  debt_cmd.py       ~ archive-pr asks push (+ PR if none); no terminal -> notice, exit 0
  ops_gate_cmd.py, tester_cmd.py  ~ one gate per invocation through the held TtyPrompt
  triage_batch_cmd.py             ~ closeout --yes asks before its first side effect
packages/fr/src/fr/ops/gate.py    ~ Gate.remote; publish / archive_and_publish ask once
                                    (quiet/stealth artifact-branch path: ungated)
packages/fr/src/fr/settings/
  model.py          ~ git.push / git.pr help: which commands ask, and how
  check.py          ~ DRIVEN_TRIAGE_KEYS + queue
tests/unit/test_tripwire_product_push.py  ~ push sites + PR callers == WRITE_SITES,
                                            each posture true in its body, shared callers match
tests/scenarios/push-settings-gate.sh     + move under ask, no terminal: refused, resume refused
```
