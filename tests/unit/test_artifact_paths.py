"""The artifact path resolver's model (spec 2026-11-04-repo-feature-settings R1, §3.E).

One layout everywhere (plan decision `placement-one-layout`): the root changes with the
placement, the relative layout below it never does.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.paths import (
    ARTIFACT_ROOT,
    CONFIG_KINDS,
    EPIC_KINDS,
    KIND_DIRS,
    ArtifactSpace,
    config_kind_path,
    feature_id,
    feature_roots,
    kind_dir,
    records_dir,
    shell_name,
    space_for,
)
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo

EXPECTED_DIRS = {
    "superpowers": ARTIFACT_ROOT,
    "archive": f"{ARTIFACT_ROOT}/implemented",
    "spec": f"{ARTIFACT_ROOT}/specs",
    "spec-archived": f"{ARTIFACT_ROOT}/implemented/specs",
    "epic": f"{ARTIFACT_ROOT}/epics",
    "epic-archived": f"{ARTIFACT_ROOT}/implemented/epics",
    "plan": f"{ARTIFACT_ROOT}/plans",
    "plan-archived": f"{ARTIFACT_ROOT}/implemented/plans",
    "plan-legacy-archived": f"{ARTIFACT_ROOT}/archived-plans",
    "spec-legacy-archived": f"{ARTIFACT_ROOT}/archived-specs",
    "journal": f"{ARTIFACT_ROOT}/journals",
    "journal-specs": f"{ARTIFACT_ROOT}/journals/specs",
    "journal-plans": f"{ARTIFACT_ROOT}/journals/plans",
    "journal-debug": f"{ARTIFACT_ROOT}/journals/debug",
    "journal-epics": f"{ARTIFACT_ROOT}/journals/epics",
    "journal-archived": f"{ARTIFACT_ROOT}/implemented/journals",
    "journal-archived-specs": f"{ARTIFACT_ROOT}/implemented/journals/specs",
    "journal-archived-plans": f"{ARTIFACT_ROOT}/implemented/journals/plans",
    "journal-archived-debug": f"{ARTIFACT_ROOT}/implemented/journals/debug",
    "journal-archived-epics": f"{ARTIFACT_ROOT}/implemented/journals/epics",
    "run": f"{ARTIFACT_ROOT}/runs",
    "run-archived": f"{ARTIFACT_ROOT}/implemented/runs",
    "change": f"{ARTIFACT_ROOT}/changes",
    "usage": f"{ARTIFACT_ROOT}/usage",
    "usage-archived": f"{ARTIFACT_ROOT}/implemented/usage",
    "audit-archived": f"{ARTIFACT_ROOT}/implemented/audits",
    # repo configuration, `.fr/` in the configuration space since S1 R9
    "workflow": ".fr/workflows",
    "verification": ".fr/verifications",
    "plan-config": ".fr/plan-config.yaml",
    "models": ".fr/models.yaml",
    "trackers": ".fr/trackers.yaml",
    "acceptance": "docs/acceptance",
    "acceptance-fragment": "docs/acceptance/features",
}


def test_kind_dirs_is_the_one_table_of_repo_relative_artifact_dirs() -> None:
    assert dict(KIND_DIRS) == EXPECTED_DIRS
    for rel in KIND_DIRS.values():
        assert not rel.startswith("/") and not rel.endswith("/")


def test_every_kind_has_a_distinct_shell_name() -> None:
    names = [shell_name(k) for k in KIND_DIRS]
    assert len(set(names)) == len(names)
    assert shell_name("plan") == "FR_PLANS_DIR"
    assert shell_name("spec") == "FR_SPECS_DIR"
    assert shell_name("models") == "FR_MODELS_FILE"
    assert shell_name("usage-archived") == "FR_ARCHIVED_USAGE_DIR"
    assert shell_name("spec-legacy-archived") == "FR_LEGACY_ARCHIVED_SPECS_DIR"
    assert shell_name("audit-archived") == "FR_ARCHIVED_AUDITS_DIR"
    for name in names:
        assert name.startswith("FR_") and name.replace("_", "").isalnum() and name.isupper()


def test_the_repo_space_is_the_toplevel_with_no_feature(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    space = space_for(root)
    assert space == ArtifactSpace("repo", root, None)
    for kind, rel in KIND_DIRS.items():
        if kind in CONFIG_KINDS:
            assert config_kind_path(root, kind) == root / rel
            with pytest.raises(KeyError, match="repo configuration"):
                kind_dir(kind, space)
            continue
        assert kind_dir(kind, space) == root / rel


def test_a_non_git_directory_is_served_as_repo(tmp_path: Path) -> None:
    assert space_for(tmp_path) == ArtifactSpace("repo", tmp_path, None)


def test_feature_roots_under_repo_is_the_root_alone(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    assert list(feature_roots(space_for(root))) == [root]


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
def test_quiet_and_stealth_keep_the_layout_below_a_feature_root(
    tmp_path: Path, placement: str
) -> None:
    x = tmp_path / "x"
    for f in ("feat__b", "feat__a"):
        (x / "features" / f).mkdir(parents=True)
    (x / "features" / "stray.txt").write_text("not a feature\n")
    space = ArtifactSpace(placement, x, "feat__a")
    assert list(feature_roots(space)) == [x / "features/feat__a", x / "features/feat__b"]
    for kind, rel in KIND_DIRS.items():
        if kind in CONFIG_KINDS:  # configuration has no place below a feature root (S1 R9)
            continue
        if kind in EPIC_KINDS:  # the epic root, shared by every feature (2026-12-09 R2)
            assert kind_dir(kind, space) == x / "epics" / rel
            continue
        assert kind_dir(kind, space) == x / "features" / "feat__a" / rel


def test_feature_roots_of_a_quiet_space_with_no_features_is_empty(tmp_path: Path) -> None:
    assert list(feature_roots(ArtifactSpace("quiet", tmp_path, "feat__a"))) == []


def test_records_dir_sits_beside_its_cursor(tmp_path: Path) -> None:
    space = ArtifactSpace("repo", tmp_path, None)
    assert records_dir("r1", space) == tmp_path / f"{ARTIFACT_ROOT}/runs/r1.records"


def test_feature_id_is_the_isolation_branch_slug() -> None:
    from fr.isolation import types

    assert feature_id("feat/a-b") == "feat__a-b"
    assert feature_id("fix/x/y") == types.branch_slug("fix/x/y") == "fix__x__y"


def test_feature_id_reuses_isolation_code(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.isolation import types

    monkeypatch.setattr(types, "branch_slug", lambda b: "patched")
    assert feature_id("feat/a") == "patched"


def test_an_unknown_kind_raises_key_error_naming_it(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="no-such-kind"):
        kind_dir("no-such-kind", ArtifactSpace("repo", tmp_path, None))
    with pytest.raises(KeyError, match="no-such-kind"):
        shell_name("no-such-kind")


def _push_fr_branch(root: Path, settings_text: str | None) -> None:
    git(root, "checkout", "-q", "--orphan", "fr")
    git(root, "rm", "-rfq", ".")
    if settings_text is not None:
        (root / "settings.yaml").write_text(settings_text)
    else:
        (root / "notes.md").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "fr")
    git(root, "push", "-q", "origin", "fr")
    git(root, "checkout", "-q", "main")


@pytest.mark.s1_open  # the old switch, read before fr 9.2 (R10)
def test_an_origin_fr_switch_to_quiet_is_served(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: quiet\n")
    assert space_for(root).placement == "quiet"


def test_an_fr_branch_that_says_repo_or_nothing_is_no_switch(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, None)
    assert space_for(root).placement == "repo"
    git(root, "push", "-q", "origin", "--delete", "fr")
    git(root, "branch", "-q", "-D", "fr")
    git(root, "fetch", "-q", "--prune")
    _push_fr_branch(root, "schema: 1\nplacement: repo\n")
    assert space_for(root).placement == "repo"


def test_no_origin_fr_ref_is_the_repo_placement(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    assert not (root / ".git/refs/remotes/origin/fr").exists()
    assert space_for(root).placement == "repo"


_SWITCH = "refs/remotes/origin/fr:settings.yaml"


def test_stealth_on_the_switch_is_refused_by_r24s_rule(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: stealth\n")
    with pytest.raises(SettingsError) as caught:
        space_for(root)
    message = str(caught.value)
    assert _SWITCH in message and "placement: stealth" in message
    assert "chosen per run, never by repo settings" in message
    assert "not yet available" not in message


def test_an_unknown_placement_on_the_switch_is_refused_naming_it(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: foo\n")
    with pytest.raises(SettingsError) as caught:
        space_for(root)
    message = str(caught.value)
    assert _SWITCH in message and "placement" in message and "'foo'" in message
    assert "not yet available" not in message


def test_an_unknown_key_on_the_switch_is_refused_naming_it(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: quiet\nbogus: 2\n")
    with pytest.raises(SettingsError, match=r"origin/fr:settings\.yaml: bogus"):
        space_for(root)


def test_garbage_yaml_on_the_switch_is_refused_naming_the_ref(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "placement: [quiet\n  : :\n")
    with pytest.raises(SettingsError) as caught:
        space_for(root)
    message = str(caught.value)
    assert _SWITCH in message and "not valid YAML" in message
    assert "not yet available" not in message


@pytest.mark.s1_open  # the old switch, read before fr 9.2 (R10)
def test_a_packed_origin_fr_ref_is_seen(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: quiet\n")
    git(root, "pack-refs", "--all")
    assert not (root / ".git/refs/remotes/origin/fr").exists()
    assert space_for(root).placement == "quiet"


def test_a_stealth_marker_is_read_first_even_over_a_quiet_switch(tmp_path: Path) -> None:
    """Precedence: the stealth marker wins over the switch, and one without its tracking
    ref refuses rather than falling back to quiet or repo (R24 "the local record")."""
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: quiet\n")
    marker = {"toplevel": str(root), "branch": "main", "mode": "worktree"}
    (root / ".fr-isolation").write_text(json.dumps({**marker, "placement": "stealth"}))
    with pytest.raises(SettingsError, match="placement: stealth without its `tracking` ref"):
        space_for(root)


def test_a_marker_without_a_placement_changes_nothing(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    marker = {"toplevel": str(root), "branch": "main", "mode": "worktree"}
    (root / ".fr-isolation").write_text(json.dumps(marker))
    assert space_for(root).placement == "repo"


@pytest.mark.s1_open  # the old switch, read before fr 9.2 (R10)
def test_a_worktree_sees_its_common_dirs_origin_fr(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, "schema: 1\nplacement: quiet\n")
    wt = tmp_path / "wt"
    subprocess.run(["git", "-C", str(root), "worktree", "add", "-q", str(wt)], check=True)
    space = space_for(wt)
    assert space.placement == "quiet" and space.feature == "wt"


def test_the_module_is_the_only_home_of_its_literals() -> None:
    assert paths.__doc__ is not None
    assert "R1" in paths.__doc__ and "only place" in paths.__doc__


# --- review p6-r3(a): the switch's placement is spelled one way ---------------------
#
# The hooks read the switch without `fr` (spec R26), so fr and they must agree on what a
# valid switch is: `placement: <value>` at column 0, nothing else on the line. Any other
# spelling YAML accepts is refused here, and the hooks treat it as fr-enabled.

NON_CANONICAL_SWITCHES = {
    "double-quoted": 'schema: 1\nplacement: "quiet"\n',
    "single-quoted": "schema: 1\nplacement: 'quiet'\n",
    "trailing-comment": "schema: 1\nplacement: quiet # the switch\n",
    "flow-mapping": "{schema: 1, placement: quiet}\n",
    "indented": "  schema: 1\n  placement: quiet\n",
    "double-space": "schema: 1\nplacement:  quiet\n",
    "trailing-space": "schema: 1\nplacement: quiet \n",
    "quoted-key": 'schema: 1\n"placement": quiet\n',
    "quoted-repo": 'schema: 1\nplacement: "repo"\n',
}


@pytest.mark.parametrize("text", NON_CANONICAL_SWITCHES.values(), ids=NON_CANONICAL_SWITCHES)
def test_a_non_canonical_placement_spelling_on_the_switch_is_refused(
    tmp_path: Path, text: str
) -> None:
    root = make_repo(tmp_path)
    _push_fr_branch(root, text)
    with pytest.raises(SettingsError) as caught:
        space_for(root)
    message = " ".join(str(caught.value).split())
    assert _SWITCH in message and "spelled exactly `placement: quiet`" in message


def test_init_quiet_writes_the_one_canonical_placement_line() -> None:
    from fr.settings.render import render_init

    lines = render_init("quiet").splitlines()
    live = [ln for ln in lines if not ln.lstrip().startswith("#") and "placement" in ln]
    assert live == ["placement: quiet"]
