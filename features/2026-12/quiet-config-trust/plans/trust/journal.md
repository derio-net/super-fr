<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-config-trust--trust

<!-- fr:journal kind=decision scope=plan id=owner-snapshot-boundary created=2026-12-20T17:40:11+00:00 phase=1 -->
### owner-snapshot-boundary · decision · Keep owner authorization separate from enforcement (phase 1)

A grant carries the verified commit, never an Enforced answer. Executable reads use that commit without git replacements. The personal grant cannot authorize a dispatch pin, label write or state repository.

<!-- fr:journal kind=discovery scope=plan id=quiet-triage-pass-order created=2026-12-20T17:40:11+00:00 phase=1 -->
### quiet-triage-pass-order · discovery · Queue and post-merge check collected values in different orders (phase 1)

The queue guard can precede the default-ref comparison while post-merge follows it. Both select the actual collected config through Facts.config_for. Bind its values only for the current pass and compare them again at the action guard.

<!-- fr:journal kind=discovery scope=plan id=owner-grant-disposable-proof created=2026-12-20T17:40:11+00:00 phase=1 -->
### owner-grant-disposable-proof · discovery · The bounded tier exposed a missing placement classification (phase 1)

The coordinated one-worker advisory tier passed 3063, skipped three and failed the command inventory. Marked settings trust as a placement reader since only the private host grant changes. The failing test, owner tests and installed config-homes and quiet-config-trust scenarios then passed together (54); docs check passed for 37 pages. Both acceptance rows are wired to CI and the minor fragment was published through fr.

<!-- fr:journal kind=discovery scope=plan id=owner-grant-installed-candidate created=2026-12-20T17:40:11+00:00 phase=1 -->
### owner-grant-installed-candidate · discovery · The installed candidate and guarded readers exercised only disposable inputs (phase 1)

The six plan-named unit files passed 204 cases. The installed quiet-config-trust scenario and scenario-registration check both passed. The scenario starts with an empty environment, a private HOME, a fake gh and SSH redirected to a local bare repository. Ruff and mypy passed on the touched sources. These are advisory checks, not suite evidence.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-20T17:40:11+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

The CLI delegates eligibility and private storage to separate modules; no further split needed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-20T17:40:11+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Guarded consumers share one owner snapshot decision and the strategy selector returns the bytes it chose.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-20T17:40:11+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Pass-local binding is confined to the guarded configuration boundary, without changing the driver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-20T17:40:11+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The installed scenario reuses the candidate harness and the operator pages point to one procedure.

<!-- fr:journal kind=review scope=plan id=quiet-trust-phase-review created=2026-12-20T17:49:02+00:00 phase=1 -->
### quiet-trust-phase-review · review · Independent review of owner authorization and its consumers (phase 1)

TrustPhaseReview raised p1-r1 through p1-r5. All five addressed in ae973c00cd. Devcontainer checks passed (246 focused cases including the installed scenario, ruff, mypy and 37 docs pages). Canonicalized fixture HOME for macOS temporary roots without weakening production checks.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-20T17:49:02+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Current-pass reload loses provenance (phase 1)

The actual driver reloads the collected facts before using the guarded settings.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-20T17:49:02+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · Standalone dispatch can retain formerly trusted authors (phase 1)

Private attributes do not survive a facts round trip but trusted author values did.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-20T17:49:02+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Exported install needs its own authority check (phase 1)

A shipped strategy keeps the same identity after the grant is lost.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-20T17:49:02+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Reject contradictory classic protection (phase 1)

Required checks can contradict an unprotected flag.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-20T17:49:02+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Include snapshot-only manifests in inventories (phase 1)

Name resolution honored the grant but inventory only listed local files.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-20T17:49:02+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Current-pass reload loses provenance (phase 1)

The live collector restores its own config only on matching pass and unguarded values. A round-trip test covers both action orders.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-20T17:49:02+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: Standalone dispatch can retain formerly trusted authors (phase 1)

Omit all owner-guarded keys at the facts writer. Reload after revocation has no commands or additional trusted logins.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-20T17:49:02+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Exported install needs its own authority check (phase 1)

Bind private exports to the grant and recheck at the execution boundary. A test revokes between export and execution with a shipped strategy.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-20T17:49:02+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Reject contradictory classic protection (phase 1)

Both branch checks reject active or malformed classic check summaries even with a false protection flag.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-20T17:49:02+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Include snapshot-only manifests in inventories (phase 1)

Both inventories enumerate the authorized tree over shipped sources; tests omit and rename local copies.

<!-- fr:journal kind=review scope=plan id=trust-lenses created=2026-12-20T18:04:47+00:00 -->
### trust-lenses · review · Whole-feature review against the owner authorization contract

Independent docs, error handling, security contract and tests reviews found 21 in-scope items, including overlapping observations on stale grants, retained walk identity and serialization. Addressed in eed0d95b00. Devcontainer checks on disposable fixtures: 607 focused passed, then 203 passed after wrapping one diagnostic, including the installed candidate and transition scenario. Ruff, mypy and docs current. CI is the suite witness.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · Preserve retired release refusal for saved facts

Standalone readers lose the negative release signal.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · Distinguish fallback from unreadable policy

The shape and strategy pages promised unconditional fallback.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · Clarify app-independent authority

No app does not imply a required second reviewer on an eligible unprotected branch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · Document saved overlap exclusions

Exclusions from a grant are not saved.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · Remove retired export from usable settings

A grant cannot restore the retired setting.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · Retain the walk obligation on unreadable installer authority

A failed proof was treated as a missing install contract.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · Bind the shipped strategy too

Logging a new override while executing the old shipped strategy misstates the walk.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Preserve the quota signal

Redaction hid the rate limit category from triage.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · Refuse unreadable switch at the authorized commit

A settings 404 was confused with absent optional triage configuration.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · Preserve service defaults without profiles

An empty mapping wrongly selects legacy CI detection.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · Inspect enforcement despite a malformed local grant

Local storage errors concealed observed policy.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · Do not save owner-derived claims

Saved claims cannot establish which authors signed them.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · Withhold PR titles on the saved view

Titles admitted by a local author list could outlive that list.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · Recheck authority before queue actions

A pass may lose authorization after planning.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · Keep selected and executed strategy identity equal

A grant can appear between selection and the walk.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · Limit derived author decisions to the collecting pass

Guarded claims and titles must not travel with shared facts.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · Refuse aliased export names

Two tree entries can map to one local destination.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · Exercise external revocation on reload

In-process revoke clears the cache and masks external revocation.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Exercise a successful fetch of a different tip

Fetch failure alone does not prove tip equality.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · Run an owner-authorized installer

Inspecting bytes alone does not prove an executable export.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-20T18:04:47+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · Test simultaneous malformed storage and enforcement

Test the independent policy result and diagnostic together.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: Preserve retired release refusal for saved facts

Saved facts retain only the retired workflow refusal from the queue. Tested a standalone reload.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: Distinguish fallback from unreadable policy

Both reference pages now name the stop on a failed policy read or fetch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: Clarify app-independent authority

Merge protection now explains which authority can apply without the app.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: Document saved overlap exclusions

Both triage and wave driver pages describe additional overlaps on saved facts.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: Remove retired export from usable settings

Wave driver page now explicitly says export remains retired.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: Retain the walk obligation on unreadable installer authority

Propagate protection errors before the settings fallback. Tested an unreadable installer tree entry.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: Bind the shipped strategy too

Quiet strategy identity covers shipped and repo selections and refuses a switch before execution.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Preserve the quota signal

Keep only a sanitized recognizable rate limit signal. Tested quota classification without raw diagnostics.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: Refuse unreadable switch at the authorized commit

Separate the exact settings read and refuse a missing switch with repo and SHA. Tested its 404.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: Preserve service defaults without profiles

Preserve absent profiles separately from empty profiles in service discovery. Tested default CI provenance.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: Inspect enforcement despite a malformed local grant

Inspect the independent live policy and retain the invalid record warning. Grant creation still refuses.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: Do not save owner-derived claims

Strip claims and settlements whose provenance cannot be replayed and invalidate stored admissions. Tested open and closed claims.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: Withhold PR titles on the saved view

Run existing title withholding on the restricted view including linked and batch PRs. Tested live versus saved text.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: Recheck authority before queue actions

Revalidate the original collected binding and fetched bytes at queue actions and resumption and before landing. Tested policy change and external revoke with no recorded action.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: Keep selected and executed strategy identity equal

Retain the source and hash of a shipped quiet selection and test an intervening override.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: Limit derived author decisions to the collecting pass

Save a restricted projection. Restore only the collecting pass after matching the projection and rechecking the live grant.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: Refuse aliased export names

Create blobs exclusively and refuse the export on collision. Tested an occupied destination.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: Exercise external revocation on reload

Removing the grant without clearing process caches now refuses reload and stops a planned queue action.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Exercise a successful fetch of a different tip

Moved the disposable bare origin while keeping the API tip stable and tested refusal at grant and use.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: Run an owner-authorized installer

Ran an actual disposable installer with distinct authorized and dirty sentinels. Only the authorized one was created.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-20T18:04:47+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: Test simultaneous malformed storage and enforcement

Tested malformed storage with enforced rules and checked enforcement plus the observed SHA and local diagnostic.
