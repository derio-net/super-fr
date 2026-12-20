<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-architecture-freshness--batch-architecture-freshness

<!-- fr:journal kind=repro scope=debug id=replay created=2026-12-20T15:11:04+00:00 -->
### replay · repro · Published pipeline reports 36 of 57 pinned; fixed facts rebuild to 6 of 234

State 3129b9c2050c, facts.json SHA256 465175177ac0732fc36e7de34110f20c3a9daa18a41efa6831da9505c1dafaed. On a private copy run python -IS authored-src/pipeline.py; 30 pins drop and architecture/pipeline.html changes from 4d1e239c5a69 to 027d51ac7d8a.

<!-- fr:journal kind=hypothesis scope=debug id=compare created=2026-12-20T15:11:20+00:00 -->
### compare · hypothesis · The authored output was retained across facts changes

The reviewed builder filters pins to open issue numbers and lists dropped numbers. The state sync transports source and fragment as separate files; no freshness comparison against fixed facts was found.

<!-- fr:journal kind=root-cause scope=debug id=stale created=2026-12-20T15:11:38+00:00 -->
### stale · root-cause · No check ties the stored pipeline fragment to a reproducible build of its inputs

The existing generator correctly excludes 30 no-longer-open pins. Its output can remain stale unnoticed because it is consumed as authored HTML without comparing it to a rebuild.

<!-- fr:journal kind=finding scope=debug id=fixed-input created=2026-12-20T15:17:04+00:00 state=fixed -->
### fixed-input · finding [fixed] · Check the reviewed pipeline twice against a supplied snapshot

Regression first (54568cda45): the stale-byte test failed because the checker did not exist. scripts/check_architecture_freshness.py pins reviewed Python by SHA256, builds twice in fresh directories from the same input bytes, compares placed pins with facts and the stored fragment with the builds. CI runs synthetic offline cases only. Seven tests passed locally with --fr-ended -n 2, plus Ruff lint and format.
Private replay: the old fragment failed with 30 closed pins named. The separately refreshed selection places 37 of 234, 20 defects. Two checks (four clean builds) matched SHA256 fbcc121844cff24b962392030550e7133261d24503fc0e9f589f4dcf1036a2ab. No state publication or historical changes.

<!-- fr:journal kind=review scope=debug id=architecture-review created=2026-12-20T15:20:48+00:00 -->
### architecture-review · review · ArchReview found a stringified issue number could mask a closed pin

Independent review of the checker and controlled tests returned d-r1. Separate cross-check by t150 found the repository scope mismatch.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-20T15:20:48+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Reject non-integer issue numbers

A stringified closed issue can be reported as missing while freshness passes.

<!-- fr:journal kind=finding scope=debug id=project-scope created=2026-12-20T15:20:48+00:00 state=open review_scope=in -->
### project-scope · finding [open] (reviewer: in scope) · Require the repository the generator links to

A foreign snapshot with matching numbers and titles could pass despite hardcoded super-fr links.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-20T15:20:48+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Reject non-integer issue numbers

Require unique positive integer issue IDs, rejecting booleans, strings, floats and zero before building. Parameterized coverage passed.

<!-- fr:journal kind=finding scope=debug id=project-scope-resolved created=2026-12-20T15:20:48+00:00 state=fixed resolves=project-scope -->
### project-scope-resolved · finding [fixed] · resolves project-scope: Require the repository the generator links to

Check kind, scope, repos and every issue's repo. Foreign and mixed cases, original stale rejection and four repeatable candidate builds verified at f0df87954d; all 16 focused tests and Ruff passed.
