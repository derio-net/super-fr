"""The gate-pass kind's 1 -> 2 hop: the `skips:` list, a recorded skip of the landing order of
post-merge ops (spec 2026-12-09-gates-and-queue R29d).

Stamp only: a file at 1 holds no skip, since no fr at 1 wrote one. A version-1 file that does
hold `skips:` was spliced by hand; the hop refuses it rather than certify it, and leaves it
byte-identical. It runs in memory too (a merged feature's root is frozen at its stamp).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "gate-pass"


def _stamp_only(path: Path) -> None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError, yaml.YAMLError:
        return  # the validator reports what does not parse
    if isinstance(data, dict) and data.get("skips"):
        raise ValueError(
            f"{path.name}: stamped gate-pass schema 1 but holds `skips:`, which an fr at "
            "schema 1 could not have written; left as it is (fix the file by hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=1,
        to_version=2,
        fn=_stamp_only,
        description="gate-pass 1 -> 2: the landing-order skips (stamp only)",
    )
)
