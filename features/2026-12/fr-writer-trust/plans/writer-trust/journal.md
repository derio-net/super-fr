<!-- fr:journal-schema=5 -->
# Journal: 2026-12-fr-writer-trust--writer-trust

<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-12-17T09:37:39+00:00 phase=1 -->
### d1 · discovery · bypass_actors absent vs empty is the key distinction for the audit (phase 1)

GitHub may omit `bypass_actors` from a ruleset detail response when the caller
lacks permission to read bypass actors.  Absent is not the same as empty: an
absent field is indeterminate (exit 2), while an explicit empty list proves no
bypass exists.  The audit enforces `"bypass_actors" not in detail` → indeterminate
so a hidden bypass cannot be silently accepted as the floor.

<!-- fr:journal kind=discovery scope=plan id=d2 created=2026-12-17T09:37:39+00:00 phase=1 -->
### d2 · discovery · The two-clone proof needs the real quiet push path under both server restrictions (phase 1)

Exercise atomic_push in metadata-only and product-plus-metadata mode after
a second clone advances the origin. A rejected deletion or divergent push
paired with a valid code update must leave both refs unchanged.
