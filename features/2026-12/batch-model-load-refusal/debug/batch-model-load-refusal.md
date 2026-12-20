<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-load-refusal--batch-model-load-refusal

<!-- fr:journal kind=hypothesis scope=debug id=binding-boundary created=2026-12-20T15:10:22+00:00 -->
### binding-boundary · hypothesis · Model errors cross the batch launch boundary untranslated

Both verbs call _orchestrator inside a TriageError handler. load_models raises ModelsError instead, before resolve_launch runs. Exercise invalid YAML in each location with disposable CLI fixtures.

<!-- fr:journal kind=repro scope=debug id=invalid-yaml created=2026-12-20T15:12:09+00:00 -->
### invalid-yaml · repro · Dispatch and drive both lose the YAML diagnostic

uv run pytest --fr-ended -n 2 --no-cov -q tests/unit/test_triage_batch_dispatch.py tests/unit/test_triage_batch_drive_cmd.py -k "malformed_bindings_before_launch or user_orchestrator_binding or closeout_and_batch_dispatch_resolve_the_same_model": four red cases (repo and user, both verbs) returned 1 without a file diagnostic; three valid-binding controls passed.

<!-- fr:journal kind=root-cause scope=debug id=launch-error created=2026-12-20T15:12:27+00:00 -->
### launch-error · root-cause · Shared preflight does not translate ModelsError into a triage configuration refusal

Both reads in _orchestrator can raise ModelsError while evaluating the arguments to resolve_launch. The dispatch path used by both verbs handles TriageError, not ModelsError. Translate once to ConfigError there, retaining the file, parser problem and position before runner lookup.

<!-- fr:journal kind=finding scope=debug id=malformed-models created=2026-12-20T15:16:46+00:00 state=fixed -->
### malformed-models · finding [fixed] · Refuse malformed model bindings before batch launch

_orchestrator translates ModelsError from either read into ConfigError with the original diagnostic. The dispatch and drive CLI tests now exit 2 with the bad path, parser problem and location. Neither calls the runner, adds a taken marker nor records a dispatch. All three valid-binding controls passed.

<!-- fr:journal kind=review scope=debug id=binding-read-review created=2026-12-20T15:30:37+00:00 -->
### binding-read-review · review · Independent review of model load refusals in batch dispatch and drive

BindingReadReview raised four in-scope findings and confirmed all four addressed on 22ccbd4dca91cf9adc42768658316e31efbd8fe7. No additional findings. The independent operator-side check also identified non-UTF-8 and unreadable files: the loader now translates those read failures with the path and reason, while a missing file still supplies no bindings. 166 focused tests passed including 44 CLI error cases, valid-binding controls and the existing model and run callers.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-20T15:30:37+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · YAML scalar conversion and overflow errors could escape the loader

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-20T15:30:37+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The YAML reader's position was lost for a literal NUL

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-20T15:30:37+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Malformed explicit boolean, integer and timestamp tags bypassed refusal

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-20T15:30:37+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Reader coordinates ignored Unicode line breaks and byte order marks

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-20T15:30:37+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: YAML scalar conversion and overflow errors could escape the loader

Catch conversion failures at safe_load. Both commands now refuse invalid dates and out-of-range Unicode escapes in either layer.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-20T15:30:37+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The YAML reader's position was lost for a literal NUL

Preserve the reader's character offset as line and column. The CLI tests check line 2, column 3 for a literal NUL.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-20T15:30:37+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Malformed explicit boolean, integer and timestamp tags bypassed refusal

Translate the three demonstrated constructor exceptions only at safe_load. All three tagged-scalar cases are covered in each CLI and layer.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-20T15:30:37+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Reader coordinates ignored Unicode line breaks and byte order marks

Count NEL, line and paragraph separators and ignore BOMs as PyYAML does. Both commands report line 4, column 3 for the Unicode fixture.
