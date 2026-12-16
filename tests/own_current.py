"""The one check behind every "this repo's own live <kind> artifacts are current" test.

Under quiet the artifacts of every feature, merged or not, sit on the shared `origin/fr`
branch: a branch that moves a kind pushes files stamped past this fr while it is unmerged,
and they are no failure of anyone else's tree (`fr.artifacts.inflight`, the rule `fr
validate artifacts` applies). The same branch leaves every OTHER feature's file on `origin/fr`
one version behind: a merged feature's root is frozen at its stamp (spec
2026-12-09-quiet-cutover R27) and an unmerged one is migrated by its own workspace, never by
this branch, so every reader across features migrates it in memory
(`fr.artifacts.runner.migrate_text`). Such a stale file passes when that in-memory migration
reaches the kind's `current_version`. Every other stamp must equal it: a stale one outside a
quiet feature root, one the in-memory migration cannot carry, and a newer one of a merged or
unjudgeable feature, fail.
"""

from __future__ import annotations

import re
from pathlib import Path


def assert_own_current(repo_root: Path, kind_name: str) -> None:
    from fr.artifacts import iter_artifact_paths
    from fr.artifacts.inflight import InFlight, in_flight
    from fr.artifacts.registry import artifact_kind

    kind = artifact_kind(kind_name)
    for path in iter_artifact_paths(repo_root, kind_name):
        version = kind.read_version(path)
        if version > kind.current_version:
            judged = in_flight(repo_root, path)
            if isinstance(judged, InFlight):
                continue
            raise AssertionError(f"{path} is newer than this fr: {judged.why}")
        if version < kind.current_version and _in_a_feature_root(path):
            _assert_migrates_in_memory(kind_name, path, kind.current_version)
            continue
        assert version == kind.current_version, f"{path} is stale"


def _in_a_feature_root(path: Path) -> bool:
    """Whether *path* lies in a feature root of the quiet layout: the clean layout's
    `features/<YYYY-MM>/<name>/...` (spec 2026-12-12-fr-branch-layout), or the older
    `features/<id>/docs/...`. Under quiet the paths come from the space `read_space`
    materialises, not the checkout, so the layout is read from the path itself."""
    parts = path.parts
    for i, part in enumerate(parts):
        if part != "features" or len(parts) <= i + 2:
            continue
        if re.fullmatch(r"\d{4}-\d{2}", parts[i + 1]) or parts[i + 2] == "docs":
            return True
    return False


def _assert_migrates_in_memory(kind_name: str, path: Path, current: int) -> None:
    import tempfile

    from fr.artifacts.registry import artifact_kind
    from fr.artifacts.runner import migrate_text

    try:
        text = migrate_text(kind_name, path.read_text(encoding="utf-8"), suffix=path.suffix)
    except Exception as exc:  # noqa: BLE001 - any failure is the finding
        raise AssertionError(f"{path} is stale and does not migrate in memory: {exc}") from exc

    with tempfile.TemporaryDirectory(prefix="fr-own-current-") as tmp:
        migrated = Path(tmp) / f"artifact{path.suffix}"
        migrated.write_text(text, encoding="utf-8")
        version = artifact_kind(kind_name).read_version(migrated)
    assert version == current, f"{path} is stale and migrates in memory only to {version}"
