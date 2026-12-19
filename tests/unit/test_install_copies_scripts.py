"""Drift guard: the configuration app's setup script and the workflow it installs reach a
consumer's machine (spec 2026-12-09-quiet-cutover R23).

`scripts/setup-config-app.sh` and `scripts/workflows/fr-config-change.yml` live at the repo
root, so they ride install.sh's wholesale `$PLUGIN_ROOT/` -> `$MARKETPLACE_DIR/` rsync, as
`scripts/setup-release-app.sh` does; there is no per-file `cp` to grep for. What this pins is
that both exist and that nothing in that rsync would exclude either of them. The executed proof
is `tests/integration/test_install_sh.py`, which runs install.sh end to end.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
SHIPPED = (
    "scripts/fr-adopt-quiet.py",
    "scripts/setup-config-app.sh",
    "scripts/workflows/fr-config-change.yml",
)


def _rsync_line() -> str:
    text = (REPO_ROOT / "scripts" / "install.sh").read_text()
    m = re.search(r'rsync[^\n]*(?:\\\n[^\n]*)*"\$PLUGIN_ROOT/"\s+"\$MARKETPLACE_DIR/"', text)
    assert m, "install.sh must rsync $PLUGIN_ROOT/ -> $MARKETPLACE_DIR/"
    return m.group(0)


@pytest.mark.parametrize("rel", SHIPPED)
def test_the_file_exists_in_the_repo_root_the_installer_copies(rel: str) -> None:
    assert (REPO_ROOT / rel).is_file()


def test_the_marketplace_rsync_excludes_neither_the_script_nor_the_workflow() -> None:
    line = _rsync_line()
    assert "--filter" not in line and "--include" not in line and "--exclude-from" not in line
    for exclude in re.findall(r"--exclude=('[^']*'|\S+)", line):
        pattern = exclude.strip("'")
        for rel in SHIPPED:
            assert pattern not in rel.split("/") and pattern not in rel, (pattern, rel)
        assert pattern not in ("*.py", "*.sh", "*.yml", "scripts", "workflows"), pattern


def test_the_script_adds_the_shipped_workflow_source() -> None:
    script = (REPO_ROOT / "scripts" / "setup-config-app.sh").read_text()
    assert "scripts/workflows/fr-config-change.yml" in script
