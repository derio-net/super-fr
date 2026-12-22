<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-unknown-placement-plans--batch-unknown-placement-plans

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:54:52+00:00 -->
### repro-1 · repro · An unnamed placement validates the product's plans

Fixture: a git repo with a header-less plan in each of docs/fr/plans, docs/fr/implemented/plans and docs/fr/archived-plans, plus refs/remotes/origin/fr-config or refs/remotes/origin/fr. With no fr, an fr that crashes, exits 2 without a refusal, or answers nothing, scripts/validate-plans.sh exits 1 naming all three plans. The bundled copy does the same. Valid stale plans would exit 0, a green check on the wrong files.
