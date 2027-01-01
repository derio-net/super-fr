"""The migration runner — registered, chained, idempotent (spec §3.B).

A node's installed `fr` changes whenever the plugin updates; the artifacts on
disk do not change with it. This module is what closes that gap: migrations
register themselves here, and the runner walks every LIVE artifact, works out
what each one needs, and applies it. Archived artifacts are never migrated, with
one exception: a `Repair` may name `extra_locators`, and the one that does,
`drop-vk-version` (`fr.artifacts.plan_vk_version`, spec 2026-11-12-remove-vk-compat
R11), reaches archived plans repair-only through `_scan_extra`.

Two shapes of migration, because not every version bump changes a shape:

- **`SchemaMigration`** — `(kind, from_version, to_version, fn)`, guarded by
  the artifact's stamp. The runner chains them (1→2, 2→3, …) up to the kind's
  `current_version` and writes the new stamp itself, *after* `fn` returns.
- **`Repair`** — predicate-guarded and version-independent. Idempotent because
  applying it makes its own predicate false; it never moves the stamp.

4.0.0 registers exactly one migration and it is a **repair**: widening plan
`fr_version` ceilings that exclude the installed major changes a *constraint*,
not a shape. Making it a schema migration would mean bumping the plan stamp —
which, since a plan's stamp IS its `_meta.yaml schema_version`, would declare a
plan-folder shape change that did not happen (see `fr_version.py`).

Three invariants the rest of the framework leans on:

1. **The work list comes from the stamp, never from the walk.** An artifact is
   migrated only when `read_version(path) < kind.current_version` (or a repair's
   predicate says so). The runner never "normalises on write": `RunState`,
   `Matrix` and `PlanMeta` are all `extra="forbid"`, so stamping a live file of
   those kinds would make it unparseable — and for the matrix would take the
   `fr acceptance check` CI gate down with it.
2. **Re-read immediately before writing.** Spec §4 names an agent writing the
   same artifact concurrently as a real hazard, so nothing decided at plan time
   is trusted at apply time: the stamp and the predicate are re-checked, and
   every `fn` reads the file itself.
3. **One artifact's failure is one artifact's failure.** A raising migration
   leaves that artifact unmodified and unstamped (so the next run retries it),
   is reported, and does not abort the others. A *chain gap* is different —
   but only when the version it gapped on came from a stamp the artifact
   actually declares. Then it is a bug in the registry, not in the data, and it
   raises before anything is written. A gap over an artifact that declares NO
   version (an empty, truncated or hand-made carrier, which reads as
   `PRE_FRAMEWORK_VERSION`) is a data problem with one file, so it is that
   file's `FailedAction` — otherwise a single empty `_meta.yaml` makes every
   `fr` command exit 2 while blaming the registry.
4. **A failure is visible or it is not a failure.** `is_stale` reports a tree
   it could not inspect as stale, so the CLI-entry gate refuses instead of
   running over it; and one problem is reported once, not once per pass.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

from fr.artifacts import root_rename
from fr.artifacts.paths import one_reader_layout
from fr.artifacts.registry import (
    ARTIFACT_KINDS,
    PRE_FRAMEWORK_VERSION,
    ArtifactError,
    ArtifactKind,
    iter_paths_of,
    no_stamp_write,
    own_feature,
    placement_links,
)
from fr.artifacts.text import NotUtf8Error
from fr.config.movers import mover as _mover

MIGRATING_ROOT: ContextVar[Path | None] = ContextVar("MIGRATING_ROOT", default=None)
"""The repo root `run_migrations` is applying under, for a hop whose artifact does not
sit in it (S1's `settings-location`: the old switch lives in the `fr` worktree, and the
configuration space it creates carries the PRODUCT checkout's files)."""

IN_MEMORY: ContextVar[bool] = ContextVar("IN_MEMORY", default=False)
"""True while `migrate_text` runs the hops over a scratch copy of a file read across
features (a merged root, frozen at its stamp). A hop that refuses a LIVE artifact for what
it must not write any more (gates-and-queue R29a: an environment over 29 characters) reads
it here instead: the file is not being written, and it must stay readable."""

_ONE_MIGRATION: ContextVar[dict[tuple[object, ...], object] | None] = ContextVar(
    "fr_one_migration", default=None
)


@contextmanager
def one_migration() -> Iterator[None]:
    """Inside, a text is dated (`text_version`) and migrated (`migrate_text`) once, by the
    registry this fr ships: both are functions of the kind, the suffix and the text, so a
    reader that meets the same cursor at each place it looks pays for it once (#2354). A
    refusal is kept too, and raised again; an `OSError` (the scratch copy could not be
    written) is not: it is asked again. A scope inside another shares its answers."""
    if _ONE_MIGRATION.get() is not None:
        yield
        return
    token = _ONE_MIGRATION.set({})
    try:
        yield
    finally:
        _ONE_MIGRATION.reset(token)


def _once[T](key: tuple[object, ...], compute: Callable[[], T]) -> T:
    memo = _ONE_MIGRATION.get()
    if memo is None:
        return compute()
    if key not in memo:
        try:
            memo[key] = compute()
        except OSError:
            raise
        except Exception as e:  # noqa: BLE001 — a refusal of this text is its answer
            memo[key] = _Refused(e)
    found = memo[key]
    if isinstance(found, _Refused):
        raise found.error
    return found  # type: ignore[return-value]


@dataclass(frozen=True)
class _Refused:
    error: Exception


def describe(e: BaseException) -> str:
    """The one text the runner reports for a raised exception (spec
    `2026-11-17-batch-acceptance-edits` R7): a `NotUtf8Error`'s message alone,
    which already names the file and the byte, and `<Type>: <message>` otherwise."""
    if isinstance(e, NotUtf8Error):
        return str(e)
    return f"{type(e).__name__}: {e}"


class ArtifactMigrationError(ArtifactError):
    """Base for every migration-runner failure."""


class MigrationChainError(ArtifactMigrationError):
    """No registered migration moves an artifact off the version it is on."""


class DuplicateMigrationError(ArtifactMigrationError):
    """Two migrations claim the same transition, or two repairs the same name."""


# --- what a migration is -------------------------------------------------


@dataclass(frozen=True)
class SchemaMigration:
    """Moves one artifact kind `from_version` → `to_version`. Stamp-guarded.

    `fn` rewrites the artifact's body: the runner writes the new stamp once
    `fn` returns. `fn` must read the file itself — it is handed a path, never a
    parsed document. A migration that MOVES data out of the artifact into a
    companion file (run 6 -> 7 writes `usage/<run>.yaml`) returns the paths it
    wrote, so they are committed with the artifact (`changed_paths`); every
    other `fn` returns `None`.

    Such a migration also DECLARES those paths up front: `companions(path)`
    names every file `fn` may write beside `path`, before it runs, so a veto
    (the CLI-entry gate's uncommitted-changes hold) can check them as well as
    the artifact — a companion the operator is editing is held back exactly
    like the artifact itself (phase-2 review p2-r26).
    """

    kind: str
    from_version: int
    to_version: int
    fn: Callable[[Path], Iterable[Path] | None]
    description: str = ""
    companions: Callable[[Path], Iterable[Path]] | None = None
    retires: bool = False
    """The kind's LAST hop, which deletes the artifact (spec
    `2026-11-04-repo-feature-settings-design` R19: the matrix split into
    fragments). Its `fn` removes `path` and returns what it wrote instead; the
    runner writes no stamp, records the removal (`PlannedAction.removed`) and
    fails the artifact if the path is still there. Only the last hop may retire:
    `MigrationRegistry.register` refuses anything else."""
    relocates: bool = False
    """The hop MOVES the artifact (spec 2026-11-19-event-driven-a-la-carte S1 §D.3): `fn`
    leaves it at `destination(path)` and the source gone. The runner writes no stamp
    (a location-stamped kind's move is its stamp; a body-stamped one's `fn` writes it),
    stages the rename (`PlannedAction.moved_to`), and validates the file at its
    destination. Unlike `retires`, it may be any hop of the chain. A destination that
    already exists with other bytes than the source is R12's refusal: that artifact
    fails, naming both paths, and the rest migrate."""
    destination: Callable[[Path], Path] | None = None
    """Where a relocating hop puts *path*; required when `relocates`. It may be *path*
    itself: a file already at its destination whose stamp did not land (the crash
    window) is finished in place."""
    expected: Callable[[Path], bytes] | None = None
    """The bytes a relocating hop gives the file at its destination, when they are not
    the source's own (profiles 2 -> 3 writes its new stamp): a destination already
    holding them is a move that happened, not R12's clash."""
    keeps: Callable[[Path], bool] | None = None
    """For a relocating hop: True when its `fn` leaves the SOURCE in place (stealth, spec
    2026-11-19-event-driven-a-la-carte R10 as amended: no deletion is committed on the
    target's branch). The runner then does not require the source gone and records no
    removal; the kind's `owns` stops claiming the kept file."""

    def __post_init__(self) -> None:
        if self.to_version <= self.from_version:
            raise ValueError(
                f"{self.kind}: a schema migration must move the version forward, "
                f"got {self.from_version} -> {self.to_version}"
            )
        if self.relocates and self.destination is None:
            raise ValueError(f"{self.kind}: a relocating migration needs a destination")
        if self.relocates and self.retires:
            raise ValueError(f"{self.kind}: a migration either relocates or retires, not both")

    @property
    def summary(self) -> str:
        return self.description or f"{self.kind} schema {self.from_version} -> {self.to_version}"


@dataclass(frozen=True)
class Repair:
    """A version-independent fix, guarded by its own predicate.

    `applies(path)` answers "does this artifact still need it?"; applying `fn`
    must make that answer False, which is where idempotence comes from. The
    stamp is not touched: a repair changes a constraint, not a shape.

    Like `SchemaMigration.fn`, `fn` may return the companion files it rewrote
    beside the artifact (the matrix repair regenerates the committed reports
    that render it), and then declares them up front in `companions` so the
    uncommitted-changes veto covers them too.
    """

    kind: str
    name: str
    applies: Callable[[Path], bool]
    fn: Callable[[Path], Iterable[Path] | None]
    description: str = ""
    companions: Callable[[Path], Iterable[Path]] | None = None
    extra_locators: tuple[str, ...] = ()
    """Globs, relative to the repo root, this repair ALSO reaches beyond its
    kind's live locator: the archive, for the one repair the operator authorised
    to touch it (`fr.artifacts.plan_vk_version`). Those paths are repaired only:
    no stamp read, no schema chain, no structure validation. Empty for every
    other repair, so `CEILING_REPAIR` still skips the archive."""
    check: Callable[[Path], object] | None = None
    """A dry run of `fn` that raises when `fn` would refuse, writing nothing.
    Asked of `extra_locators` paths only: one it fails is reported as
    unrepairable and never counts as stale (R12)."""

    @property
    def summary(self) -> str:
        return self.description or f"{self.kind} repair: {self.name}"


# --- what the runner reports ---------------------------------------------


@dataclass(frozen=True)
class PlannedAction:
    """One artifact × one migration. `from_version is None` marks a repair."""

    kind: str
    path: Path
    summary: str
    from_version: int | None = None
    to_version: int | None = None
    repair: str | None = None
    also_wrote: tuple[Path, ...] = ()
    """Companion files the migration wrote beside `path` (`SchemaMigration.fn`)."""
    removed: tuple[Path, ...] = ()
    """Paths the step deleted (a retiring step's own artifact), staged as removals."""
    moved_to: Path | None = None
    """A relocating step's destination (S1 §D.3): `path` was moved here, so the commit
    stages both, which git records as a rename."""
    untouched: bool = False
    """The step changed nothing at `path`: a location-stamped kind's hop that does not
    move its file (S1 `settings-location` creates the configuration branch and keeps the
    old switch as R6's legacy copy). Only `also_wrote` is staged."""
    destination_existed: bool = False
    """A relocation found identical bytes already at its destination. Its Git changes
    may belong to the operator, not to this move."""

    @property
    def is_repair(self) -> bool:
        return self.repair is not None


@dataclass(frozen=True)
class FailedAction:
    """An artifact the runner could not migrate, and why. Never fatal."""

    kind: str
    path: Path
    summary: str
    error: str
    also_wrote: tuple[Path, ...] = ()
    """Companion files the failing step had already written — its `fn`
    returned, then the stamp did not take — reported so they are never an
    unseen, uncommitted change (p2-r26)."""


@dataclass(frozen=True)
class MigrationReport:
    dry_run: bool
    applied: tuple[PlannedAction, ...] = ()
    skipped: tuple[PlannedAction, ...] = ()
    """Planned, then found unnecessary at apply time — another writer got there
    first. Recorded rather than dropped: it is the visible half of invariant 2."""
    failed: tuple[FailedAction, ...] = ()
    elsewhere: tuple[Path, ...] = ()
    """Under quiet, stale artifacts in ANOTHER feature's root: reported, never rewritten
    from this workspace (`registry.own_feature`); its own workspace migrates them."""
    unrepairable: tuple[FailedAction, ...] = ()
    """`Repair.extra_locators` paths (archived plans) the repair cannot read or
    rewrite. Reported, left byte-identical, and never a failure: they do not
    make `ok` false and so never hold the CLI-entry gate (spec
    2026-11-12-remove-vk-compat R12)."""

    @property
    def changed_paths(self) -> tuple[Path, ...]:
        """Exactly the paths that were rewritten, in order, deduplicated.

        Phase 4 stages *these* — `git add -- <paths>`, never `-A` — so an
        operator's unrelated in-flight edits stay in the working tree.
        """
        seen: dict[Path, None] = {}
        for a in self.applied:
            if not a.untouched:
                seen[a.path] = None
            moved = (a.moved_to,) if a.moved_to is not None else ()
            for companion in (*a.also_wrote, *a.removed, *moved):
                seen[companion] = None
        return tuple(seen)

    @property
    def ok(self) -> bool:
        return not self.failed


# --- the registry of migrations ------------------------------------------


@dataclass
class MigrationRegistry:
    """Every registered migration, keyed by kind.

    Holds the artifact kinds it operates over so the runner has exactly one
    injection point: `MIGRATIONS` carries the shipped `ARTIFACT_KINDS`, and a
    test can hand it synthetic kinds without any production code growing a
    second enumeration (`registry.py` remains the only one).
    """

    kinds: Mapping[str, ArtifactKind] = field(default_factory=lambda: dict(ARTIFACT_KINDS))
    _schema: dict[str, list[SchemaMigration]] = field(default_factory=dict, repr=False)
    _repairs: dict[str, list[Repair]] = field(default_factory=dict, repr=False)

    def kind(self, name: str) -> ArtifactKind:
        from fr.artifacts.registry import UnknownArtifactKindError

        try:
            return self.kinds[name]
        except KeyError:
            raise UnknownArtifactKindError(
                f"unknown artifact kind {name!r} (known: {', '.join(sorted(self.kinds))})"
            ) from None

    def register(self, migration: SchemaMigration | Repair) -> SchemaMigration | Repair:
        """Register `migration`. Returns it, so it can be used as a decorator target."""
        kind = self.kind(migration.kind)  # unknown kind fails at import, not at run time
        if isinstance(migration, SchemaMigration):
            existing = self._schema.setdefault(migration.kind, [])
            if migration.retires and migration.to_version != kind.current_version:
                raise ValueError(
                    f"{migration.kind}: a retiring migration must be the kind's last hop "
                    f"(to version {kind.current_version}), got "
                    f"{migration.from_version} -> {migration.to_version}"
                )
            for m in existing:
                if m.retires and migration.from_version >= m.to_version:
                    raise ValueError(
                        f"{migration.kind}: {m.from_version} -> {m.to_version} retires the "
                        f"kind, so no migration may start at {migration.from_version}"
                    )
            for m in existing:
                if m.from_version == migration.from_version:
                    raise DuplicateMigrationError(
                        f"{migration.kind}: two migrations start at version "
                        f"{migration.from_version}"
                    )
            existing.append(migration)
            existing.sort(key=lambda m: m.from_version)
        else:
            repairs = self._repairs.setdefault(migration.kind, [])
            if any(r.name == migration.name for r in repairs):
                raise DuplicateMigrationError(
                    f"{migration.kind}: two repairs named {migration.name!r}"
                )
            repairs.append(migration)
        return migration

    def schema_migrations(self, kind: str) -> tuple[SchemaMigration, ...]:
        return tuple(self._schema.get(kind, ()))

    def repairs(self, kind: str) -> tuple[Repair, ...]:
        return tuple(self._repairs.get(kind, ()))

    def chain(self, kind: str, from_version: int) -> tuple[SchemaMigration, ...]:
        """The migrations that carry an artifact from `from_version` to current.

        Raises `MigrationChainError` on a gap. A gap is a registry bug, so it is
        loud: silently applying the reachable half would leave the artifact in a
        shape no version ever defined.
        """
        target = self.kind(kind).current_version
        steps: list[SchemaMigration] = []
        at = from_version
        while at < target:
            for m in self.schema_migrations(kind):
                if m.from_version == at:
                    steps.append(m)
                    at = m.to_version
                    break
            else:
                raise MigrationChainError(
                    f"{kind}: no registered migration from version {at} "
                    f"(need to reach {target}) — the chain has a gap"
                )
        return tuple(steps)


LINK_REFUSAL = "is a link: fr reads and writes nothing through one on the placement branch"
"""Why nothing at or below such a link was migrated."""

MIGRATIONS = MigrationRegistry()
"""The shipped registry. `fr.artifacts` imports the built-in migrations into it."""


# --- planning ------------------------------------------------------------


@_mover
def plan_migrations(
    repo_root: Path, *, registry: MigrationRegistry | None = None
) -> tuple[PlannedAction, ...]:
    """Everything that needs doing under `repo_root`, without doing any of it.

    Reads only. Archived artifacts are excluded by construction (`iter_paths_of`),
    except the repairable paths a repair's `extra_locators` reach (`_scan_extra`).
    """
    reg = registry if registry is not None else MIGRATIONS
    actions: list[PlannedAction] = list(_rename_actions(root_rename.plan(repo_root)))
    with one_reader_layout():
        owned = own_feature(repo_root)
        for name, kind in _ordered_kinds(reg):
            for path in filter(owned, iter_paths_of(repo_root, kind)):
                actions.extend(_actions_for(reg, name, kind, path)[0])
        actions.extend(t.action for t in _scan_extra(repo_root, reg).repairable)
    return tuple(actions)


def _rename_actions(rename: root_rename.RootRename) -> Iterator[PlannedAction]:
    """One `PlannedAction` per file the root rename moves (spec 2026-12-09-quiet-cutover
    R48): staged at both ends, which git records as a rename. No stamp is written."""
    for move in rename.moves:
        yield PlannedAction(
            kind=root_rename.ACTION_KIND,
            path=move.source,
            summary=f"rename the artifact root: {move.source.name}",
            repair=root_rename.REPAIR_NAME,
            moved_to=move.dest,
            removed=(move.source,) if move.identical else (),
            destination_existed=move.identical,
        )


def _rename_failures(rename: root_rename.RootRename) -> list[FailedAction]:
    return [
        FailedAction(root_rename.ACTION_KIND, path, "the artifact root rename held back", why)
        for path, why in rename.refusals
    ]


def _links_of(
    repo_root: Path, owned: Callable[[Path], bool], *, own: bool = False
) -> list[FailedAction]:
    """The links among what *owned* says is this run's to migrate: nothing behind one is."""
    return [
        FailedAction("feature", link, "a link on the placement branch", LINK_REFUSAL)
        for link in placement_links(repo_root, own=own)
        if owned(link.parent)
    ]


@_mover
def is_stale(repo_root: Path, *, registry: MigrationRegistry | None = None) -> bool:
    """Is anything under `repo_root` out of date? Bails on the first `yes`.

    Phase 3's CLI-entry callback runs before *every* command, so it must not
    walk the whole tree when the answer is available early.

    A `FailedAction` counts as a yes. "Stale" here means *not known to be
    current*: an artifact whose stamp will not read, or whose repair predicate
    raises, is a tree of unknown state — and the gate's whole promise is to
    refuse rather than run over one. Discarding those failures made the gate
    wave through precisely the case it exists for.
    """
    reg = registry if registry is not None else MIGRATIONS
    if root_rename.is_pending(repo_root):
        return True  # R48: a tree still below the old root is stale, whatever its stamps
    with one_reader_layout():
        owned = own_feature(repo_root)
        for name, kind in _ordered_kinds(reg):
            for path in filter(owned, iter_paths_of(repo_root, kind)):
                actions, failures = _actions_for(reg, name, kind, path)
                if actions or failures:
                    return True
        if _links_of(repo_root, owned, own=True):
            return True  # what it stands for cannot be told
        # An extra-locator path counts only when it is repairable: one whose
        # predicate or rewrite check raises is reported by `fr migrate artifacts`
        # and holds nothing (spec 2026-11-12-remove-vk-compat R12).
        return bool(_scan_extra(repo_root, reg, first_only=True).repairable)


def inspection_failures(
    repo_root: Path, *, registry: MigrationRegistry | None = None
) -> tuple[FailedAction, ...]:
    """Every artifact whose state could not even be read — an unparseable
    file, an unreadable stamp, a repair predicate that raised.

    `is_stale` counts these as "not known to be current", which is right for
    refusing; this is for SAYING why. An artifact here is not out of date, and
    `fr migrate artifacts` cannot fix it — the refusal must name the file and
    the error rather than send the operator to a migration (#812).
    """
    reg = registry if registry is not None else MIGRATIONS
    failures: list[FailedAction] = []
    with one_reader_layout():
        owned = own_feature(repo_root)
        for name, kind in _ordered_kinds(reg):
            # Live paths only: an extra-locator (archived) path never makes the
            # tree stale, so it can never be why the gate refuses.
            for path in filter(owned, iter_paths_of(repo_root, kind)):
                failures.extend(_actions_for(reg, name, kind, path)[1])
        failures.extend(_links_of(repo_root, owned, own=True))
    return tuple(failures)


@dataclass(frozen=True)
class _ExtraTarget:
    """One extra-locator path a repair will rewrite."""

    name: str
    repair: Repair
    path: Path

    @property
    def action(self) -> PlannedAction:
        return PlannedAction(
            kind=self.name, path=self.path, summary=self.repair.summary, repair=self.repair.name
        )


@dataclass(frozen=True)
class _ExtraScan:
    """What the registered repairs' `extra_locators` reach under one repo."""

    repairable: tuple[_ExtraTarget, ...] = ()
    unrepairable: tuple[FailedAction, ...] = ()


def _scan_extra(repo_root: Path, reg: MigrationRegistry, *, first_only: bool = False) -> _ExtraScan:
    """Classify every path a repair's `extra_locators` reach: repairable (its
    predicate is true and its dry check passes), unrepairable (either raised),
    or clean (left out). The ONE walk of those paths; all four runner walks
    read it.

    No stamp, no schema chain, no structure validation: these paths are
    repaired only. A path the kind's own locator also reaches is left to the
    live walk. `first_only` stops at the first repairable path (`is_stale`).
    """
    repairable: list[_ExtraTarget] = []
    unrepairable: list[FailedAction] = []
    for name, kind in _ordered_kinds(reg):
        extra = [r for r in reg.repairs(name) if r.extra_locators]
        if not extra:
            continue
        live = set(iter_paths_of(repo_root, kind))
        for r in extra:
            paths = {p for loc in r.extra_locators for p in repo_root.glob(loc)}
            for path in sorted(p for p in paths if p.is_file() and p not in live):
                try:
                    if not r.applies(path):
                        continue
                    if r.check is not None:
                        r.check(path)
                    # The write replaces the file through its directory. One that
                    # cannot be written would pass every check, fail every apply,
                    # and keep the repo stale for good (review p2-r1).
                    if not os.access(path.parent, os.W_OK):
                        raise PermissionError(f"{path.parent} is not writable")
                except Exception as e:
                    unrepairable.append(FailedAction(name, path, r.summary, describe(e)))
                    continue
                repairable.append(_ExtraTarget(name, r, path))
                if first_only:
                    return _ExtraScan(tuple(repairable), tuple(unrepairable))
    return _ExtraScan(tuple(repairable), tuple(unrepairable))


def _ordered_kinds(reg: MigrationRegistry) -> list[tuple[str, ArtifactKind]]:
    """Kinds in a stable, name-sorted order (review r5-e7).

    `dict` preserves insertion order, which is stable for the SHIPPED registry
    but not for one assembled by a caller — and `iter_paths_of` already sorts
    within a kind. Sorting here makes the whole walk a function of the data
    alone, so `report.changed_paths` (hence the `git add` pathspec, hence the
    commit) is byte-reproducible for a given tree.
    """
    return sorted(reg.kinds.items())


def _chain_for(
    reg: MigrationRegistry, name: str, kind: ArtifactKind, path: Path
) -> tuple[tuple[SchemaMigration, ...], FailedAction | None]:
    """The schema steps `path` needs — or the one failure that stands in for them.

    Two data problems are caught here and turned into a `FailedAction` for this
    artifact alone (invariant 3):

    - the stamp does not read at all (`ArtifactStampError`, unparseable YAML);
    - the artifact declares NO version, reads as `PRE_FRAMEWORK_VERSION`, and
      no registered migration moves it off there.

    A chain gap over a version the artifact *declares* still raises: that is a
    registry bug — a shape was bumped without a migration to reach it — and
    silently degrading it to a per-file failure would hide the one case the
    loud error was written for.
    """
    try:
        declared = kind.read_stamp(path)
    except Exception as e:
        return (), FailedAction(name, path, f"{name} stamp", describe(e))
    version = PRE_FRAMEWORK_VERSION if declared is None else declared
    try:
        return reg.chain(name, version), None
    except MigrationChainError:
        if declared is not None:
            raise
        return (), FailedAction(
            name,
            path,
            f"{name} stamp",
            f"declares no version ({kind.stamp} is absent), so it reads as version "
            f"{PRE_FRAMEWORK_VERSION} — and no registered migration moves it to "
            f"{kind.current_version}. The file may be empty, truncated or hand-made; "
            f"check it and add the stamp by hand.",
        )


def _actions_for(
    reg: MigrationRegistry, name: str, kind: ArtifactKind, path: Path
) -> tuple[list[PlannedAction], list[FailedAction]]:
    """What `path` needs right now — schema migrations first, then repairs.

    The order matters: a repair inspects the artifact's current shape, so the
    shape has to be current before it looks. Any *data* problem (an unreadable
    stamp, an unstamped artifact no migration can move, a predicate that
    raises) becomes a `FailedAction` for this one artifact.
    """
    actions: list[PlannedAction] = []
    failures: list[FailedAction] = []
    chain, failure = _chain_for(reg, name, kind, path)
    if failure is not None:
        return actions, [failure]
    if kind.retired and not chain:
        # A file of a retired kind is never current: nothing reads it any more.
        return actions, [
            FailedAction(
                name,
                path,
                f"{name} retired",
                f"retired kind: no fr reads {kind.locator} any more, and no migration moves "
                f"a file already at version {kind.current_version}; remove it by hand",
            )
        ]
    for m in chain:
        moved_to = None
        if m.relocates and m.destination is not None:
            try:
                moved_to = m.destination(path)
                refusal = both_paths_refusal(path, moved_to, _expected(m, path, moved_to))
            except Exception as e:
                return [], [FailedAction(name, path, m.summary, describe(e))]
            if refusal is not None:
                return [], [FailedAction(name, path, m.summary, refusal)]
        actions.append(
            PlannedAction(
                kind=name,
                path=path,
                summary=m.summary,
                from_version=m.from_version,
                to_version=m.to_version,
                moved_to=moved_to,
            )
        )
        if moved_to is not None:
            break  # later hops run at the destination, planned there next time
    for r in reg.repairs(name):
        try:
            needed = r.applies(path)
        except Exception as e:
            failures.append(FailedAction(name, path, r.summary, describe(e)))
            continue
        if needed:
            actions.append(PlannedAction(kind=name, path=path, summary=r.summary, repair=r.name))
    return actions, failures


# --- running -------------------------------------------------------------


def _held(
    reg: MigrationRegistry,
    name: str,
    path: Path,
    actions: list[PlannedAction],
    veto: Callable[[Path], str | None],
) -> str | None:
    """`veto`'s reason for `path`, or for any companion its planned steps
    declare (`SchemaMigration.companions`, `Repair.companions`); `None` when
    all are clear."""
    reason = veto(path)
    if reason is not None:
        return reason
    steps = {(m.from_version, m.to_version): m for m in reg.schema_migrations(name)}
    repairs = {r.name: r for r in reg.repairs(name)}
    for action in actions:
        step: SchemaMigration | Repair | None = (
            repairs.get(action.repair)
            if action.repair is not None
            else steps.get((action.from_version, action.to_version))  # type: ignore[arg-type]
        )
        if isinstance(step, SchemaMigration) and step.relocates and action.moved_to is not None:
            reason = veto(action.moved_to)
            if reason is not None:
                return f"its destination {action.moved_to} {reason}"
        if step is None or step.companions is None:
            continue
        try:
            declared = tuple(step.companions(path))
        except Exception as e:
            return f"its migration cannot name the companions it would write ({e})"
        for companion in declared:
            reason = veto(companion)
            if reason is not None:
                return f"its companion {companion.name} {reason}"
    return None


@_mover
def run_migrations(
    repo_root: Path,
    *,
    dry_run: bool = True,
    registry: MigrationRegistry | None = None,
    veto: Callable[[Path], str | None] | None = None,
    only: Collection[Path] | None = None,
    owned: Callable[[Path], bool] | None = None,
) -> MigrationReport:
    """Migrate every stale artifact under `repo_root`, or only the files in *only*.

    Dry-run by default, like every other fr mutation: the report says what
    *would* happen and not one byte is written.

    Plans the whole tree first, then applies — so a chain gap anywhere raises
    before anything anywhere is written, and so an action that has become
    unnecessary by the time its turn comes can be reported as `skipped` rather
    than silently vanishing.

    `veto` is an optional per-artifact hold: given a path with work to do, it
    returns a reason NOT to touch it, or `None`. The caller supplies the
    policy — the CLI-entry gate passes `commit.uncommitted_veto`, which holds
    back an artifact the operator has uncommitted edits in — and the runner
    stays git-agnostic. A vetoed artifact becomes a `FailedAction`, not a
    silent skip, so the gate refuses instead of continuing.

    *only* (wave-merge-queue R16) restricts the run to those files: nothing else is read for
    migration, the archive's repairs included. It refuses, before one byte is written, a file
    that is no live artifact, and a file whose chain holds a retiring step: a retiring hop
    rewrites the repository's layout, so it is not per-file and is never run partly
    (`PartialMigrationError`).
    """
    reg = registry if registry is not None else MIGRATIONS
    planned: list[tuple[str, ArtifactKind, Path, list[PlannedAction]]] = []
    failed: list[FailedAction] = []
    elsewhere: list[Path] = []
    with one_reader_layout() as read_again:
        owned_given = owned
        # *owned* replaces this checkout's own artifacts with another set: the shared epic
        # root, which `fr migrate artifacts` migrates through its own writer (spec
        # 2026-12-09-epics-off-repo R14).
        owned = owned if owned is not None else own_feature(repo_root)
        wanted = {p.resolve() for p in only} if only is not None else None
        found: set[Path] = set()

        # The root rename (spec 2026-12-09-quiet-cutover R48) is a step of the whole tree, run
        # before the per-kind chains and all or nothing: one refusal holds every move and every
        # chain, so no chain rewrites a file the rename would then refuse to carry. A `--path`
        # run (*only*) and the epic root's own run (*owned*) leave it alone.
        renamed: list[PlannedAction] = []
        if wanted is None and owned_given is None:
            rename = root_rename.plan(repo_root, veto)
            if rename.refusals:
                return MigrationReport(dry_run=dry_run, failed=_distinct(_rename_failures(rename)))
            renamed = list(_rename_actions(rename))
            if not dry_run and rename.moves:
                root_rename.apply(rename)
                read_again()  # what was read before the files moved names their old places
                owned = own_feature(repo_root)

        for name, kind in _ordered_kinds(reg):
            for path in iter_paths_of(repo_root, kind):
                if wanted is not None:
                    if path.resolve() not in wanted:
                        continue
                    found.add(path.resolve())
                if not owned(path):
                    if _actions_for(reg, name, kind, path)[0]:
                        elsewhere.append(path)
                    continue
                actions, planning_failures = _actions_for(reg, name, kind, path)
                failed.extend(planning_failures)
                if not actions:
                    continue
                held = _held(reg, name, path, actions, veto) if veto is not None else None
                if held is not None:
                    failed.append(FailedAction(name, path, f"{name} migration held back", held))
                    continue
                planned.append((name, kind, path, actions))

        if wanted is not None:
            _refuse_a_partial_run(reg, planned, wanted - found)
        elif owned_given is None:  # the shared epic root's links are its caller's to report
            failed.extend(_links_of(repo_root, owned))

        # Extra-locator paths (the archive): repair-only, held by the veto like any
        # path, and an unrepairable one reported apart from `failed` (R12). A `--path` run
        # reads none of it.
        scan = _scan_extra(repo_root, reg) if wanted is None else _ExtraScan((), ())
        unrepairable: list[FailedAction] = list(scan.unrepairable)
        extra: list[_ExtraTarget] = []
        for target in scan.repairable:
            held = (
                _held(reg, target.name, target.path, [target.action], veto)
                if veto is not None
                else None
            )
            if held is not None:
                failed.append(
                    FailedAction(
                        target.name, target.path, f"{target.name} migration held back", held
                    )
                )
                continue
            extra.append(target)

    if dry_run:
        return MigrationReport(
            dry_run=True,
            applied=(
                *renamed,
                *(a for _, _, _, actions in planned for a in actions),
                *(t.action for t in extra),
            ),
            failed=_distinct(failed),
            elsewhere=tuple(dict.fromkeys(elsewhere)),
            unrepairable=tuple(unrepairable),
        )

    applied: list[PlannedAction] = list(renamed)
    skipped: list[PlannedAction] = []
    token = MIGRATING_ROOT.set(Path(repo_root))
    try:
        results = [
            (actions, _apply_to_one(reg, name, kind, path)) for name, kind, path, actions in planned
        ]
    finally:
        MIGRATING_ROOT.reset(token)
    for actions, (done, failures) in results:
        applied.extend(done)
        failed.extend(failures)
        # `skipped` means "planned, then found unnecessary — another writer got
        # there first". An action that FAILED is not skipped, and neither is
        # anything that never ran because an earlier step for the same artifact
        # failed and returned: `_apply_to_one` abandons the whole path.
        #
        # Keyed on the PATH (review r5-c5). Keying the failure half on
        # `(path, summary)` only matched the one action whose summary the
        # failure happened to carry, so an artifact with a schema step AND a
        # repair — where the schema step failed and the repair therefore never
        # ran — reported the repair as `skipped`, i.e. "already done", when it
        # had not been attempted at all.
        applied_keys = {_key(a) for a in done}
        abandoned = {f.path for f in failures}
        skipped.extend(
            a for a in actions if _key(a) not in applied_keys and a.path not in abandoned
        )

    for target in extra:
        outcome = _repair_extra(target)
        if isinstance(outcome, FailedAction):
            unrepairable.append(outcome)
        elif outcome is None:
            skipped.append(target.action)
        else:
            applied.append(outcome)

    return MigrationReport(
        dry_run=False,
        applied=tuple(applied),
        skipped=tuple(skipped),
        failed=_distinct(failed),
        elsewhere=tuple(dict.fromkeys(elsewhere)),
        unrepairable=tuple(unrepairable),
    )


class PartialMigrationError(MigrationChainError):
    """A `--path` run that cannot be run per file: a named file is no live artifact, or its
    chain holds a retiring step. Raised before anything is written."""


def _refuse_a_partial_run(
    reg: MigrationRegistry,
    planned: Sequence[tuple[str, ArtifactKind, Path, list[PlannedAction]]],
    missing: Collection[Path],
) -> None:
    if missing:
        raise PartialMigrationError(
            "not a live artifact of any kind (archived, retired or not an fr artifact), so "
            "nothing was migrated: " + ", ".join(sorted(str(p) for p in missing))
        )
    for name, _kind, path, actions in planned:
        steps = {(m.from_version, m.to_version): m for m in reg.schema_migrations(name)}
        for action in actions:
            step = steps.get((action.from_version, action.to_version))  # type: ignore[arg-type]
            if step is not None and step.retires:
                raise PartialMigrationError(
                    f"{path.name}: the {name} migration {action.from_version} -> "
                    f"{action.to_version} retires the kind, so it rewrites the whole repository "
                    "and is not per file; nothing was migrated. Run `fr migrate artifacts "
                    "--yes` for the whole repository"
                )


def _repair_extra(target: _ExtraTarget) -> PlannedAction | FailedAction | None:
    """Apply one extra-locator repair, re-deciding immediately before the write
    (invariant 2). `None` when another writer got there first."""
    r = target.repair
    try:
        if not r.applies(target.path):
            return None
        wrote = tuple(r.fn(target.path) or ())
    except Exception as e:
        return FailedAction(target.name, target.path, r.summary, describe(e))
    return PlannedAction(
        kind=target.name, path=target.path, summary=r.summary, repair=r.name, also_wrote=wrote
    )


def _distinct(failures: list[FailedAction]) -> tuple[FailedAction, ...]:
    """The same failure, reported once. Order preserved, first occurrence kept.

    Planning and applying deliberately evaluate the same guards (invariant 2:
    nothing decided at plan time is trusted at apply time), so an artifact with
    both a schema step and a raising repair predicate produced two identical
    `FailedAction`s — printed twice by the gate and by `fr migrate artifacts`,
    and double-counted in the "N artifact(s) could not be migrated" line. Two
    *different* errors on one artifact are still two failures; only exact
    duplicates collapse.
    """
    seen: dict[tuple[object, ...], FailedAction] = {}
    for f in failures:
        seen.setdefault((f.kind, f.path, f.summary, f.error), f)
    return tuple(seen.values())


def _key(action: PlannedAction) -> tuple[object, ...]:
    return (action.path, action.from_version, action.to_version, action.repair)


def both_paths_refusal(
    source: Path, destination: Path, expected: bytes | None = None
) -> str | None:
    """R12's refusal when *destination* already holds OTHER bytes than *source* (both a
    file's old and new path exist), else None. A destination holding the source's own
    bytes is a move that already happened (a crash after the copy, or the configuration
    branch created with it): finishing it loses nothing."""
    if destination == source or not destination.exists():
        return None
    try:
        want = source.read_bytes() if expected is None else expected
        if destination.is_file() and destination.read_bytes() == want:
            return None
    except OSError:
        pass
    from fr.config.migrate import branch_remedy

    return (
        f"both {source} and {destination} exist: fr will not choose between them. Keep the "
        f"one you want, delete the other, and run `fr migrate artifacts --yes` again (S1 R12)"
        f"{branch_remedy(source)}"
    )


def _expected(step: SchemaMigration, path: Path, dest: Path) -> bytes | None:
    if step.expected is None or dest == path or not dest.exists():
        return None
    return step.expected(path)


def relocate_file(source: Path, destination: Path) -> None:
    """Move *source* to *destination* on disk (a destination already holding the same
    bytes is kept, the source removed). The commit stages both, so a tracked file's move
    is a rename in history; an untracked one stays untracked (`commit_migration`)."""
    if source.is_symlink():
        raise ValueError(f"{source} is a symlink: fr moves the file itself, never a link to it")
    refusal = both_paths_refusal(source, destination)
    if refusal is not None:
        raise FileExistsError(refusal)
    if destination == source:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        source.unlink()
    else:
        os.replace(source, destination)


def _relocate(
    name: str, kind: ArtifactKind, path: Path, step: SchemaMigration
) -> tuple[PlannedAction | None, FailedAction | None]:
    """One relocating hop: `fn` moves *path* to its destination; the runner checks the
    source is gone, the destination is there at the hop's version and valid. No stamp
    is written (S1 §D.2, §D.3)."""
    assert step.destination is not None
    try:
        dest = step.destination(path)
        refusal = both_paths_refusal(path, dest, _expected(step, path, dest))
        if refusal is not None:
            return None, FailedAction(name, path, step.summary, refusal)
        destination_existed = dest != path and dest.exists()
        also_wrote = tuple(step.fn(path) or ())
    except Exception as e:
        return None, FailedAction(name, path, step.summary, describe(e))
    wrote = (*also_wrote, dest) if dest != path else also_wrote

    def failure(why: str) -> tuple[None, FailedAction]:
        return None, FailedAction(name, path, step.summary, why, also_wrote=wrote)

    kept = dest != path and step.keeps is not None and step.keeps(path)
    if dest != path and path.exists() and not kept:
        return failure(f"the relocating step returned but {path} still exists")
    if not dest.is_file():
        return failure(f"the relocating step returned but {dest} is not there")
    try:
        landed = kind.read_version(dest)
        problems = kind.validate(dest)
    except Exception as e:
        return failure(describe(e))
    if landed != step.to_version:
        return failure(
            f"after the move {dest} reads as version {landed}, not {step.to_version} ({kind.stamp})"
        )
    if problems:
        return failure(f"{dest} is not valid after the move: {'; '.join(problems)}")
    return (
        PlannedAction(
            kind=name,
            path=path,
            summary=step.summary,
            from_version=step.from_version,
            to_version=step.to_version,
            also_wrote=also_wrote,
            removed=(path,) if dest != path and not kept else (),
            moved_to=dest if dest != path else None,
            destination_existed=destination_existed,
        ),
        None,
    )


def _apply_to_one(
    reg: MigrationRegistry, name: str, kind: ArtifactKind, path: Path
) -> tuple[list[PlannedAction], list[FailedAction]]:
    """Apply everything `path` needs, re-deciding immediately before each write.

    Nothing here trusts the planning pass: the stamp is re-read before every
    schema step and the predicate re-evaluated before every repair, because an
    agent may have written the file in between (spec §4). Whatever the plan
    said, this is what actually happens.
    """
    applied: list[PlannedAction] = []
    failed: list[FailedAction] = []

    # Schema migrations: re-read the stamp before each step. The loop is
    # BOUNDED by the number of registered steps for this kind, and every pass
    # must observe the stamp actually move. Neither guard is theoretical: the
    # YAML carrier reads with `yaml.safe_load` (a duplicate top-level key ->
    # the LAST wins) and writes by rewriting the FIRST matching line, so a
    # `_meta.yaml` carrying `schema_version` twice made this spin forever —
    # `fr <anything>` hanging with no output and no error.
    for _ in range(len(reg.schema_migrations(name)) + 1):
        chain, failure = _chain_for(reg, name, kind, path)
        if failure is not None:
            failed.append(failure)
            return applied, failed
        if not chain:
            break
        step = chain[0]
        if step.relocates:
            moved, failure = _relocate(name, kind, path, step)
            if failure is not None:
                failed.append(failure)
                return applied, failed
            assert moved is not None
            applied.append(moved)
            path = moved.moved_to or path  # None: finished in place (the crash window)
            continue
        try:
            also_wrote = tuple(step.fn(path) or ())
        except Exception as e:
            # Unstamped on purpose: the artifact stays stale, so the next run
            # retries it instead of skipping a half-migration forever.
            failed.append(FailedAction(name, path, step.summary, describe(e)))
            return applied, failed
        if step.retires:
            # The last hop deleted the artifact: there is nothing to stamp, and
            # no repair can run over a file that is gone.
            if path.exists():
                failed.append(
                    FailedAction(
                        name,
                        path,
                        step.summary,
                        f"the retiring step returned but {path.name} still exists",
                        also_wrote=also_wrote,
                    )
                )
                return applied, failed
            applied.append(
                PlannedAction(
                    kind=name,
                    path=path,
                    summary=step.summary,
                    from_version=step.from_version,
                    to_version=step.to_version,
                    also_wrote=also_wrote,
                    removed=(path,),
                )
            )
            return applied, failed
        try:
            kind.write_version(path, step.to_version)
            landed = kind.read_version(path)
        except Exception as e:
            failed.append(
                FailedAction(name, path, step.summary, describe(e), also_wrote=also_wrote)
            )
            return applied, failed
        if landed != step.to_version:
            failed.append(
                FailedAction(
                    name,
                    path,
                    step.summary,
                    f"stamping it with version {step.to_version} did not take — "
                    f"{kind.stamp} still reads as {landed}. The carrier probably declares "
                    f"the stamp twice; fix it by hand and re-run.",
                    also_wrote=also_wrote,
                )
            )
            return applied, failed
        applied.append(
            PlannedAction(
                kind=name,
                path=path,
                summary=step.summary,
                from_version=step.from_version,
                to_version=step.to_version,
                also_wrote=also_wrote,
                untouched=kind.write_version is no_stamp_write,
            )
        )
    else:
        failed.append(
            FailedAction(
                name,
                path,
                f"{name} stamp",
                f"more than {len(reg.schema_migrations(name))} schema step(s) were still "
                f"pending after applying every registered one — the chain does not "
                f"terminate for this artifact.",
            )
        )
        return applied, failed

    # Repairs: re-evaluate the predicate immediately before applying.
    for r in reg.repairs(name):
        try:
            if not r.applies(path):
                continue
            wrote = tuple(r.fn(path) or ())
        except Exception as e:
            failed.append(FailedAction(name, path, r.summary, describe(e)))
            continue
        applied.append(
            PlannedAction(kind=name, path=path, summary=r.summary, repair=r.name, also_wrote=wrote)
        )

    return applied, failed


# --- migrating text in memory (spec 2026-12-09-quiet-cutover R27) --------------------


def text_version(
    kind: str, text: str, *, suffix: str = ".yaml", registry: MigrationRegistry | None = None
) -> int:
    """The version *text* declares for *kind* (`PRE_FRAMEWORK_VERSION` when it declares none)."""
    if registry is not None:
        return _text_version(kind, text, suffix, registry)
    return _once(
        ("version", kind, suffix, text), lambda: _text_version(kind, text, suffix, MIGRATIONS)
    )


def _text_version(kind: str, text: str, suffix: str, reg: MigrationRegistry) -> int:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="fr-text-") as tmp:
        path = Path(tmp) / f"artifact{suffix}"
        path.write_text(text, encoding="utf-8", newline="")
        return reg.kind(kind).read_version(path)


def migrate_text(
    kind: str, text: str, *, suffix: str = ".yaml", registry: MigrationRegistry | None = None
) -> str:
    """*text*, an artifact of *kind*, as this fr reads it: every registered hop from its stamp
    to the kind's current version, then every repair whose predicate holds, run over a scratch
    copy. Nothing the artifact came from is written.

    A merged feature's root on `fr` is frozen (R27), so a reader that crosses features calls
    this on what it read instead of migrating the root. A hop that does not stay inside the
    file (it retires or relocates it, or writes a companion) has no in-memory meaning and
    is refused, naming the kind and the hop. A stamp NEWER than this fr's is returned as it
    is: `text_version` tells a caller that it is newer. `IN_MEMORY` is set while it runs.
    """
    reg = registry or MIGRATIONS
    spec = reg.kind(kind)
    token = IN_MEMORY.set(True)
    try:
        if registry is not None:
            return _migrate_text(kind, text, suffix, reg, spec)
        key = ("migrate", kind, suffix, text, MIGRATING_ROOT.get())
        return _once(key, lambda: _migrate_text(kind, text, suffix, reg, spec))
    finally:
        IN_MEMORY.reset(token)


def _migrate_text(
    kind: str, text: str, suffix: str, reg: MigrationRegistry, spec: ArtifactKind
) -> str:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="fr-text-") as tmp:
        path = Path(tmp) / f"artifact{suffix}"
        path.write_text(text, encoding="utf-8", newline="")
        for step in reg.chain(kind, spec.read_version(path)):
            if step.retires or step.relocates or step.companions is not None:
                what = "retires" if step.retires else "relocates"
                if not (step.retires or step.relocates):
                    what = "writes a companion of"
                raise ArtifactMigrationError(
                    f"{kind}: {step.summary} cannot run in memory (it {what} the file); "
                    f"run `fr migrate artifacts --yes` in the workspace that owns it"
                )
            wrote = tuple(step.fn(path) or ())
            if wrote:
                raise ArtifactMigrationError(
                    f"{kind}: {step.summary} wrote a companion file and cannot run in memory"
                )
            spec.write_version(path, step.to_version)
        for repair in reg.repairs(kind):
            if repair.applies(path):
                if tuple(repair.fn(path) or ()):
                    raise ArtifactMigrationError(
                        f"{kind}: {repair.summary} wrote a companion file and cannot run in memory"
                    )
        return path.read_text(encoding="utf-8")
