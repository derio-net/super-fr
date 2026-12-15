"""The name of a branch's directory while this clone's `fr` holds commits that are not pushed
(spec 2026-12-12-fr-branch-layout §A): it is free here and on the branch as it was fetched.

Every repo is a local sandbox with a bare origin.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.stealth_repo import approved_asks, stealth_home
from tests.unit.test_feature_ownership import Shop, quiet, shop

__all__ = ["approved_asks", "quiet", "shop", "stealth_home"]

pytestmark = pytest.mark.usefixtures("approved_asks")

ADD = ("change", "add", "--bump", "patch", "--summary", "s")
MONTH = feature_id_of("x")[:7]


def _feature(name: str, branch: str) -> dict[str, str]:
    return {f"features/{MONTH}/{name}/feature.yaml": f"fr_schema: 1\nbranch: {branch}\n",
            f"features/{MONTH}/{name}/spec.md": "---\nfr_schema: 3\n---\n# S\n"}  # fmt: skip


def _names(shop: Shop) -> set[str]:
    return {n.split("/")[2] for n in shop.tree() if n.startswith("features/")}


def _unpushed(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The workspace of `feat/other`, whose feature is in this clone alone."""
    other = shop.on("feat/other")
    url = git(shop.product, "remote", "get-url", "origin").strip()
    git(shop.product, "remote", "set-url", "origin", f"{url}.gone")
    said = shop.fr(other, "run", "start", "fr-goal", "--branch", "feat/other",
                   "--no-fetch")  # fmt: skip
    assert "in this clone alone" in said
    git(shop.product, "remote", "set-url", "origin", url)
    assert "other" not in _names(shop)
    return other


def test_a_name_taken_elsewhere_gets_a_number_while_another_feature_is_not_pushed(
    quiet: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = quiet.on("feat/widget")
    other = _unpushed(quiet, monkeypatch)
    quiet.write(tmp_path, _feature("widget", "fix/widget"))

    quiet.fr(at, *ADD)

    assert _names(quiet) == {"widget", "widget-2", "other"}
    assert "branch: fix/widget" in quiet.show(f"features/{MONTH}/widget/feature.yaml")
    assert "branch: feat/widget" in quiet.show(f"features/{MONTH}/widget-2/feature.yaml")
    for checkout in (at, other):
        quiet.fr(checkout, "push")


def test_a_name_known_to_be_taken_is_not_used_offline_either(
    quiet: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = quiet.on("feat/widget")
    _unpushed(quiet, monkeypatch)
    quiet.write(tmp_path, _feature("widget", "fix/widget"))
    git(at, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    url = git(quiet.product, "remote", "get-url", "origin").strip()
    git(quiet.product, "remote", "set-url", "origin", f"{url}.gone")

    said = quiet.fr(at, *ADD, code=2)  # the fragment itself cannot be pushed

    assert f"{MONTH}-widget-2 is 'feat/widget''s feature in this clone alone" in said
    git(quiet.product, "remote", "set-url", "origin", url)
    quiet.fr(at, "push")
    assert _names(quiet) == {"widget", "widget-2", "other"}


def test_offline_a_free_name_is_kept_here_and_pushed_later(
    quiet: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = _unpushed(quiet, monkeypatch)
    quiet.fr(other, "push")
    assert _names(quiet) == {"other"}


def test_the_branch_of_another_clone_gets_no_second_directory(
    shop: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`feat/widget` started on another host, and this clone (under quiet) has commits it did
    not push."""
    at = shop.on("feat/widget")
    if shop.stealth is None:
        _unpushed(shop, monkeypatch)
    shop.write(tmp_path, _feature("widget", "feat/widget"))

    shop.fr(at, *ADD)

    assert _names(shop) == {"widget"} | ({"other"} if shop.stealth is None else set())
    assert f"features/{MONTH}/widget/change.yaml" in shop.tree()


def test_a_taken_name_gets_a_number_under_stealth_too(shop: Shop, tmp_path: Path) -> None:
    at = shop.on("feat/widget")
    shop.write(tmp_path, _feature("widget", "fix/widget"))
    shop.fr(at, *ADD)
    assert _names(shop) == {"widget", "widget-2"}
