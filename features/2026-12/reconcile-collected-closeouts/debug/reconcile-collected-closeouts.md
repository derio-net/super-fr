<!-- fr:journal-schema=6 -->
# Journal: 2026-12-reconcile-collected-closeouts--reconcile-collected-closeouts

<!-- fr:journal kind=repro scope=debug id=80cab5d7f2a9 created=2026-12-19T17:28:52+00:00 -->
### 80cab5d7f2a9 · repro · Unfinished legacy markers hold R44 indefinitely

In a synthetic judgements schema 16 scope, give a collected start marker neither merged nor closed and link a started member closeout by archive branch. The current reader reports both under way without consulting forge outcomes, even after both PRs merge. No live scope inspected.

<!-- fr:journal kind=root-cause scope=debug id=42d4717a4f8b created=2026-12-19T17:31:05+00:00 -->
### 42d4717a4f8b · root-cause · Removal of collected close-out left a reader with no writer

The pass skips legacy collected close-outs. R44 still folds started batch events independently from unresolved start markers in both cached and durable judgements. The synthetic reader returned under way even for a recorded PR number. Planned batches are a brief, not archive evidence; only a verified exact archive outcome can end the hold. A live PR check alone cannot distinguish an abandoned no-PR start from a session about to push.
