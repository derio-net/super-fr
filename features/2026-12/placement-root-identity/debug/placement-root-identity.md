<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-root-identity--placement-root-identity

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-19T17:28:56+00:00 -->
### repro · repro · Attached placement reads can raise ValueError (#2122)

Reported: create linked worktrees below a parent whose spelling differs in case from its registered path on a case-insensitive volume. In an attached workspace, run `fr validate artifacts` with merged features on the quiet branch. `_rel` raises instead of reading their history. Detached reads use a snapshot.

<!-- fr:journal kind=hypothesis scope=debug id=identity created=2026-12-19T17:30:22+00:00 -->
### identity · hypothesis · Compare the resolved checkout ancestor by directory identity

Git reports the physical worktree via --show-toplevel. A case-only alias of HOME can leave a different parent spelling in the resolved feature path. Both _rel and the sibling reuse check in pushed_refs compare components lexically. Exercise the two paths on a linked product and placement worktree and check git reads stay batched.

<!-- fr:journal kind=root-cause scope=debug id=cause created=2026-12-19T17:31:35+00:00 -->
### cause · root-cause · Resolved paths can still spell the same parent differently

The attached reader gets its placement root from HOME and its Git toplevel from rev-parse. Path.resolve follows links but on case-insensitive macOS it can retain the supplied case. Path.relative_to compares components, not directory identities, so a valid ancestor fails the test. The sibling cache uses the same lexical assumption. A detached reader instead uses SnapshotSource.rel.

<!-- fr:journal kind=discovery scope=debug id=native created=2026-12-19T17:34:43+00:00 -->
### native · discovery · Native linked fixture reaches the same mismatch while reading a legacy switch

The case-insensitive fixture uses two HOME spellings, a linked product branch and the linked fr worktree with merged features. Strict validation raised ValueError in config.migrate._config_settings_for_legacy before frozen history: a case-only mismatch misclassified the root settings file as a nested target. The attached old-layout reader reached the merged row through conversion; full status then separately requires a writable current layout, so exercise its read-only summary.

<!-- fr:journal kind=finding scope=debug id=verified-root created=2026-12-19T17:40:14+00:00 state=fixed -->
### verified-root · finding [fixed] · Verify the placement directory before taking a Git-relative path

Resolve links first and compare the ancestor at the checkout depth by directory identity when its spelling differs. Keep the Git suffix intact, reuse a sibling discovery only under that checkout, and report unverified paths as placement read failures. This also covers the attached old-layout reader and the legacy settings stamp. Snapshot-relative paths still come from their source.

The native case-insensitive linked fixture now passes strict validation and reports the merged row with and without a legacy settings copy. The old-layout brief, unrelated checkout refusal, mixed file reads and escaping link pass too. The distinct case-sensitive sibling test is conditional on the volume. Detached validation and acceptance checks and the bounded Git-process tests for quiet and stealth passed.

<!-- fr:journal kind=discovery scope=debug id=independent created=2026-12-19T17:43:46+00:00 -->
### independent · discovery · Independent review found a loop and a snapshot alias boundary

A non-strict resolve can leave a symlink loop unresolved and return it as a Git path. An alternate spelling of a materialized snapshot can miss the source mapping even when both roots name the same directory. Fail on link errors while still allowing missing historical paths, and look up a snapshot by directory identity when its literal root does not match.

<!-- fr:journal kind=review scope=debug id=native-review created=2026-12-19T17:47:07+00:00 -->
### native-review · review · PlacementIdentityReview returned no findings on 7884a7cc

Separate read-only review of the diff from 7533b1d8 checked checkout identity, snapshot handling, containment and sibling batching. The reviewer returned a fenced `none`. The subsequent independent review boundaries are recorded separately.

<!-- fr:journal kind=finding scope=debug id=snapshot-and-loop created=2026-12-19T17:47:07+00:00 state=fixed -->
### snapshot-and-loop · finding [fixed] · Reject a link loop and retain the source of a case-aliased snapshot

Independent review found that a loop with a missing suffix could survive non-strict resolution and that an alternate spelling of a snapshot missed its registered source. 90abc6d5 uses ALLOW_MISSING on Python 3.14 and verifies snapshot aliases by directory identity at registered depths. The regression reads an actual materialized snapshot with a Git prefix. Focused checks: 11 passed, one case-sensitive-only test skipped on the case-insensitive volume. Ruff, targeted mypy and docs check passed.
