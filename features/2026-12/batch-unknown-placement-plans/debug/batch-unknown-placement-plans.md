<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-unknown-placement-plans--batch-unknown-placement-plans

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:54:52+00:00 -->
### repro-1 · repro · An unnamed placement validates the product's plans

Fixture: a git repo with a header-less plan in each of docs/fr/plans, docs/fr/implemented/plans and docs/fr/archived-plans, plus refs/remotes/origin/fr-config or refs/remotes/origin/fr. With no fr, an fr that crashes, exits 2 without a refusal, or answers nothing, scripts/validate-plans.sh exits 1 naming all three plans. The bundled copy does the same. Valid stale plans would exit 0, a green check on the wrong files.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T12:55:13+00:00 -->
### cause-1 · root-cause · The repo literals are applied to any missing directory answer, whatever the placement

validate-plans.sh fills FR_PLANS_DIR, FR_ARCHIVED_PLANS_DIR and FR_LEGACY_ARCHIVED_PLANS_DIR with docs/fr literals whenever fr named none, because the := defaults do not look at FR_PLACEMENT_SEEN. #2064 exempted one combination only: quiet or stealth, and the live plans directory. So an unknown placement still reads all three, and a known quiet or stealth, for which fr prints no archive directory, still reads both archives. One cause: the literals belong to the repo placement (named repo, or unnamed with no configuration branch fetched).

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T12:59:07+00:00 state=fixed -->
### fix-1 · finding [fixed] · The docs/fr literals apply only under the repo placement

scripts/validate-plans.sh (c23ba888fd) fills the three plans directories with docs/fr literals only when the placement is repo, or unnamed with no configuration branch fetched. Under any other placement a directory fr did not name is not read. An unknown placement prints one line naming the ref and exits 0, as the old plan-config file does. The bundled copy is byte-identical. Tests in tests/unit/test_validate_plans_paths_read.py (5182daa304) ran first and failed 24 of 53; they cover both copies, both refs, a missing fr, a crash, an unclassified exit 2, an empty answer, quiet and stealth with and without a feature, repo, a refusal, and a named file.
