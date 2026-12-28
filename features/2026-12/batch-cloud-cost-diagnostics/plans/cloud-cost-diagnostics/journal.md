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

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-28T20:00:56+00:00 phase=1 -->
### review-phase-1 · review · Independent review: 5 findings, all in scope, all fixed and checked (phase 1)

Phase1Review read spec, plan and the whole diff and tried to break it. A fresh checker confirmed each fix in round 1 and raised nothing new.

Checked and sound:

- **Reader:** I ran 19 synthetic transcripts.
  - They covered a price in the middle, a repeated id, a synthetic message, malformed and truncated lines, a null or zero total, and the flag with and without later work. Each gave the reason or price the spec asks for.
  - On this host's 232 real transcripts, 230 are priced and 2 have no price record. None loses its price as incomplete or flagged.
- **Usage file:**
  - The new validator accepts every entry the reader and `session_entry` build, and the entries round-trip. The one exception is a `NaN` total, which was accepted before this change too.
  - A refresh of an archived file stamped 1 or 2 keeps its stamp and adds no key.
  - The merge keeps the old tokens and reason once the transcript is gone.
- **Other callers:** `effective_entries` returns what it did before, so `fr usage compare` is unchanged.
- **Other sessions' spend:** an empty session id is never looked up, and lookups use the exact id. The unrelated-session test passes.
- **Pull request text:** it holds only counts and fixed labels, with no session id, path or transcript text.
- **Report:** the new HTML values are escaped and partial totals are marked. A zero total the harness itself reported stays a price; an unknown one shows `—`.
- **Changed tests:** I found none weakened. The chain check removed from the version 2 migration test is now in `test_migration_runner.py`.
- **Scenario:** it asserts the new sentences and the withheld dollars, so it would fail without the feature. I read this from the script and did not run it with the feature removed.

**Runs:**
- The scenario passes.
- The usage, cost, pull request, archive and migration test files I ran pass: 250 passed, 10 skipped. My first two broader runs hit their time limit on a busy machine, so I re-ran the files in smaller groups. I did not run the whole suite or every migration test file.
- `fr docs check` is clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T20:00:56+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · packages/fr/src/fr/usage/unpriced.py:93 (also docs/explainers/fr-audit.md:138-140): the --recompute advice fails for an archived run under repo (phase 1)

P2

- **What fails:** when another host label recorded the session, fr says "`fr run cost <run> --recompute` here shows whatever price the harness has written by now". `--recompute` loads only the live cursor (`_load_or_exit` uses `run_path`). The plain command falls back to the archived cursor, so it prints advice that cannot work.
- **Reproduction:**
  1. In a `repo`-placement repo, put a cursor in `implemented/runs/` that names a Claude session with no price record.
  2. Run `FR_HOSTNAME=a fr usage backfill`.
  3. Run `FR_HOSTNAME=b fr run cost <run>`. It prints the advice.
  4. Run `FR_HOSTNAME=b fr run cost <run> --recompute`. It exits 2 with "no run … at docs/fr/runs/….yaml".
- **Fix:** let `--recompute` read the archived cursor (`_cost_cursor` already does this), or give a different answer for an archived run.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T20:00:56+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · packages/fr/src/fr/run/cost.py:131-142: figures carried from an old cursor by fr usage backfill are reported as unpriced sessions (phase 1)

P2

- **What fails:** `live_readings` leaves out only `migrated` captures. When no transcript is readable, `fr usage backfill` stores the same kind of cursor figures in a `backfill` capture (`usage/backfill.py`, `_cursor_figures`). `fr run cost` then invents sessions and says a host can still price them. R10 says such figures are not sessions, though it names only `migrated` captures.
- **Reproduction on real data:** `uv run fr run cost 2026-09-bounded-executor-handoff` prints:
  - `phase/4/implement-phase#1: no price. No reason was recorded…`
  - `Only the host that ran the session can price it…`
  - `No price for 4 of 4 sessions`, under a line that says `9 read, 0 unavailable`
- **Second case:** the backfill test's `WITH_FIGURES` cursor gives the same result for `a-gone`, which is an attempt's agent id.
- **Fix:** leave out entries that are cursor figures, whatever capture holds them. For example, compare the entry with the sessions the cursor names. Merely matching `#` or `(main)` in the name would miss agent ids such as `a-gone`.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T20:00:56+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · packages/fr/src/fr/run/cost.py:145-163: the --recompute advice is also given for a session --recompute will not read (phase 1)

P3

- **What fails:** `--recompute` reads only sessions named by the cursor or bound to the workspace (`ambient=False`). A session captured only because it was the calling one at `deliver` is in the usage file but not in that set.
- **Reproduction:**
  1. Use a run whose cursor names no session. Capture it with `ambient=True`, `FR_HOSTNAME=a` and `CLAUDE_CODE_SESSION_ID=<id>`.
  2. Add the price record to the transcript.
  3. `FR_HOSTNAME=b fr run cost r1` recommends `--recompute`.
  4. `--recompute` prints `unavailable: no session found`, although the price is in the transcript on that host.
- **How common:** one real unpriced session on the `fr` branch (`batch-workflow-solo`) is not named by its cursor. I did not check whether a workspace still binds it.
- **Fix:** give this answer only when the session is among those `--recompute` would read.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-28T20:00:56+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · docs/explainers/fr-audit.md:131, docs/explainers/01-fr-goal.md:653: two sentences do not match the code (phase 1)

P3

- `fr-audit.md` sits under a "What fr prints" table for `fr run cost` and quotes "no reason recorded". That command prints "No reason was recorded for the missing price." (`unpriced.py:75`). Only the report, the pull request and the archive note use the quoted words, which are also the words R3 gives.
- `01-fr-goal.md` says that when a session has tokens but no dollars "the file keeps the reason". That is true only for Claude Code sessions captured by this version or later.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-28T20:00:56+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · packages/fr/src/fr/commands/usage_cmd.py:176: the help for fr usage report is out of date (phase 1)

P3

- It still says "reading live for any session not yet collected". `_load` now also re-reads a collected session that has no price or could not be read.
- The same sentence is in `docs/reference/cli.md:260`, which this change stamped as still true, and in `plugins/super-fr/skills/fr-audit/SKILL.md:27`.

<!-- fr:journal kind=decision scope=plan id=report-here-answer created=2026-12-28T20:00:56+00:00 phase=1 -->
### report-here-answer · decision · A session the run does not name gets a `fr usage report --session` command, not `--recompute` (phase 1)

R5 gives `--recompute` for a transcript on this host that another host label recorded. `--recompute` reads only what the cursor or workspace names, so for a session captured only as the calling one it would find nothing. fr then names the command that does read it.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T20:00:56+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: packages/fr/src/fr/usage/unpriced.py:93 (also docs/explainers/fr-audit.md:138-140): the --recompute advice fails for an archived run under repo (phase 1)

`--recompute` reads the live cursor, then the archived one; tested. Checked fixed by FixCheck1.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T20:00:56+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: packages/fr/src/fr/run/cost.py:131-142: figures carried from an old cursor by fr usage backfill are reported as unpriced sessions (phase 1)

Only an entry with activity figures counts as an unpriced session; carried cursor figures have none, whichever capture holds them. Tested on a backfilled run; the checker confirmed it over 328 real files.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T20:00:56+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: packages/fr/src/fr/run/cost.py:145-163: the --recompute advice is also given for a session --recompute will not read (phase 1)

`--recompute` is recommended only for a session the cursor or workspace names; any other gets `fr usage report --session`. Tested.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-28T20:00:56+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: docs/explainers/fr-audit.md:131, docs/explainers/01-fr-goal.md:653: two sentences do not match the code (phase 1)

Both sentences now say what the code does.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-28T20:00:56+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: packages/fr/src/fr/commands/usage_cmd.py:176: the help for fr usage report is out of date (phase 1)

Help, cli.md and the fr-audit skill with its two mirrors say it.
