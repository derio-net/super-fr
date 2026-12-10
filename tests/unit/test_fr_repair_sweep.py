"""scripts/fr-repair-sweep.sh follows the artifact root (spec 2026-12-09-quiet-cutover R47,
R48; review p2-r9): `docs/fr`, or the old root where a repo is not yet renamed.

Local sandbox repos with a bare origin and a stand-in `fr` on PATH; no network.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

from tests.unit.settings_repo import git

pytestmark = [
    pytest.mark.own_artifacts,
    pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash"),
]

SWEEP = Path(__file__).resolve().parents[2] / "scripts" / "fr-repair-sweep.sh"

# A stand-in `fr`: `repair --yes` appends a line to the one plan below whichever root exists.
_FAKE_FR = f"""#!/usr/bin/env bash
case "$1" in
  --version) echo "fr 0.0.0-test" ;;
  repair)
    if [ "${{2:-}}" = --yes ]; then
      for r in {ARTIFACT_ROOT} {OLD_ARTIFACT_ROOT}; do
        if [ -d "$r/plans" ]; then echo repaired >> "$r/plans/p.md"; break; fi
      done
    fi ;;
esac
"""


def _repo(top: Path, name: str, art: str) -> Path:
    origin = top / f"{name}.git"
    git(top, "init", "-q", "--bare", "-b", "main", str(origin))
    repo = top / "repos" / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    (repo / art / "plans").mkdir(parents=True)
    (repo / art / "plans" / "p.md").write_text("# p\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "main")
    return repo


def test_the_sweep_repairs_a_repo_below_either_root(tmp_path: Path) -> None:
    new = _repo(tmp_path, "renamed", ARTIFACT_ROOT)
    old = _repo(tmp_path, "unmigrated", OLD_ARTIFACT_ROOT)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "fr"
    fake.write_text(_FAKE_FR)
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    done = subprocess.run(
        ["bash", str(SWEEP), "one-by-one", str(tmp_path / "repos")],
        input="n\nn\n",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    for repo, art in ((new, ARTIFACT_ROOT), (old, OLD_ARTIFACT_ROOT)):
        changed = git(repo, "show", "--name-only", "--format=", "HEAD").split()
        assert changed == [f"{art}/plans/p.md"], (repo.name, changed, done.stdout)
        subject = git(repo, "log", "-1", "--format=%s").strip()
        assert "fr repair" in subject, (repo.name, subject, done.stdout)
        assert git(repo, "status", "--porcelain").strip() == ""
