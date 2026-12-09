"""The artifact root is `docs/fr` under every placement (spec 2026-12-09-quiet-cutover R47,
R48; plan 2026-12-07-cutover phase 2).

Every repo here is a local sandbox with a bare origin; nothing reaches a network.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.view import view_for

from tests.unit.settings_repo import git
from tests.unit.test_placement_merged import Product, quiet  # noqa: F401  (fixture)

# --- task 1: the constant, and a quiet feature root below it --------------------------


def test_the_root_is_docs_fr() -> None:
    assert paths.ARTIFACT_ROOT == "docs/fr"
    assert paths.OLD_ARTIFACT_ROOT == "docs/superpowers"
    for kind, rel in paths.KIND_DIRS.items():
        if kind in paths.CONFIG_KINDS:
            continue
        if "acceptance" in kind:
            assert rel.startswith("docs/acceptance"), (kind, rel)
        else:
            assert rel == "docs/fr" or rel.startswith("docs/fr/"), (kind, rel)
    assert paths.ARTIFACT_TREES == ("docs/fr", "docs/acceptance")


def test_the_old_root_maps_to_the_new_one() -> None:
    old = paths.OLD_ARTIFACT_ROOT
    assert paths.from_old_root(f"{old}/plans/x/_meta.yaml") == "docs/fr/plans/x/_meta.yaml"
    assert paths.from_old_root(old) == "docs/fr"
    assert paths.from_old_root("docs/superpowers-x/y") is None
    assert paths.from_old_root("docs/acceptance/features/a.yaml") is None
    assert paths.from_old_root("docs/fr/plans/x") is None


def _write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def test_a_feature_root_below_docs_fr_is_read_by_the_view(quiet: Product) -> None:  # noqa: F811
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, "docs/fr/runs/r.yaml", "run: r\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    assert view_for(quiet.root).show("run", "r.yaml", branch="feat/a") == "run: r\n"


# --- task 2 (b): a frozen quiet root still below the old name ---------------------------


def test_a_quiet_feature_root_below_the_old_root_is_read_by_the_view(
    quiet: Product,  # noqa: F811
) -> None:
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/runs/r.yaml", "run: old\n")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/plans/p/_meta.yaml", "plan: p\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    view = view_for(quiet.root)
    assert view.show("run", "r.yaml", branch="feat/a") == "run: old\n"
    assert view.files("plan", branch="feat/a") == {"p/_meta.yaml": "plan: p\n"}
    assert view.every("run") == {"feat__a": {"r.yaml": "run: old\n"}}


def test_the_new_root_wins_over_the_old_one_in_the_view(quiet: Product) -> None:  # noqa: F811
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/runs/r.yaml", "run: old\n")
    _write(froot, "docs/fr/runs/r.yaml", "run: new\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    view = view_for(quiet.root)
    assert view.show("run", "r.yaml", branch="feat/a") == "run: new\n"
    assert view.files("run", branch="feat/a") == {"r.yaml": "run: new\n"}
