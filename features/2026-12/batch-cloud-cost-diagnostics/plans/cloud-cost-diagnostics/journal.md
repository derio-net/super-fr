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

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-28T20:11:31+00:00 -->
### lens-review-1 · review · Docs accuracy: 4 findings fixed and checked, 2 older ones out of scope

LensDocs read every touched page in full against the code. A fresh checker confirmed the four fixes and raised nothing new.

- **Stamp:** `.docs-reviews/feat-batch-cloud-cost-diagnostics.yaml` is true. `docs/reference/workflow-shapes.md` describes no cost output, and the change touches no step, shape or cursor field.
- **`docs/reference/cli.md`:** the changed `fr usage report` line matches the CLI help and `_load`.
- **`docs/explainers/01-fr-goal.md:653-658`:** the new text matches the code.
- **`fr-audit` skill copies:** the `.hermes` and `.opencode` copies are identical to the source.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-28T20:11:31+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · "A price that is already stored as exact stays as it is" is false for a capture.

P2

- **Page:** `docs/explainers/fr-audit.md:154-155`.
- **Code:**
  - `build_capture` re-reads every session the run has evidence for, priced or not (`packages/fr/src/fr/usage/capture.py`).
  - `_merge` keeps the old entry only when the new reading is `unavailable`. A resumed session's stored price is therefore replaced by no dollars and `price-incomplete`.
  - The change's own test shows this: `tests/unit/test_usage_capture.py`, `test_a_priced_session_that_is_resumed_becomes_unpriced_with_its_reason`. `test_usage_refresh_after_exit.py` shows the same through `fr archive`.
  - Only the refresh skips priced sessions (`packages/fr/src/fr/usage/backfill.py:189-192`).
- **Correct wording:** "A later capture on the same host (at `deliver`, or by `fr archive` under `repo`) reads every session again. If a session was resumed after its price was written, the capture replaces that price with no dollars and the reason. `fr usage backfill` and the close-out's repricing read only the sessions that have no price. So a price in a finished run's file stays, even when a later resume made it too low."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-28T20:11:31+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · "An archived run takes it with fr usage backfill" holds under repo only.

P3

- **Page:** `docs/explainers/fr-audit.md:137`.
- **Code:** under quiet and stealth nothing is archived. Backfill takes the runs of merged features and writes to `after-merge/` (`packages/fr/src/fr/usage/backfill.py:89-110`).
- **Correct wording:** "A finished run takes it with `fr usage backfill`: an archived run under `repo`, a run of a merged feature under quiet and stealth."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-28T20:11:31+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · the page promises a "No reason was recorded" line for figures that get no line at all.

P3

- **Page:** `docs/explainers/fr-audit.md:131-132`, "files written by an older fr, hold no reason. `fr run cost` then prints …".
- **Code:**
  - Figures carried over from an old run cursor have tokens and no dollars but are not counted as sessions (`is_unpriced` in `packages/fr/src/fr/usage/unpriced.py`; `live_readings` in `packages/fr/src/fr/run/cost.py`).
  - I called `price_notice` on a `migrated` entry and a carried `backfill` entry. Both returned no lines.
- **Correct wording:** add "Figures carried over from an old run cursor are not sessions. fr prints no reason and no recovery advice for them, and does not count them."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-28T20:11:31+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · an unpriced Hermes session no longer shows coarse attribution.

P3

- **Pages:** `docs/explainers/fr-audit.md:192-193` and `plugins/super-fr/skills/fr-audit/SKILL.md:64-65` both say the report marks Hermes sessions that way.
- **Code:**
  - The new branch at `packages/fr/src/fr/usage/render.py:57-58` overwrites that note with the reason. Rendering such a session printed only `no reason recorded`.
  - Hermes sessions can be unpriced (`packages/fr/src/fr/usage/readers/hermes.py:76-92`).
- **Fix:** either print both notes in `render.py`, or change the wording on both pages to "A Hermes session with a price is marked `coarse attribution`; one without a price shows the missing-price reason instead."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-28T20:11:31+00:00 state=open review_scope=out -->
### l-docs-accuracy-r5 · finding [open] (reviewer: out of scope) · fr run cost prints more than two tables.

P3

- **Page:** `docs/explainers/01-fr-goal.md:660-669` says "two tables".
- **Code:** it also prints "By model" (`packages/fr/src/fr/commands/run_cmd.py:2037-2051`), which the merge base already did.
- **Correct wording:** "prints it as up to three tables: per step, per phase (when fr can read the run's cursor and it has phases) and per model".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-28T20:11:31+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · two command-table rows were already incomplete.

P3

- **`docs/explainers/fr-audit.md:88`** says `backfill` writes files only for runs that have none. It also prices unpriced sessions in existing files (`packages/fr/src/fr/usage/backfill.py:10-16`). Add "and adds prices this host can now read to files that lack them".
- **`plugins/super-fr/skills/fr-audit/SKILL.md:21`** lists `--harness opencode|hermes`. `omp` is also accepted (`packages/fr/src/fr/usage/readers/__init__.py:36`). Add `omp`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-28T20:11:31+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: "A price that is already stored as exact stays as it is" is false for a capture.

The page separates a capture, which re-reads every session, from the refresh, which reads only unpriced ones. Checked by FixCheck2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-28T20:11:31+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: "An archived run takes it with fr usage backfill" holds under repo only.

The page names the finished runs per placement.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-28T20:11:31+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: the page promises a "No reason was recorded" line for figures that get no line at all.

The page says carried figures get no reason, no advice and no count.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-28T20:11:31+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: an unpriced Hermes session no longer shows coarse attribution.

The report prints the reason and the coarse mark together; tested.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-28T20:11:31+00:00 state=open resolves=l-docs-accuracy-r5 out_of_scope=true -->
### l-docs-accuracy-r5-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r5: fr run cost prints more than two tables.

The page said "two tables" before this change, and the by-model table is older still.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-28T20:11:31+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: two command-table rows were already incomplete.

Both table rows were incomplete before this change, which edits neither row.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved-2 created=2026-12-28T20:41:11+00:00 state=open resolves=l-docs-accuracy-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2294 -->
### l-docs-accuracy-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2294] · resolves l-docs-accuracy-r5: fr run cost prints more than two tables.

Filed at deliver as https://github.com/derio-net/super-fr/issues/2294.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2026-12-28T20:41:11+00:00 state=open resolves=l-docs-accuracy-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2295 -->
### l-docs-accuracy-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2295] · resolves l-docs-accuracy-r6: two command-table rows were already incomplete.

Filed at deliver as https://github.com/derio-net/super-fr/issues/2295.

<!-- fr:journal kind=discovery scope=plan id=post-deliver-correction created=2026-12-29T07:25:11+00:00 -->
### post-deliver-correction · discovery · Correction after delivery: whose sessions and whose figures a run's cost counts

After delivery at 51255807124c a pre-approval review by the wave orchestrator held the PR for three defects, all confirmed:

1. `fr run cost --recompute` read a cursor that says it is another run. It now goes through `fr.run.cursors.find_run`, live or archived; a misnamed cursor exits 2.
2. Recompute and its advice took sessions of a reused branch name. An archived or merged run now counts its cursor only; any other run counts sessions first bound between the runs before and after it on its branch, and before its own last step.
3. An entry without activity figures was taken for carried-over cursor figures. What wrote the capture now decides.

Three fresh reviewers checked the corrections in turn (CorrectionReview, CorrectionCheck, CorrectionCheck2). Their further findings are fixed in c1192f2838 and d78b086d3d. The candidate walk passes on d78b086d3d.

Accepted limit: with no readable default ref under quiet or stealth, recompute counts the cursor's sessions only and does not say why.

Not changed, older than this PR: `fr archive`'s closeout capture still finds workspace sessions by branch name alone.
