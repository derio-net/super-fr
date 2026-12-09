"""Static test fixtures that spell the artifact root (spec 2026-12-09-quiet-cutover R47).

A static fixture file cannot name `fr.artifacts.paths.ARTIFACT_ROOT`, so it holds the token
`{{ARTIFACT_ROOT}}` where the root belongs, and a test reads it through this module, which
templates the token at load. A captured fixture pinned by sha is never templated: it is
exempt (`tests/unit/test_tripwire_artifact_root.py` names each one).
"""

from __future__ import annotations

import atexit
import shutil
import subprocess
import tempfile
from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT

TOKEN = "{{ARTIFACT_ROOT}}"
REPO = Path(__file__).resolve().parent.parent
UNIT_FIXTURES = REPO / "tests" / "unit" / "fixtures"

_COPIES: dict[Path, Path] = {}


def templated(text: str) -> str:
    """*text* with the token replaced by the artifact root."""
    return text.replace(TOKEN, ARTIFACT_ROOT)


def read_templated(path: Path) -> str:
    """The text of the fixture at *path*, its token templated."""
    return templated(path.read_text(encoding="utf-8"))


def templated_tree(src: Path) -> Path:
    """A copy of the directory *src* with the token templated in every text file, made once
    per process and removed at exit. The copy sits at the same path RELATIVE TO ITS OWN git
    repository (`<tmp>/tests/unit/fixtures`, `<tmp>` a `git init`), so a sibling path still
    resolves and a plan's repo-relative path reads the same as in the checkout."""
    src = src.resolve()
    if src not in _COPIES:
        home = Path(tempfile.mkdtemp(prefix="fr-fixtures-")).resolve()
        atexit.register(shutil.rmtree, home, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(home)], check=True)
        dest = home / src.relative_to(REPO)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"))
        for path in dest.rglob("*"):
            if path.is_file():
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                if TOKEN in text:
                    path.write_text(templated(text), encoding="utf-8")
        _COPIES[src] = dest
    return _COPIES[src]


def unit_fixture(name: str) -> Path:
    """The templated copy of `tests/unit/fixtures/<name>`."""
    return templated_tree(UNIT_FIXTURES) / name
