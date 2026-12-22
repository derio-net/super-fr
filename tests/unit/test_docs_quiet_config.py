"""`fr docs check` under quiet with no `fr-config` worktree, which is how CI runs it
(super-fr#1974): it reads the page list from the fetched branch, never "nothing to check"."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_docs_cmd import CONFIG, PAGE
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A quiet repo whose page covers `src/x.py`, on a branch that changed only the latter."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    root = make_repo(tmp_path)
    (root / "docs").mkdir()
    (root / "docs" / "a.md").write_text(PAGE)
    (root / "src").mkdir()
    (root / "src" / "x.py").write_text("x = 1\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "page")
    git(root, "push", "-q", "origin", "main")
    push_quiet_switch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/q")
    (root / "src" / "x.py").write_text("x = 2\n")
    git(root, "commit", "-qam", "change")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return root


def _put_config(root: Path, text: str) -> None:
    """*text* as `.fr/docs.yaml` on `origin/fr-config`, beside the switch."""
    wt = root.parent / "cfg"
    git(root, "worktree", "add", "-q", "--detach", str(wt), "origin/fr-config")
    (wt / ".fr" / "docs.yaml").write_text(text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "docs")
    git(wt, "push", "-q", "origin", "HEAD:refs/heads/fr-config")
    git(root, "worktree", "remove", "--force", str(wt))
    git(root, "fetch", "-q", "origin")


def _check() -> tuple[int, str]:
    done = CliRunner().invoke(app, ["docs", "check"])
    return done.exit_code, done.output


@pytest.mark.parametrize("detached", [False, True])
def test_the_config_is_read_from_the_fetched_branch(root: Path, detached: bool) -> None:
    _put_config(root, CONFIG)
    if detached:
        git(root, "checkout", "-q", "--detach")
    code, out = _check()
    assert code == 1 and "src/x.py" in out, out
    assert not (Path.home() / ".cache" / "fr" / "worktrees").exists()  # a read makes nothing


def test_a_bad_config_on_the_branch_is_an_error(root: Path) -> None:
    _put_config(root, "pages: [a]\nbogus: 1\n")
    code, out = _check()
    assert code == 2 and ".fr/docs.yaml" in out, out


def test_a_branch_without_the_file_owes_nothing(root: Path) -> None:
    code, out = _check()
    assert code == 0 and "nothing to check" in out, out


def test_a_shallow_clone_that_shows_no_config_is_an_error(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It fetched one branch, so it cannot tell a quiet repo from one with no pages."""
    _put_config(root, CONFIG)
    shallow = tmp_path / "shallow"
    origin = (tmp_path / "origin.git").as_uri()
    git(tmp_path, "clone", "-q", "--depth", "1", "-b", "main", origin, str(shallow))
    monkeypatch.setenv("FR_REPO_ROOT", str(shallow))
    code, out = _check()
    assert code == 2 and "fetch-depth: 0" in out, out


def test_a_base_that_does_not_exist_is_an_error_without_a_config_too(root: Path) -> None:
    done = CliRunner().invoke(app, ["docs", "check", "--base", "origin/nope"])
    assert done.exit_code == 2 and "origin/nope" in done.output, done.output


def test_a_shallow_clone_that_has_the_branch_can_tell(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shallow = tmp_path / "shallow"
    origin = (tmp_path / "origin.git").as_uri()
    git(tmp_path, "clone", "-q", "--depth", "1", "--no-single-branch", origin, str(shallow))
    monkeypatch.setenv("FR_REPO_ROOT", str(shallow))
    code, out = _check()
    assert code == 0 and "nothing to check" in out, out


def test_a_quiet_repo_fails_a_page_that_gives_the_repo_layout_unqualified(root: Path) -> None:
    """Spec 2026-12-docs-placement-accuracy R5, R8: the placement `load_config` read is the
    one the check judges the pages by; qualifying the unit passes."""
    _put_config(root, CONFIG)
    plans = f"{ARTIFACT_ROOT}/plans/x.yaml"
    page = root / "docs" / "a.md"
    page.write_text(PAGE + f"\nPlans live in {plans}.\n")
    git(root, "commit", "-qam", "page")
    code, out = _check()
    assert code == 1 and f"placement: docs/a.md:9: names {plans}" in out, out
    assert "this repo is quiet" in out, out
    page.write_text(PAGE + f"\nUnder the repo placement, plans live in {plans}.\n")
    git(root, "commit", "-qam", "qualified")
    code, out = _check()
    assert code == 0 and "placement" not in out, out


def test_delivers_docs_witness_refuses_an_unqualified_page_in_a_quiet_repo(root: Path) -> None:
    """Lens review l-tests-r4: `deliver`'s witness judges the pages by the placement
    `load_config` read (R8), so it refuses the placement finding."""
    from fr.run.evidence.derived import docs_witness

    _put_config(root, CONFIG)
    plans = f"{ARTIFACT_ROOT}/plans/x.yaml"
    (root / "docs" / "a.md").write_text(PAGE + f"\nPlans live in {plans}.\n")
    git(root, "commit", "-qam", "page")
    verdict = docs_witness("docs", root, announce=False)
    assert verdict.witness is None
    text = "\n".join(say.text for say in verdict.refusal)
    assert f"placement: docs/a.md:9: names {plans}" in text, text


def test_a_directory_git_cannot_answer_for_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("FR_REPO_ROOT", str(plain))
    code, out = _check()
    assert code == 2 and "ls-files" in out, out
