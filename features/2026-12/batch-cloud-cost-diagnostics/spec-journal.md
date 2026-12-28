<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-cost-diagnostics

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-28T18:00:07+00:00 input=true -->
### operator-brief · discovery · Batch cloud-cost-diagnostics: explain unavailable Claude Cloud costs (#2288)

Batch `cloud-cost-diagnostics` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Explain unavailable Claude Cloud costs.

super-fr#2288: Claude Cloud usage: explain why token counts are present but dollar cost is unavailable for a delivered run

**Pilot 7, fr 11.10.0, Claude Code Cloud, quiet placement.** A completed run recorded input, output, cache read and cache write counts for the main and subagent models. The published usage record contained no dollar amount and the PR cost table printed dashes. A fresh close-out session had no price figure to compare against the pilot budget. This is not a report of zero spend or missing token counts.

`packages/fr/src/fr/usage/readers/claude_code.py` intentionally relies on the main transcript’s last `cost-state` and leaves dollars unknown if none is present. We have not established whether the harness omitted that record, it arrived after capture, or fr could not use it. A different supervised run did report dollars. Do not infer a regression from that comparison.

### Desired outcome
- Explain the observable reason in the cost/usage report when possible, distinguishing missing harness pricing, incomplete capture and an unreadable source. State when the reason itself cannot be established.
- Indicate whether a supported later capture can recover the amount, and when losing the original session prevents that. A fresh reader must not attribute another session’s spend to this run.
- Keep tokens, never render unknown as zero, never invent a price from list rates, and do not copy private transcripts into published artifacts. Make it clear that a dollar budget cannot be verified from an unpriced record.

Exercise a priced session, a token-only session, and a later read without the original transcript.

<!-- fr:journal kind=decision scope=spec id=d-stored-reason created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-stored-reason · decision · The reason for a missing price is stored in the usage file

Question 1 (persist): where the reason lives. Answer: a fixed reason code in the usage file, with a format bump 2 to 3 and a migration, so a close-out without the transcript can explain it.

<!-- fr:journal kind=decision scope=spec id=d-partial-price created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-partial-price · decision · A price that does not cover the whole session is no price

Question 2 (partial): a Claude Code price followed by more work, or one the harness flags as missing a model. Answer: treat it as no price, with its own reason, so a later capture can correct it.

<!-- fr:journal kind=decision scope=spec id=d-claude-only created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-claude-only · decision · Only Claude Code gets specific reasons

Question 3 (harnesses). Answer: Claude Code only; OpenCode, Hermes and omp sessions without a price say that no reason was recorded.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-verification · decision · Verified by a candidate walk; no post-merge gate

Question 4 (verify): candidate. The installed build runs a priced session, a token-only session and a later read without the transcript; no gate after the merge.

<!-- fr:journal kind=discovery scope=spec id=stale-price created=2026-12-28T18:00:07+00:00 -->
### stale-price · discovery · A resumed session can carry an old, too low price

In 54 of 231 local Claude Code transcripts more work followed an earlier price record. A capture at that point reads the old total as exact, and refresh only revisits sessions with no price. The cause of the pilot run's missing price stays unestablished.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-28T18:17:45+00:00 -->
### spec-plan-review-1 · review · independent spec+plan review: 9 findings

Checked the spec and its plan against the journal's decisions and the operator's brief
(d-stored-reason, d-partial-price, d-claude-only, d-verification, stale-price), against
the code, and against themselves.

Decisions are honoured: the reason is a fixed code in the usage file with a 2 -> 3 stamp
bump and a migration. A partial price counts as no price, with its own reason. Only
Claude Code gets specific reasons. Verification is a candidate walk with no post-merge
gate. The brief's asks are covered: reasons, whether the price can be recovered, no
other session's spend, no zero, no list price, no transcript text, and the budget line.

Each of R1-R9 is in at least one acceptance row, and all three rows are in the phase's
acceptance list. The phase is the only agentic one and runs RED/GREEN/REFACTOR. The
Test Plan heading is exact, and no section asks for a step after merge.

verified:
- packages/fr/src/fr/usage/readers/claude_code.py:100 — `_cost`. It takes the LAST cost-state, returns Cost() when there is none or when the total is not numeric, and ignores hasUnknownModelCost (spec "What the code does" holds).
- packages/fr/src/fr/usage/readers/claude_code.py:1-12 — module docstring stating the last-cost-state rule (plan T1.S2 updates it).
- packages/fr/src/fr/usage/model.py:70 — `Cost(usd, source, by_model)`, extra="forbid". `missing` is new.
- packages/fr/src/fr/run/telemetry.py:235 — `message_groups` (first record per message.id wins). It returns the first record, so its position relative to cost-state can be derived.
- packages/fr/src/fr/run/telemetry.py:222 — `_is_real_model` (`<synthetic>` excluded).
- packages/fr/src/fr/run/telemetry.py:616 — `claude_code_session(env, session)`, an exact-id glob. With an empty id it falls back to the current session.
- packages/fr/src/fr/usage/sources.py:21 — `source_of(harness, session, env)`. For opencode and hermes it returns the database path whether or not the session is in it (the plan's "reader finds the session" handles this).
- packages/fr/src/fr/usage/file.py:94 — `SessionEntry` (extra="forbid", `unavailable` validator); file.py:330 `session_entry`; file.py:452 `_session`; file.py:163 `UsageFile.schema_version`.
- packages/fr/src/fr/usage/capture.py:149 — `_merge`: a new reading wins, and an old reading survives a new `unavailable` (spec "existing merge rules stay").
- packages/fr/src/fr/usage/capture.py:164 — `unpriced_sessions` (models present and every usd null); capture.py:69 `this_host`.
- packages/fr/src/fr/usage/capture.py:264-283 — `capture` keeps the loaded file's stamp today (so plan T2.S2 must change it).
- packages/fr/src/fr/usage/backfill.py:181 — `refreshed_file`: only this host's unpriced entries, replaced only by a priced reading, without changing the file's stamp. backfill.py:244 `refresh_archived`.
- packages/fr/src/fr/closeout.py:1528 — `refresh_archived(product_root, os.environ, feature=...)`.
- packages/fr/src/fr/commands/archive_cmd.py:846 — `refresh_archived(..., max_age_days=USAGE_REFRESH_MAX_AGE_DAYS)`.
- packages/fr/src/fr/archive.py:962 — `_note_unpriced`, called at archive.py:954 after the closeout capture.
- packages/fr/src/fr/run/cost.py:120 — `effective_entries`; cost.py:360 `recompute_entries` (ambient=False).
- packages/fr/src/fr/commands/run_cmd.py:1922 — `cost_cmd`, `--recompute`, and the `unavailable:` lines at 2065-2071.
- packages/fr/src/fr/record/pr_body.py:1667 — `_cost`, through `live_usage(..., ambient=True)`. pr_body.py:1689 `cost_markdown`; 1707-1711 is the "`fr run cost` reads it afterwards" sentence the spec quotes.
- packages/fr/src/fr/usage/rollup.py:46 — `SessionRow`; usage/render.py:38 `_session_cells`.
- packages/fr/src/fr/commands/usage_cmd.py:147 — `_load`: cached copy first, live reading only when there is no cache.
- packages/fr/src/fr/artifacts/registry.py:824-835 — usage kind `current_version=2`, `validate=validate_usage`, viewed_as_itself.
- packages/fr/src/fr/artifacts/usage_split_v2.py:30-55 — the stamp-only refusal pattern T2 copies; it is imported by packages/fr/src/fr/artifacts/__init__.py.
- packages/fr/src/fr/artifacts/structure.py:613 — `validate_usage`, model-driven (it picks up the new field without an edit).
- tests/fixtures/usage/claude-code/145101c9-bdfc-4f5d-a8be-617eeced7485.jsonl:425,431,437,439 — the last assistant record comes before the three cost-state records, which carry hasUnknownModelCost:false (so "fixture as it is stays exact" holds).
- test files the plan names exist: tests/unit/test_usage_readers.py, test_usage_kind.py, test_usage_capture.py, test_usage_refresh_after_exit.py, test_migration_usage_split_v2.py, test_run_cost_cmd.py, test_pr_body_cost.py, test_usage_report.py, test_tripwire_module_budget.py, test_import_direction.py, tests/integration/test_scenarios.py; scripts/sync-readme.py; docs/explainers/fr-audit.md, docs/explainers/01-fr-goal.md:621-646.

<!-- fr:journal kind=finding scope=spec id=first-review-s1 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s1 · finding [open] (reviewer: in scope) · Recovery needs each entry's capture host, but effective_entries drops it and its callers are not named

check: codebase
target: spec|plan
evidence: spec Design "Saying" ("Recovery is worked out ... from the host label of the capture"); plan P1.T3.S2; run/cost.py:120-153; callers run_cmd.py:1984, record/pr_body.py:1677, usage/compare.py:261,280,499
scope: R5 cannot be built from the entries the reports read today; this change is what needs the host.
`effective_entries` collapses all captures into one entry per session and returns no host label, so `fr run cost` cannot tell "same host label" from "other host label". The plan's GREEN step names neither a change to `effective_entries` nor a new function that pairs each entry with its capture's host. It also does not name the three callers, among them `fr usage compare`, which the spec says must not change. Name the function that carries the host label and every caller of it, and say how compare stays untouched.

<!-- fr:journal kind=finding scope=spec id=first-review-s2 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s2 · finding [open] (reviewer: in scope) · The R5 "other host label → --recompute shows it, not stored" answer is wrong for a run that is not archived yet

check: consistency
target: spec
evidence: spec R5 and Design shape "yes, other host label --> --recompute shows it, not stored"; usage/capture.py:187-236 (build_capture reads every candidate session into THIS host's capture); archive.py:953 (closeout capture); usage/backfill.py:181-193 (refresh re-reads only this host's own unpriced entries); run/cost.py:129-132 (among readings the later capture in file order wins)
scope: The spec states this recovery answer and the plan tests it as a fixed function of (label, transcript), so it is in scope.
For a live run, any later capture on this host (a resolve, deliver or `fr archive` closeout) reads the run's sessions from the cursor. It stores the reading under this host's label whichever label recorded it first, so the price can be stored. Only for an archived run does refresh skip a session this host never captured. Separately, `effective_entries` picks between two hosts' readings by file order, not by price, so a stored price can still be hidden. Split the answer by archived versus live, and say which reading `fr run cost` shows when captures disagree on price. Then make the plan's T3.S1 cases match.

<!-- fr:journal kind=finding scope=spec id=first-review-s3 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s3 · finding [open] (reviewer: in scope) · The recovery answer under `fr run cost --recompute` is undefined

check: consistency
target: spec|plan
evidence: spec R5/R4; plan P1.T3.S1 "`--recompute` works the same"; commands/run_cmd.py:1960-1966 (recompute path loads no usage file); run/cost.py:360-388 (entries carry no capture host)
scope: The plan promises behaviour the spec never defines, for a path this change prints into.
With `--recompute` there is no capture and no stored host label, and every entry was just read on this host. None of R5's three answers fits: "--recompute shows it" is circular when you are already running it. Say what `--recompute` prints for an unpriced session's recovery (for example only "a later capture can add it", or no recovery line), and test that case.

<!-- fr:journal kind=finding scope=spec id=first-review-s4 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s4 · finding [open] (reviewer: in scope) · Migrated (run-6) entries would be counted and explained as unpriced sessions

check: codebase
target: spec
evidence: artifacts/run_usage_split.py:134-203 (entries named `(main)`, an agent id or `<unit>#<n>`, with usd null or usd_source none); run/cost.py:136-153 (effective_entries keeps them); usage/capture.py:164-176; spec R4-R6 "each unpriced session"
scope: The new count, reason and recovery lines are what would mislabel these entries; nothing prints that today.
A `migrated` capture's entries are attempt figures, not sessions, and never had dollars. Under R4-R6 they would raise the "N sessions have no price" count and print "no reason recorded". Their recovery would be "not on this host / only the original host can price it", because the transcript lookup for `(main)` or `phase/1/...#1` finds nothing. That claims a recovery path that never existed. Say that replayed entries are left out of the count, the reasons and the recovery (they already have the "only figures migrated" note), or say how they are reported.

<!-- fr:journal kind=finding scope=spec id=first-review-s5 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s5 · finding [open] (reviewer: in scope) · The plan bumps the usage kind but never runs `fr migrate artifacts --yes` on the run's own artifacts

check: plan
target: plan
evidence: .claude/rules/artifact-versioning.md ("Any PR that moves a kind's current_version runs `fr migrate artifacts --yes` and commits the result in the same PR"); F/runs/batch-cloud-cost-diagnostics/usage.yaml:1 (`schema_version: 2`); plan P1.T2.S2
scope: This change moves the version, so this rule applies to it.
T2.S2 bumps `current_version` to 3 and adds the hop. No step runs the migration on this feature's own usage file, which sits on the placement branch at version 2, or commits the result. Add the dogfood migration and its commit (on the placement branch under quiet) to T2.S2 or T4.S2.

<!-- fr:journal kind=finding scope=spec id=first-review-s6 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s6 · finding [open] (reviewer: in scope) · Design shape leaves out files the change edits and puts the version bump in the wrong file

check: consistency
target: spec
evidence: spec "## Design shape"; plan P1.T2.S2 and P1.T3.S2; usage/capture.py:279-283; usage/rollup.py:46; artifacts/registry.py:829; artifacts/__init__.py (usage_split_v2 import); run/cost.py:120
scope: The picture is the spec's own claim about the change.
The shape draws `usage/file.py  SessionEntry.unpriced; version 3`, but the version lives in `artifacts/registry.py` (`current_version`). It omits `usage/capture.py` (the stamp the Design says a capture writes) and `usage/rollup.py` (`SessionRow`, which the plan edits). It also omits `artifacts/__init__.py` (the import that registers the hop) and `run/cost.py` (needed per s1). Add them, and put "version 3" under registry.py.

<!-- fr:journal kind=finding scope=spec id=first-review-s7 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s7 · finding [open] (reviewer: in scope) · The candidate scenario does not exercise what the acceptance rows claim

check: plan
target: plan
evidence: F/acceptance.yaml rows usage-missing-price-explained ("fr run cost, fr usage report and the pull request"), usage-partial-price-withheld ("or that used a model the harness could not price"), usage-price-recoverable (R5); plan P1.T4.S1 (drives only `fr run cost` / `--recompute`)
scope: All three rows are `verify: candidate` with this scenario as their evidence, so a gap here is a gap in this change's verification.
The scenario never runs `fr usage report`, never renders the cost section, and never stages a `hasUnknownModelCost: true` session. Of R5's three answers it reaches only "not on this host" and possibly the same-host case. Add those cases to `usage-unpriced-reasons.sh`: the report in both formats, the cost-section renderer, a flagged-model session, and a transcript present under another host label (with `FR_HOSTNAME`). The other option is to cut the row text down to what the walk proves.

<!-- fr:journal kind=finding scope=spec id=first-review-s8 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s8 · finding [open] (reviewer: in scope) · R7 keeps a reason-less cached copy even when a readable transcript is on this host

check: consistency
target: spec
evidence: spec R7 ("uses that reading if it has one; otherwise it keeps the cached copy"); plan P1.T3.S1; commands/usage_cmd.py:147-154
scope: The rule is new in this change, and it is worse than it needs to be (unsure whether "has one" means a price or a reading, so tagged in).
Every cache file written by today's fr has no `missing`, and a cache taken before a resume holds an old reason. Under R7 as the plan reads it ("replaced ... by a priced live reading"), such a session prints "no reason recorded" or the stale reason although the transcript sits right there. Use the live reading whenever the cached copy is unpriced and the live reading is not `unavailable`, and keep the cache only when the transcript is gone.

<!-- fr:journal kind=finding scope=spec id=first-review-s9 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### first-review-s9 · finding [open] (reviewer: in scope) · Stale exact prices already stored are not corrected, and the spec does not say so

check: consistency
target: spec
evidence: spec intro ("A capture taken at that point books the old, too low total as `exact` ... nothing corrects it"); journal stale-price; usage/backfill.py:190,234 and usage/capture.py:164-176 (refresh revisits only entries with null usd)
scope: The spec names this defect itself, so whether the change fixes it is part of the change; unsure, tagged in.
R2 stops new captures from storing an incomplete price. But archived and live entries already priced `exact` from an old cost-state are never re-read: refresh only looks at null-dollar entries, and a live entry is replaced only by a new capture on its own host. State the limit in "Not changed" (or in R2), or extend the refresh. Otherwise a reader of the spec will assume the stale totals it describes get fixed.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-28T18:17:45+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The R5 "other host label" answer can be false, and its cut-off is the delivery instead of the archive

check: codebase
target: spec|plan
evidence: spec R5 and Design shape ("a capture here adds it until the run is delivered; then --recompute shows it"); usage/file.py:196-205 (upsert_capture replaces a host's capture where it is in the file and appends only a new host); run/cost.py:129-132 (among readings the later capture in the file wins); usage/capture.py:187-236 (build_capture reads every session with evidence into this host's capture); archive.py:950-954 (the closeout capture at `fr archive`, after merge, ambient=False); plan P1.T3.S1 (recovery tested as a pure function of label and transcript)
scope: R5's wording and the recovery rule are new in this change. Unsure whether an operator will often hit the file-order case, so tagged in.
Problem (a): R5 says a capture here can add the price when another host label recorded the session. That only shows up in `fr run cost` if this host's capture comes after the recording host's capture in the file. If this host captured first, upsert_capture rewrites its capture where it already sits. The other host's later, unpriced reading still wins. `fr run cost` then keeps printing the session as unpriced with the same "a capture here adds it" answer, after that capture has already stored the price.
Problem (b): "until the run is delivered" is the wrong cut-off. The `fr archive` closeout capture runs after merge and also stores a reading under this host's label (archive.py:953). The real cut-off is the archive.
Fix: say "until the run is archived". Either have `fr run cost` show a priced reading over an unpriced one from another host for the same session (and test it), or make R5 say the stored price may stay hidden while another host's later capture holds an unpriced reading. Add the file-order case to P1.T3.S1.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-2 created=2026-12-28T18:17:45+00:00 -->
### spec-plan-review-2 · review · independent spec+plan re-review: 1 finding

s1, s3, s4, s5, s6, s7, s8 and s9 are resolved by the corrected spec and plan. s2 is partly resolved; the rest is raised as s10.
verified:
- packages/fr/src/fr/run/cost.py:120-153 — effective_entries: the later live reading wins unless it is unavailable; migrated entries are kept separately (the base for live_readings).
- packages/fr/src/fr/run/cost.py:360-388 — recompute_entries reads every session on this host with ambient=False (R5's "--recompute uses the first answer").
- packages/fr/src/fr/commands/run_cmd.py:1922-2071 — cost_cmd: the --recompute branch, effective_entries at 1984, the migrated note, the unavailable lines.
- packages/fr/src/fr/record/pr_body.py:1668-1711 — _cost via live_usage(ambient=True); cost_markdown holds the "`fr run cost` reads it afterwards" sentence.
- packages/fr/src/fr/usage/compare.py:261,280,499 — the effective_entries callers that must not change.
- packages/fr/src/fr/usage/capture.py:149-176 — _merge and unpriced_sessions; capture.py:187-236 build_capture; capture.py:264-293 capture keeps the loaded stamp (T2.S2 changes it).
- packages/fr/src/fr/usage/file.py:95-123 — SessionEntry (extra=forbid, unavailable validator); file.py:196 upsert_capture; file.py:182 current_usage_schema_version reads the registry.
- packages/fr/src/fr/usage/backfill.py:182-212 — refreshed_file: only this host's unpriced entries, replaced only by a priced reading.
- packages/fr/src/fr/archive.py:933-983 — _archive_usage closeout capture and _note_unpriced.
- packages/fr/src/fr/commands/usage_cmd.py:147-154 — _load: the cached copy first.
- packages/fr/src/fr/usage/readers/claude_code.py:1-12,100-115 — module docstring and _cost (last cost-state, flag ignored).
- .claude/rules/artifact-versioning.md:266-271 — under quiet only the caller's own unmerged root is migrated; the PR moving the version migrates its own.
- tests/scenarios/_common.sh:94 — candidate_python.
- scripts/sync-readme.py:35,223 — writes README.md and the CLI page.

<!-- fr:journal kind=finding scope=spec id=first-review-s1-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s1 -->
### first-review-s1-resolved · finding [fixed] · resolves first-review-s1: Recovery needs each entry's capture host, but effective_entries drops it and its callers are not named

`live_readings` in fr.run.cost carries the host label; `effective_entries` calls it and its output, so `fr usage compare` too, is unchanged.

<!-- fr:journal kind=finding scope=spec id=first-review-s2-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s2 -->
### first-review-s2-resolved · finding [fixed] · resolves first-review-s2: The R5 "other host label → --recompute shows it, not stored" answer is wrong for a run that is not archived yet

The Design says which reading wins, as today; the storing claim is settled by s10.

<!-- fr:journal kind=finding scope=spec id=first-review-s3-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s3 -->
### first-review-s3-resolved · finding [fixed] · resolves first-review-s3: The recovery answer under `fr run cost --recompute` is undefined

R5 says the later-capture answer applies under `--recompute`; the plan tests it.

<!-- fr:journal kind=finding scope=spec id=first-review-s4-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s4 -->
### first-review-s4-resolved · finding [fixed] · resolves first-review-s4: Migrated (run-6) entries would be counted and explained as unpriced sessions

New R10: migrated figures are left out of counts, reasons and recovery.

<!-- fr:journal kind=finding scope=spec id=first-review-s5-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s5 -->
### first-review-s5-resolved · finding [fixed] · resolves first-review-s5: The plan bumps the usage kind but never runs `fr migrate artifacts --yes` on the run's own artifacts

P1.T2.S2 previews the migration and applies it only to this feature's own usage file.

<!-- fr:journal kind=finding scope=spec id=first-review-s6-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s6 -->
### first-review-s6-resolved · finding [fixed] · resolves first-review-s6: Design shape leaves out files the change edits and puts the version bump in the wrong file

The shape now names capture.py, registry.py, artifacts/__init__.py, run/cost.py and rollup.py.

<!-- fr:journal kind=finding scope=spec id=first-review-s7-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s7 -->
### first-review-s7-resolved · finding [fixed] · resolves first-review-s7: The candidate scenario does not exercise what the acceptance rows claim

The scenario now covers the report in both formats, the cost section, the flagged model and the other host label.

<!-- fr:journal kind=finding scope=spec id=first-review-s8-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s8 -->
### first-review-s8-resolved · finding [fixed] · resolves first-review-s8: R7 keeps a reason-less cached copy even when a readable transcript is on this host

R7 uses any live reading and keeps the cache only when the session cannot be read.

<!-- fr:journal kind=finding scope=spec id=first-review-s9-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=first-review-s9 -->
### first-review-s9-resolved · finding [fixed] · resolves first-review-s9: Stale exact prices already stored are not corrected, and the spec does not say so

Stated under Not changed: a stored too-low price stays, and why.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-28T18:17:45+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The R5 "other host label" answer can be false, and its cut-off is the delivery instead of the archive

R5 and the shape now promise only what always holds for another host's session: `--recompute` here shows the price the harness has written; no claim about the stored record or a cut-off.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-28T18:18:20+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  usage-missing-price-explained: none
  usage-partial-price-withheld: none
  usage-price-recoverable: none
row_kinds:
  usage-missing-price-explained: candidate
  usage-partial-price-withheld: candidate
  usage-price-recoverable: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-28T21:41:23+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate walk exercises every requested case against the installed build before merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
