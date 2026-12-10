"""An `origin/fr` that is not fr's (review pr1431-r8).

A repo may have an unrelated branch named `fr` (a French locale, say) whose root
`settings.yaml` is not fr's. A file with no live `placement` line is not a switch: it
reads as `repo`, as the hooks read it, and no fr command refuses over its schema. The
canonical-spelling rule (p6-r3) still holds for a file that DOES name placement. And
`fr placement move --to quiet` refuses to adopt such a branch as its parent.

Every repo is a local sandbox with a bare origin; nothing reaches a network.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, outside_repo
from fr.placement import move, quiet
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_drift import _switch_to


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    quiet._CACHE.clear()
    yield home
    quiet._CACHE.clear()


LOCALE = "locale: fr_FR\nstrings: messages.po\n"


def test_a_foreign_fr_branch_with_no_placement_line_reads_as_repo(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, LOCALE)
    assert quiet.read_switch(root) is None
    assert outside_repo(root) is None


def test_a_switch_naming_placement_badly_still_refuses(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, "placement: 'quiet'\n")
    with pytest.raises(SettingsError, match="spelled exactly"):
        quiet.read_switch(root)


def test_a_canonical_switch_with_a_foreign_key_still_refuses(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, "placement: quiet\nlocale: fr_FR\n")
    with pytest.raises(SettingsError):
        quiet.read_switch(root)


def test_move_to_quiet_refuses_an_origin_fr_that_is_not_a_switch(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, LOCALE)
    before = git(root, "ls-remote", "origin", "refs/heads/fr").split()[0]
    lines: list[str] = []
    with pytest.raises(SettingsError, match=r"origin/fr.*not an fr switch"):
        move.move(root, "quiet", emit=lines.append)
    assert git(root, "ls-remote", "origin", "refs/heads/fr").split()[0] == before
    assert not move.state_path(root).exists()


# --- R15: fr recognises its own `fr` branch by structure -----------------------------------


def _push_fr(root: Path, files: dict[str, str], *, orphan: bool = True) -> None:
    """Replace origin's `fr` with one commit holding *files*: an orphan beside the product,
    or (orphan=False) a branch cut from the product's head."""
    url = git(root, "remote", "get-url", "origin").strip()
    scratch = root.parent / "fr-structure"
    if orphan:
        git(root.parent, "init", "-q", "-b", "fr", str(scratch))
        git(scratch, "remote", "add", "origin", url)
    else:
        git(root.parent, "clone", "-q", url, str(scratch))
        git(scratch, "checkout", "-q", "-b", "fr")
        git(scratch, "rm", "-rfq", ".")  # a clean tree, so only the history is foreign
    git(scratch, "config", "user.name", "t")
    git(scratch, "config", "user.email", "t@example.invalid")
    for rel, text in files.items():
        (scratch / rel).parent.mkdir(parents=True, exist_ok=True)
        (scratch / rel).write_text(text)
    git(scratch, "add", "-A")
    git(scratch, "commit", "-qm", "chore(fr): feature write")
    git(scratch, "push", "-q", "--force", "origin", "fr")
    git(root, "fetch", "-q", "origin")
    quiet._CACHE.clear()


FEATURE_WRITE = {
    f"features/f1/{ARTIFACT_ROOT}/specs/s.md": "# s\n",
    "ledger/f0/docs/acceptance/features/s.yaml": "x: 1\n",
}


def test_an_fr_branch_holding_only_features_and_ledger_is_fr_own(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr(root, FEATURE_WRITE)
    assert quiet.fr_branch_problem(root) is None
    move._refuse_foreign_fr_branch(root)  # a move from repo to quiet goes on


def test_the_single_commit_switch_branch_of_before_9_2_is_still_accepted(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr(root, {"settings.yaml": "placement: quiet\n"})
    assert quiet.fr_branch_problem(root) is None


def test_an_fr_branch_with_another_top_level_path_is_refused_naming_it(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr(root, {**FEATURE_WRITE, "locales/fr.po": "x\n"})
    problem = quiet.fr_branch_problem(root)
    assert problem is not None and "locales" in problem
    with pytest.raises(SettingsError, match="locales"):
        move._refuse_foreign_fr_branch(root)


def test_an_fr_branch_sharing_history_with_the_product_is_refused(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr(root, FEATURE_WRITE, orphan=False)
    problem = quiet.fr_branch_problem(root)
    assert problem is not None and "shares history" in problem
    with pytest.raises(SettingsError, match="shares history"):
        move._refuse_foreign_fr_branch(root)
