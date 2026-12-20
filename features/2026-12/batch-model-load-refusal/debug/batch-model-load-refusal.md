<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-load-refusal--batch-model-load-refusal

<!-- fr:journal kind=hypothesis scope=debug id=binding-boundary created=2026-12-20T15:10:22+00:00 -->
### binding-boundary · hypothesis · Model errors cross the batch launch boundary untranslated

Both verbs call _orchestrator inside a TriageError handler. load_models raises ModelsError instead, before resolve_launch runs. Exercise invalid YAML in each location with disposable CLI fixtures.
