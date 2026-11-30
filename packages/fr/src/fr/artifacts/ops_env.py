"""The `ops` kind's 2 -> 3 hop: `env:` on a post-merge op (spec
2026-11-29-tester-gate-walker R2, Artifact versions).

`env:` is a new key on an `extra="forbid"` model, so an older fr raises on it. Stamp-only:
every version-2 `ops.yaml` is a valid version-3 file, so the body is kept byte for byte
and the runner moves the stamp. A version-2 file cannot carry `env:` (no fr that wrote
version 2 knew the key), so the hop refuses one that does, leaving it byte-identical, as
the 1 -> 2 hop does for `none:` (`fr.artifacts.ops_none`).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "ops"


def carries_env(data: object) -> bool:
    """Whether a parsed `ops.yaml` names `env:` on any op."""
    if not isinstance(data, dict):
        return False
    ops = data.get("ops")
    return isinstance(ops, list) and any(isinstance(o, dict) and "env" in o for o in ops)


def _stamp_only(path: Path) -> None:
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError:
        return  # the validator reports the parse; there is nothing here to certify
    if carries_env(data):
        raise ValueError(
            f"{path.name}: stamped ops schema 2 but an op carries `env:` — an fr at schema 2 "
            "could not have written it; left as it is (fix the file by hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=2,
        to_version=3,
        fn=_stamp_only,
        description="ops 2 -> 3: `env:` on a post-merge op (stamp only)",
    )
)
