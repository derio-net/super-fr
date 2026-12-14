"""Real git fixtures for the epic root (spec 2026-12-09-epics-off-repo): a quiet checkout
and a stealth workspace, each a clone of a LOCAL bare remote. Nothing touches the network
or a forge, and git is never mocked.

A test module that uses them imports `stealth_home` (it sets `HOME` in `tmp_path`, so the
quiet `fr` worktree and the stealth tracking worktree live there) and lists it in
`__all__`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import stealth

from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_pair
from tests.unit.test_placement_quiet import quiet_repo_both

EPIC_REL = "demo/epic.md"
JOURNAL_REL = "demo/journal.md"
CLOSED_REL = "demo/closed.yaml"
"""Where the epic root keeps the epic `demo` (spec 2026-12-12-fr-branch-layout R8)."""
FEATURE = f"{paths.FEATURES_DIR}/2026-12/x"
FEATURE_YAML = "fr_schema: 1\nbranch: feat/x\n"
"""Another branch's feature on the placement branch, and the file that says whose it is."""


@dataclass(frozen=True)
class Placed:
    """One fixture: the product checkout, the bare repo holding the placement branch, that
    branch's name, and the directory of the branch's tree the artifact root stands for
    (empty under quiet, `<target-dir>` under stealth)."""

    placement: str
    root: Path
    remote: Path
    branch: str
    prefix: str

    def rel(self, below_epic_root: str) -> str:
        """A path below the epic root, as a path of the placement branch's tree."""
        top = f"{self.prefix}/{paths.EPIC_ROOT_DIR}" if self.prefix else paths.EPIC_ROOT_DIR
        return f"{top}/{below_epic_root}"

    def files(self) -> list[str]:
        """Every file of the placement branch on the remote."""
        return git(self.remote, "ls-tree", "-r", "--name-only", self.branch).splitlines()

    def show(self, rel: str) -> str:
        return git(self.remote, "show", f"{self.branch}:{rel}")

    def tip(self) -> str:
        return git(self.remote, "rev-parse", self.branch).strip()


def quiet_placed(tmp_path: Path) -> Placed:
    root = quiet_repo_both(tmp_path)
    return Placed(paths.QUIET, root, tmp_path / "origin.git", "fr", "")


def stealth_placed(tmp_path: Path) -> Placed:
    target, track = stealth_pair(tmp_path)
    state = HostWorktreeTarget(target).up(
        profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{track}@main")
    )
    root = Path(state.worktree)
    return Placed(paths.STEALTH, root, track, "main", stealth.target_dir(root))


def placed(kind: str, tmp_path: Path) -> Placed:
    return quiet_placed(tmp_path) if kind == paths.QUIET else stealth_placed(tmp_path)


def second_clone(fixture: Placed, tmp_path: Path, name: str = "other") -> Path:
    """Another clone of the placement branch, with an identity: a second writer."""
    clone = tmp_path / name
    git(tmp_path, "clone", "-q", "-b", fixture.branch, str(fixture.remote), str(clone))
    git(clone, "config", "user.name", "o")
    git(clone, "config", "user.email", "o@example.invalid")
    return clone


def push_from(clone: Path, fixture: Placed, files: dict[str, str], message: str = "other") -> str:
    """Write *files* (paths below the epic root) in *clone*, commit and push them; the
    pushed commit."""
    git(clone, "pull", "-q", "--ff-only", "origin", fixture.branch)
    for rel, text in files.items():
        path = clone / fixture.rel(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", message)
    git(clone, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    return git(clone, "rev-parse", "HEAD").strip()


def placement_worktree(fixture: Placed) -> Path:
    """The git worktree that holds the placement branch (the quiet `fr` worktree, or the
    stealth tracking worktree); made when missing."""
    space = paths.space_for(fixture.root)
    return space.root.parent if fixture.placement == paths.STEALTH else space.root


def commit_placement(fixture: Placed, files: dict[Path, str], message: str = "seed") -> str:
    """Write *files* (absolute paths in the placement worktree), commit them there and push
    the placement branch; the commit."""
    wt = placement_worktree(fixture)
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", message)
    git(wt, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    git(wt, "fetch", "-q", "origin")
    return git(wt, "rev-parse", "HEAD").strip()


def fetch_placement(fixture: Placed) -> None:
    """Fetch the placement branch's remote ref without moving the worktree."""
    git(placement_worktree(fixture), "fetch", "-q", "origin")
