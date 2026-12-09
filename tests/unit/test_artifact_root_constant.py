"""R47: the artifact root is ONE public constant, and every path table derives from it."""

from __future__ import annotations

from fr.artifacts import paths
from fr.commands.settings_cmd import paths_answers


def test_the_root_is_the_public_constant_with_todays_value() -> None:
    assert paths.ARTIFACT_ROOT == "docs/fr"
    assert not hasattr(paths, "_SP")


def _under_root(rel: str) -> bool:
    return rel == paths.ARTIFACT_ROOT or rel.startswith(f"{paths.ARTIFACT_ROOT}/")


def test_every_root_bearing_table_value_starts_with_the_root() -> None:
    config = paths.CONFIG_KINDS
    bearing = {
        k: v for k, v in paths.KIND_DIRS.items() if k not in config and "acceptance" not in k
    }
    assert bearing and all(_under_root(v) for v in bearing.values()), bearing
    # The configuration kinds lived below the OLD root, so their old paths stay there.
    old = paths.OLD_ARTIFACT_ROOT
    assert all(v.startswith(f"{old}/") for v in paths.LEGACY_CONFIG.values())
    assert paths.ARTIFACT_ROOT in paths.ARTIFACT_TREES


def test_every_directory_settings_paths_prints_for_an_artifact_kind_starts_with_it(
    tmp_path,
) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    answers = paths_answers(tmp_path, create=False)
    root = answers["FR_ARTIFACT_ROOT"]
    for kind, rel in paths.KIND_DIRS.items():
        if kind in paths.CONFIG_KINDS or "acceptance" in kind:
            continue
        printed = answers[paths.shell_name(kind)]
        assert printed.startswith(root) and rel in printed, (kind, printed)


def test_the_root_is_placement_bound() -> None:
    assert paths.placement_bound(f"{paths.ARTIFACT_ROOT}/x")
