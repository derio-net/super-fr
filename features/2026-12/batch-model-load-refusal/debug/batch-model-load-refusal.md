<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-load-refusal--batch-model-load-refusal

<!-- fr:journal kind=hypothesis scope=debug id=binding-boundary created=2026-12-20T15:10:22+00:00 -->
### binding-boundary · hypothesis · Model errors cross the batch launch boundary untranslated

Both verbs call _orchestrator inside a TriageError handler. load_models raises ModelsError instead, before resolve_launch runs. Exercise invalid YAML in each location with disposable CLI fixtures.

<!-- fr:journal kind=repro scope=debug id=invalid-yaml created=2026-12-20T15:12:09+00:00 -->
### invalid-yaml · repro · Dispatch and drive both lose the YAML diagnostic

uv run pytest --fr-ended -n 2 --no-cov -q tests/unit/test_triage_batch_dispatch.py tests/unit/test_triage_batch_drive_cmd.py -k "malformed_bindings_before_launch or user_orchestrator_binding or closeout_and_batch_dispatch_resolve_the_same_model": four red cases (repo and user, both verbs) returned 1 without a file diagnostic; three valid-binding controls passed.
