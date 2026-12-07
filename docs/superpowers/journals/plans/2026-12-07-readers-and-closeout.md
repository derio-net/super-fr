<!-- fr:journal-schema=5 -->
# Journal: 2026-12-07-readers-and-closeout

<!-- fr:journal kind=discovery scope=plan id=p1-scanner-list created=2026-12-07T20:22:18+00:00 phase=1 -->
### p1-scanner-list · discovery · the R2 scanner's list when phase 1 added it, against the spec's audit table (phase 1)

PENDING_READERS as the extended scanner gives it over packages/*/src (13 modules):
fr/archive.py, fr/closeout.py, fr/commands/acceptance_cmd.py, fr/commands/push_cmd.py,
fr/debt/engine.py, fr/gatebackfill/candidates.py, fr/gatebackfill/trackers.py,
fr/isolation/local.py, fr/isolation/preserve.py, fr/triage/cursor.py,
fr/triage/ledger.py, fr/triage/plan_overlap.py, fr/usage/compare.py.

What the scanner flags: a `/` join of a placement-bound constant (or a loop variable over
one, or over a literal tuple of them) to a root the resolver did not give; and an artifact
path built from such a constant (the name, `str()`/`Path()`/`.as_posix()` of it, a `/` or
`+` chain, an f-string, or a local assigned one, judged per function scope) passed to a
git read (`show`, `list_dir`, `snapshot_paths`, `exists_at`, `first_add`, `_last_commit`,
`read_file_at_ref`, any `git*` call) or placed in a `["git", ...]` argv.

Audit-table modules the scanner does NOT flag, because they build no path for git by these
forms (they compare diff paths with a constant, or pass a path through a helper or a
return value the AST cannot follow): triage/drift.py, triage/collect.py,
triage/batch_drive.py, triage/wave_driver_items.py, gatebackfill/delivery.py,
ops/gate.py, acceptance/fold.py (its FRAGMENTS_REL is derived two hops from KIND_DIRS).
Their phases still convert them; they are simply not tracked by the list.

Flagged but not in the audit table: commands/acceptance_cmd.py (the retired matrix read at
a ref), commands/push_cmd.py (debug journals added on the branch), isolation/preserve.py
(a run cursor at the default ref). placement/quiet.py `read_run_plan_slugs` was flagged by
the loop rule and converted in place to `paths.below(feature_root, kind)` (its root is a
feature root by construction), so it is not listed.

<!-- fr:journal kind=owed scope=plan id=pending-readers-unplanned created=2026-12-07T20:22:18+00:00 phase=1 -->
### pending-readers-unplanned · owed · five PENDING_READERS entries no phase of this plan converts (phase 1)

what: convert fr/archive.py, fr/isolation/local.py, fr/isolation/preserve.py, fr/commands/acceptance_cmd.py and fr/commands/push_cmd.py to read artifacts through fr.artifacts.view or the resolver, and remove them from PENDING_READERS in tests/unit/test_tripwire_artifact_paths.py
why: R2 holds every reader to the view; these five still build an artifact path for git by hand, and isolation/local.py is a held module (1734 of 1735 lines) no phase here may grow
how: a later plan converts each module, and the tripwire's only-shrinks test fails until its entry is removed
owed_key: plan:2026-12-07-readers-and-closeout#p1

<!-- fr:journal kind=discovery scope=plan id=p1-files-at-still-empty created=2026-12-07T20:22:18+00:00 phase=1 -->
### p1-files-at-still-empty · discovery · placement.merged.files_at still answers {} when its ref cannot be read (phase 1)

T2.S3 moved files_at onto the view's _ls/_cat and had to keep every test unedited, so it
catches the view's refusal (ViewUnreachable is a SettingsError) and returns {} as before.
That is the R3 pattern the view refuses; its one reader is acceptance/fold.py, which phase 4
rewrites (`_merged_outside`, `_outside_fold`). ops.placement.ArtifactCheckout keeps raising
GitError from list_files and materialise (the view's refusal is re-raised as GitError).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-07T20:22:18+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the skeleton task is one function and one dataclass; task 2 replaced its show_at_commit read with the shared _ls/_cat helpers, which is the clean-up

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-07T20:22:18+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the refusal is one exception class, one context manager and one message builder over the reads task 2 already shared; nothing duplicated was left

<!-- fr:journal kind=owed scope=plan id=pending-readers-unplanned-fold created=2026-12-07T20:33:02+00:00 phase=1 -->
### pending-readers-unplanned-fold · owed · acceptance/fold.py joins PENDING_READERS and no phase of this plan converts its tip listing (phase 1)

what: convert fr/acceptance/fold.py's own-tip fragment reads (`_tip_fragments` ls-tree of FRAGMENTS_REL, the cat-file read beside it) to fr.artifacts.view, and remove it from PENDING_READERS in tests/unit/test_tripwire_artifact_paths.py
why: review p1-r3 made the R2 scanner follow FRAGMENTS_REL = FRAGMENTS_DIR.as_posix() and git argvs that start with a subcommand, which flags fold.py; phase 4 adds the ledger read to the fold but does not move this listing, so it joins the five modules pending-readers-unplanned names
how: a later plan converts the listing, and the tripwire's only-shrinks test fails until the entry is removed
owed_key: plan:2026-12-07-readers-and-closeout#p1
