"""A clone of a bare origin, shared by the settings tests."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env={**os.environ, **_ENV},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def make_repo(tmp_path: Path) -> Path:
    """A clone of a bare origin with one commit on main, HEAD on main."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    work = tmp_path / "work"
    git(tmp_path, "init", "-q", "-b", "main", str(work))
    # The identity lives in the clone's own config, not only in `git()`'s env: fr's own
    # commits here (the squash's commit-tree, a cursor commit) run with the process env,
    # and a CI runner has no global identity, nor a hostname git will guess one from.
    git(work, "config", "user.name", _ENV["GIT_AUTHOR_NAME"])
    git(work, "config", "user.email", _ENV["GIT_AUTHOR_EMAIL"])
    git(work, "remote", "add", "origin", str(origin))
    (work / "README.md").write_text("x\n")
    git(work, "add", "-A")
    git(work, "commit", "-qm", "seed")
    git(work, "push", "-q", "-u", "origin", "main")
    git(work, "remote", "set-head", "origin", "main")
    return work


def land_on_main(repo: Path, text: str) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "settings.yaml").write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "settings")
    git(repo, "push", "-q", "origin", "main")


def feature_path(name: str) -> str:
    """The directory of the feature *name* that this test started, below the placement's root."""
    from fr.artifacts.clean_layout import month_of_today

    return f"features/{month_of_today()}/{name}"


def feature_id_of(name: str) -> str:
    from fr.artifacts.clean_layout import month_of_today

    return f"{month_of_today()}-{name}"


def plant_old(top: Path, branch: str, files: Mapping[str, str], message: str = "old") -> Path:
    """*branch*'s feature below the placement root *top* as fr 9.2 kept it: its `OWNER` and
    *files*, by their repo path, in one commit of the checkout that holds *top*."""
    from fr.placement.old_layout import OldLayout

    layout = OldLayout(top, branch.replace("/", "__"))
    here = layout.emitted("")
    layout.bookkeeping(layout.own or "").claim(branch, None)
    for rel, text in files.items():
        (here / rel).parent.mkdir(parents=True, exist_ok=True)
        (here / rel).write_text(text)
    git(top, "add", "-A", ".")
    git(top, "commit", "-qm", message)
    return here


def write_own(ws: Path, files: Mapping[str, str], message: str = "chore(fr): own") -> Path:
    """*files*, by their path in its directory, in the feature of the workspace *ws*'s own branch,
    which fr starts here, in one commit of the checkout that holds the placement. The
    directory."""
    from fr.artifacts.layout import layout_for

    layout = layout_for(ws)
    here = layout.place(layout.start())
    for rel, text in files.items():
        (here / rel).parent.mkdir(parents=True, exist_ok=True)
        (here / rel).write_text(text)
    git(here, "add", "-A", ".")
    git(here, "commit", "-qm", message)
    return here


def plant(
    top: Path, name: str, branch: str | None = None, files: Mapping[str, str] | None = None
) -> Path:
    """This month's feature *name* below the placement root *top*, written by hand: its
    `feature.yaml` (naming *branch*) and *files*, by their path below it. Nothing is
    committed."""
    here = top / feature_path(name)
    claim = "fr_schema: 1\n" + (f"branch: {branch}\n" if branch else "")
    for rel, text in {"feature.yaml": claim, **(files or {})}.items():
        (here / rel).parent.mkdir(parents=True, exist_ok=True)
        (here / rel).write_text(text)
    return here
