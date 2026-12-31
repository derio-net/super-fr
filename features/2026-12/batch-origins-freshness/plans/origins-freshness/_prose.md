# Origins freshness and Architecture coverage

Two phases, one per issue, so each is proven on its own. Phase 1 is Origins (super-fr#2320), phase 2
Architecture (super-fr#2321). They share the shell, `page_shell(counts=)` and the driver's page loop.

## What to keep in mind

- The operator's live state is `~/.cache/fr/triage/`. The wave driver owns it: copy it to a scratch
  directory to see real data, never render into it. Evidence comes from fixtures.
- Unknown is never zero. A missing, unreadable, older or unmeasured input is a dash with its reason.
- Renders are pure: same inputs, same bytes, no clock. The command passes the time.
- No verdict on age: dates and counting ages only.
- fr never writes `origins.yaml`, `subsystems.yaml` or a manifest. The definition record is the one
  file a render adds, and no entry is ever rewritten.
- `<nav class="pages">` stays on one line. `triage_batch_cmd.py` has a line budget and `wave_driver*.py`
  may not pass 1,000 lines. A page's file name is written only in `components.py`.
- Batch `triage-interactions` runs beside this one and edits `components.py`, `render.py` and perhaps
  `shell.py`. Keep edits there small.
- This repo is on the quiet placement: change fragment, journals and acceptance rows live on the `fr`
  branch (`fr settings paths --shell`); code and docs on the feature branch.
- The host is busy: run the narrowest tests, and the fast tier once at the end of a phase.
