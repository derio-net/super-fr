"""The `spec` kind's 2 -> 3 hop: gate instances and environments in `## Verification`
(spec 2026-11-29-tester-gate-walker, Artifact versions).

An older fr refuses `gate: tester@staging` (its `gate:` regex has no `@`), so a spec that
may use the new grammar is stamped past what it reads. Every version-2 spec is a valid
version-3 one: the body is kept byte for byte and the runner moves the stamp.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

INSTANCES_VERSION = 3
"""The first spec stamp that may carry `environments:`, an instance `gate:` line or a
`[<gate>@<env>]` Test Plan tag."""


def instance_grammar_problems(text: str, stamp: int | None) -> list[str]:
    """What a spec stamped below `INSTANCES_VERSION` carries of the instance grammar
    (review p1-r4): an older fr would refuse it at run time. A body that does not parse
    is reported by the readers that need it, not here."""
    if stamp is None or stamp >= INSTANCES_VERSION:
        return []
    from fr.spec import TestPlanHeadingError, test_plan_steps
    from fr.verification.spec_section import SectionError, parse_section

    used: list[str] = []
    try:
        section = parse_section(text)
    except SectionError:
        section = None
    if section is not None:
        if section.envs:
            used.append("an `environments:` line")
        if any("@" in g for g in [section.gate or "", *section.row_gates.values()]):
            used.append("a gate-instance `gate:` line")
    try:
        steps = test_plan_steps(text)
    except TestPlanHeadingError, ValueError:
        steps = []
    if any(s.gate and "@" in s.gate for s in steps):
        used.append("a `[<gate>@<env>]` Test Plan tag")
    if not used:
        return []
    return [f"{', '.join(used)} needs `fr_schema: {INSTANCES_VERSION}` or later (stamped {stamp})"]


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
