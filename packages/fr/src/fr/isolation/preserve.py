"""Preserve fr's own records across a worktree teardown (#575, spec §3.D).

A run cursor lives INSIDE its workspace, usually uncommitted, so a `down
--force` used to take the run with it. This module keeps a copy beside the
isolation state, in the repo's git common dir — repo-scoped, reachable from
every worktree and from gc's host-wide sweep through `state.repo_root`:

    <git-common-dir>/fr/preserved/<sanitized-branch>/
      teardown.json   # the tombstone — written only after a VERIFIED removal
      files/<repo-relative path>
      staging/        # stage()'s copies until commit() promotes them
        stage.json    # what was staged, and whether removal was attempted
        files/<repo-relative path>

Two-phase by design: `stage` copies before anything is destroyed (and raises
if it cannot, so the down aborts with the workspace intact); `commit` records
the teardown only once the worktree is verifiably gone. Between the two,
`mark_removal_attempted` flips `stage.json`, and from then on staging/ is the
ONLY copy of what the removal may already have destroyed: it is never wiped,
a retry merges into it, and `restore` points at it if nothing promoted it
(phase-4 review p4-f2/f4).

`restore` runs when `up` CREATES a worktree for an EXISTING branch, never when
it reuses one or cold-starts a new branch of the same name (p4-f5). It is
guarded: nothing is restored onto a branch that does not descend from the
torn-down head (or whose head is gone, p4-f8), and a file changed since is a
reported conflict, never overwritten. A tombstone that was restored is
history: the next teardown starts a fresh one (p4-f1).

INVARIANT (p4-n7): NOTHING deletes preserved data unless its tombstone carries
`restored_at`. Preserved data is a tombstone and the `files/` it lists. Every
other "start fresh" — a declined restore, a lineage break, a null prior head —
MOVES the whole prior record aside to `<branch>@<UTC>/` with the reason
stamped (`_set_aside`), never deletes it. The only other removals are of
copies that are not preserved data: a staging/ written before any removal was
attempted (the tree it copied is intact), and a staging/ whose every needed
copy was promoted before the tombstone naming them was written.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any, TypeGuard

import yaml

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.layout import Layout, layout_for, layout_over, repo_rel
from fr.artifacts.paths import KIND_DIRS
from fr.isolation.types import (
    IsolationError,
    IsolationState,
    _git_common_dir,
    _sanitize,
    state_dir,
)

Runner = Callable[..., "subprocess.CompletedProcess[str]"]

RECORDS_PREFIX = f"{KIND_DIRS['superpowers']}/"


def _in(root: Path, kind: str, name: str = "") -> Path:
    """*kind*'s artifact in *root*, a workspace's own checkout, laid out as `repo` has it."""
    return layout_over(Path(root), "repo").path(kind, name)


TOMBSTONE = "teardown.json"
STAGE_JSON = "stage.json"
VERSION = 1
NO_PRESERVE = "--no-preserve"
# Never copied from inside an ignored match, and a cap on what ignored files
# may add in total — an ignored tree is often a cache, not a record (p4-n6).
CACHE_DIRS = frozenset(
    {".venv", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
)
IGNORED_CAP_BYTES = 50 * 1024 * 1024


# ------------------------------------------------------------------ records


@dataclass(frozen=True)
class BranchRun:
    """One run file of this branch, as far as raw YAML can tell."""

    id: str
    cursor: str
    active: bool
    file: str  # repo-relative
    unreadable: bool = False
    # The first step with state `running`, itself or through a unit (`None`: none).
    running_step: str | None = None

    @property
    def running(self) -> bool:
        """Work may be in flight: a step or unit `running`, or a file fr cannot
        read (unknown is not finished). `pending` and `blocked` are not running."""
        return self.unreadable or self.running_step is not None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "cursor": self.cursor,
            "active": self.active,
            "file": self.file,
        }
        if self.unreadable:
            out["unreadable"] = True
        return out

    @classmethod
    def from_json(cls, data: Any) -> BranchRun | None:
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            return None
        return cls(
            id=data["id"],
            cursor=str(data.get("cursor") or "?"),
            active=bool(data.get("active", True)),
            file=str(data.get("file") or ""),
            unreadable=bool(data.get("unreadable", False)),
        )


@dataclass(frozen=True)
class PreservedFile:
    path: str  # repo-relative
    base_blob: str | None  # HEAD blob at teardown; None when untracked there
    # False only for a run file copied although it is committed and unchanged
    # (p4-f3): kept so a restore has it, but alone it is no reason for a tombstone.
    changed: bool = True


@dataclass
class PreserveRecord:
    """What `stage` copied, awaiting `commit` after the verified removal."""

    root: Path  # preserved dir for this branch
    branch: str
    worktree: Path
    head: str | None
    runs: list[BranchRun] = field(default_factory=list)
    files: list[PreservedFile] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # non-regular entries (p4-f7)

    @property
    def staging(self) -> Path:
        return self.root / "staging"

    @property
    def worthwhile(self) -> bool:
        """A tombstone is written only for a changed file, a deletion or an
        ACTIVE run — never for a clean down or a gc reap (p4-f11)."""
        return (
            any(f.changed for f in self.files)
            or bool(self.deleted)
            or any(r.active for r in self.runs)
        )

    def unpreserved_runs(self) -> list[str]:
        """Active runs whose file did not make it into the record (p4-f3)."""
        copied = {f.path for f in self.files}
        return [r.id for r in self.runs if r.active and r.file not in copied]


@dataclass
class TeardownReport:
    """What `down` ended and where its record went (spec §3.D.3)."""

    branch: str = ""
    preserved_dir: Path | None = None
    ended_runs: list[tuple[str, str]] = field(default_factory=list)
    # Why nothing was preserved, when something should have been: NO_PRESERVE,
    # or a failed commit naming the staging dir that still holds the copies.
    reason: str | None = None
    preserved_files: int = 0
    skipped: list[str] = field(default_factory=list)
    unpreserved_runs: list[str] = field(default_factory=list)
    superseded: list[str] = field(default_factory=list)


@dataclass
class RestoreResult:
    restored: list[str] = field(default_factory=list)
    # Recorded deletions still present in the checkout: reported, never
    # re-applied — restore never deletes (p4-d1).
    not_redeleted: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    refused: str | None = None  # the notice, when a guard declined to restore


# ------------------------------------------------------------ run discovery


def _unreadable(run: str, path: Path, root: Path) -> BranchRun:
    return BranchRun(id=run, cursor="?", active=True, file=_rel(path, root), unreadable=True)


def _rel(path: Path, worktree: Path) -> str:
    try:
        return path.relative_to(worktree).as_posix()
    except ValueError:
        return str(path)


def _running_step(steps: dict[Any, dict[str, Any]]) -> str | None:
    for name, step in steps.items():
        units = step.get("units")
        in_units = isinstance(units, dict) and any(
            isinstance(u, dict) and u.get("state") == "running" for u in units.values()
        )
        if step.get("state") == "running" or in_units:
            return str(name)
    return None


def running_hold(runs: list[BranchRun]) -> str | None:
    """Why gc must keep a workspace: `run <id> step <step> is running`, or the
    unreadable file's own line (R9). `None` when no run is running."""
    for r in runs:
        if r.unreadable:
            return f"run {r.id} is unreadable ({r.file})"
        if r.running_step is not None:
            return f"run {r.id} step {r.running_step} is running"
    return None


def _listing_failure(root: Path) -> str | None:
    """Why the runs dir below *root* exists and cannot be listed, else None. An absent dir
    is no cursor; `Path.glob`, which `branch_runs` lists with, reads an unlistable one as
    empty, i.e. "nothing running" (l-security-r2)."""
    runs = _in(root, "run")
    try:
        os.listdir(runs)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return f"{runs} cannot be listed: {exc.strerror or exc}"
    return None


def gc_run_hold(worktree: Path, branch: str) -> str | None:
    """Why gc must keep the workspace at *worktree* (R9), under every placement, or None.

    The run cursors live at the placement's own artifact root (l-security-r1): the
    worktree itself under `repo`, the branch's feature in the repo's `fr` worktree under
    quiet, or in the stealth tracking clone (`fr.artifacts.paths.space_for`, computed with
    `create=False`, so gc never creates a quiet worktree). Both that and the worktree
    are read, and either one running, unreadable or unlistable keeps it. Fail closed: a
    placement that cannot be resolved (the error, e.g. a lost marker whose state records
    quiet), a non-`repo` root that is absent, and a feature that cannot be told or listed are
    `run cursor location unknown`."""
    from fr.artifacts.paths import REPO, space_for

    wt = Path(worktree)
    try:
        space = space_for(wt, create=False)
        if space.placement != REPO:
            if not space.root.is_dir():
                return (
                    f"run cursor location unknown (the {space.placement} root {space.root} is "
                    "absent)"
                )
            layout = layout_for(wt, read_only=True)
            _own_files(layout)
            if (hold := running_hold(_own_runs(layout, branch))) is not None:
                return hold
    except Exception as exc:  # any failure is unknown, and unknown keeps it (fail closed)
        return f"run cursor location unknown ({exc})"
    if (failed := _listing_failure(wt)) is not None:
        return f"run cursor location unknown ({failed})"
    return running_hold(branch_runs(wt, branch))


def _own_files(layout: Layout) -> list[Path]:
    """Every file of the features that the checkout of *layout* writes. A directory that
    cannot be listed raises."""
    return [
        Path(at) / name
        for fid in layout.own_parts
        if (top := layout.emitted("", feature=fid)).exists()
        for at, _, names in os.walk(top, onerror=_raise)
        for name in names
    ]


def _own_runs(layout: Layout, branch: str) -> list[BranchRun]:
    """*branch*'s runs in those features."""
    return [run for fid in layout.own_parts for run in _feature_runs(layout, fid, branch)]


def _feature_runs(layout: Layout, fid: str, branch: str) -> list[BranchRun]:
    """*branch*'s runs in the feature *fid*: a cursor's `run:` is its id only where the layout
    files that id at the cursor's own path (#2046)."""
    from fr.artifacts.layout import names_run

    def names(served: str, field: object) -> bool:
        return names_run(layout, served, field, feature=fid)

    return _runs_in(layout.held("run", feature=fid), layout.root, branch, names)


def _raise(exc: OSError) -> None:
    """`os.walk`'s `onerror`: an unlistable directory is unknown, never empty (l-security-r2)."""
    raise exc


def gc_root_hold(worktree: Path, branch: str) -> str | None:
    """Why gc must not read *branch*'s landed content as finished work (gh#2018), or None.

    Under quiet and stealth the feature's spec, journals and plan live on the placement
    branch, where the product branch's diff cannot show them: a design session's product
    branch has nothing at all. A feature that holds files keeps the workspace until a run of the
    branch is there with every step done, and one of them names the spec, when it has a spec or
    a spec journal: one that no run names is a later design. What cannot be resolved keeps it
    too."""
    from fr.artifacts.layout import FEATURE_FILE
    from fr.artifacts.paths import REPO, space_for

    try:
        if space_for(Path(worktree), create=False).placement == REPO:
            return None
        layout = layout_for(Path(worktree), read_only=True)
        if all(p.name == FEATURE_FILE for p in _own_files(layout)):
            return None  # a branch that has its name on the placement branch, and nothing yet
        runs = _own_runs(layout, branch)
        at = layout.emitted("", feature=layout.own_parts[0])
        named = any(_names_spec(layout.root / r.file) for r in runs)
        designs = [
            path for fid in layout.own_parts for kind in ("spec", "journal-specs")
            for path in layout.held(kind, feature=fid).values()
        ]  # fmt: skip
    except Exception as exc:  # unknown keeps it, as in `gc_run_hold`
        return f"feature root unknown ({exc})"
    if not runs or any(r.active for r in runs):
        return f"{at} holds the feature's artifacts, and no finished run covers them"
    if designs and not named:
        return f"{at} holds {', '.join(p.name for p in designs)}, which no finished run names"
    return None


def _names_spec(cursor: Path) -> bool:
    """Whether a step of the run at *cursor* recorded the spec it wrote."""
    steps = yaml.safe_load(cursor.read_text())["steps"]
    return any("spec" in (step.get("emitted") or {}) for step in steps.values())


def branch_runs(worktree: Path, branch: str) -> list[BranchRun]:
    """This branch's run files under `docs/fr/runs/`, read with plain
    `yaml.safe_load` — never the live `extra="forbid"` model, so an old stamp or
    a half-written file still reads. NEVER raises.

    Kept: files whose `branch:` equals `branch` (a checkout carries other
    branches' finished runs — not this workspace's). A file that cannot be read
    or parsed, or is not shaped like a run (no mapping, no `branch`, `steps` not
    a mapping), is kept as active and `unreadable`: unknown is not "finished".
    """
    try:
        paths = sorted(_in(Path(worktree), "run").glob("*.yaml"))
    except OSError:
        return []
    return _runs_in({p.stem: p for p in paths}, Path(worktree), branch)


def _same_name(served: str, field: object) -> bool:
    """Under `repo` a cursor's one name is its file's."""
    return field == served


def _runs_in(
    cursors: Mapping[str, Path],
    root: Path,
    branch: str,
    names: Callable[[str, object], bool] = _same_name,
) -> list[BranchRun]:
    """`branch_runs` of *cursors* (the name the layout serves it by -> file), which are below
    *root*. A run's id is its cursor's `run:` only where *names* says the layout files that id at
    the same path, else the served name: a cursor that names another run never holds it
    (`fr.run.cursors.checked_run_id`, #2046)."""
    from fr.run.cursors import checked_run_id

    runs: list[BranchRun] = []
    for name, path in cursors.items():
        try:
            data = yaml.safe_load(path.read_text())
        except Exception:
            runs.append(_unreadable(name, path, root))
            continue
        if not isinstance(data, dict) or "branch" not in data:
            runs.append(_unreadable(name, path, root))
            continue
        if data.get("branch") != branch:
            continue
        steps = data.get("steps")
        if not isinstance(steps, dict) or not all(isinstance(s, dict) for s in steps.values()):
            runs.append(_unreadable(name, path, root))
            continue
        run_id = data.get("run")
        cursor = data.get("cursor")
        runs.append(
            BranchRun(
                id=checked_run_id(name, run_id, partial(names, name)),
                cursor=cursor if isinstance(cursor, str) and cursor else "?",
                active=any(s.get("state") != "done" for s in steps.values()),
                file=_rel(path, root),
                running_step=_running_step(steps),
            )
        )
    return runs


def runs_line(runs: list[BranchRun]) -> str:
    """`holds run <id> at step <cursor>`, one line per ACTIVE run ('' if none)."""
    lines = []
    for r in runs:
        if not r.active:
            continue
        line = f"holds run {r.id} at step {r.cursor}"
        if r.unreadable:
            line += f" (unreadable run file {r.file})"
        lines.append(line)
    return "\n".join(lines)


def name_runs(runs: list[BranchRun], refusal: str, branch: str) -> str:
    """Prefix a refusal with the active runs it would end (spec §3.D.1), as a
    sentence with the branch as its subject — `isolation: <b> holds active run
    <id> (at step <s>) — tearing it down ends that run here`. The one helper
    both `_down_worktree_tail` and `down_refusal` go through. `runs_line` stays
    bare: in the `down --all` listing the branch is already the row's subject."""
    lines = []
    for r in runs:
        if not r.active:
            continue
        where = f"at step {r.cursor}"
        if r.unreadable:
            where += f", unreadable run file {r.file}"
        lines.append(
            f"isolation: {branch} holds active run {r.id} ({where}) — "
            "tearing it down ends that run here"
        )
    return "\n".join([*lines, refusal])


# ------------------------------------------------------------------ storage


def preserved_dir(repo_root: Path, branch: str) -> Path:
    """Keyed on the WORKSPACE's repo (`state.repo_root`), never the caller's:
    gc sweeps other repos' workspaces from whichever repo triggered it."""
    return _git_common_dir(repo_root) / "fr" / "preserved" / _sanitize(branch)


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text())
    except OSError, ValueError:
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe(path: Any) -> TypeGuard[str]:
    """A repo-relative path under docs/fr/ that cannot escape the
    worktree — anything else read from disk is refused (p4-f15)."""
    if not isinstance(path, str) or not path.startswith(RECORDS_PREFIX):
        return False
    p = PurePosixPath(path)
    return not p.is_absolute() and ".." not in p.parts


# -------------------------------------------------------------------- stage


def _porcelain(run: Runner, worktree: Path) -> list[tuple[str, str, str | None]] | None:
    """(XY, path, rename-source) per `git status --porcelain=v1 -z -uall
    --ignored=matching` entry under docs/fr/ — ignored entries too, so
    a gitignored cursor is not silently left behind (p4-f3). None when git
    status fails (the caller falls back to a git-less copy, p4-f10)."""
    try:
        # spec 2026-12-02-test-flakes R1: a background sweep must not take a
        # workspace's index lock
        res = run(
            [
                "git",
                "--no-optional-locks",
                "status",
                "--porcelain=v1",
                "-z",
                "-uall",
                "--ignored=matching",
                "--",
                RECORDS_PREFIX.rstrip("/"),
            ],
            cwd=worktree,
        )
    except UnicodeDecodeError as e:
        raise IsolationError(
            f"could not read {worktree}'s changes under {KIND_DIRS['superpowers']}/ (a path git "
            f"reports is not UTF-8: {e}) — nothing was torn down. Rename it and retry, or "
            "discard fr's records with `fr isolation down --force --no-preserve`."
        ) from e
    if res.returncode != 0:
        return None
    tokens = (res.stdout or "").split("\0")
    out: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if len(tok) < 4:
            continue
        xy, path, source = tok[:2], tok[3:], None
        if xy[0] in "RC" and i < len(tokens):
            source = tokens[i]  # under -z the source FOLLOWS the destination
            i += 1
            if xy[0] == "C":
                source = None  # a copy keeps its source
        out.append((xy, path, source))
    return out


def _blob(run: Runner, worktree: Path, rev: str, path: str) -> str | None:
    res = run(["git", "rev-parse", "--verify", "--quiet", f"{rev}:{path}"], cwd=worktree)
    return (res.stdout.strip() or None) if res.returncode == 0 else None


def _head(run: Runner, worktree: Path) -> str | None:
    res = run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=worktree)
    return (res.stdout.strip() or None) if res.returncode == 0 else None


def _hash_object(run: Runner, worktree: Path, path: str) -> str | None:
    res = run(["git", "hash-object", "--", path], cwd=worktree)
    return (res.stdout.strip() or None) if res.returncode == 0 else None


class _Collector:
    """Accumulates the paths a stage will copy, delete-record or skip."""

    def __init__(self, worktree: Path) -> None:
        self.worktree = worktree
        self.files: dict[str, str | None] = {}  # path -> base_blob
        self.unchanged: set[str] = set()
        self.deleted: list[str] = []
        self.skipped: list[str] = []
        self.ignored_bytes = 0

    def add(self, path: str, base_blob: str | None, ignored: bool = False) -> None:
        p = self.worktree / path
        if p.is_symlink() or not p.is_file():
            if path not in self.skipped:
                self.skipped.append(path)
            return
        if ignored and path not in self.files:
            size = p.stat().st_size
            if self.ignored_bytes + size > IGNORED_CAP_BYTES:
                self.skipped.append(f"{path} (over the 50 MB cap for ignored files)")
                return
            self.ignored_bytes += size
        self.files.setdefault(path, base_blob)
        self.skipped = [s for s in self.skipped if not s.startswith(f"{path} (")]

    def walk(self, rel_dir: str, blob: Callable[[str], str | None], ignored: bool = False) -> None:
        """Every regular file under `rel_dir`, never following a link, never
        descending into a nested repository (p4-f7) or a cache dir (p4-n6)."""
        top = self.worktree / rel_dir
        if (top / ".git").exists() or top.name in CACHE_DIRS:
            self.skipped.append(rel_dir.rstrip("/") + "/")
            return
        for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
            here = Path(dirpath)
            for d in list(dirnames):
                sub = here / d
                if sub.is_symlink() or (sub / ".git").exists() or d in CACHE_DIRS:
                    dirnames.remove(d)
                    self.skipped.append(_rel_posix(sub, self.worktree) + "/")
            for name in sorted(filenames):
                rel = _rel_posix(here / name, self.worktree)
                self.add(rel, blob(rel), ignored=ignored)


def _rel_posix(path: Path, worktree: Path) -> str:
    return path.relative_to(worktree).as_posix()


def _collect(run: Runner, worktree: Path, runs: list[BranchRun]) -> _Collector:
    c = _Collector(worktree)
    entries = _porcelain(run, worktree)
    if entries is None:
        # git cannot read the tree (p4-f10): copy docs/fr/ wholesale,
        # base_blob null, so a restore only fills absent paths or reports a
        # conflict — never overwrites on a guess.
        if _in(worktree, "superpowers").is_dir():
            c.walk(RECORDS_PREFIX, lambda _p: None, ignored=True)
        return c
    for xy, path, source in entries:
        if source is not None and source.startswith(RECORDS_PREFIX):
            if not (worktree / source).exists():
                c.deleted.append(source)  # a rename's source half (p4-f6)
        if not path.startswith(RECORDS_PREFIX):
            continue
        ignored = xy == "!!"
        if path.endswith("/"):
            c.walk(path, lambda p: _blob(run, worktree, "HEAD", p), ignored=ignored)
            continue
        target = worktree / path
        if "D" in xy and not target.exists() and not target.is_symlink():
            c.deleted.append(path)
            continue
        c.add(path, None if ignored else _blob(run, worktree, "HEAD", path), ignored=ignored)
    # Every run file of the branch, listed or not — a cursor a status did not
    # show (ignored, or committed and unchanged) is still the run (p4-f3).
    for r in runs:
        if r.file in c.files or not _safe(r.file):
            continue
        base = _blob(run, worktree, "HEAD", r.file)
        c.add(r.file, base)
        if r.file in c.files and base and _hash_object(run, worktree, r.file) == base:
            c.unchanged.add(r.file)
    return c


def stage(
    state: IsolationState, run: Runner, runs: list[BranchRun] | None = None
) -> PreserveRecord:
    """Copy every changed, untracked or ignored path under `docs/fr/`
    (plus every run file of the branch) into `staging/`, with its HEAD blob.
    Writes NO tombstone — that is `commit`'s, after the verified removal.
    Raises `IsolationError` when it cannot copy: the caller aborts the down
    with the workspace intact.

    A staging/ whose removal was ATTEMPTED is a previous down's only copy of
    what that removal may have destroyed (p4-f2): it is never wiped. This
    stage merges into it: where the path still exists in the tree, the tree
    wins; an earlier entry survives only for a path now absent or unreadable
    (p4-n2), and no deletion is added that the first attempt did not record
    (a half-removed tree reads as deletions). stage.json is written for every
    preserving down, a clean tree included (p4-n1)."""
    root = preserved_dir(state.repo_root, state.branch)
    worktree = Path(state.worktree)
    if runs is None:
        runs = branch_runs(worktree, state.branch)
    staging = root / "staging"
    prior = _load_json(staging / STAGE_JSON)
    retry = bool(prior and prior.get("removal_attempted"))

    c = _collect(run, worktree, runs) if worktree.is_dir() else _Collector(worktree)
    head = _head(run, worktree) if worktree.is_dir() else None
    record = PreserveRecord(
        root,
        state.branch,
        worktree,
        head,
        runs=list(runs),
        files=[
            PreservedFile(p, b, changed=p not in c.unchanged) for p, b in sorted(c.files.items())
        ],
        deleted=sorted(set(c.deleted)),
        skipped=c.skipped,
    )
    current = set(c.files)
    if retry and prior is not None:
        _merge_prior(record, prior, current)
    if not retry and staging.exists():
        shutil.rmtree(staging)  # nothing was destroyed after it: safe to redo
    # stage.json is written for EVERY preserving down — a clean tree too — so
    # the removal is always marked and a retry never mistakes a half-removed
    # tree for fresh work (p4-n1).
    try:
        for f in record.files:
            if f.path not in current:
                continue  # an earlier attempt's copy: kept, never re-copied (p4-n2)
            src = worktree / f.path
            dst = staging / "files" / f.path
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst, follow_symlinks=False)
        _write_stage(record, removal_attempted=retry)
    except OSError as e:
        raise IsolationError(
            f"could not preserve {state.branch}'s records under "
            f"{KIND_DIRS['superpowers']}/ ({e}) — "
            "nothing was torn down. Free the space or fix the tree and retry, or discard "
            f"them with `fr isolation down --branch {state.branch} --force --no-preserve`."
        ) from e
    return record


def _gone(worktree: Path, path: str) -> bool:
    """Absent or unreadable in the tree — the only case in which an earlier
    attempt's entry still speaks for the path (p4-n2)."""
    p = worktree / path
    return p.is_symlink() or not p.is_file()


def _merge_prior(record: PreserveRecord, prior: dict[str, Any], current: set[str]) -> None:
    """Fold an earlier, removal-attempted stage into this one. Where the path
    still exists in the tree the tree wins and the earlier entry is dropped —
    a retry on an intact tree must not resurrect what the operator has since
    settled (p4-n2). Each kept snapshot keeps its own base_blob.

    A copy may sit in `files/` rather than staging/ when a commit crashed
    between its promotions and the tombstone write: accepted when no tombstone
    lists it (p4-n5)."""
    worktree = record.worktree
    listed = {
        f.get("path")
        for f in (_load_json(record.root / TOMBSTONE) or {}).get("files", [])
        if isinstance(f, dict)
    }
    for entry in prior.get("files", []):
        if not isinstance(entry, dict) or not _safe(entry.get("path")):
            continue
        path = entry["path"]
        if path in current or not _gone(worktree, path):
            continue
        staged = (record.staging / "files" / path).is_file()
        promoted = (record.root / "files" / path).is_file() and path not in listed
        if staged or promoted:
            record.files.append(
                PreservedFile(path, entry.get("base_blob"), bool(entry.get("changed", True)))
            )
    record.files.sort(key=lambda f: f.path)
    # Deletions: the first attempt's only, and only while still absent.
    record.deleted = sorted(
        p for p in prior.get("deleted", []) if _safe(p) and not (worktree / p).exists()
    )
    known = {r.id for r in record.runs}
    for data in prior.get("runs", []):
        r = BranchRun.from_json(data)
        if r is not None and r.id not in known and (not r.file or _gone(worktree, r.file)):
            record.runs.append(r)
    if record.head is None and isinstance(prior.get("head"), str):
        record.head = prior["head"]


def _write_stage(record: PreserveRecord, removal_attempted: bool) -> None:
    _write_json(
        record.staging / STAGE_JSON,
        {
            "version": VERSION,
            "branch": record.branch,
            "worktree": str(record.worktree),
            "head": record.head,
            "removal_attempted": removal_attempted,
            "runs": [r.to_json() for r in record.runs],
            "files": [
                {"path": f.path, "base_blob": f.base_blob, "changed": f.changed}
                for f in record.files
            ],
            "deleted": record.deleted,
            "skipped": record.skipped,
        },
    )


def mark_removal_attempted(record: PreserveRecord) -> None:
    """Called just before `git worktree remove`: from here on staging/ may be
    the only copy, so it is protected (never wiped, merged on retry). Creates
    stage.json if the stage wrote none (p4-n1)."""
    _write_stage(record, removal_attempted=True)


# ------------------------------------------------------------------- commit


def _default_run(argv: list[str], cwd: Path | None = None, **_kw: Any) -> Any:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)


def _is_ancestor(run: Runner, root: Path, older: str, newer: str) -> bool:
    common = root.parent.parent.parent  # <common>/fr/preserved/<branch>
    res = run(["git", f"--git-dir={common}", "merge-base", "--is-ancestor", older, newer])
    return res.returncode == 0


def _set_aside(root: Path, stamps: dict[str, str], keep_staging: bool = False) -> Path:
    """Move a preserved record aside to `<branch>@<UTC>` — the one way a record
    whose tombstone lacks `restored_at` leaves the live slot (p4-n7). The
    tombstone there is stamped with `stamps`. `keep_staging` leaves the live
    staging/ behind (a commit in progress still needs it). Raises OSError."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    aside = root.parent / f"{root.name}@{stamp}"
    n = 1
    while aside.exists():
        n += 1
        aside = root.parent / f"{root.name}@{stamp}-{n}"
    if keep_staging:
        aside.mkdir(parents=True)
        for child in list(root.iterdir()):
            if child.name != "staging":
                os.replace(child, aside / child.name)
    else:
        os.replace(root, aside)
    tomb = _load_json(aside / TOMBSTONE) or {}
    tomb.update(stamps)
    _write_json(aside / TOMBSTONE, tomb)
    return aside


def _changed_key(entry: dict[str, Any]) -> dict[str, bool]:
    c = entry.get("changed")
    return {"changed": c} if isinstance(c, bool) else {}


def commit(record: PreserveRecord, forced: bool, run: Runner = _default_run) -> Path | None:
    """Promote the staged copies (`os.replace`) and write the tombstone — call
    ONLY after the worktree removal is verified. The tombstone is written
    atomically BEFORE staging/ is removed (p4-f9).

    An UNRESTORED prior tombstone merges (newer copies win, runs unioned, the
    new `head` recorded). A RESTORED one is history — its content went back
    into the worktree and may since have been committed over — so this starts
    fresh rather than re-applying it on the next `up` (p4-f1). Returns the
    preserved dir, or None when there was nothing worth recording."""
    root = record.root
    staging = record.staging
    if not record.worthwhile:
        # Not preserved data: an unworthy record's staged copies are all of
        # committed, unchanged blobs (worthwhile == any changed copy).
        shutil.rmtree(staging, ignore_errors=True)
        try:
            root.rmdir()  # only when empty
        except OSError:
            pass
        return None
    prior = _load_json(root / TOMBSTONE)
    prior_head = prior.get("head") if prior else None
    if record.head is None and isinstance(prior_head, str) and prior_head:
        record.head = prior_head  # a git-less teardown keeps the lineage (p4-n4)
    # Fresh unless the prior tombstone is unrestored AND of this lineage.
    # Which fresh decides what may happen to the prior record (INVARIANT):
    #   restored   → history; its files/ may be deleted (after the new
    #                tombstone is written);
    #   null prior head / lineage break → it is set aside, never deleted.
    restored = prior is not None and bool(prior.get("restored_at"))
    aside_reason: str | None = None
    if prior is not None and not restored:
        if not (isinstance(prior_head, str) and prior_head):
            aside_reason = "null-prior-head"
        elif record.head is None or not _is_ancestor(run, root, prior_head, record.head):
            aside_reason = "lineage-break"
    fresh = prior is None or restored or aside_reason is not None
    old_files = root / "files.old"
    fallback: Path | None = None  # where an interrupted commit's copies may sit
    fallback_listed: set[str] = set()
    if aside_reason is not None:
        assert prior is not None
        fallback_listed = {
            str(f.get("path")) for f in prior.get("files", []) if isinstance(f, dict)
        }
        aside = _set_aside(
            root,
            {"set_aside_at": _now(), "set_aside_reason": aside_reason},
            keep_staging=True,
        )
        fallback = aside / "files"
    elif restored:
        # Deletable history: parked in files.old only so an interrupted
        # commit's promoted copies can be recovered, then removed below.
        # A files.old already present means an earlier restored-prior commit
        # was interrupted: it holds that history, and files/ holds only what
        # the interrupted commit promoted — so neither is deleted here.
        if not old_files.exists() and (root / "files").exists():
            os.replace(root / "files", old_files)
        fallback = old_files
    if fresh:
        prior = {}
    assert prior is not None
    # path → its files entry. `changed` is persisted (p5-f2): whether the copy
    # differs from the committed blob is decided HERE, through git's filters
    # (`git hash-object`), and a later reader hashing raw bytes cannot redo it
    # under CRLF/LFS/clean filters. A prior entry without the key keeps none.
    files: dict[str, dict[str, Any]] = {
        f["path"]: {k: v for k, v in f.items() if k in ("path", "base_blob", "changed")}
        for f in prior.get("files", [])
        if isinstance(f, dict) and _safe(f.get("path"))
    }
    deleted = {p for p in prior.get("deleted", []) if _safe(p)}
    runs: dict[str, dict[str, Any]] = {
        r["id"]: r for r in prior.get("runs", []) if isinstance(r, dict) and "id" in r
    }
    for f in record.files:
        dst = root / "files" / f.path
        src = staging / "files" / f.path
        if (
            not src.is_file()
            and fallback is not None
            and f.path not in fallback_listed
            and (fallback / f.path).is_file()
        ):
            src = fallback / f.path  # promoted by an earlier, interrupted commit
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
        files[f.path] = {"path": f.path, "base_blob": f.base_blob, "changed": f.changed}
        deleted.discard(f.path)
    for path in record.deleted:
        # A preserved copy is never deleted to honour a later deletion
        # (INVARIANT): the copy stays listed, restorable; the deletion is
        # recorded only for a path nothing preserves.
        if path not in files:
            deleted.add(path)
    for r in record.runs:
        for stale in [k for k, v in runs.items() if r.file and v.get("file") == r.file]:
            del runs[stale]  # the same cursor, listed by the id an older fr gave it (#2046)
        runs[r.id] = r.to_json()
    _write_json(
        root / TOMBSTONE,
        {
            "version": VERSION,
            "branch": record.branch,
            "worktree": str(record.worktree),
            "torn_down_at": _now(),
            "forced": forced,
            "head": record.head,
            "runs": list(runs.values()),
            "files": [
                {"path": p, "base_blob": e.get("base_blob"), **_changed_key(e)}
                for p, e in sorted(files.items())
            ],
            "deleted": sorted(deleted),
        },
    )
    if restored:
        shutil.rmtree(old_files, ignore_errors=True)  # restored_at: deletable history
    # Every needed staged copy was promoted (os.replace) before the tombstone
    # above named it; what remains is stage.json and superseded copies (p4-n2).
    shutil.rmtree(staging, ignore_errors=True)
    return root


# ------------------------------------------------------------------ restore


def _same_bytes(a: Path, b: Path) -> bool:
    try:
        return hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest()
    except OSError:
        return False


def _short(sha: str | None) -> str:
    return (sha or "?")[:12]


def _decline(
    root: Path, tomb: dict[str, Any], result: RestoreResult, why: str, worktree: Path
) -> tuple[RestoreResult, Path]:
    """Restore declined: move the whole preserved dir (staging/ included)
    aside to `<branch>@<UTC>` with `declined_at` stamped, so no later teardown
    of the same name merges it back (p4-n3), and say where it went."""
    try:
        aside = _set_aside(root, {"declined_at": _now()})
    except OSError:
        aside = root
    notice = (
        f"isolation: NOT restoring the preserved records — {why}. They were moved to "
        f"{aside}; if they belong here: cp -R {aside / 'files'}/. {worktree}/"
    )
    result.refused = notice
    print(notice, file=sys.stderr)
    return result, aside


def _staging_notice(branch: str, base: Path, merged: bool) -> None:
    """The unfinished-teardown notice, printed with the path staging/ is at
    NOW and a promise that is true for it (p4-n8)."""
    where = base / "staging" / "files"
    then = (
        f"or the next `fr isolation down --branch {branch}` merges them"
        if merged
        else "it was set aside with the declined record and will not be merged"
    )
    print(
        f"isolation: an unfinished teardown of {branch} left fr's records at {where} "
        f"(never promoted, so NOT restored) — copy what belongs here, {then}.",
        file=sys.stderr,
    )


def _inside(worktree: Path, dst: Path) -> bool:
    try:
        return dst.resolve().is_relative_to(worktree.resolve())
    except OSError:
        return False


def restore(
    repo_root: Path, branch: str, worktree: Path, run: Runner, *, new_branch: bool = False
) -> RestoreResult | None:
    """Copy a torn-down branch's preserved records back into a FRESHLY CREATED
    worktree (spec §3.D.4). None when there is no unrestored tombstone. Every
    line goes to stderr: `--print-path` and `fr run start` own stdout.

    `new_branch` — `up` cold-started a brand-new branch that merely reuses the
    name: nothing is restored, the notice says where the records are (p4-f5)."""
    root = preserved_dir(repo_root, branch)
    worktree = Path(worktree)
    stage_state = _load_json(root / "staging" / STAGE_JSON)
    pending = bool(stage_state and stage_state.get("removal_attempted"))
    tomb = _load_json(root / TOMBSTONE)
    if tomb is None or tomb.get("restored_at"):
        if pending:
            _staging_notice(branch, root, merged=True)
        return None
    result = RestoreResult()

    def _declined(why: str) -> RestoreResult:
        assert tomb is not None
        declined, aside = _decline(root, tomb, result, why, worktree)
        if pending:
            _staging_notice(branch, aside, merged=aside == root)
        return declined

    torn = tomb.get("torn_down_at", "?")
    if new_branch:
        return _declined(
            f"{branch} was created as a NEW branch, unrelated to the {branch} torn down {torn}",
        )
    old_head = tomb.get("head")
    if not (isinstance(old_head, str) and old_head):
        return _declined("the teardown recorded no commit (null head)")
    exists = run(["git", "cat-file", "-e", f"{old_head}^{{commit}}"], cwd=worktree)
    if exists.returncode != 0:
        return _declined(
            f"the commit {branch} was torn down at ({_short(old_head)}) no longer exists "
            "in this repo, so fr cannot tell whether they still apply",
        )
    ancestor = run(["git", "merge-base", "--is-ancestor", old_head, "HEAD"], cwd=worktree)
    if ancestor.returncode != 0:
        return _declined(
            f"{branch} is now {_short(_head(run, worktree))}, which does not descend from "
            f"{_short(old_head)} (the commit it was torn down at)",
        )
    if pending:
        _staging_notice(branch, root, merged=True)
    for entry in tomb.get("files", []):
        path = entry.get("path") if isinstance(entry, dict) else None
        if not _safe(path):
            print(
                f"isolation: ignoring preserved path outside {KIND_DIRS['superpowers']}/: {path!r}",
                file=sys.stderr,
            )
            continue
        base = entry.get("base_blob")
        src, dst = root / "files" / path, worktree / path
        if not src.is_file():
            continue
        if not _inside(worktree, dst):
            print(
                f"isolation: refusing to restore {path}: it resolves outside the worktree "
                f"(a symlink in the checkout); the preserved copy stays at {src}",
                file=sys.stderr,
            )
            continue
        if not dst.exists() and not dst.is_symlink():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            result.restored.append(path)
        elif _same_bytes(src, dst):
            continue
        elif base and dst.is_file() and _hash_object(run, worktree, path) == base:
            shutil.copy2(src, dst)
            result.restored.append(path)
        else:
            result.conflicts.append(path)
    # Restore NEVER deletes (p4-d1): a recorded deletion that is present in
    # the checkout is reported, and the operator decides.
    for path in tomb.get("deleted", []):
        if not _safe(path):
            print(
                f"isolation: ignoring preserved path outside {KIND_DIRS['superpowers']}/: {path!r}",
                file=sys.stderr,
            )
            continue
        if (worktree / path).exists():
            result.not_redeleted.append(path)
    tomb["restored_at"] = _now()
    _write_json(root / TOMBSTONE, tomb)
    active = [r for r in tomb.get("runs", []) if isinstance(r, dict) and r.get("active")]
    which = ", ".join(f"run {r.get('id')} at {r.get('cursor')}" for r in active)
    if result.restored:  # never a "restored 0" line (p4-f11)
        print(
            f"isolation: restored {len(result.restored)} preserved file(s)"
            + (f" ({which})" if which else ""),
            file=sys.stderr,
        )
    if result.not_redeleted:
        print(
            f"isolation: {len(result.not_redeleted)} path(s) deleted before teardown were "
            f"not re-deleted: {', '.join(result.not_redeleted)}",
            file=sys.stderr,
        )
    for path in result.conflicts:
        print(
            f"isolation: preserved {path} conflicts with the checkout — left in place; "
            f"the preserved copy stays at {root / 'files' / path}",
            file=sys.stderr,
        )
    return result


# --------------------------------------------------------- run-not-found


def _blob_id(path: Path, like: str) -> str | None:
    """Git's object id for `path`'s RAW bytes, in the hash `like` was written
    in (40 hex → SHA-1, 64 → SHA-256). Only the fallback for a tombstone
    written before `changed` was persisted: raw bytes are not git's clean
    blob under CRLF/LFS/filters (p5-f2). None when unreadable."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    algo = hashlib.sha256 if len(like) == 64 else hashlib.sha1
    return algo(b"blob %d\0" % len(data) + data).hexdigest()


def _names_run(record: dict[str, Any], run_id: str) -> dict[str, Any] | None:
    """The record's run entry for `run_id` — by id, or by the run file's
    conventional path. None when it does not list the run."""
    file = repo_rel("run", run_id)
    for r in record.get("runs", []):
        if isinstance(r, dict) and (r.get("id") == run_id or r.get("file") == file):
            return r
    return None


def _run_file(entry: dict[str, Any], run_id: str) -> str:
    file = entry.get("file")
    return file if _safe(file) else repo_rel("run", run_id)


def _files_entry(tomb: dict[str, Any], file: str) -> dict[str, Any] | None:
    for f in tomb.get("files", []):
        if isinstance(f, dict) and f.get("path") == file:
            return f
    return None


def _is_committed(entry: dict[str, Any], copy: Path) -> bool:
    """True only when the copy is known to equal a committed blob: a non-null
    `base_blob` and `changed` false (p5-f3). A tombstone predating the
    persisted `changed` falls back to comparing blob ids (p5-f2)."""
    base = entry.get("base_blob")
    if not (isinstance(base, str) and base):
        return False
    changed = entry.get("changed")
    if isinstance(changed, bool):
        return not changed
    return _blob_id(copy, base) == base


def _git_ok(repo_root: Path, *args: str) -> bool:
    try:
        return (
            subprocess.run(
                ["git", "-C", str(repo_root), *args], capture_output=True, text=True
            ).returncode
            == 0
        )
    except OSError:
        return False


def _restore_blocker(repo_root: Path, tomb: dict[str, Any], branch: str) -> str | None:
    """Why `up --branch` would NOT restore this tombstone, or None when it
    plausibly will (p5-f4): the recorded head must still be a commit, and the
    branch must exist locally or on origin — else `up` cold-starts a new
    branch and restore declines."""
    head = tomb.get("head")
    if not (isinstance(head, str) and head):
        return "no teardown head was recorded"
    if not _git_ok(repo_root, "cat-file", "-e", f"{head}^{{commit}}"):
        return f"its teardown head {_short(head)} no longer exists"
    if not any(
        _git_ok(repo_root, "show-ref", "--verify", "--quiet", ref)
        for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}")
    ):
        return f"{branch} exists neither locally nor on origin"
    return None


def _live_holder(repo_root: Path, run_id: str) -> tuple[Path, str] | None:
    """A live workspace of this repo (isolation state) holding the run file —
    preferring one whose branch the run file itself names (a checkout can
    carry another branch's run file, p5-f7). Read tolerantly: one corrupt
    state file must not hide the others."""
    try:
        states = sorted(state_dir(repo_root).glob("*.json"))
    except OSError:
        return None
    here = Path(repo_root).resolve()
    holders: list[tuple[Path, str, bool]] = []
    for sp in states:
        try:
            st = IsolationState.model_validate_json(sp.read_text())
            wt = Path(st.worktree)
            if wt.resolve() == here:
                continue
            f = _in(wt, "run", run_id)
            if not f.is_file():
                continue
            try:
                data = yaml.safe_load(f.read_text())
            except Exception:
                data = None
            own = isinstance(data, dict) and data.get("branch") == st.branch
            holders.append((wt, st.branch, own))
        except Exception:
            continue
    if not holders:
        return None
    wt, branch, _own = next((h for h in holders if h[2]), holders[0])
    return wt, branch


def _preserved_dirs(repo_root: Path) -> list[Path]:
    base = _git_common_dir(repo_root) / "fr" / "preserved"
    try:
        return sorted(p for p in base.iterdir() if p.is_dir())
    except OSError:
        return []


def _is_set_aside(tomb: dict[str, Any]) -> bool:
    return bool(tomb.get("set_aside_at") or tomb.get("declined_at"))


def _head_line(run_id: str, tomb: dict[str, Any]) -> str:
    return (
        f"run {run_id} is not in this checkout: its workspace for {tomb.get('branch') or '?'} "
        f"({tomb.get('worktree') or '?'}) was torn down at {tomb.get('torn_down_at') or '?'}"
    )


def _explain_tombstone(
    repo_root: Path, run_id: str, root: Path, tomb: dict[str, Any], entry: dict[str, Any]
) -> str:
    head = _head_line(run_id, tomb)
    b = tomb.get("branch") or "?"
    restored_at = tomb.get("restored_at")
    if restored_at:
        return (
            f"{head}; its record was restored into a workspace at {restored_at}; if that "
            f"workspace is gone, what survives is what {b} committed."
        )
    file = _run_file(entry, run_id)
    copy = root / "files" / file
    fentry = _files_entry(tomb, file)
    if fentry is None or not copy.is_file():
        return (
            f"{head}; fr kept no copy of its record — what survives is what {b} committed "
            f"(`fr isolation up --branch {b}`, then run fr from there)."
        )
    if _is_committed(fentry, copy):
        return (
            f"{head}; its cursor is committed on {b} — `fr isolation up --branch {b}`, "
            "then run fr from there."
        )
    blocker = _restore_blocker(repo_root, tomb, b)
    if blocker is not None:
        return (
            f"{head}; its record is preserved at {copy}, but `fr isolation up --branch {b}` "
            f"will not restore it automatically ({blocker}) — copy it back by hand."
        )
    return (
        f"{head}; its record is preserved — `fr isolation up --branch {b}` "
        "restores it, then run fr from there."
    )


def _explain_staging(run_id: str, root: Path, tomb: dict[str, Any] | None) -> str | None:
    """An unfinished teardown (p5-f1): the removal was attempted, `commit`
    never wrote a tombstone, and staging/ is fr's only copy."""
    stage = _load_json(root / "staging" / STAGE_JSON)
    if not stage or not stage.get("removal_attempted"):
        return None
    entry = _names_run(stage, run_id)
    if entry is None:
        return None
    b = stage.get("branch") or "?"
    copy = root / "staging" / "files" / _run_file(entry, run_id)
    where = f"fr's copy is at {copy}" if copy.is_file() else f"fr's copies are under {copy.parent}"
    then = (
        "it was set aside with the declined record and will not be merged"
        if tomb is not None and _is_set_aside(tomb)
        else f"or the next `fr isolation down --branch {b}` merges it"
    )
    return (
        f"run {run_id} is not in this checkout: a teardown of its workspace for {b} "
        f"({stage.get('worktree') or '?'}) was never recorded (unfinished); {where} — "
        f"copy it back, {then}."
    )


def explain_missing(repo_root: Path, run_id: str, path: Path) -> str:
    """Why `runs/<run_id>.yaml` is not at `path` (spec §3.D.5) — in order:

    1. another live workspace of this repo holds it → run fr from there;
    2. a live tombstone lists it → torn down at T, and then: its record is
       preserved (and `up` restores it — or, when `up` would decline, where
       the copy is), its cursor is committed on the branch, it was already
       restored once, or fr kept no copy (p5-f3/f4);
    3. an UNFINISHED teardown's staging/ lists it (removal attempted, no
       tombstone) → fr's staged copy (p5-f1);
    4. a SET-ASIDE record (`<branch>@<UTC>/`, declined or a lineage break)
       lists it → name that directory. `up` never restores from one, so it is
       not promised; but "fr has no record of one" would be false;
    5. otherwise → never started here, listing the runs this checkout has.

    3 and 4 are not in the spec's list — decided in phase 5 (plan journal).
    Called lazily from the CLI (`fr/run/model.py` stays import-free). NEVER
    raises: every read is tolerant, and a failure degrades to the plain answer.
    """
    try:
        live = _live_holder(repo_root, run_id)
        if live is not None:
            wt, branch = live
            return (
                f"run {run_id} lives in the workspace at {wt} (branch {branch}) — "
                "run fr from there."
            )
        dirs = [(d, _load_json(d / TOMBSTONE)) for d in _preserved_dirs(repo_root)]
        listing: list[tuple[Path, dict[str, Any], dict[str, Any]]] = []
        for d, tomb in dirs:
            if tomb is not None and (entry := _names_run(tomb, run_id)) is not None:
                listing.append((d, tomb, entry))
        listing.sort(key=lambda x: str(x[1].get("torn_down_at") or ""), reverse=True)
        live_t: list[tuple[Path, dict[str, Any], dict[str, Any]]] = []
        aside: list[tuple[Path, dict[str, Any], dict[str, Any]]] = []
        for item in listing:
            (aside if _is_set_aside(item[1]) else live_t).append(item)
        if live_t:
            return _explain_tombstone(repo_root, run_id, *live_t[0])
        for d, tomb in dirs:
            msg = _explain_staging(run_id, d, tomb)
            if msg is not None:
                return msg
        if aside:
            root, tomb, entry = aside[0]
            reason = tomb.get("set_aside_reason") or ("declined" if tomb.get("declined_at") else "")
            copy = root / "files" / _run_file(entry, run_id)
            where = f"; its copy is {copy}" if copy.is_file() else ""
            return (
                f"{_head_line(run_id, tomb)}; its preserved record was set aside at "
                f"{root}{f' ({reason})' if reason else ''} and is not restored automatically"
                f"{where}."
            )
        on_ref = _on_default_ref(repo_root, run_id)
        if on_ref is not None:
            return (
                f"run {run_id} is not in this checkout, but it is on {on_ref}: this clone "
                "has not pulled it yet. Pull the default branch here (`git pull --ff-only` "
                "while on it), then re-run."
            )
    except Exception:  # never raise: fall through to the plain answer
        pass
    return _never_existed(repo_root, run_id, path)


def _on_default_ref(repo_root: Path, run_id: str) -> str | None:
    """The default branch's remote-tracking ref (`origin/main`) when it holds
    `runs/<run_id>.yaml`, else None (gh#811: a close-out session in a base
    clone that has not pulled the merge). Reads the local ref only; a caller
    that wants it current fetches first, as `fr pickup --run` does."""
    from fr.git import git_answer, remote_default_ref

    ref = remote_default_ref(repo_root)
    if not isinstance(ref, str):
        return None
    spec = f"{ref}:{repo_rel('run', run_id)}"
    return ref if git_answer(repo_root, "cat-file", "-e", spec).returncode == 0 else None


def _never_existed(repo_root: Path, run_id: str, path: Path) -> str:
    try:
        ids = sorted(p.stem for p in _in(Path(repo_root), "run").glob("*.yaml"))
    except OSError:
        ids = []
    return (
        f"no run {run_id} at {path}, and fr has no record of one (never started here, "
        f"or a mistyped id). Runs in this checkout: {', '.join(ids) or 'none'}."
    )
