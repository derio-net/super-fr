<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-landing-evidence--landing-evidence

<!-- fr:journal kind=discovery scope=plan id=p1-fr-push-log-reaches-the-creation created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-fr-push-log-reaches-the-creation · discovery · The fr branch's push log reaches back to its creation (phase 1)

Followed with `per_page=100` on 2026-12-26, the activity log of this repository's
`fr` branch held 1422 entries on 15 pages: 1421 `push` and, as the very last entry,
one `branch_creation` (2026-12-11T14:34:30Z, `before` forty zeros). Every entry's
`before` is the `after` of the one below it, no two entries share a second, and the
last page carries only a `rel="prev"` link. At about 100 pushes a day the log of a
busy `fr` branch outgrows `ACTIVITY_PAGE_CAP` (30 pages of 100) in about a month, so
a merged PR's commit must be kept on the first pass after it lands (R5).

<!-- fr:journal kind=decision scope=plan id=p1-baseline-record-feature-is-the-id-at-the-commit created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-baseline-record-feature-is-the-id-at-the-commit · decision · The kept record names the feature by its id at the landing commit; the ledger maps it to the tip (phase 1)

`find_baseline` reads the feature and the run at the landing commit itself (it must,
to check a kept record against "what is read at the commit", R5), so the record's
`feature` is the id at that commit, which never changes. `gated_rows_at(baseline=)`
maps it to the tip's id through `PlacementView.feature_at_tip` (the same id for a clean
commit, `formerly` for an old-layout one, narrowed by the old spec when one old
directory became several features), and a missing or ambiguous match is a
`TriageError`. So `LedgerRead` carries no feature id: nothing downstream needs it.

<!-- fr:journal kind=decision scope=plan id=p1-push-log-errors-split-final-and-passing created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-push-log-errors-split-final-and-passing · decision · pushlog.py defines its two errors; the client raises the final one, the driver maps forge failures to the other (phase 1)

`PushLogCutError` (the log cannot be followed back: final) and `PushLogReadError` (the
read failed: may pass) live in `fr.placement.pushlog`, which imports nothing but
`timestamps.parse_aware`; `fr.ghclient` raises the cut one from the shared page walk,
and `fr.triage.baseline.push_log` turns `GhError` and `UnsupportedForgeOperation` into
the read one. The reader thus knows no client, and every forge failure is a reason that
may pass, never kept (R4, R5).

<!-- fr:journal kind=decision scope=plan id=p1-landing-mixin created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-landing-mixin · decision · The driver's landing reads are a mixin of their own, wave_driver_landing.py (phase 1)

`wave_driver_execute.py` is at 997 of the layering test's 1000 lines and
`batch_drive.py` at its budget, so `_landing`, `_push_log` and `_keep_baselines` are
`LandingMixin`; `run_pass` gains one call to `_keep_baselines` right after the snapshot
(with `--yes`), and the write goes through a new `DriverPorts.save_baselines`. The
loose route no longer shares one read of every cursor at the tip: each PR's cursor is
read at its own landing, and `gated_rows_at` lost its `texts` parameter.

<!-- fr:journal kind=finding scope=plan id=p1-fragment-check-needs-origin-fr created=2026-12-26T10:32:24+00:00 phase=1 state=open review_scope=in -->
### p1-fragment-check-needs-origin-fr · finding [open] (reviewer: in scope) · The change fragment is committed in the fr worktree but not pushed, so check-change-fragment still fails here (phase 1)

`features/2026-12/batch-landing-evidence/change.yaml` is committed on the local `fr`
branch (ad17dccddb). `scripts/check-change-fragment.py origin/main` reads `origin/fr`,
so it passes only once the orchestrator pushes `fr`; this executor may not push.

<!-- fr:journal kind=discovery scope=plan id=p1-old-layout-dir-splits-by-spec created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-old-layout-dir-splits-by-spec · discovery · One old-layout feature directory can convert into several features, one per spec (phase 1)

A sandbox feature root of the old layout that held two specs converted into two clean
features, both naming the same old directory in `formerly.features`. So the tip's
feature of a landing commit in the old layout is matched by the old directory and, when
that names several, by the old spec too (`PlacementView.feature_at_tip`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Read baseline.py, the BaselineRecord model and save_baselines after green: save_baselines is the same three-line sibling of save_queues over the shared _rewrite, find_baseline's kept and found paths already share _held and _read_at, and the one-record-per-PR rule lives once in the Judgements validator, which the writer's own re-validation reuses. Nothing was duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Read gated_rows_at, read_cursors, _snapshot, _append_outcomes and _recorded_rows after green: the commit a read is made at is decided once, by runview.commit_for, the feature id once at the top of gated_rows_at, and the formerly lookup lives once in PlacementView.feature_at_tip. The texts parameter of gated_rows_at lost its last caller in T4 and was removed there.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Docs and the change fragment only, no code: the four pages each say the new behaviour once in the section the plan names, and AGENTS.md says it in the one ledger paragraph and the schema list.
