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
