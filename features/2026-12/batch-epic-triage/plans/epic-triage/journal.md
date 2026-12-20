<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-triage--epic-triage

<!-- fr:journal kind=decision scope=plan id=p1-product-checkpoint created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-product-checkpoint · decision · Exact paths for the parent-owned product checkpoint (phase 1)

Select these product-worktree paths only. The quiet step record is separate. The previously committed docs/epics.md relationship section and quiet change fragment are not part of this checkpoint.

```
.hermes/skills/fr/fr-triage/SKILL.md
.opencode/skills/fr-triage/SKILL.md
docs/explainers/fr-triage.md
docs/explainers/fr-wave-driver.md
packages/fr/src/fr/commands/triage_cmd.py
packages/fr/src/fr/epic/index.py
packages/fr/src/fr/ghclient.py
packages/fr/src/fr/issue_relations.py
packages/fr/src/fr/real_ghclient.py
packages/fr/src/fr/real_ghrestclient.py
packages/fr/src/fr/triage/check.py
packages/fr/src/fr/triage/collect.py
packages/fr/src/fr/triage/collect_epics.py
packages/fr/src/fr/triage/epics.py
packages/fr/src/fr/triage/kanban.py
packages/fr/src/fr/triage/kanban_render.py
packages/fr/src/fr/triage/model.py
packages/fr/src/fr/triage/privacy.py
packages/fr/src/fr/triage/render.py
packages/fr/src/fr/triage/stage.py
packages/fr/src/fr/triage/views.py
plugins/super-fr/skills/fr-triage/SKILL.md
tests/scenarios/epics.sh
tests/scenarios/fixtures/epics/triage.py
tests/unit/test_queue_requests.py
tests/unit/test_real_ghclient.py
tests/unit/test_real_ghrestclient.py
tests/unit/test_triage_batch_conflict.py
tests/unit/test_triage_batch_drive_cmd.py
tests/unit/test_triage_batch_list.py
tests/unit/test_triage_batch_model.py
tests/unit/test_triage_batch_verbs.py
tests/unit/test_triage_batch_waves.py
tests/unit/test_triage_eject_owed.py
tests/unit/test_triage_epics.py
tests/unit/test_triage_exports.py
tests/unit/test_triage_judgements_schema16.py
tests/unit/test_triage_model.py
tests/unit/test_triage_queue_schema17.py
tests/unit/test_triage_replacement_events.py
tests/unit/test_wave_queue_smoke.py
tests/unit/triage_fixtures.py
```

<!-- fr:journal kind=discovery scope=plan id=p1-epic-triage-evidence created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-epic-triage-evidence · discovery · Offline epic relationships and reopened-parent evidence for the acceptance rows (phase 1)

`epic-triage`: `tests/unit/test_triage_epics.py` covers schema 25 and 26, legacy and current judgements and queue history, author trust (including valid text admission without index authority), partial refresh in both directions, conflicting/unknown states and privacy. `test_ranked_groups_share_membership_and_open_batch_warnings` exercises native extras, unavailable vs known empty groups, placement and Next up, multiple open needs, closed needs, earlier waves, explicit after and cancelled batches in both board consumers. `tests/unit/test_real_ghclient.py::test_graphql_list_has_bounded_native_hints_and_preserves_issues_on_failure` and `tests/unit/test_real_ghrestclient.py::test_rest_list_projects_native_hints_without_detail_reads` exercise bulk adapter boundaries.

`triage-reopened-parent`: `tests/unit/test_triage_epics.py::test_reopened_parent_keeps_both_history_windows_and_active_pr` uses 200 and 1,000 as real limits; the parent stays unsettled with three open children in both windows, PR #1195 is retained in the larger window, and a concurrent open PR wins while a failed native read with a positive hint still prevents false settlement.

Installed candidate entrypoint for both rows: `tests/scenarios/epics.sh` now calls `tests/scenarios/fixtures/epics/triage.py` under the candidate interpreter. The scenario invokes the CLI's collect, text and JSON check, backlog and Batches commands against an offline forge. It asserts the two actual PR windows and the same parent stage, the native extra, unavailable and empty groups, and warnings before and after explicit coverage. The fixture itself passed using the workspace interpreter; the installed candidate run, acceptance amendments and browser inspection are parent-owned and are not claimed here.

<!-- fr:journal kind=discovery scope=plan id=p1-offline-epic-board created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-offline-epic-board · discovery · Host-visible HTML for the parent to inspect (phase 1)

Open the following host paths from the successful offline fixture run. In Issues, expand Ranked features to see Payment children with `payments#1193`, Unavailable group with `epic not collected`, and Known empty group with `0 open`. On Batches, expand the Dependent card to see the uncovered open prerequisite; its counterpart under `covered/batches.html` no longer warns. The larger history window still shows the reopened parent in backlog.

- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/issues.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/backlog.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/batches.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/covered/batches.html`

Reproduce from the workspace with `uv run fr isolation exec --branch feat/batch-epic-triage -- sh -c 'preview=$(mktemp -d .venv-container/epic-triage-preview.XXXXXX) && uv run python tests/scenarios/fixtures/epics/triage.py "$preview/render"'`. The fixture blocks Git transports and uses a separate directory and host identity.

<!-- fr:journal kind=discovery scope=plan id=p1-advisory-test-logs created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-advisory-test-logs · discovery · Focused developer checks only; CI remains suite evidence (phase 1)

The focused set passed: 994 tests, including the schema, forge, privacy, rendering and skill-mirror regressions. The final REST/native edge-case rerun passed: 150 tests. Both ran inside `uv run fr isolation exec --branch feat/batch-epic-triage --`.

Host-visible logs in `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/`: `phase-1-focused.log`, `phase-1-rest-final.log` and `phase-1-fast-final.log`. The final `uv run pytest --fr-scope origin/main --fr-scope-budget 120 --fr-scope-deadline 240 --fr-ended -n 2 -q --no-cov` run exited 0: 883 passed, 21 skipped at the advisory deadline. This is not `evidence.tests`; CI remains suite evidence.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

Preserved the existing engine writer and removed stale version pins from its callers; the historical queue hop remains bounded to stamps below 17.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Kept adapter hints separate from the exhaustive native port and put both refresh directions through one qualified reconciliation pass.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Applied the exception to derived issue stage only; retained the actual PR records and the existing diagnostic command's exit behavior.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

Shared native membership and batch-order advice across checks and board consumers, without changing scheduling or readiness.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Reused the installed epics scenario, the existing mirror generators and the repo's advisory tier; no separate harness or verification protocol was needed.
