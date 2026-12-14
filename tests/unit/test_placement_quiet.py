"""The quiet placement's switch and settings source (spec 2026-11-04-repo-feature-settings
R2, R4, R23 "the switch"; plan 2026-11-12-placement-resolver phase 3, task 1).

Every repo here is a clone of a LOCAL bare origin: nothing touches the network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import space_for
from fr.settings import SettingsError, load_settings
from fr.settings.load import SERVABLE_PLACEMENTS

from tests.unit.settings_repo import feature_id_of, feature_path, git, land_on_main, make_repo

# S1's transition behaviour, before fr 9.2 (spec 2026-11-28-s1-followups R10).
pytestmark = pytest.mark.s1_open

QUIET = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n"


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def push_fr_branch(root: Path, settings_text: str | None) -> None:
    """An orphan `fr` branch on origin, root settings.yaml holding *settings_text*;
    the local branch is deleted again so only `origin/fr` speaks."""
    back = git(root, "symbolic-ref", "--short", "HEAD").strip()
    git(root, "checkout", "-q", "--orphan", "fr")
    git(root, "rm", "-rfq", ".")
    if settings_text is not None:
        (root / "settings.yaml").write_text(settings_text)
    else:
        (root / "notes.md").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "fr")
    git(root, "push", "-q", "origin", "fr")
    git(root, "checkout", "-q", back)
    git(root, "branch", "-q", "-D", "fr")


def push_quiet_switch(root: Path, settings_text: str) -> None:
    """A quiet switch as `fr settings init --quiet` leaves it before fr 9.2: the orphan
    `fr` branch holding the old copy AND `fr-config` holding the same bytes at
    `.fr/settings.yaml`. It reads as quiet on both sides of S1's transition gate (spec
    2026-11-28-s1-followups R10): for a test that needs a quiet repo, not the old switch."""
    push_fr_branch(root, settings_text)
    push_config_branch(root, settings_text)


def quiet_repo_both(tmp_path: Path, branch: str = "feat/q") -> Path:
    """`quiet_repo` with the switch on both branches (`push_quiet_switch`)."""
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    git(root, "checkout", "-q", "-b", branch)
    return root


def quiet_repo(tmp_path: Path, branch: str = "feat/q") -> Path:
    root = make_repo(tmp_path)
    push_fr_branch(root, QUIET)
    git(root, "checkout", "-q", "-b", branch)
    return root


def test_quiet_is_servable() -> None:
    assert "quiet" in SERVABLE_PLACEMENTS


def test_an_origin_fr_switch_reads_as_quiet(tmp_path: Path, _home: Path) -> None:
    root = quiet_repo(tmp_path)
    space = space_for(root)
    assert space.placement == "quiet"
    assert space.root == _home / ".cache" / "fr" / "worktrees" / "work" / "fr"
    assert space.feature == feature_id_of("q")


def test_the_quiet_policy_comes_from_origin_fr(tmp_path: Path) -> None:
    root = quiet_repo(tmp_path)
    eff = load_settings(root)
    assert eff.settings.placement == "quiet"
    assert eff.settings.forge.labels == "off"
    assert eff.sources["forge.labels"] == "quiet"
    assert eff.sources["placement"] == "quiet"
    assert eff.sources["git.push"] == "default"
    assert eff.source == "quiet"
    assert eff.ref == "refs/remotes/origin/fr"


def test_the_switch_is_read_by_commit_never_a_working_tree(tmp_path: Path) -> None:
    root = quiet_repo(tmp_path)
    # A settings.yaml sitting in the product checkout is nobody's switch.
    (root / "settings.yaml").write_text("schema: 1\nplacement: repo\n")
    assert space_for(root).placement == "quiet"


@pytest.mark.parametrize("text", ["schema: 1\nplacement: repo\n", None])
def test_an_fr_branch_saying_repo_or_nothing_is_no_switch(tmp_path: Path, text: str | None) -> None:
    root = make_repo(tmp_path)
    push_fr_branch(root, text)
    assert space_for(root).placement == "repo"
    assert load_settings(root).source != "quiet"


def test_no_origin_is_repo_even_with_a_local_fr_branch(tmp_path: Path) -> None:
    root = tmp_path / "solo"
    git(tmp_path, "init", "-q", "-b", "main", str(root))
    git(root, "config", "user.name", "t")
    git(root, "config", "user.email", "t@example.invalid")
    (root / "a.md").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "seed")
    git(root, "checkout", "-q", "--orphan", "fr")
    git(root, "rm", "-rfq", ".")
    (root / "settings.yaml").write_text(QUIET)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "fr")
    git(root, "checkout", "-q", "main")
    assert space_for(root).placement == "repo"
    assert load_settings(root).settings.placement == "repo"


def test_a_stealth_marker_outranks_the_switch(tmp_path: Path) -> None:
    """Stealth (chosen per run) is read before the quiet switch; a marker that records it
    without its tracking ref refuses instead of falling back to quiet (R24)."""
    root = quiet_repo(tmp_path)
    marker = {"toplevel": str(root), "branch": "feat/q", "mode": "worktree"}
    (root / ".fr-isolation").write_text(json.dumps({**marker, "placement": "stealth"}))
    with pytest.raises(SettingsError, match="without its `tracking` ref"):
        space_for(root)


def test_a_default_branch_settings_file_is_ignored_under_quiet_with_a_note(
    tmp_path: Path,
) -> None:
    root = make_repo(tmp_path)
    land_on_main(root, "forge:\n  labels: on\n  comments: off\n")
    push_fr_branch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/q")
    eff = load_settings(root)
    assert eff.settings.forge.labels == "off"  # the switch's value
    assert eff.settings.forge.comments == "on"  # the default, not main's `off`
    assert ".fr/settings.yaml" in eff.ref_note and "ignored" in eff.ref_note


def test_a_repo_file_claiming_quiet_is_refused_pointing_at_the_switch(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    land_on_main(root, "placement: quiet\n")
    with pytest.raises(SettingsError) as caught:
        load_settings(root)
    message = str(caught.value)
    assert ".fr/settings.yaml" in message and "fr settings init --quiet" in message


def test_two_branches_of_one_name_share_no_directory(tmp_path: Path) -> None:
    """Two branches may name their features alike (gh#1419: `feat/a__b` and `feat__a/b` once
    shared an id): each gets a directory of its own, so neither writes into the other's."""
    root = quiet_repo(tmp_path, "feat/same")
    first = layout_for(root).start()
    git(root, "checkout", "-q", "-b", "fix/same")
    second = layout_for(root).start()
    assert (first, second) == (feature_id_of("same"), feature_id_of("same-2"))


def test_settings_paths_prints_the_quiet_answers(
    tmp_path: Path, _home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands.settings_cmd import paths_answers

    root = quiet_repo(tmp_path)
    answers = paths_answers(root)
    fr_root = _home / ".cache" / "fr" / "worktrees" / "work" / "fr"
    feature = fr_root / feature_path("q")
    assert answers["FR_PLACEMENT"] == "quiet"
    assert answers["FR_FEATURE"] == feature_id_of("q")
    assert answers["FR_FEATURE_DIR"] == str(feature)
    assert answers["FR_SPEC_FILE"] == str(feature / "spec.md")
    assert answers["FR_PLANS_DIR"] == str(feature / "plans")
    # the worktree was created on demand from origin/fr, on a local `fr` branch, and the
    # feature's directory with it, so that a tool may write there
    assert (fr_root / "settings.yaml").is_file()
    assert git(fr_root, "symbolic-ref", "--short", "HEAD").strip() == "fr"
    assert (feature / "feature.yaml").is_file()


def test_a_same_named_repo_never_reuses_another_repos_fr_worktree(tmp_path: Path) -> None:
    """Two repos called `work` share `~/.cache/fr/worktrees/work/fr`: the second must
    refuse rather than write its artifacts into the first one's `fr` branch."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first = quiet_repo(tmp_path / "a")
    assert space_for(first).placement == "quiet"  # creates the shared path for `a`
    second = quiet_repo(tmp_path / "b")
    with pytest.raises(SettingsError) as caught:
        space_for(second)
    message = str(caught.value)
    assert str(tmp_path / "a") in message and str(tmp_path / "b") in message


def test_a_new_fr_worktree_of_an_old_local_branch_is_brought_up_to_origin(tmp_path: Path) -> None:
    """A clone may hold a local `fr` and no worktree of it (`fr settings init --quiet` leaves
    that). The worktree made of it holds what was fetched, not what the branch was left at."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "branch", "--no-track", "fr", "origin/fr")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(other))
    (other / "note.txt").write_text("from another host\n")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "chore(fr): another host")
    git(other, "push", "-q", "origin", "fr")
    git(repo, "fetch", "-q", "origin")

    made = space_for(repo).root

    assert (made / "note.txt").read_text() == "from another host\n"
    assert git(made, "rev-parse", "HEAD") == git(repo, "rev-parse", "origin/fr")


def test_a_worktree_at_the_path_not_on_fr_is_refused(tmp_path: Path, _home: Path) -> None:
    root = quiet_repo(tmp_path)
    path = _home / ".cache" / "fr" / "worktrees" / "work" / "fr"
    path.parent.mkdir(parents=True)
    git(root, "worktree", "add", "-q", "-b", "other", str(path), "main")
    with pytest.raises(SettingsError, match="refs/heads/fr"):
        space_for(root)


# --- S1 (spec 2026-11-19-event-driven-a-la-carte R5, R6, R13): the switch on fr-config -----


def push_config_branch(root: Path, settings_text: str | None) -> None:
    """An orphan `fr-config` branch on origin whose tree is `.fr/` (`.fr/settings.yaml`
    holding *settings_text*); the local branch is deleted so only `origin/fr-config`
    speaks."""
    back = git(root, "symbolic-ref", "--short", "HEAD").strip()
    git(root, "checkout", "-q", "--orphan", "fr-config")
    git(root, "rm", "-rfq", ".")
    (root / ".fr").mkdir(exist_ok=True)
    if settings_text is not None:
        (root / ".fr" / "settings.yaml").write_text(settings_text)
    else:
        (root / ".fr" / "ci.yaml").write_text("tests: local\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "fr-config")
    git(root, "push", "-q", "origin", "fr-config")
    git(root, "checkout", "-q", back)
    git(root, "branch", "-q", "-D", "fr-config")


def test_the_switch_on_fr_config_reads_as_quiet(tmp_path: Path) -> None:
    from fr.placement.quiet import read_switch

    root = make_repo(tmp_path)
    push_config_branch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/q")
    assert read_switch(root) is not None
    eff = load_settings(root)
    assert eff.settings.placement == "quiet"
    assert eff.settings.forge.labels == "off"
    assert eff.ref == "refs/remotes/origin/fr-config"
    assert "origin/fr-config:.fr/settings.yaml" in eff.ref_note


def test_the_old_switch_alone_still_reads_as_quiet(tmp_path: Path) -> None:
    """R13: until the owed release, the root settings.yaml on `fr` is the fallback."""
    root = quiet_repo(tmp_path)
    eff = load_settings(root)
    assert eff.settings.placement == "quiet"
    assert eff.ref == "refs/remotes/origin/fr"
    assert "origin/fr:settings.yaml" in eff.ref_note


def test_an_fr_config_without_settings_falls_back_to_the_old_switch(tmp_path: Path) -> None:
    root = quiet_repo(tmp_path)
    push_config_branch(root, None)
    assert load_settings(root).ref == "refs/remotes/origin/fr"


def test_the_same_switch_in_both_places_reads_from_fr_config(tmp_path: Path) -> None:
    root = quiet_repo(tmp_path)
    push_config_branch(root, QUIET)
    eff = load_settings(root)
    assert eff.settings.placement == "quiet"
    assert eff.ref == "refs/remotes/origin/fr-config"


def test_two_switches_that_differ_refuse_naming_both(tmp_path: Path) -> None:
    """R6: fr refuses to act when the two settings files differ."""
    from fr.placement.quiet import read_switch

    root = quiet_repo(tmp_path)
    push_config_branch(root, QUIET + "git:\n  push: plain\n")
    with pytest.raises(SettingsError) as caught:
        read_switch(root)
    message = str(caught.value)
    assert "origin/fr-config:.fr/settings.yaml" in message
    assert "origin/fr:settings.yaml" in message
    with pytest.raises(SettingsError):
        space_for(root)
