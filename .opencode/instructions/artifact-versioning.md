# Artifact versioning — a shape change ships its own migration

## Rule

`fr` and the skills generate kinds of artifact — plans, journals, runs, step
records, usage files, acceptance fragments, specs, epics and more (the registry lists them;
the acceptance `matrix` kind is RETIRED, see below) — and every one of them declares
the version it was written for (`fr.artifacts.registry`, spec
`2026-08-30-artifact-migration-framework-design.md` §3.A). A node's installed
`fr` changes whenever the plugin updates, mid-flight; the files on disk do not
change with it.

**Any PR that changes an artifact's shape ships three things in the SAME PR:**

1. a **stamp bump** — `current_version` for that kind, in
   `packages/fr/src/fr/artifacts/registry.py`, and nowhere else;
2. a **registered migration** that moves an artifact from the old version to
   the new one — `SchemaMigration` when the shape moves, `Repair` when only a
   constraint does — registered into `MIGRATIONS` via a module imported by
   `fr/artifacts/__init__.py`. *A migration nobody imports never runs*;
3. a **structure validator** for that kind, reached as `ArtifactKind.validate`
   (`fr.artifacts.structure`) and exercised by `fr validate artifacts`, which
   CI runs over this repo's own artifacts.

"Shape" means what a reader must handle: a new required field, a renamed or
removed one, a changed carrier, a new nesting. Adding an **optional, defaulted**
field is not a shape change *when no released `fr` can read the file at all* —
a genuinely narrow exemption that expires the moment the kind ships. Check the
claim before relying on it. If a released `fr` could read the file, it IS a
shape change: the models are `extra="forbid"`, so an old reader does not ignore
your new key, it raises.

The `run` kind proved this on itself in the 2026-09-18 harness-parity PR.
Adding an optional, defaulted `StepRecord.answered_by` was treated as a shape
change, and the live evidence arrived immediately: an `fr` 4.4.0 on `PATH` reads
a cursor written by the new one and fails with `schema_version — Extra inputs
are not permitted`. Optional and defaulted buys you nothing against a
closed-world model held by an older reader.

Related obligation, from the same closed-world models: the first PR that moves
any kind's `current_version` past 1 must, in that PR, add an optional defaulted
`schema_version: int = 1` to that kind's model — `RunState`, `Matrix` and
`PlanMeta` all reject an unknown key, so the stamp the migration writes would
make the file unparseable by the `fr` that wrote it. (`PlanMeta` is the
exception that proves it: a plan's stamp *is* its existing `schema_version`.)

## Removing or moving a field freezes the old shape — migrations never read with the live model

**The first migration that removes or moves a field freezes the prior shape as a
legacy model, and no migration may validate an old file against the live one.**

Every `run` migration up to 3 → 4 "parsed first, refused rather than certified" —
correctly — but did it with the LIVE `parse_run_state`. That was sound only by
accident: every change so far had been additive, so the live model happened to
be a superset of every older shape. The 4 → 5 rewrite (2026-09-20, one record per
unit) REMOVES `items`, `dispatch` and `accounting` from an `extra="forbid"` model.
Validated against the live model, a v2 cursor carrying `items` stops parsing, and
the chain `2 → 3 → 4 → 5` refuses every older cursor **at its first hop** —
stranding exactly the files the framework exists to carry. Nothing would have
gone red: a refusal is a per-artifact failure, reported politely, forever.

So, when a change removes or moves a field:

1. **Freeze the prior shape** as its own closed-world model beside the live one
   (`fr.run.legacy.RunStateV4`, a superset of versions 1–4), with its
   vocabularies INLINED rather than imported — a frozen reader that follows a
   live vocabulary stops being a reader of the old version the day the
   vocabulary moves. Pin its source (`legacy.FROZEN_CLASS_SHA256`,
   `tests/unit/test_run_legacy.py`): a cursor on someone's unmerged branch is
   already written, and editing the reader changes what fr believes those bytes
   mean. A later removal freezes a `…V5` beside it; it does not edit `…V4`.
2. **Point EVERY hop at it**, not only the new one
   (`fr.artifacts.run_cursor.cursor_guard`). The old hops are the ones that
   break, and they break silently.
   `tests/unit/test_migration_run_unit_record.py::test_no_run_migration_names_the_live_parser`
   is the tripwire.
3. **Build the rewrite in memory and write once**, through
   `fr.artifacts.atomic.write_text_atomic`. A body rewrite can half-write in a
   way a stamp cannot: every refusal must fire before a byte moves, and a cursor
   the rewrite cannot convert is left **byte-identical** and reported as that one
   artifact's failure while the rest migrate.
4. **Survive your own crash window.** `fn` writes the body and the runner writes
   the stamp afterwards; a crash in between leaves a new body under an old stamp,
   which the frozen reader (closed-world, by design) refuses. The rewriting `fn`
   must recognise a body that is already WHOLLY in the new shape and let the
   runner finish — the one legitimate use of the live model in a migration,
   because "is this already v5?" is a question only the v5 model can answer.
5. **Assert every hop of the chain**, not just its endpoint
   (`test_the_run_kind_is_reachable_all_the_way_from_version_one_to_eleven`; for the record
   kind `test_record_lens.py::test_the_record_chain_from_one_reaches_twelve_hop_by_hop`, for the
   journal kind `test_migration_gate_names.py::test_the_journal_chain_from_one_reaches_eight_hop_by_hop`).
   It is this repo's only guard against two branches allocating
   the same version number, which has now happened twice.

## Retiring a kind — its last hop deletes it

**A kind that is replaced by another is retired by its own last migration, never by
deleting its registry entry.** The `matrix` kind (`docs/acceptance/matrix.yaml`) was
split into per-feature `acceptance-fragment` files (spec
`2026-11-04-repo-feature-settings-design.md` R19). Its 5 → 6 hop,
`fr.artifacts.matrix_fragments`, is a `SchemaMigration(..., retires=True)`: it reads the
old body with the frozen `fr.acceptance.legacy.MatrixV5`, builds every fragment in memory
and validates them with an in-memory fold, writes them, and deletes the matrix and its
committed reports. The runner writes no stamp for a retiring step, fails the artifact if
the path still exists, and stages the deletion (`PlannedAction.removed`). Only a kind's
LAST hop may retire (`MigrationRegistry.register` refuses anything else), and the kind
carries `retired=True`: a file still at its locator is stale, and `fr validate
artifacts` says "retired kind: run fr migrate artifacts --yes". The kind stays in the
registry so a repo that has not migrated yet still migrates.

## What the CLI-entry gate will and will not do

It fires before every command, migrates when it can, and **refuses in four
situations rather than write** (`fr.artifacts.trigger`). All four print the same
six lines: what is stale, why fr will not act *here*, then `fr migrate
artifacts` (preview), `fr migrate artifacts --yes` (apply) and
`FR_SKIP_MIGRATION=1` (bypass).

1. **A context that may not write** — the opt-out (`FR_NON_INTERACTIVE`) and the
   refuse row: no TTY, no CI marker, and not a valid fr-isolation workspace (a
   bridge/daemon checkout, an agent in a base clone). Its refusal adds a
   `carry it:  fr isolation up --branch <branch>` line. CI and a valid workspace
   are NOT in this list: they migrate. See "Which contexts migrate" below.
2. **HEAD is the repository's default branch.** No automatic migration and no
   automatic commit on `main` (or whatever `origin/HEAD` says the default is).
   An `fr` command typed in the base clone used to leave a real commit on a
   protected branch that the operator then had to notice and undo. Work happens
   on a branch; `fr migrate artifacts --yes` still works anywhere, because you
   typed it.
3. **An artifact you have uncommitted changes in.** `git add -- <path>` stages
   the *whole* file, so migrating a `_meta.yaml` you are mid-edit in would
   commit your half-typed line under `chore(fr): migrate ...`. fr holds that one
   file back, reports it, and migrates the rest. Commit or stash your edit, or
   run the migration yourself. (The alternative — migrate it but leave it out
   of the commit — was rejected: it rewrites a file you have open and leaves no
   sign it did.) **The root rename is the one exception, and it holds everything**
   (spec `2026-12-09-quiet-cutover` R48, `fr.artifacts.root_rename`): it is a step
   of the whole tree, run before the per-kind chains, that moves every file below
   `docs/superpowers/` (the old root) to `docs/fr/` without changing a byte. One file with
   uncommitted changes below the old root, or a destination that already holds
   different bytes, refuses the whole rename: the file is named, nothing moves,
   and no chain runs. A half-renamed tree would split one feature's artifacts
   across two roots.
4. **An artifact it cannot inspect** — an unreadable stamp, a repair predicate
   that raises, a `_meta.yaml` that is empty or truncated. Unknown state is not
   "current"; the gate refuses and names the file.

**Exempt commands** are `migrate` plus the read-only commands in
`fr.artifacts.trigger.READ_ONLY_COMMANDS` — `status`, `skills`, `isolation`, `init`,
`validate`, `harness`, `triage`, `usage`, `services`, `cloud`, `debt`, `gate`, `release`, `settings`, `docs`, `lenses` and `hosts` at the time of writing, but the tuple is the source of
truth — and `run ready`, the one verb in `READ_ONLY_VERBS`: every other verb of `run` stays
gated — along with `--help`, `--version` and `FR_SKIP_MIGRATION=1`. The criterion for
membership is the tuple's own docstring: the command never mutates a registered artifact.
`harness` meets it by only reading hook registrations; `triage` by never reading or
writing an artifact at all (its state lives under `~/.cache/fr/triage/`); `usage` by only
reading a run cursor and harness transcripts and writing under `~/.cache/fr/usage/`. `services`
only reads the profile declarations (`.fr/profiles.yaml`) and the repo's CI files, and must work on an
unmigrated repo. `cloud` writes nothing (`doctor` reads, `setup-script` prints) and must
diagnose an environment not yet fit for fr. `debt` writes nothing (`issue` writes only to the
forge, with `--yes`; `archive-pr` only through a nested `fr archive`, which the gate checks on its
own). `gate` writes only to the forge, with `--yes` (a merged PR's labels are the gate ledger). `release`
writes nothing (`status` reads tags and the forge; the train checker can supply offline facts).
`settings` mutates no registered artifact (`show`/`check` read `.fr/settings.yaml` from the default
ref; `init` writes that file, which is no artifact kind, and under quiet creates and pushes the
`fr-config` and `fr` branches).
`docs` writes nothing (it reads `.fr/docs.yaml`, page files and read-only git, none a registered artifact) and runs in CI on a tree the gate would refuse.
`lenses` writes no registered artifact (it reads `.fr/lenses.yaml` and the shipped lens manifests; `reset` writes `.fr/lenses.yaml` alone, which is configuration) and must work on a repo with stale artifacts.
`hosts` writes no repo file and must work on a repo with stale artifacts. `check` reads the stations, the profile declarations and the host's `hosts.yaml`, and writes only the model probe cache; `capacity` and `release` read `hosts.yaml` and write only the host's capacity ledger under `~/.cache/fr/host/`.
`run ready` moves remote-tracking refs and writes nothing else; from a checkout whose artifacts sit
only below the old root it refuses, as `status` does.
Two of those
matter beyond tidiness: `fr status` is
registered as never mutating and must not mutate by proxy, and `fr validate
artifacts` is the diagnostic for exactly the state the gate repairs — if the
gate ran first, a human could never see it report a stale artifact. The list is
pinned literally by
`tests/unit/test_migration_trigger.py::test_the_exemption_list_is_exactly_these_things`:
adding an exemption means arguing for it in a diff to that line, because the
failure mode of an over-broad list is silence.

## Two operational facts, learned by running the thing

### 1. Which contexts migrate

**Decision, 2026-10-31** ([derio-net/super-fr#1242](https://github.com/derio-net/super-fr/issues/1242),
spec `2026-11-01-auto-migrate-own-commit-design.md`): the gate used to migrate
only at an operator's terminal and refuse everywhere else. Almost all real fr
work is non-interactive — an agent's Bash tool, a pod, `fr isolation exec`, CI —
so in practice it never migrated: it refused in the middle of unrelated work, and
a consumer's `main` went red on every fr release with nothing in the repo
changed. It now classifies the context once (`fr.artifacts.trigger.classify`),
in this precedence:

| Context | Test | Migrates | Commits |
|---|---|---|---|
| ci | any truthy `CI_ENV_VARS` marker | working tree, in place (veto kept) | **never** |
| opt-out | `FR_NON_INTERACTIVE` truthy | no | no |
| interactive | TTY on stdin and stdout | yes | yes (git-state guards apply) |
| workspace | valid fr-isolation workspace (`fr.isolation.marker.valid_workspace`) | yes | yes (git-state guards apply) |
| refuse | anything else | no | no |

A **valid workspace** passes the edit gate's own checks: the marker parses, its
`toplevel` is this checkout, `mode: worktree` (or none) is a real linked
worktree, `mode: external` has container evidence, and HEAD has not drifted to a
branch other than the marker's. Its branch survives and reaches a PR, which is
why a commit there is safe.

The **refuse** row covers a bridge or daemon checkout that is `reset --hard` on every
tick (#286): a commit there is discarded *and* misleading. Its refusal
names `fr isolation up --branch <branch>`, then `fr migrate artifacts --yes` there
(a read-only command there migrates nothing; any other fr command there migrates and
commits it); `fr migrate artifacts --yes` (exempt, no TTY needed) still works
anywhere you type it.

Two invariants still hold in every context:

1. **No automatic commit on the default branch** — and the detached-HEAD,
   wrong-root, lock-held and uncommitted-file refusals keep their behaviour in
   both committing contexts.
2. **A migration is always its own visible commit** — `chore(fr): migrate <n>
   ... to fr <version>`, holding only the migrated paths, on top of any work
   already on the branch. History is never rewritten.

**The CI ride-along caveat.** CI migrates the working tree and commits nothing;
it says so on stderr (and as a `::warning::` annotation under GitHub Actions).
A real CI checkout is discarded, but a local shell or agent that exports `CI=1`
and later runs `git add -A` would fold the in-place migration into its work
commit — the warning's "Do not commit these files with other work" is the
mitigation.

**What must not change:** never commit in CI, and never commit outside a valid
workspace or an operator's terminal. Do not widen the committing contexts with an
agent-detecting exemption or a looser workspace test; what an agent must never be
able to do is proceed over stale artifacts in a context where its commit would be
lost or land on a protected branch.

### 2. Moving `current_version` makes this repo's own CI red until you migrate

The moment a kind's `current_version` moves, every live artifact of that kind
in *this* repo is stale — and `.github/workflows/acceptance-report.yml`
installs `fr` from this checkout and runs `fr acceptance check` with `CI=true`.
That now migrates in place and passes, but `fr validate artifacts` is exempt from
the gate, so the `validate-artifacts` job reports a stale tree. `fr validate artifacts` is
strict by default, everywhere, CI included. This repo's `validate-artifacts` job passes
`--allow-migratable` on every event: pull requests and the merge queue's `fr-queue/**` pushes
(wave-merge-queue R21), and since spec 2026-12-09-quiet-cutover R27 on `main` too, because the
release migrates nothing and a merged feature's root stays at its stamp. A stale stamp that a
registered migration moves passes and prints `stale, migratable`, so a live artifact that
merged before a shape change no longer fails every other PR (#1564). One whose migration
refuses, one no migration reaches and one newer than this fr still fail, with one exception.
Under quiet and stealth the shared artifact branch also carries every unmerged feature, so a
branch that moves a kind pushes a file newer than every other checkout's fr. Such a file passes,
listed as `newer, unmerged`, only while its feature is positively in flight
(`fr.artifacts.inflight`): git finds it unmerged against a readable default ref and history,
with a `BASE` this clone holds and no notice about it, its `OWNER` branch still exists on the
remote (a local branch proves nothing), it has no merge record, and the forge, which `fr validate
artifacts` reads when it can, has no merged PR for that branch. A merged feature's newer file, and
any doubt, still fail, and the failure says why it was not excused
(`tests/own_current.py` applies the same rule to the own-artifact tests). A release migrates and
commits no artifact: the release job runs no `fr migrate artifacts`, its commit may carry only
version values and consumed fragments, and a read across features (`fr.artifacts.view`)
migrates what it read in memory (`fr.artifacts.runner.migrate_text`). A file it cannot read,
and one stamped newer than this fr ("written by a newer fr; upgrade"), is a per-file problem:
a reader of every feature names it and reads the others, and a reader gating one feature fails
only on that feature's own file. Under quiet only the caller's own unmerged feature root is
migrated; a merged root is frozen and
reported. The PR that moves the version still migrates its own artifacts. So:

**Any PR that moves a kind's `current_version` runs `fr migrate artifacts --yes`
and commits the result in the same PR.**

**A new hop for a kind the view reads must be in-memory migratable.** A merged feature's
root is frozen at its stamp, so every read across features runs the hops above it through
`migrate_text`, which cannot retire, relocate or write a companion. A `SchemaMigration` of
such a kind (`fr.artifacts.view.registry_kinds`) from a version at or above its floor, or a
`Repair` with `companions`, fails
`tests/unit/test_migrate_text.py::test_every_hop_a_merged_root_may_need_runs_in_memory`,
which names the hop. Keep such a change inside the file, or move it to a kind the view does
not read.

Dogfood it; do not hand-edit the artifacts. This already happened once, on the
branch that built the framework: turning the gate on refused the repo's own CI
over a single plan carrying `fr_version: '>=3.0.0,<4.0.0'`, and the fix was to
run the framework's own migration (one line, `<4.0.0` → `<5.0.0`) rather than
patch the file by hand.

## Enforcement

- `fr validate artifacts` — stamp (unreadable, stale, or newer-than-this-`fr`
  all fail closed) plus per-kind structure. Run in CI by the
  `validate-artifacts` job in `.github/workflows/ci.yml`, and locally by
  `tests/unit/test_validate_artifacts.py::test_this_repos_own_artifacts_are_structurally_valid`.
- `tests/unit/test_tripwire_artifact_kinds.py` — nothing outside
  `fr.artifacts.registry` may enumerate artifact kinds. Adding a kind stays a
  one-module edit; a second list is how a kind gets migrated but never
  validated.
- `tests/unit/test_migration_runner.py::test_the_shipped_registry_registers_nothing_for_the_version_one_kinds`
  — registering a schema migration for a kind still at version 1 fails, and the
  failure message tells you the model must accept `schema_version` first.
- A **duplicate YAML key** in any of the three YAML-carried kinds fails
  `fr validate artifacts`. PyYAML keeps the last occurrence silently, which is
  how `docs/acceptance/matrix.yaml` lost a test ref that nothing reported
  missing; `fr.yamlio.StrictLoader` is the detector.

## What this rule does not cover

Archived artifacts under `docs/fr/implemented/`. They record what
shipped and are frozen (spec §2 non-goals): no locator reaches them, no
migration rewrites them, and `fr validate artifacts` does not check them. A
migration that "fixes" history is a bug, not a courtesy.

**The exceptions are two, each decided by the operator.** The first is the `drop-vk-version` plan repair
(`fr.artifacts.plan_vk_version`, spec `2026-11-12-remove-vk-compat-design.md`
R11), authorised by the operator. It removes one retired key from archived
`_meta.yaml` files through `Repair.extra_locators`, so archived plans stay
readable by `fr status` and gate backfill. It is repair-only (no stamp, no
validation), and an archived file it cannot rewrite is reported by
`fr migrate artifacts`, left byte-identical, and holds nothing: it never makes
the repo stale. The second is the artifact-root rename
(`fr.artifacts.root_rename`, spec `2026-12-09-quiet-cutover` R48): it moves the files
below `implemented/` along with the rest of the old root, as a path move that changes
no byte, so it does not rewrite their content. A third archive-reaching change needs
the same explicit decision.
