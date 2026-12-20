<!-- fr:journal-schema=6 -->
# Journal: 2026-12-merged-before-deliver--merged-before-deliver

<!-- fr:journal kind=repro scope=debug id=early-merge created=2026-12-20T08:24:03+00:00 -->
### early-merge · repro · A merged run cannot resolve its last step

Synthetic recipe: push a quiet debugging cursor with debug and review done and deliver running, merge its product branch, then run fr archive --branch feat/a and fr pickup --run <id>. The existing archive writes only a merge cache; pickup requires a done deliver. The merged cursor cannot be edited.
