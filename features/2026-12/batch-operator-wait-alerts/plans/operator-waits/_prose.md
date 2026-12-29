# Operator waits: say what each worker does, and raise the alarm

Two phases, one per issue. Phase 1 (#2291) gives fr one record of what each batch in flight does,
kept by a watcher that runs beside the driver's passes, and shows it in the summary, on the pages
and in `drive status`. Phase 2 (#2292) sends notices from that record.

## What to keep in mind

- Never touch a real worker, the operator's hc core or a real batch's form. Every capture and
  walk uses an hc core of its own: `HC_SESSION=<name>` and scratch `XDG_CONFIG_HOME`,
  `XDG_STATE_HOME`, `XDG_RUNTIME_DIR` and `XDG_DATA_HOME`, with `HC_TERMINAL_ID`,
  `HC_TERMINAL_SOCKET` and `HC_SOCKET` unset. Set them inside a script or a subshell, never in
  the session's own shell. Compare the core id with the operator's before creating a terminal.
  End the core at the end.
- `hc send` into a box with a draft joins the text to the draft and submits it. This was measured.
- `status.msg` is question text. It is dropped where hc's answer is read, not later.
- The watcher thread must not touch the driver's fields. One immutable tuple goes from the pass
  to the watcher, and the watcher alone writes `activity.json`.
- `wave_driver*.py` may not pass 1,000 lines or import `fr_dispatch`; `triage_batch_cmd.py`
  has little room under its budget. New logic goes into the new modules.
- Another batch (super-fr#2290) changes `protocols.py`, `hc_runner.py` and `wave_driver_execute.py`
  too. Keep edits there small and additive.
- This repo is on the quiet placement: the change fragment, the journals and the acceptance rows
  live on the `fr` branch (`fr settings paths --shell`), code and docs on the feature branch.
