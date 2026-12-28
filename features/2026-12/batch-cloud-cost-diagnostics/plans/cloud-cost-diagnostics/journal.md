<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-cost-diagnostics--cloud-cost-diagnostics

<!-- fr:journal kind=decision scope=plan id=one-phase created=2026-12-28T18:04:26+00:00 -->
### one-phase · decision · One phase: a stored reason nobody prints, or a report with nothing to print, is not a reviewable half

The reader, the stored code and the wording are one ask, so the run takes the light shape.

<!-- fr:journal kind=decision scope=plan id=p1-transcript-lookup-all-readers created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-transcript-lookup-all-readers · decision · The recovery answer looks a session up in every reader by its exact id (phase 1)

A usage entry does not record its own harness, and a capture's `harness` is the
capturing process's, not the session's. So `fr.usage.unpriced.transcript_here` asks
every reader in turn, by exact session id (`fr.usage.sources.source_of`). A Claude
Code or omp file counts when it is found. An OpenCode or Hermes database counts only
when its reader finds the session in it. An empty id (the no-session placeholder) is
never looked up, because the Claude Code lookup would fall back to the calling session.

<!-- fr:journal kind=decision scope=plan id=p1-run-cmd-budget created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-run-cmd-budget · decision · fr run cost's new lines come from fr.run.cost.price_notice; run_cmd.py shrank by 2 lines (phase 1)

run_cmd.py was at its 4170-line budget. `price_notice(file, recomputed, total, run_id,
env)` returns the total cell (marked `(partial)`) and every line printed after the
tables, including the unread `unavailable:` lines it already printed. run_cmd keeps
one call and a two-line loop; it is now 4168 lines.

<!-- fr:journal kind=decision scope=plan id=p1-pr-cost-markdown-signature created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-pr-cost-markdown-signature · decision · cost_markdown takes the run's live readings instead of the run id (phase 1)

The run id fed only the old "`fr run cost` reads it afterwards" sentence, which is
gone. `cost_markdown(summary, phases, sessions)` gets the live readings
(`live_readings`, migrated captures left out) and appends `fr.usage.unpriced.pr_note`:
counts per reason, no session id.

<!-- fr:journal kind=decision scope=plan id=p1-report-cache-rule created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-report-cache-rule · decision · fr usage report keeps a cached copy only when it is priced or the session can no longer be read (phase 1)

`_load` returns the cache when it has dollars. Otherwise it reads the session live and
uses that reading, priced or not, unless the live read is `unavailable`, in which case
the cache stays (R7).

<!-- fr:journal kind=decision scope=plan id=p1-archive-note created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-archive-note · decision · fr archive's note names each unpriced session with its reason and keeps its next-archive promise (phase 1)

`fr.usage.unpriced.archive_note` lists `session (reason)` and says the next
`fr archive` here, or `fr usage backfill`, prices it once the harness has written a
complete price. Its test now writes a real usage file: patching
`fr.usage.file.load_usage` before `fr.usage.capture` was first imported left the
patched function bound in capture and broke later tests in the same worker.

<!-- fr:journal kind=discovery scope=plan id=p1-migrate-preview created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-migrate-preview · discovery · The migrate preview named no file of this feature; nothing was applied (phase 1)

`uv run fr migrate artifacts` (preview, after the 2 -> 3 bump) listed 194 other
features' after-merge usage files as "stale, another feature's, not migrated here" and
three epic journals (event-driven-a-la-carte, fr-operations,
metadata-off-product-branch) as "would migrate ... journal 6 -> 7". It did not name
this feature's usage file, which is already stamped `schema_version: 3` (a capture by
this branch's fr stamped it). Per the plan, `--yes` was not run. The first preview
attempt was refused with "another fr process is migrating this repository right now".

<!-- fr:journal kind=discovery scope=plan id=p1-t3-red-partial created=2026-12-28T19:28:52+00:00 phase=1 -->
### p1-t3-red-partial · discovery · The pure tests of fr.usage.unpriced were first run after the module existed (phase 1)

In T3 the module was written before its own unit tests were run, so
tests/unit/test_usage_unpriced.py was never observed red. The command-level tests
(test_run_cost_cmd, test_pr_body_cost, test_usage_report) were observed red (11
failures) before the wiring landed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-28T19:28:52+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

_cost gained one helper, _work_after, that reuses telemetry.message_groups and _is_real_model; nothing else in the reader changed shape, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-28T19:28:52+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the field, its validator, the stamp and the migration each sit beside the code they extend (usage_unpriced_v3.py mirrors usage_split_v2.py); no duplication was left to remove

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-28T19:28:52+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario reuses _common.sh helpers and the pages only add prose; no code to clean
