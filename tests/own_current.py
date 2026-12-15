"""The one check behind every "this repo's own live <kind> artifacts are current" test.

Under quiet the artifacts of every feature, merged or not, sit on the shared `origin/fr`
branch: a branch that moves a kind pushes files stamped past this fr while it is unmerged,
and they are no failure of anyone else's tree (`fr.artifacts.inflight`, the rule `fr
validate artifacts` applies). Every other stamp must equal the kind's `current_version`:
a stale one, and a newer one of a merged or unjudgeable feature, fail.
"""

from __future__ import annotations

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
        assert version == kind.current_version, f"{path} is stale"
