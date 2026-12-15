"""A file that is in a feature's directory and is none of its artifacts is never read as one
(spec 2026-12-12-fr-branch-layout R3): whoever reads the pushed branch gets the run's own
cursor, and `fr validate artifacts` names the file."""

from __future__ import annotations

import pytest
from fr.artifacts.clean_layout import file_role, role_of
from fr.artifacts.paths import outside_repo
from fr.artifacts.validate import validate_repo
from fr.artifacts.view import ViewUnreachable
from fr.placement import view as placement_view
from fr.placement.clean_read import At, every

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.test_run_found_anywhere import _cursor

__all__ = ["clean_quiet"]

BEFORE, AFTER = "a-stray.yaml", "stray.yaml"
"""One sorts before `run.yaml` and one after it."""


@pytest.fixture
def product(clean_quiet: CleanProduct) -> CleanProduct:
    clean_quiet.feature("a")
    clean_quiet.complete_plan("a")
    fid = clean_quiet.feature_id("a")
    clean_quiet.write("a", {"runs/a/run.yaml": _cursor(fid, "spec.md", "plans/a")})
    assert outside_repo(clean_quiet.root) == "quiet"
    return clean_quiet


def _run_file(product: CleanProduct) -> str:
    return (product.feature_root("a") / "runs/a/run.yaml").read_text()


@pytest.mark.parametrize("name", [BEFORE, AFTER, "deep/run.yaml", "other.md"])
def test_a_stray_file_in_a_runs_folder_never_replaces_its_cursor(
    product: CleanProduct, name: str
) -> None:
    own, fid = _run_file(product), product.feature_id("a")
    product.write("a", {f"runs/a/{name}": own.replace("feat/a", "feat/b")})
    view = placement_view.placement_view(product.root)
    assert view.show("run", fid, branch="feat/a") == own
    assert view.files("run", branch="feat/a") == {f"{fid}.yaml": own}
    assert view.every("run")[fid] == {f"{fid}.yaml": own}
    assert view.artifact("run", fid) == {f"{fid}.yaml": own}


@pytest.mark.parametrize("name", [BEFORE, AFTER])
def test_validation_names_a_stray_file(product: CleanProduct, name: str) -> None:
    def named() -> list[str]:
        issues = validate_repo(product.root, kind_name="feature").issues
        return [i.path.name for i in issues if "no file of a feature" in i.message]

    assert named() == []
    product.write("a", {f"runs/a/{name}": "x: 1\n"})
    assert named() == [name]


def test_a_files_role_is_its_own_place_and_a_folders_is_not(product: CleanProduct) -> None:
    fid, month = "2026-12-a", "2026-12"
    assert role_of(fid, month, ["runs", "a"]) == ("run", fid, "")  # the folder
    for parts in (["runs", "a"], ["plans", "a"], ["runs", "a", "records"],
                  ["runs", "a", "stray.yaml"], ["runs", "a", "usage.yaml", "x"],
                  ["after-merge", "stray.yaml"], ["stray.md"]):  # fmt: skip
        assert file_role(fid, month, parts) is None, parts
    assert file_role(fid, month, ["runs", "a", "run.yaml"]) == ("run", fid, "")
    assert file_role(fid, month, ["plans", "a", "01.yaml"]) == ("plan", f"{fid}--a", "01.yaml")


def test_two_files_that_are_one_artifact_are_refused_naming_both(
    product: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No path of the layout gives two; a rule that does one day must not pick one of them."""
    fid = product.feature_id("a")
    view = placement_view.placement_view(product.root)
    tip = view._clean(None)
    one = f"features/{fid[:7]}/a/runs/a/run.yaml"
    two = f"features/{fid[:7]}/a/feature.yaml"
    files = [
        placement_view._File(fid, "run", fid, f"{fid}.yaml", path, False) for path in (one, two)
    ]
    monkeypatch.setattr(placement_view.PlacementView, "_files", lambda self, commit: tuple(files))
    with pytest.raises(ViewUnreachable) as shown:
        view.show("run", fid, branch="feat/a")
    listed = [At(fid, fid, "", path, False) for path in (one, two)]
    with pytest.raises(ViewUnreachable) as read:
        every(view.repo, tip, listed, "run", None)
    for refusal in (shown, read):
        assert one in str(refusal.value) and two in str(refusal.value)
