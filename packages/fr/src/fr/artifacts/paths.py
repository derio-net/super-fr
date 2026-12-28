"""The artifact path resolver (spec 2026-11-04-repo-feature-settings R1, §3.E).

One resolver, keyed by kind and placement, produces every artifact path fr writes.
`KIND_DIRS` is the one table of repo-relative artifact directories (and the few
repo-local fr files) of the `repo` placement; an `ArtifactSpace` says which placement one
checkout is on and where its root is: the repo toplevel (`repo`), the `fr` worktree
(`quiet`), or the target's directory in the tracking worktree (`stealth`).

**Who names a path.** `fr.artifacts.layout` gives a caller the layout of its checkout, and
the layout alone says where an artifact is: `<toplevel>/<KIND_DIRS[kind]>` under `repo`, a
feature's own directory outside it (`fr.artifacts.clean_layout`, spec
2026-12-12-fr-branch-layout). `FEATURE_OWNER`, `LEDGER_DIR` and the rest of the old form of
the placement branch are for the one reader of it, `fr.placement.old_layout`.

**The only place.** This module is the only place an artifact directory literal
(`docs/superpowers/...`, `docs/acceptance/...`) may appear in fr's source; the tripwire
`tests/unit/test_tripwire_artifact_paths.py` refuses one anywhere else.

The placement is read in the plan's precedence: a stealth marker in this workspace
(`fr.placement.stealth`, chosen per run, R24), then a valid `refs/remotes/origin/fr`
switch (quiet, `fr.placement.quiet`), then `repo`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.settings import SettingsError

REPO: Final = "repo"
QUIET: Final = "quiet"
STEALTH: Final = "stealth"
FEATURES_DIR: Final = "features"
"""Below a quiet or stealth root, each feature's artifacts live at `features/<feature-id>/`."""
FEATURE_OWNER: Final = "OWNER"
"""`<root>/features/<feature-id>/OWNER` names the branch that owns that feature root (one
line), so a second branch with the same id is refused even from another clone (gh#1419)."""
FEATURE_BASE: Final = "BASE"
"""`<root>/features/<feature-id>/BASE`: the product commit the branch stood on (its merge
base with the default ref) when it claimed the root, written with `OWNER` by the same
first fr commit. Merged status counts only commits the base does not contain (R17)."""
FEATURE_HEADS: Final = "HEADS"
"""`<root>/features/<feature-id>/HEADS`: the product heads `fr push` pushed for the feature,
one sha a line, append-only: owned evidence that outlives the branch's refs (R17)."""
LEDGER_DIR: Final = "ledger"
"""Below a quiet or stealth root, `ledger/<feature-id>/` holds what was recorded for a
feature after it merged (spec 2026-12-03-metadata-off-product-branch R6): amendments and gate
passes. Its frozen `features/<feature-id>/` is never edited after the merge."""
EPIC_ROOT_DIR: Final = "epics"
"""Below a quiet or stealth root, `epics/` is the epic root (spec 2026-12-09-epics-off-repo
R2): every epic and its journal, laid out as below a feature root. It belongs to no
feature, never freezes, and holds none of a feature root's bookkeeping files."""
README_FILE: Final = "README.md"
"""The file at the top of a quiet or stealth root that explains its layout (R15)."""
RECORDS_SUFFIX: Final = ".records"
"""A run's step records sit at `<runs dir>/<run-id>.records/`, beside its cursor."""
MEMORY_REF: Final = "refs/remotes/origin/fr"
"""Quiet's memory branch, `fr`, as last fetched: the artifacts live there."""
SWITCH_REF: Final = "refs/remotes/origin/fr-config"
"""The quiet switch (spec 2026-11-19-event-driven-a-la-carte R5): the remote configuration
branch `fr-config`, as last fetched, holding `SWITCH_SETTINGS`."""
SWITCH_SETTINGS: Final = ".fr/settings.yaml"
LEGACY_SWITCH_REF: Final = MEMORY_REF
"""Where an fr below S1 reads the switch: the root `settings.yaml` of `fr` (R6, R13). fr
reads it when `SWITCH_REF` holds no settings, and writes it in step with the new one until
the release R14's owed entry names."""
LEGACY_SWITCH_SETTINGS: Final = "settings.yaml"

ARTIFACT_ROOT: Final = "docs/fr"
"""The repo-relative root every fr artifact kind sits under (spec 2026-12-09-quiet-cutover
R47): tests, scripts and readers name it through this one constant."""
OLD_ARTIFACT_ROOT: Final = "docs/superpowers"
"""The root every artifact sat under before spec 2026-12-09-quiet-cutover R47. It never moves:
a frozen reader of an older shape (`fr.artifacts.matrix_fragments`) names it, never the live
`ARTIFACT_ROOT`, and `from_old_root` is the one map from it to the live root (R48)."""
_ACC = "docs/acceptance"

# (kind, repo-relative path, shell variable suffix). The ONE table: `KIND_DIRS` and the
# `fr settings paths` names are both derived from it.
_TABLE: Final[tuple[tuple[str, str, str], ...]] = (
    ("superpowers", ARTIFACT_ROOT, "SUPERPOWERS_DIR"),
    ("archive", f"{ARTIFACT_ROOT}/implemented", "ARCHIVE_DIR"),
    ("spec", f"{ARTIFACT_ROOT}/specs", "SPECS_DIR"),
    ("spec-archived", f"{ARTIFACT_ROOT}/implemented/specs", "ARCHIVED_SPECS_DIR"),
    ("epic", f"{ARTIFACT_ROOT}/epics", "EPICS_DIR"),
    ("epic-archived", f"{ARTIFACT_ROOT}/implemented/epics", "ARCHIVED_EPICS_DIR"),
    ("plan", f"{ARTIFACT_ROOT}/plans", "PLANS_DIR"),
    ("plan-archived", f"{ARTIFACT_ROOT}/implemented/plans", "ARCHIVED_PLANS_DIR"),
    ("plan-legacy-archived", f"{ARTIFACT_ROOT}/archived-plans", "LEGACY_ARCHIVED_PLANS_DIR"),
    ("spec-legacy-archived", f"{ARTIFACT_ROOT}/archived-specs", "LEGACY_ARCHIVED_SPECS_DIR"),
    ("journal", f"{ARTIFACT_ROOT}/journals", "JOURNALS_DIR"),
    ("journal-specs", f"{ARTIFACT_ROOT}/journals/specs", "SPEC_JOURNALS_DIR"),
    ("journal-plans", f"{ARTIFACT_ROOT}/journals/plans", "PLAN_JOURNALS_DIR"),
    ("journal-debug", f"{ARTIFACT_ROOT}/journals/debug", "DEBUG_JOURNALS_DIR"),
    ("journal-epics", f"{ARTIFACT_ROOT}/journals/epics", "EPIC_JOURNALS_DIR"),
    ("journal-archived", f"{ARTIFACT_ROOT}/implemented/journals", "ARCHIVED_JOURNALS_DIR"),
    (
        "journal-archived-specs",
        f"{ARTIFACT_ROOT}/implemented/journals/specs",
        "ARCHIVED_SPEC_JOURNALS_DIR",
    ),
    (
        "journal-archived-plans",
        f"{ARTIFACT_ROOT}/implemented/journals/plans",
        "ARCHIVED_PLAN_JOURNALS_DIR",
    ),
    (
        "journal-archived-debug",
        f"{ARTIFACT_ROOT}/implemented/journals/debug",
        "ARCHIVED_DEBUG_JOURNALS_DIR",
    ),
    (
        "journal-archived-epics",
        f"{ARTIFACT_ROOT}/implemented/journals/epics",
        "ARCHIVED_EPIC_JOURNALS_DIR",
    ),
    ("run", f"{ARTIFACT_ROOT}/runs", "RUNS_DIR"),
    ("run-archived", f"{ARTIFACT_ROOT}/implemented/runs", "ARCHIVED_RUNS_DIR"),
    ("change", f"{ARTIFACT_ROOT}/changes", "CHANGES_DIR"),
    ("usage", f"{ARTIFACT_ROOT}/usage", "USAGE_DIR"),
    ("usage-archived", f"{ARTIFACT_ROOT}/implemented/usage", "ARCHIVED_USAGE_DIR"),
    ("audit-archived", f"{ARTIFACT_ROOT}/implemented/audits", "ARCHIVED_AUDITS_DIR"),
    ("workflow", ".fr/workflows", "WORKFLOWS_DIR"),
    ("verification", ".fr/verifications", "VERIFICATIONS_DIR"),
    ("plan-config", ".fr/plan-config.yaml", "PLAN_CONFIG_FILE"),
    ("models", ".fr/models.yaml", "MODELS_FILE"),
    ("trackers", ".fr/trackers.yaml", "TRACKERS_FILE"),
    ("acceptance", _ACC, "ACCEPTANCE_DIR"),
    ("acceptance-fragment", f"{_ACC}/features", "ACCEPTANCE_FRAGMENTS_DIR"),
)

KIND_DIRS: Mapping[str, str] = MappingProxyType({k: rel for k, rel, _ in _TABLE})
"""kind -> repo-relative POSIX path. The same relative path under every placement."""

CONFIG_KINDS: Final = frozenset({"workflow", "verification", "models", "trackers", "plan-config"})
"""The `KIND_DIRS` rows that are repo CONFIGURATION (S1 R9): `.fr/<file>` in the
configuration space (`fr.config.space`), never below a feature root. `config_kind_path`
answers where."""

LEGACY_CONFIG: Final[Mapping[str, str]] = MappingProxyType(
    {
        "workflow": f"{OLD_ARTIFACT_ROOT}/workflows",
        "verification": f"{OLD_ARTIFACT_ROOT}/verifications",
        "plan-config": f"{OLD_ARTIFACT_ROOT}/plan-config.yaml",
        "models": f"{OLD_ARTIFACT_ROOT}/models.yaml",
        "trackers": f"{OLD_ARTIFACT_ROOT}/trackers.yaml",
    }
)
"""Where the configuration kinds lived before S1 (R9, R13): repo-relative, in the product
checkout. A reader finding a file only there uses it with a notice
(`fr.config.space.legacy`); `fr migrate artifacts --yes` moves it."""

EPIC_KINDS: Final = frozenset({"epic", "epic-archived", "journal-epics", "journal-archived-epics"})
"""The `KIND_DIRS` rows that live in the epic root under quiet and stealth (spec
2026-12-09-epics-off-repo R2): `kind_dir` answers `<root>/epics/<rel>` for them, never a
feature root."""

ARTIFACT_TREES: Final = (ARTIFACT_ROOT, _ACC)
"""The two repo-relative trees fr's artifacts live under."""
OWNED_TREES: Final = (ARTIFACT_ROOT, OLD_ARTIFACT_ROOT, _ACC)
"""Every repo-relative tree that is fr's: the two artifact trees and the old root an
unmigrated repo, or an old branch, still holds (spec 2026-12-09-quiet-cutover R48).
`placement_bound` reads it: the move carries every tracked file below the trees (R43),
`audits/`, `brainstorms/` and `debugging/` included, which no kind locates."""
FR_WRITTEN_BELOW_ROOT: Final = ("audits", "brainstorms", "debugging", "changes")
"""The folders below the artifact root that fr or its skills write and no kind locates: the
audit pages, brainstorm notes, debugging write-ups and the change fragment (spec
2026-12-09-quiet-cutover R54). Add a name here, once, when fr starts writing another."""
_OWN_BELOW_ROOT: Final = tuple(
    sorted(
        {
            rel.removeprefix(f"{ARTIFACT_ROOT}/").split("/", 1)[0]
            for rel in KIND_DIRS.values()
            if rel.startswith(f"{ARTIFACT_ROOT}/")
        }
        | set(FR_WRITTEN_BELOW_ROOT)
        | {rel.removeprefix(f"{OLD_ARTIFACT_ROOT}/") for rel in LEGACY_CONFIG.values()}
    )
)
OWNED_DIRS: Final = (
    OLD_ARTIFACT_ROOT,
    *(f"{ARTIFACT_ROOT}/{name}" for name in _OWN_BELOW_ROOT),
    _ACC,
)
"""What the stealth push's leak refusal (R24) claims (review p2-r2): the whole old root (no
target keeps a `docs/superpowers` of its own), every folder or file fr writes below the new
root (`KIND_DIRS`, `FR_WRITTEN_BELOW_ROOT`, the configuration kinds' names), and
`docs/acceptance`. Not the whole new root: `docs/fr/` is also where a French-language target
keeps its own docs, and a path fr never writes there (`docs/fr/index.md`) is the target's.
Each entry is a folder or a file: a reader matches `entry` itself and `entry/...`."""


def from_old_root(rel: str) -> str | None:
    """*rel* (repo-relative, POSIX) below `OLD_ARTIFACT_ROOT`, spelled below `ARTIFACT_ROOT`
    instead; None when *rel* is not the old root or below it (spec 2026-12-09-quiet-cutover
    R48). The ONE map from the old root's name to the new one: the view, a run cursor's
    `emitted` paths, an acceptance level ref and the root rename all read through it."""
    if rel == OLD_ARTIFACT_ROOT:
        return ARTIFACT_ROOT
    head = f"{OLD_ARTIFACT_ROOT}/"
    return f"{ARTIFACT_ROOT}/{rel.removeprefix(head)}" if rel.startswith(head) else None


def to_old_root(rel: str) -> str | None:
    """The inverse of `from_old_root`: *rel* below `ARTIFACT_ROOT`, spelled below the old
    root; None when it is not below the live root."""
    if rel == ARTIFACT_ROOT:
        return OLD_ARTIFACT_ROOT
    head = f"{ARTIFACT_ROOT}/"
    return f"{OLD_ARTIFACT_ROOT}/{rel.removeprefix(head)}" if rel.startswith(head) else None


_SHELL_NAMES: Final[Mapping[str, str]] = MappingProxyType({k: f"FR_{v}" for k, _, v in _TABLE})


def _known(kind: str, table: Mapping[str, str]) -> str:
    try:
        return table[kind]
    except KeyError:
        raise KeyError(
            f"unknown artifact kind {kind!r} (known: {', '.join(sorted(KIND_DIRS))})"
        ) from None


def shell_name(kind: str) -> str:
    """The `fr settings paths --shell` variable for *kind* (`plan` -> `FR_PLANS_DIR`)."""
    return _known(kind, _SHELL_NAMES)


@dataclass(frozen=True)
class ArtifactSpace:
    """Where one checkout's artifacts live: the placement, its root, and (outside
    `repo`) the feature whose root below it this checkout writes."""

    placement: str
    root: Path
    feature: str | None = None
    refused: str | None = field(default=None, compare=False)
    """Why fr writes nothing here (the branch is not in the clean layout, spec
    2026-12-12-fr-branch-layout R19): raised by whoever asks for a place in it."""

    @property
    def checkout(self) -> Path:
        """Git checkout to lock and publish, even before the first target file exists."""
        if self.placement == STEALTH:
            from fr.placement.stealth import tracking_root

            return tracking_root(self)
        return self.root

    def usable(self) -> ArtifactSpace:
        """This space, or `SettingsError` saying why nothing is written in it."""
        if self.refused is not None:
            from fr.settings import SettingsError

            raise SettingsError(self.refused)
        return self


def feature_root(space: ArtifactSpace) -> Path:
    """The directory of the space's feature: the root itself under `repo` and where the
    checkout writes no feature."""
    if space.placement == REPO or space.usable().feature is None:
        return space.root
    from fr.artifacts.layout import layout_of

    return layout_of(space).emitted("")


def artifact_root(repo_root: Path) -> Path:
    """The directory the repo-relative layout hangs from for the checkout at
    *repo_root*: its toplevel under `repo`, this feature's root in the `fr` worktree
    under quiet. `artifact_root(root) / RUNS_REL` is how a module holding a relative
    constant asks the resolver."""
    from fr.placement.modes import is_reading

    root = Path(repo_root)
    return feature_root(read_space(root) if is_reading() else space_for(root))


def emitted_path(repo_root: Path, rel: str, *, layout: Layout | None = None) -> Path:
    """The file or directory a run cursor's `emitted` spec or plan names, for the checkout
    at *repo_root* (or in *layout*). A run records it as its layout names it, so the layout
    resolves it, never the product checkout, which under quiet or stealth holds no fr artifact
    (R1, R23)."""
    if layout is not None:
        return layout.emitted(rel)
    from fr.artifacts.layout import layout_for

    return layout_for(Path(repo_root)).emitted(rel)


PLAN_HOME_KINDS: Final = ("plan", "plan-archived", "plan-legacy-archived")
"""The directories a plan folder sits directly below, live or archived."""


PLANS_FOLDER: Final = "plans"
"""Where a feature of the clean layout keeps its plans."""


def plan_layout_root(plan_dir: Path) -> Path | None:
    """The artifact root *plan_dir* hangs from, read from the layout alone: when it sits
    directly below a plans directory (`<root>/<plans dir>/<slug>`), `<root>`, else None.
    No placement read: in the clean layout of a quiet or stealth branch a plan is at
    `features/<YYYY-MM>/<name>/plans/<plan>`, and its feature's directory is named by that
    path alone."""
    from fr.artifacts.clean_names import split_id

    parent = Path(plan_dir).parent
    above = parent.parent
    if (
        parent.name == PLANS_FOLDER
        and above.parent.parent.name == FEATURES_DIR
        and split_id(f"{above.parent.name}-{above.name}") is not None
    ):
        return above
    for kind in PLAN_HOME_KINDS:
        rel = Path(KIND_DIRS[kind]).parts
        if len(parent.parts) > len(rel) and parent.parts[-len(rel) :] == rel:
            return Path(*parent.parts[: -len(rel)])
    return None


def plan_id(plan_dir: Path) -> str:
    """The id of the plan in *plan_dir*: its folder's name, and in the clean layout of a quiet
    or stealth branch `<feature id>--<folder>`. By the path alone, like `plan_layout_root`:
    the plan may be another feature's, or in a copy of a commit."""
    from fr.artifacts.clean_names import RUN_SEPARATOR, split_id

    root = plan_layout_root(plan_dir)
    name = Path(plan_dir).name
    if root is None or root.parent.parent.name != FEATURES_DIR:
        return name
    fid = f"{root.parent.name}-{root.name}"
    return name if split_id(fid) is None else f"{fid}{RUN_SEPARATOR}{name}"


def spec_id(spec: Path) -> str:
    """The id of the spec in the file *spec*, which its journal and its rows are named for: the
    file's name without `-design`, and in the clean layout, where every spec's file has one
    name, the id of its feature. By the path alone, like `plan_id`."""
    from fr.artifacts.clean_layout import feature_at

    found = feature_at(Path(spec).parent)
    return found[1] if found is not None else Path(spec).stem.removesuffix("-design")


def product_checkout_for(layout_root: Path, toplevel: Path) -> Path | None:
    """The product checkout whose artifact root is *layout_root*, a quiet or stealth
    feature root below *toplevel* (the `fr` worktree or tracking clone holding it), or
    None when none can be named. A plan there belongs to that checkout: its repo
    configuration, its acceptance fold and its placement are read from it, never from
    the `fr` worktree, whose own space names no feature.

    Candidates, each confirmed by asking its own space (never guessed from a name): the
    checkout `FR_REPO_ROOT` or the working directory sits in, then (quiet) every
    workspace the repository's isolation states record, since the `fr` worktree shares
    the product repository's git dir. A stealth tracking clone is a separate repository,
    so only the first two can name its checkout."""
    import os

    from fr.settings import SettingsError

    target = Path(layout_root).resolve()
    top = Path(toplevel).resolve()

    def confirms(cand: Path) -> bool:
        try:
            return feature_root(space_for(cand, create=False)).resolve() == target
        except SettingsError, OSError, ValueError:
            return False

    # gh#1438: every parse searched every recorded workspace. A checkout already named in
    # this process is re-confirmed by its own space (one read) before the search.
    cached = _CHECKOUT_CACHE.get((target, top))
    if cached is not None:
        if cached.is_dir() and confirms(cached):
            return cached
        _CHECKOUT_CACHE.pop((target, top), None)

    def candidates() -> Iterator[Path]:
        env = os.environ.get("FR_REPO_ROOT")
        here: list[Path] = []
        starts = [Path(env)] if env else []
        try:
            starts.append(Path.cwd())
        except OSError:
            pass  # a deleted working directory names no checkout (review F7)
        for start in starts:
            try:
                cur = start.resolve()
            except OSError:
                continue
            while True:
                if (cur / ".git").exists():
                    here.append(cur)
                    yield cur
                    break
                if cur.parent == cur:
                    break
                cur = cur.parent
        # The workspaces the repository's isolation states record: the `fr` worktree's
        # (quiet: it shares the product's git dir), then this checkout's (stealth: the
        # tracking clone is another repository, but the base clone records them).
        for root in (top, *here):
            yield from (Path(w) for w in _recorded_states(root))

    seen: set[Path] = set()
    for cand in candidates():
        cand = cand.resolve()
        if cand in seen or cand == top or not cand.is_dir():
            continue
        seen.add(cand)
        if confirms(cand):
            _CHECKOUT_CACHE[(target, top)] = cand
            return cand
    return None


_CHECKOUT_CACHE: dict[tuple[Path, Path], Path] = {}
"""`product_checkout_for`'s named checkouts, per (feature root, toplevel), this process.
Only a checkout that was named is kept, and each use re-confirms it; a miss is searched
again, so a workspace brought up later in the process is found."""


def clear_checkout_cache() -> None:
    """Forget every product checkout `product_checkout_for` named (tests)."""
    _CHECKOUT_CACHE.clear()


class AmbiguousArtifactError(Exception):
    """More than one feature root holds the artifact a lookup asked for."""


def config_kind_path(product: Path, kind: str) -> Path:
    """Where configuration kind *kind* (`CONFIG_KINDS`) lives for the product checkout
    *product*: `<configuration space>/.fr/<file>` (S1 R9), under every placement."""
    from fr.config.space import config_space

    if kind not in CONFIG_KINDS:
        raise KeyError(f"{kind!r} is not repo configuration (known: {sorted(CONFIG_KINDS)})")
    return config_space(Path(product)).dir.parent / KIND_DIRS[kind]


def below(root: Path, kind: str) -> Path:
    """*kind*'s directory directly below *root*, with NO placement read. For a root that
    already is an artifact root by construction (a feature root, an exported tree, the
    root an artifact's own path names), or a reader of the product checkout's OWN git
    tree, comparing it with its own history (which under quiet holds no fr artifact,
    R23). Every other caller asks `artifact_root` (the tripwire holds the line)."""
    return Path(root) / _known(kind, KIND_DIRS)


def feature_id(branch: str) -> str:
    """The feature id of *branch*: fr's isolation branch slug (`feat/a-b` -> `feat__a-b`)."""
    from fr.isolation import types

    return types.branch_slug(branch)


_SAFE_FEATURE_ID: Final = re.compile(r"[A-Za-z0-9._-]+")
_REF_FORBIDDEN: Final = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]")


def unsafe_branch(branch: str) -> str | None:
    """Why *branch* cannot name a feature root, or None. The rules of `git
    check-ref-format --branch` that a pure check can hold (no process: this runs on every
    quiet or stealth lookup): not empty, not `-`-led, no `..`, no `@{`, no control or
    special character, no empty, `.`-led or `.lock` component, no leading or trailing
    `/`, no trailing `.`, and not `@` alone."""
    if not branch or branch == "@" or branch.startswith(("-", "/")) or branch.endswith(("/", ".")):
        return "empty, `@`, or a leading `-`/`/`, or a trailing `/`/`.`"
    if ".." in branch or "@{" in branch or _REF_FORBIDDEN.search(branch):
        return "it holds `..`, `@{`, a space, a control character or one of ~^:?*[\\"
    for part in branch.split("/"):
        if not part or part.startswith(".") or part.endswith(".lock"):
            return "a path component is empty, starts with `.` or ends with `.lock`"
    return None


def checked_feature_id(branch: str) -> str:
    """*branch*'s feature id, refused (`SettingsError`) unless it is a safe single path
    segment: the branch passes `unsafe_branch`, and its id matches `[A-Za-z0-9._-]+` and
    is not all dots. The ONE check every quiet, stealth, merged and move path takes
    before a feature id names a directory: a branch is repo content (a run cursor names
    it), so a crafted one must never reach a path outside `features/<id>/`. (The id is
    not injective, gh#1419; that is refused elsewhere, not here.)"""
    from fr.settings import SettingsError

    why = unsafe_branch(branch) if isinstance(branch, str) else "not a string"
    fid = feature_id(branch) if why is None else ""
    if why is None and (not _SAFE_FEATURE_ID.fullmatch(fid) or not fid.strip(".")):
        why = f"its feature id {fid!r} is not one safe path segment"
    if why is not None:
        raise SettingsError(f"branch {branch!r} cannot name a feature root: {why}")
    return fid


def _common_dir(repo_root: Path) -> Path | None:
    """The repository's common git dir, read from the filesystem (no subprocess: this
    runs on every artifact lookup), or None outside a git checkout."""
    dot = repo_root / ".git"
    if dot.is_dir():
        git_dir = dot
    elif dot.is_file():
        try:
            line = dot.read_text().strip()
        except OSError:
            return None
        if not line.startswith("gitdir:"):
            return None
        git_dir = (repo_root / line.removeprefix("gitdir:").strip()).resolve()
    else:
        return None
    common = git_dir / "commondir"
    if common.is_file():
        try:
            return (git_dir / common.read_text().strip()).resolve()
        except OSError:
            return None
    return git_dir


def _marker_placement(repo_root: Path) -> str | None:
    """The placement this workspace's `.fr-isolation` marker recorded at `up` (R23
    "sticky"), or None for no marker. A marker an older fr wrote without the key was
    written before quiet existed, so it recorded `repo` (review p3-r5): a workspace made
    before the switch appeared refuses rather than silently moving."""
    from fr.isolation.marker import MARKER, _read
    from fr.settings import SettingsError

    root = Path(repo_root)
    path = root / MARKER
    if not (path.exists() or path.is_symlink()):
        _refuse_a_lost_marker(root)
        return None
    # Review pr1431-r2: a marker that is there but cannot be validated is a refusal,
    # never "no marker", which would read a stealth workspace as `repo`.
    data = _read(root)
    if isinstance(data, str):
        raise SettingsError(
            f"{data}: fr cannot tell this workspace's placement from it, and will not guess "
            f"`repo`. {_REPAIR}"
        )
    placement = data.get("placement", REPO)
    if not isinstance(placement, str):
        raise SettingsError(
            f"the {MARKER} marker at {root} records a placement that is not a string "
            f"({placement!r}). {_REPAIR}"
        )
    return placement


_REPAIR: Final = (
    "Restore it with `fr isolation up --branch <branch>` (with `--stealth <repo>@<branch>` "
    "for a stealth run) from the base clone"
)

_STATE_CACHE: dict[tuple[str, int], dict[str, tuple[str, str, str | None]]] = {}
"""(state dir, its mtime) -> {resolved worktree: (placement, branch, tracking)}."""


def _recorded_states(root: Path) -> dict[str, tuple[str, str, str | None]]:
    """Every isolation state of the repo with a placement off the product branch, keyed
    by its resolved worktree path. Filesystem only (no git), cached on the directory's
    mtime: this runs on every artifact lookup in a checkout with no marker."""
    common = _common_dir(root)
    if common is None:
        return {}
    states = common / "fr" / "isolation"
    try:
        stamp = states.stat().st_mtime_ns
    except OSError:
        return {}
    key = (str(states), stamp)
    if key in _STATE_CACHE:
        return _STATE_CACHE[key]
    import json

    found: dict[str, tuple[str, str, str | None]] = {}
    for f in sorted(states.glob("*.json")):
        try:
            data = json.loads(f.read_text())
        except OSError, ValueError:
            continue
        if not isinstance(data, dict):
            continue
        placement, worktree = data.get("placement"), data.get("worktree")
        if placement in (QUIET, STEALTH) and isinstance(worktree, str):
            tracking = data.get("tracking")
            found[str(Path(worktree).resolve())] = (
                placement,
                str(data.get("branch", "")),
                tracking if isinstance(tracking, str) else None,
            )
    _STATE_CACHE.clear()
    _STATE_CACHE[key] = found
    return found


def _refuse_a_lost_marker(root: Path) -> None:
    """No marker: refuse when this checkout's isolation state records quiet or stealth
    (review pr1431-r2: `git clean -fdx` removes the excluded marker, and the state is
    the other record of the placement `up` chose); else there is no marker to speak of."""
    from fr.isolation.marker import MARKER
    from fr.placement.stealth import command_ref
    from fr.settings import SettingsError

    recorded = _recorded_states(root).get(str(root.resolve()))
    if recorded is None:
        return
    placement, branch, tracking = recorded
    stealth = f" --stealth {command_ref(tracking)}" if placement == STEALTH and tracking else (
        " --stealth <repo>@<branch>" if placement == STEALTH else ""
    )  # fmt: skip
    raise SettingsError(
        f"this workspace's {MARKER} marker is missing, and its isolation state records "
        f"placement {placement}: fr will not read it as `repo`. Restore the marker with "
        f"`fr isolation up --branch {branch}{stealth}` from the base clone, then run the "
        "command again"
    )


def sticky_refusal(recorded: str, current: str, source: str) -> SettingsError:
    """R23 "sticky": the placement a workspace recorded and the one the switch now names
    disagree. The one wording `space_for` and every other sticky check share; a drift,
    whose remedy is `fr placement migrate-branch`."""
    from fr.placement.drift import DriftError

    return DriftError(
        f"{source}: this workspace was set up under placement: {recorded}, but the "
        f"switch (origin/fr-config, or the old origin/fr) now says placement: {current} (the "
        "branch was deleted or renamed, or its settings changed). fr will not move a live "
        f"workspace between placements by itself: run `fr placement migrate-branch` in it to "
        f"move its artifacts (R28), restore the switch to placement: {recorded}, or finish this "
        "workspace and start the next one with `fr isolation up`"
    )


@dataclass(frozen=True)
class MovedSpace:
    """What an open `moved_space` answers for one product checkout."""

    product: Path
    space: ArtifactSpace
    checkout: Path
    """The checkout of the placement branch that the space is in; it is on no branch."""
    ref: str
    """The ref that the placement's pushed branch is known by, which *checkout* cannot say."""


_MOVED: ContextVar[MovedSpace | None] = ContextVar("fr_moved_space", default=None)


@contextmanager
def moved_space(product: Path, space: ArtifactSpace, checkout: Path, ref: str) -> Iterator[None]:
    """In this block, in this process, the artifacts of the product checkout *product* are in
    *space*, for readers and for writers: a private checkout of the placement branch, where an
    epic write is built and checked while other sessions use the shared one (spec
    2026-12-batch-epic-write-isolation). What finds an artifact starts from the product
    checkout, so nothing below has to be told of the move."""
    moved = MovedSpace(Path(product).resolve(), space, Path(checkout).resolve(), ref)
    token = _MOVED.set(moved)
    try:
        yield
    finally:
        _MOVED.reset(token)


def moved_of(product: Path) -> MovedSpace | None:
    """The open `moved_space` of the checkout *product*, or None."""
    moved = _MOVED.get()
    return moved if moved is not None and Path(product).resolve() == moved.product else None


def moved_holding(path: Path) -> MovedSpace | None:
    """The open `moved_space` whose checkout *path* is in, or None."""
    moved = _MOVED.get()
    if moved is None or not Path(path).resolve().is_relative_to(moved.checkout):
        return None
    return moved


def space_for(repo_root: Path, *, create: bool = True) -> ArtifactSpace:
    """The artifact space of the checkout at *repo_root*: the one it was moved to
    (`moved_space`), else its placement's own (`placement_space`)."""
    moved = moved_of(repo_root)
    return moved.space if moved is not None else placement_space(repo_root, create=create)


def placement_space(repo_root: Path, *, create: bool = True) -> ArtifactSpace:
    """The space that the placement of the checkout at *repo_root* names, a `moved_space` or
    not: for whoever asks about the shared checkout itself.

    Precedence: a stealth marker (R24: stealth is chosen per run and recorded in the
    workspace, so no command run there falls back to `repo`), then a valid `origin/fr`
    switch (quiet), then `repo`. A workspace whose marker recorded one placement while
    the switch now names another refuses, naming both (R23 "sticky").

    `create=False` only computes the space: the quiet fr worktree and branch are not
    created and the stealth tracking repo is not asked (`fr settings paths --no-create`,
    which the hooks and the OpenCode plugin call, review p6-r4)."""
    from fr.isolation.marker import MARKER
    from fr.placement.quiet import quiet_space, read_switch
    from fr.settings.load import unservable_placement

    root = Path(repo_root)
    marked = _marker_placement(root)
    if marked == STEALTH:
        from fr.placement.stealth import stealth_space

        return stealth_space(root, create=create)
    if marked is not None and marked not in (REPO, QUIET):
        raise unservable_placement(marked, str(root / MARKER))
    current = QUIET if read_switch(root) is not None else REPO
    if marked is not None and marked != current:
        raise sticky_refusal(marked, current, str(root / MARKER))
    if current == QUIET:
        return quiet_space(root, create=create)
    return ArtifactSpace(REPO, root, None)


@dataclass(frozen=True)
class SnapshotSource:
    """Where a `read_space` copy came from: its root, the git repository and ref it was
    read from, and the directory of that ref's tree its root stands for (empty under
    quiet, `<target>` under stealth)."""

    root: Path
    repo: Path
    ref: str
    base: str
    files: str = ""
    """The commit its files are from, when they are not those of *ref*: a checkout's, with what
    is not pushed yet (`fr.placement.unconverted`). What *ref* held is read from *ref*."""

    def rel(self, path: Path) -> str:
        """*path* (inside the copy) as a path of the ref's tree."""
        below = Path(path).resolve().relative_to(self.root).as_posix()
        below = "" if below == "." else below
        return f"{self.base}/{below}".strip("/") if self.base else below


_SOURCES: dict[Path, SnapshotSource] = {}
"""A materialised tree's resolved root -> where it came from."""
_SOURCE_IDS: dict[int, dict[tuple[int, int], SnapshotSource]] = {}
"""By root depth and directory identity, for a different spelling of the same copy.
The number of ancestor probes depends on the depths, not the number of copies."""


def register_source(source: SnapshotSource) -> None:
    """Remember where the copy at `source.root` came from."""
    info = source.root.stat()
    _SOURCES[source.root] = source
    _SOURCE_IDS.setdefault(len(source.root.parts), {})[info.st_dev, info.st_ino] = source


def snapshot_source(path: Path) -> SnapshotSource | None:
    """The `read_space` copy that holds *path*, or None when *path* is in no such copy:
    what lets a reader that asks git about a feature root (the fr commit a merged feature
    is frozen at) ask the placement repository, not the temporary copy."""
    if not _SOURCES:
        return None
    resolved = Path(path).resolve()
    for depth, identities in _SOURCE_IDS.items():
        below = len(resolved.parts) - depth
        if below < 0:
            continue
        root = resolved.parents[below - 1] if below else resolved
        if source := _SOURCES.get(root):
            return source
        try:
            info = root.stat()
            source = identities.get((info.st_dev, info.st_ino))
            if source is not None and root.samefile(source.root):
                # rel() and other readers take the suffix from this spelling.
                return replace(source, root=root)
        except OSError:
            continue
    return None


_ONE_READER_LAYOUT: ContextVar[dict[Any, Any] | None] = ContextVar(
    "fr_one_reader_layout", default=None
)
"""What `fr.placement.unconverted.reader_layout` answered in the open `one_reader_layout`."""


@contextmanager
def one_reader_layout() -> Iterator[Callable[[], None]]:
    """Every reader's layout asked for in this block is the first one's (gh#2177). A check that
    asks for it several times compares paths of one answer with paths of another; where a
    reader takes the branch from its ref, a fetch by another session between the two gives two
    copies, and every path of the second lies outside the first. Yields what forgets the
    answers so far, for a caller that has itself written below the root it reads."""
    if (held := _ONE_READER_LAYOUT.get()) is not None:
        yield held.clear
        return
    answers: dict[Any, Any] = {}
    token = _ONE_READER_LAYOUT.set(answers)
    try:
        yield answers.clear
    finally:
        _ONE_READER_LAYOUT.reset(token)


def held_reader_layouts() -> dict[Any, Any] | None:
    """The answers of the open `one_reader_layout`, or None outside one."""
    return _ONE_READER_LAYOUT.get()


def read_space(repo_root: Path) -> ArtifactSpace:
    """The artifact space a READER of the checkout at *repo_root* uses (spec
    2026-12-03-metadata-off-product-branch R24). It never creates a worktree. Under `repo`
    it is `space_for`. Under quiet and stealth it is where the reader's layout is
    (`fr.placement.unconverted.reader_layout`): the placement's own checkout when that is
    there, HEAD names a branch and it is in the clean layout, else a temporary copy of the
    branch, or of its conversion. A ref that was not fetched refuses, naming it and the fetch
    (`ViewUnreachable`). A writer keeps `space_for`."""
    root = Path(repo_root)
    placement = outside_repo(root)
    if placement is None:
        from fr.placement.quiet import unfetched_configuration

        if (problem := unfetched_configuration(root)) is not None:
            raise problem
        return space_for(root)
    from fr.placement.unconverted import reader_layout

    layout = reader_layout(root, placement)
    return ArtifactSpace(placement, layout.root, layout.own)


def live_space(repo_root: Path) -> ArtifactSpace | None:
    """The placement's own space for the checkout at *repo_root*, under quiet or stealth, when
    that checkout of the placement branch is there and HEAD names a branch; else None (and
    under `repo`). Nothing is created."""
    root = Path(repo_root)
    placement = outside_repo(root)
    from fr.placement.quiet import branch_of

    if placement is None or branch_of(root) is None:  # a detached HEAD names no feature
        return None
    return _existing(root, placement, lambda: space_for(root, create=False))


def is_snapshot(space: ArtifactSpace) -> bool:
    """Whether *space* is in a temporary copy of a branch (`read_space`): no writer may write
    into it, and nothing durable (a report) belongs there."""
    return space.placement != REPO and snapshot_source(space.root) is not None


def _existing(
    root: Path, placement: str, compute: Callable[[], ArtifactSpace]
) -> ArtifactSpace | None:
    """The space *compute* names when its root exists on disk, else None (its worktree
    was never made here, and a reader must not make it). A refusal while the placement's
    worktree IS here (R23's sticky refusal, an unservable placement, an owner that does not
    match) is raised, never read as "no worktree" (l-errors-r9): only its absence falls
    through to the snapshot."""
    from fr.settings import SettingsError

    try:
        space = compute()
    except SettingsError:
        if _placement_home(root, placement) is None:
            return None
        raise
    return space if space.root.is_dir() else None


def _placement_home(root: Path, placement: str) -> Path | None:
    """The placement's worktree for the checkout at *root* when it exists on disk: the
    quiet `fr` worktree, or the stealth tracking worktree. None when it does not."""
    if placement == QUIET:
        from fr.placement.quiet import worktree_path

        home = worktree_path(root)
    else:
        from fr.placement import stealth

        found = stealth.marker_tracking(root)
        if found is None:
            return None
        home = stealth.worktree_path(root, found[0])
    return home if (home / ".git").exists() else None


def epic_read_root(repo_root: Path) -> Path:
    """The epic root a READER of the checkout at *repo_root* opens (spec
    2026-12-09-epics-off-repo R7): `<reader space root>/epics` under quiet and stealth
    (`read_space`: it never creates a worktree, and a detached checkout reads the
    snapshot, which carries `epics/`), the toplevel under `repo`."""
    space = read_space(Path(repo_root))
    return space.root if space.placement == REPO else space.root / EPIC_ROOT_DIR


def epic_write_root(repo_root: Path) -> Path:
    """The epic root a WRITER of the checkout at *repo_root* writes (R2, R3):
    `<writer space root>/epics` under quiet and stealth (`space_for`), the toplevel under
    `repo`. Every write below it goes through `fr.epic.root.commit_epic`."""
    space = space_for(Path(repo_root))
    return space.root if space.placement == REPO else space.root / EPIC_ROOT_DIR


def outside_repo(repo_root: Path) -> str | None:
    """`quiet` or `stealth` when the checkout's artifacts live off its product branches,
    None under `repo`. Reads the marker and the switch only: no worktree is created and
    no tracking repo asked, so a writer can refuse BEFORE it writes."""
    root = Path(repo_root)
    if _marker_placement(root) == STEALTH:
        return STEALTH
    from fr.placement.quiet import read_switch

    return QUIET if read_switch(root) is not None else None


def control_character(text: str) -> bool:
    """Whether *text* holds a character that ends a line, a field or the display's state (a
    newline, a tab, an escape): no name of an fr artifact does, and a name that does can read as
    two where names are listed by lines. A letter of any script is none."""
    return any(unicodedata.category(c) == "Cc" for c in text)


def placement_bound(rel: str) -> bool:
    """Does the repo-relative path (or glob) *rel* name a placement-bound fr artifact?
    `docs/fr/**`, the old root `docs/superpowers/**` and `docs/acceptance/**` are, except
    the configuration kinds' old paths (`LEGACY_CONFIG`, read in the product checkout until
    they move); repo configuration elsewhere (`.devcontainer/`, `.claude/`, `.fr/`) is not."""
    rel = rel.removeprefix("./")
    for own in LEGACY_CONFIG.values():
        if rel == own or rel.startswith(f"{own}/"):
            return False
    return any(rel == root or rel.startswith(f"{root}/") for root in OWNED_TREES)


def closed_out(records: str | None) -> bool:
    """Whether a feature's merge records hold a `closeout: true` one: frozen history (spec
    2026-12-09-epics-off-repo R13). Records that cannot be read say nothing is closed out, so
    the feature stays in scope for validation."""
    if records is None:
        return False
    from fr.placement.merged import parse_cache

    parsed, notice = parse_cache(records)
    return notice is None and any(r.closeout for r in parsed)


def repo_glob(kind: str, pattern: str) -> str:
    """A glob below *kind*'s directory under the `repo` placement, relative to the
    toplevel (`repo_glob("plan", "*/_meta.yaml")`): how `fr.artifacts.registry` builds
    each `ArtifactKind.locator`, which is the resolver's `repo` output (§3.E)."""
    return f"{_known(kind, KIND_DIRS)}/{pattern}"
