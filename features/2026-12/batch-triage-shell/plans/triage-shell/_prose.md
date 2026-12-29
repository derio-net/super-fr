# Triage shell: one frame for every page, and Overview

Two phases, one per ask. Phase 1 gives the six pages one shell: bar, width, fonts, source dates
and sections that stay as the reader left them. Phase 2 turns the Backlog page into Overview.

## What to keep in mind

- The operator's live state is `~/.cache/fr/triage/`. Read it at most to see real data; copy it to a
  scratch directory first, and never render into it: the wave driver owns it. Evidence that is
  committed or shown in the PR comes from fixtures.
- Renders are pure: same inputs, same bytes, no clock. Ages are the browser's work.
- No forge text reaches a `<script>`; every script is a constant.
- A page's file name is written only in `components.py` (test_tripwire_triage_page_names.py).
- `<nav class="pages">` stays on one line: `refresh_navs` and `strip_nav` match it with a regex.
- `triage_batch_cmd.py` has a line budget; `wave_driver*.py` may not pass 1,000 lines.
- Batch `epic-relationships` (super-fr#2322) is under way beside this one and may touch
  `render.py`. Keep edits outside the spec's list out.
- This repo is on the quiet placement: the change fragment, the journals and the acceptance rows
  live on the `fr` branch (`fr settings paths --shell`), code and docs on the feature branch.
- Later children of the epic own Operations, filters, the inspector and origins coverage.
