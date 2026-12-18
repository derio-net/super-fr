<!-- fr:journal-schema=6 -->
# Journal: 2026-12-gate-release-advice--gate-release-advice

<!-- fr:journal kind=repro scope=debug id=advice-repro created=2026-12-18T09:15:12+00:00 -->
### advice-repro · repro · Last gate passed but release advice could not identify train mode

Operator report: after a successful last gate in a quiet repo with queue.release: train on origin/fr-config, advice reported KeyError: triage is not repo configuration. Reproduce in a temporary checkout by calling target_release_mode with a matching origin and a fetched configuration branch, without passing another gate.

<!-- fr:journal kind=hypothesis scope=debug id=config-space created=2026-12-18T09:20:35+00:00 -->
### config-space · hypothesis · Check whether triage is a configuration-space file rather than an artifact kind

The existing fixture replaced located with a path, bypassing its kind lookup. Compare the wave driver read and exercise real fetched refs with a conflicting product file.

<!-- fr:journal kind=root-cause scope=debug id=wrong-reader created=2026-12-18T09:20:51+00:00 -->
### wrong-reader · root-cause · The last-gate reader passed a file key to the legacy kind resolver

located calls config_kind_path, which rejects triage before any YAML is read. The exception became ModeUnknown even when the configuration was valid. ConfigSpace.at_default resolves the triage key at the appropriate fetched ref, without a quiet worktree.

<!-- fr:journal kind=finding scope=debug id=release-advice created=2026-12-18T09:21:50+00:00 state=fixed -->
### release-advice · finding [fixed] · Read the release mode from the repo's configuration ref

Replaced the legacy kind lookup with ConfigSpace.at_default. A missing file on a known ref uses workflow advice; missing refs, invalid config and an unrelated checkout stay unknown. The previous path mock hid the failure. A fake-forge last pass now reads a real quiet config ref without a worktree and rejects workflow advice for train. Repo and stealth fixtures cover the other placements. The gate, reason-safety and config tripwire tests passed (87 tests).

<!-- fr:journal kind=review scope=debug id=advice-review created=2026-12-18T09:33:01+00:00 -->
### advice-review · review · FirstReviewRetry and AdviceRecheck verified the last-gate release advice findings

GateAdviceReview raised d-r1 and d-r2. FirstReviewRetry independently verified both findings and confirmed both fixes on 5f8740dbf4. AdviceRecheck raised d-r3. Independent review also identified error excerpts and unusable train declarations. The advice now reports only the exception class and checks train prerequisites with queue_refusal. Independent recheck cleared 5f8740dbf4.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-18T09:33:01+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Matching slugs on different forge hosts can select the wrong mode

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-18T09:33:01+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · CI HEAD can stand in for an unfetched remote default

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-18T09:33:01+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · An alternate remote can share the origin ref prefix

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-18T09:33:01+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Matching slugs on different forge hosts can select the wrong mode

Only the advice checks the resolved host as well as slug. A fake-forge last pass on a different host gets conditional advice, never the local train verdict.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-18T09:33:01+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: CI HEAD can stand in for an unfetched remote default

Under repo placement read the checked commit of a fetched origin ref. Regression tests cover committed CI HEAD and unfetched local main.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-18T09:33:01+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: An alternate remote can share the origin ref prefix

Require the selected remote to equal origin before checking the qualified ref. Tests cover a separate remote and an overlapping name in existing Git configuration.
