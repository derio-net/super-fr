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
