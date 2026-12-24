"""One rule for live, landed and waiting, shared by quiet plan discovery and the listing of
ready tickets (spec 2026-12-batch-ready-tickets R4)."""

from __future__ import annotations

import subprocess
from typing import Any

import pytest
from fr.placement import merged, refhistory
from fr.placement.live import ForgeHistoryError, LiveFeatures
from fr.placement.merged import MergedPr
from fr.placement.view import placement_view
from fr.settings import SettingsError

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet", "stealthy"]


class Forge:
    """The forge's merged pull requests of a branch, or a failed read."""

    def __init__(self, prs: dict[str, list[MergedPr]] | None = None, *, fail: bool = False):
        self.prs, self.fail = prs or {}, fail

    def merged_prs(self, branch: str, *, strict: bool = False) -> list[MergedPr]:
        if self.fail:
            raise RuntimeError("HTTP 502")
        return list(self.prs.get(branch, []))


def _live(product: CleanProduct) -> LiveFeatures:
    return LiveFeatures(placement_view(product.root))


def _state(product: CleanProduct, name: str, forge: Any = None) -> str:
    return _live(product).state(product.feature_id(name), forge or Forge())


def _claim(product: CleanProduct, name: str, text: str) -> None:
    (product.feature_root(name) / "feature.yaml").write_text(text)
    product.fr_commit(name)


def test_an_unmerged_claim_is_live_and_a_merge_commit_landed(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.feature("b")
    assert _state(quiet, "a") == "live"
    quiet.merge("b")
    assert _state(quiet, "b") == "landed"


def test_a_squash_merge_only_the_forge_knows_has_landed(quiet: CleanProduct) -> None:
    quiet.feature("a")
    tip = quiet.merge("a", squash=True)
    assert _state(quiet, "a") == "live"
    squashed = Forge({"feat/a": [MergedPr(7, "feat/a", tip)]})
    assert _state(quiet, "a", squashed) == "landed"


def test_an_earlier_claim_that_landed_keeps_the_feature_landed(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.merge("a")
    tip = git(quiet.ops, "rev-parse", "main").strip()
    git(quiet.ops, "push", "-q", "origin", f"{tip}:refs/heads/feat/a2")
    _claim(quiet, "a", f"fr_schema: 1\nbranch: feat/a2\nbase: {tip}\n")
    git(quiet.ops, "fetch", "-q", "origin")
    assert _state(quiet, "a") == "landed"


def test_a_feature_with_no_claim_waits(quiet: CleanProduct) -> None:
    quiet.feature("a")
    _claim(quiet, "a", "fr_schema: 1\n")
    assert _state(quiet, "a") == "waiting"


@pytest.mark.parametrize(
    ("claim", "why"),
    [
        ("fr_schema: 1\nbranch: feat/a\nfork: someone\nbase: {base}\n", "live branch and base"),
        ("fr_schema: 1\nbranch: feat/a\n", "live branch and base"),
    ],
)
def test_a_claim_that_cannot_be_judged_refuses(quiet: CleanProduct, claim: str, why: str) -> None:
    quiet.feature("a")
    base = git(quiet.ops, "rev-parse", "main").strip()
    _claim(quiet, "a", claim.format(base=base))
    with pytest.raises(SettingsError, match=why):
        _state(quiet, "a")


def test_a_merge_the_default_ref_lacks_refuses_and_a_forge_failure_says_so(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a")
    quiet.feature("b")
    elsewhere = Forge({"feat/a": [MergedPr(7, "feat/a", "f" * 40)]})
    live = _live(quiet)
    with pytest.raises(SettingsError, match="merge absent from"):
        live.state(quiet.feature_id("a"), elsewhere)
    with pytest.raises(ForgeHistoryError, match="unreadable forge merge history"):
        live.state(quiet.feature_id("a"), Forge(fail=True))
    assert live.state(quiet.feature_id("b"), Forge()) == "live"


def test_a_shallow_clone_refuses(quiet: CleanProduct, tmp_path) -> None:
    quiet.feature("a")
    (quiet.root / ".git" / "shallow").write_text(git(quiet.root, "rev-parse", "main"))
    with pytest.raises(SettingsError, match="shallow"):
        _state(quiet, "a")


def test_discovery_refuses_a_shallow_history_before_it_looks_for_the_plan(
    quiet: CleanProduct,
) -> None:
    from pathlib import Path

    from fr.placement.dispatch import QuietPlans

    quiet.feature("a")
    (quiet.root / ".git" / "shallow").write_text(git(quiet.root, "rev-parse", "main"))
    with pytest.raises(SettingsError, match="shallow"):
        QuietPlans(quiet.root).live(None, Path("no-such-plan"))  # type: ignore[arg-type]


def _git_processes(monkeypatch: pytest.MonkeyPatch, product: CleanProduct, names: list) -> int:
    refhistory.clear()
    merged._VIEWS.clear()
    real, calls = subprocess.run, []

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        if isinstance(argv, list) and argv[:1] == ["git"]:
            calls.append(argv)
        return real(argv, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", run)
        live = _live(product)
        fids = [product.feature_id(n) for n in names]
        live.read(fids)
        assert {live.state(f, Forge()) for f in fids} == {"live"}
    return len(calls)


def test_the_claims_of_many_features_are_read_in_one_go(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("a", "b"):
        quiet.feature(name)
    few = _git_processes(monkeypatch, quiet, ["a", "b"])
    for name in ("c", "d", "e", "f"):
        quiet.feature(name)
    assert _git_processes(monkeypatch, quiet, ["a", "b", "c", "d", "e", "f"]) == few


def test_a_stealth_tracking_view_is_judged_against_the_targets_default(
    stealthy: CleanProduct,
) -> None:
    stealthy.feature("a")
    stealthy.feature("b")
    stealthy.merge("b")
    assert _state(stealthy, "a") == "live"
    assert _state(stealthy, "b") == "landed"


def test_under_repo_a_run_landed_when_the_default_holds_its_cursor(tmp_path) -> None:
    from fr.artifacts.layout import repo_rel
    from fr.artifacts.paths import to_old_root
    from fr.placement.live import landed_on_default

    from tests.unit.settings_repo import make_repo

    repo = make_repo(tmp_path)
    for kind, run, branch, old in [
        ("run", "x", "feat/x", False), ("run-archived", "y", "feat/y", False),
        ("run", "z", "feat/other", False), ("run", "old", "feat/old", True),
        ("run-archived", "older", "feat/older", True),
    ]:  # fmt: skip
        rel = repo_rel(kind, run)
        path = repo / str(to_old_root(rel) if old else rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"schema_version: 14\nrun: {run}\nbranch: {branch}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "landed runs")
    git(repo, "push", "-q", "origin", "main")
    runs = [("x", "feat/x"), ("x", "feat/again"), ("y", "feat/y"), ("z", "feat/z"),
            ("w", "feat/w"), ("old", "feat/old"), ("older", "feat/older")]  # fmt: skip
    assert landed_on_default(repo, runs) == {
        ("x", "feat/x"), ("y", "feat/y"), ("old", "feat/old"), ("older", "feat/older"),
    }  # fmt: skip
