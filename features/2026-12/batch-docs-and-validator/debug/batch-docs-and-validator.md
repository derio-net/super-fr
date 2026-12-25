<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-docs-and-validator--batch-docs-and-validator

<!-- fr:journal kind=repro scope=debug id=repro-validator created=2026-12-25T14:07:08+00:00 -->
### repro-validator · repro · validate-plans.sh judges by inputs that are not fr's answer

No fr on PATH, scratch repo. (1) super-fr#2163: a .fr-isolation marker with placement stealth and no origin refs: the product plan is validated, exit 1. (2) super-fr#2164: a valid plan passes (exit 0), then fails as malformed (exit 1) once FR_PLAN_CONFIG_FILE names another repo's config.
