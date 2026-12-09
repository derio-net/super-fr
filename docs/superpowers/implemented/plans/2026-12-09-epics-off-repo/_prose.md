# Epics under the quiet and stealth placements

The plan for spec `2026-12-09-epics-off-repo`, sub-feature S2 of the epic
`metadata-off-product-branch` (issue #1950). Two phases, one per independently reviewable ask:

1. **The epic root and its verbs** (skeleton). One shared `epics/` root on the placement branch,
   a reader and a writer resolver, the one writer `fr.epic.root.commit_epic` (fetch, build on the
   tip, take a refused push back, rebuild fr-built writes at most three times), `create`,
   `journal add|resolve --scope epic`, `close` as a record, `edit`/`save` over a copy outside
   every checkout, the migration gate kept off the shared root, the #1957 archive defect, and
   the epic's own D37 replacing Q1.
2. **The move** that S3's cut-over runs: archived artifacts at live paths with a
   `closeout: true` record (one representation of done), a closed-out root frozen against
   validation and migration, epics in the epic root with `closed.yaml`, the README at the top of
   the placement branch, and the docs.

Phase 2 depends on phase 1's resolvers and `closed.yaml` reader. Both are `hard`: phase 1
changes a concurrency path every epic writer relies on; phase 2 changes the move every repo's
cut-over runs (journal decisions `tier-2026-12-09-epics-off-repo-p1` / `-p2`).

S3 (`feat/quiet-cutover`) spells the artifact root through `paths.ARTIFACT_ROOT`; this plan adds
no literal root anywhere and keys every remap on `paths.KIND_DIRS`, so the two branches meet in
`paths.py` only at its constants.
