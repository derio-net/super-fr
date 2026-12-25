<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-intake--batch-epic-intake

<!-- fr:journal kind=repro scope=debug id=repro-status-date created=2026-12-25T00:21:02+00:00 -->
### repro-status-date · repro · An impossible date in one run cursor escapes the epic status handler

yaml.safe_load("created: 2026-13-45") raises a plain ValueError (month must be in 1..12). epic/status.py _run_specs catches yaml.YAMLError, OSError and UnicodeError only.

<!-- fr:journal kind=repro scope=debug id=repro-status-owner created=2026-12-25T00:21:16+00:00 -->
### repro-status-owner · repro · A run whose spec another feature owns hides every row

On main at bbf7c89b, `fr epic status event-driven-a-la-carte --offline` in this repo exits 2 and prints no table: the run of 2026-11-acceptance-fragments recorded a spec that 2026-11-repo-feature-settings owns.
