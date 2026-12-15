"""`fr acceptance check` on a branch behind the default ref (spec
2026-11-29-batch-ci-evidence-truth R5-R7).

The effective matrix folds in rows and amendments the default ref gained since the
branch was cut; their refs name paths this branch's tree does not hold. Only the refs the
branch's own tree carries are held to resolve while it is behind. Every case builds real
git repos: "behind" is an ancestry fact.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.test_acceptance_fold import Repo, _git, _row

runner = CliRunner()
BASE = "2026-01-01-base"
ORIGIN = "docs/origin.md"


def _with_unit(row: dict[str, Any], ref: str) -> dict[str, Any]:
    return {**row, "origin": [f"widgets:{ORIGIN}"], "levels": {"unit": [f"widgets:{ref}"]}}


def _add_level(row: str, ref: str) -> dict[str, Any]:
    return {
        "row": row,
        "op": "add-level",
        "base": 0,
        "why": "more evidence",
        "level": "unit",
        "ref": f"widgets:{ref}",
    }


@pytest.fixture(autouse=True)
def _fresh() -> None:
    clear_fold_cache()


def _world(tmp_path: Path) -> Repo:
    """main holds `base-row` (ref `docs/base.md`, present); a branch `feat/b` is cut and holds
    its own row `b-row` (ref `docs/b.md`, present)."""
    repo = Repo(tmp_path)
    (repo.root / "docs").mkdir()
    for name in ("base", "b", "origin"):
        (repo.root / "docs" / f"{name}.md").write_text(f"{name}\n")
    repo.feature(BASE, rows=[_with_unit(_row("base-row"), "docs/base.md")])
    repo.feature("2026-01-02-b", rows=[_with_unit(_row("b-row"), "docs/b.md")], merge=False)
    return repo


def _main_gains(repo: Repo, feature: str, **kw: Any) -> None:
    """main moves on (the branch stays where it is), and the move is fetched."""
    branch = _git(repo.root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    repo.feature(feature, **kw)
    repo.checkout(branch)


def _check(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("FR_REPO_ROOT", str(repo.root))
    return runner.invoke(app, ["acceptance", "check", "--no-fetch"])


def test_a_ref_only_the_default_ref_added_is_skipped_while_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a-missing-in-b.md")])

    res = _check(repo, monkeypatch)

    assert res.exit_code == 0, res.output
    assert "ref does not resolve" not in res.output
    warn = next(ln for ln in res.output.splitlines() if "behind" in ln)
    assert "origin/main" in warn and "2 refs of 1 row" in warn


def test_an_amendment_added_on_main_to_a_row_the_branch_holds_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", amendments=[_add_level("base-row", "docs/not-in-b.md")])

    res = _check(repo, monkeypatch)

    assert res.exit_code == 0, res.output
    assert "ref does not resolve" not in res.output
    assert any("behind" in ln for ln in res.output.splitlines())


def test_the_branchs_own_bad_ref_is_still_an_error_while_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _world(tmp_path)
    (repo.root / "docs" / "b.md").unlink()
    repo.commit("drop b.md")
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a.md")])

    res = _check(repo, monkeypatch)

    assert res.exit_code == 1
    assert "row b-row: ref does not resolve" in res.output


def test_after_merging_main_a_broken_ref_of_main_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a.md")])
    _git(repo.root, "merge", "-q", "origin/main", "-m", "merge main")
    assert (
        subprocess.run(
            ["git", "-C", str(repo.root), "merge-base", "--is-ancestor", "origin/main", "HEAD"]
        ).returncode
        == 0
    )

    res = _check(repo, monkeypatch)

    assert res.exit_code == 1
    assert "row a-row: ref does not resolve" in res.output
    assert "behind" not in res.output


# --- review p1-r6: every path on which held_refs answers None (no loosening) ---


def test_held_refs_is_none_while_up_to_date(tmp_path: Path) -> None:
    from fr.acceptance.fold import held_refs

    repo = _world(tmp_path)
    repo.checkout("main")

    assert held_refs(repo.root) is None


def test_held_refs_is_none_without_a_default_ref(tmp_path: Path) -> None:
    from fr.acceptance.fold import held_refs

    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a.md")])
    _git(repo.root, "remote", "remove", "origin")

    assert held_refs(repo.root) is None


def test_held_refs_is_none_when_git_cannot_say(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.git
    from fr.acceptance.fold import held_refs

    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a.md")])
    monkeypatch.setattr(
        fr.git,
        "git_answer",
        lambda root, *args: subprocess.CompletedProcess(args, 128, "", "fatal: bad ref"),
    )

    assert held_refs(repo.root) is None


def test_held_refs_is_none_under_quiet_placement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.acceptance.fold as fold

    repo = _world(tmp_path)
    _main_gains(repo, "2026-01-03-a", rows=[_with_unit(_row("a-row"), "docs/a.md")])
    assert fold.held_refs(repo.root) is not None  # behind, repo placement: held
    monkeypatch.setattr(fold, "outside_repo", lambda root: root)

    assert fold.held_refs(repo.root) is None
