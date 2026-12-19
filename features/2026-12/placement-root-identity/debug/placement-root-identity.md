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
