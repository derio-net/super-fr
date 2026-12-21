<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-inventory-readiness--quiet-inventory-readiness

<!-- fr:journal kind=repro scope=debug id=repro-2158 created=2026-12-21T20:18:53+00:00 -->
### repro-2158 · repro · Inventory holds a completed train's superseded release slot

Offline synthetic forge (tests/unit/fixtures/adopt_quiet/offline.py): quiet repo whose queue record has a 3-slot release train landing slot 3, then one-slot trains; slot 2 keeps its provisional release (one commit on its landed combination). Base script `--redacted example-one` prints `quiet without-app blocked queue`, summary blocked=1, exit 1. Cause: `inspect` holds every `fr-queue/` tip the default branch does not contain.
