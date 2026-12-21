"""`FR_SHIPPED_DEFAULTS_DIR` for a test that built a flat directory of one kind's manifests.

The per-kind `FR_SHIPPED_WORKFLOWS_DIR` / `_VERIFICATIONS_DIR` / `_LENSES_DIR` are refused
from fr 9.2 (spec 2026-11-28-s1-followups R6), so a test that set one would turn red the
day a release crosses the gate (R10). `defaults_root(flat, kind)` gives the one variable's
value instead: a tree beside *flat* whose `<kind>/` is a link to it, so the test keeps
writing its manifests where it always did.
"""

from __future__ import annotations

import os
from pathlib import Path

FROZEN_V1_WORKFLOWS = (
    Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr" / "workflow" / "v1"
)
"""The frozen version-1 definitions a recorded `@1` cursor resolves to (spec
2026-12-batch-workflow-solo §B)."""


def legacy_defaults(base: Path) -> Path:
    """A `FR_SHIPPED_DEFAULTS_DIR` below *base* whose `workflows/` holds the frozen version-1
    shapes: a test of the engine as a legacy (`@1`) cursor drives it. The shipped defaults are
    schema 2 since phase 5 of that spec; the suite runs a new run on them only where a test
    asks for them (`@pytest.mark.shipped_defaults`). Lenses and verifications fall through to
    the wheel's copies, file by file."""
    import shutil

    root = Path(base) / "v1-defaults"
    if not (root / "workflows").is_dir():
        root.mkdir(parents=True, exist_ok=True)
        staged = root / f".workflows-{os.getpid()}"
        shutil.copytree(FROZEN_V1_WORKFLOWS, staged)
        try:
            staged.rename(root / "workflows")
        except OSError:  # another worker made it first: the same bytes
            shutil.rmtree(staged, ignore_errors=True)
    return root


def defaults_root(flat: Path, kind: str = "workflows") -> Path:
    """A `FR_SHIPPED_DEFAULTS_DIR` whose `<kind>/` is *flat* (created if missing)."""
    flat = Path(flat).absolute()
    if flat.name == kind:  # already `<root>/<kind>`: nothing to build
        return flat.parent
    root = flat.parent / f"{flat.name}.defaults"
    link = root / kind
    if not link.is_symlink():
        root.mkdir(parents=True, exist_ok=True)
        # Relative, so a tree copied from a fixture template still points at its own copy.
        link.symlink_to(os.path.relpath(flat, root), target_is_directory=True)
    return root
