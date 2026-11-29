"""The `spec` kind's 2 -> 3 hop: gate instances and environments in `## Verification`
(spec 2026-11-29-tester-gate-walker, Artifact versions).

An older fr refuses `gate: tester@staging` (its `gate:` regex has no `@`), so a spec that
may use the new grammar is stamped past what it reads. Every version-2 spec is a valid
version-3 one: the body is kept byte for byte and the runner moves the stamp.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def _stamp_only(path: Path) -> None:
    return None


MIGRATIONS.register(
    SchemaMigration(
        kind="spec",
        from_version=2,
        to_version=3,
        fn=_stamp_only,
        description="spec 2 -> 3: environments and gate instances (stamp only)",
    )
)
