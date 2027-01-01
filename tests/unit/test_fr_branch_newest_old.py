"""fr-branch-convert-real-copy.sh finds the newest commit of `origin/fr` in the old layout
(`_fr_branch_says.py newest-old`). It once asked `git ls-tree` per commit, 5463 of them and more
with every push (#2354): the search answers what that loop answered, in git processes that do not
grow with the history."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"
REAL_GIT = shutil.which("git")

# The loop the scenario ran before, verbatim: the reference answer.
PER_COMMIT_LOOP = r"""
found=""
while read -r sha; do
  names="$(git -C "$1" ls-tree --name-only "$sha" features/)"
  if grep -q '__' <<< "$names" && ! grep -Eq '^features/[0-9]{4}-[0-9]{2}$' <<< "$names"; then
    found="$sha"; break
  fi
done < <(git -C "$1" rev-list --first-parent "$2")
printf '%s\n' "$found"
"""


def _git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def _commit(repo: Path, files: dict[str, str | None], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        if text is None:
            _git(repo, "rm", "-rq", name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        _git(repo, "add", name)
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _repo(tmp_path: Path, newer: int) -> tuple[Path, dict[str, str]]:
    """A branch whose `features/` goes from nothing to the old layout, through both layouts at
    once, to the clean one, with *newer* commits in the clean layout on top."""
    repo = tmp_path / f"repo-{newer}"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "fr")
    at = {"empty": _commit(repo, {}, "nothing yet")}
    at["readme"] = _commit(repo, {"features/README.md": "x"}, "a file, no feature")
    at["old"] = _commit(repo, {"features/feat__a/spec.md": "a"}, "old layout")
    at["old file"] = _commit(repo, {"features/b__c.md": "b"}, "an old-layout name as a file")
    at["old again"] = _commit(repo, {"features/feat__a/spec.md": "a2"}, "same names, new tree")
    at["both"] = _commit(repo, {"features/2026-12/a/spec.md": "a"}, "both layouts")
    at["clean"] = _commit(
        repo, {"features/feat__a": None, "features/b__c.md": None}, "the clean layout"
    )
    for n in range(newer):
        at[f"newer {n}"] = _commit(repo, {"features/2026-12/a/spec.md": f"{n}"}, f"newer {n}")
    return repo, at


def _loop(repo: Path, ref: str) -> str:
    done = subprocess.run(
        ["bash", "-c", PER_COMMIT_LOOP, "bash", str(repo), ref],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _search(repo: Path, ref: str, log: Path) -> str:
    """The scenario's search, with every git process it starts written to *log*."""
    shim = log.parent / f"{log.name}.bin"
    shim.mkdir()
    (shim / "git").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexec "{REAL_GIT}" "$@"\n')
    (shim / "git").chmod(stat.S_IRWXU)
    done = subprocess.run(
        [sys.executable, "-P", str(SCENARIOS / "_fr_branch_says.py"), "newest-old", str(repo), ref],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}"},
    )
    return done.stdout.strip()


@pytest.mark.parametrize("newer", [3, 40])
def test_the_search_finds_the_commit_the_per_commit_loop_found(tmp_path: Path, newer: int) -> None:
    repo, at = _repo(tmp_path, newer)
    found = _search(repo, "fr", tmp_path / "git.log")
    assert found == _loop(repo, "fr") == at["old again"]


def test_its_git_processes_do_not_grow_with_the_history(tmp_path: Path) -> None:
    counts = []
    for newer in (3, 40):
        repo, _ = _repo(tmp_path, newer)
        log = tmp_path / f"git-{newer}.log"
        _search(repo, "fr", log)
        counts.append(len(log.read_text().splitlines()))
    assert counts[0] == counts[1] <= 3, counts


def test_a_branch_never_in_the_old_layout_has_no_such_commit(tmp_path: Path) -> None:
    repo = tmp_path / "clean"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "fr")
    _commit(repo, {}, "nothing yet")
    _commit(repo, {"features/2026-12/a/spec.md": "a"}, "clean")
    _commit(repo, {"features/2026-12/b__c/spec.md": "b"}, "an old-looking name, one level down")
    assert _search(repo, "fr", tmp_path / "git.log") == _loop(repo, "fr") == ""
