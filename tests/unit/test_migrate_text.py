"""`fr.artifacts.runner.migrate_text`: an artifact's text brought to this fr's shape in memory
(spec 2026-12-09-quiet-cutover R27). A merged feature's root is frozen on `fr`, so a reader
that crosses features migrates what it read, never what it holds.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fr.artifacts import registry as reg_mod
from fr.artifacts import runner

pytestmark = pytest.mark.own_artifacts

KIND = "demo"


def _read(path: Path) -> int | None:
    m = re.search(r"^v: (\d+)$", path.read_text(), re.M)
    return int(m.group(1)) if m else None


def _write(path: Path, version: int) -> None:
    text = path.read_text()
    path.write_text(re.sub(r"^v: \d+$", f"v: {version}", text, flags=re.M))


def _registry(version: int = 3) -> runner.MigrationRegistry:
    kind = reg_mod.ArtifactKind(
        name=KIND,
        current_version=version,
        locator="demo/*.yaml",
        stamp="v",
        read_stamp=_read,
        write_version=_write,
        validate=lambda _p: [],
    )
    return runner.MigrationRegistry(kinds={KIND: kind})


def _rename(path: Path) -> None:
    path.write_text(path.read_text().replace("old:", "new:"))


def _append(path: Path) -> None:
    path.write_text(path.read_text() + "x: 1\n")


def test_an_older_stamp_is_migrated_hop_by_hop_in_memory() -> None:
    reg = _registry()
    reg.register(runner.SchemaMigration(KIND, 1, 2, _rename))
    reg.register(runner.SchemaMigration(KIND, 2, 3, _append))

    got = runner.migrate_text(KIND, "v: 1\nold: a\n", registry=reg)

    assert got == "v: 3\nnew: a\nx: 1\n"


def test_a_current_text_comes_back_byte_identical() -> None:
    text = "v: 3\nold: a\n"
    assert runner.migrate_text(KIND, text, registry=_registry()) == text


def test_a_registered_repair_runs_too() -> None:
    reg = _registry()
    reg.register(
        runner.Repair(
            KIND,
            "rename",
            applies=lambda p: "old:" in p.read_text(),
            fn=_rename,
        )
    )

    assert runner.migrate_text(KIND, "v: 3\nold: a\n", registry=reg) == "v: 3\nnew: a\n"


@pytest.mark.parametrize(
    "step",
    [
        runner.SchemaMigration(KIND, 1, 2, lambda p: None, retires=True),
        runner.SchemaMigration(
            KIND, 1, 2, lambda p: None, relocates=True, destination=lambda p: p.with_suffix(".x")
        ),
        runner.SchemaMigration(KIND, 1, 2, lambda p: None, companions=lambda p: [p.parent / "c"]),
    ],
    ids=["retiring", "relocating", "companion-writing"],
)
def test_a_hop_that_leaves_the_file_is_refused_naming_the_kind_and_hop(
    step: runner.SchemaMigration,
) -> None:
    reg = _registry(2)
    reg.register(step)

    with pytest.raises(runner.ArtifactMigrationError) as err:
        runner.migrate_text(KIND, "v: 1\n", registry=reg)

    assert KIND in str(err.value) and step.summary in str(err.value)


def test_a_hop_that_writes_a_companion_is_refused() -> None:
    reg = _registry(2)
    reg.register(runner.SchemaMigration(KIND, 1, 2, lambda p: [p.parent / "side.yaml"]))

    with pytest.raises(runner.ArtifactMigrationError, match="companion"):
        runner.migrate_text(KIND, "v: 1\n", registry=reg)


def test_a_newer_stamp_is_reported_by_text_version_and_left_alone() -> None:
    reg = _registry()
    text = "v: 9\nold: a\n"

    assert runner.text_version(KIND, text, registry=reg) == 9
    assert runner.migrate_text(KIND, text, registry=reg) == text


# --- p7-r5: every hop a merged root may still need runs in memory ----------------------

MERGED_ROOT_FLOOR = {
    "acceptance-fragment": 2,
    "epic": 1,
    "journal": 5,
    "plan": 2,
    "record": 13,
    "run": 12,
    "spec": 3,
    "usage": 2,
}
"""The oldest stamp a merged feature root on `fr` may hold per view-read kind: each kind's
`current_version` when the cutover (spec 2026-12-09-quiet-cutover R27) made merged roots
frozen. A hop from a version at or above it can meet a frozen root, so it must run through
`migrate_text`. Lower it never; a new view-read kind adds its version at the time."""

REPAIRS_KEYED_BY_FILE_NAME = {
    ("acceptance-fragment", "design-name"): (
        "applies only to a file named `<slug>-design.yaml`; migrate_text's scratch copy is "
        "`artifact.yaml`, so it never runs in memory"
    ),
}


def test_every_view_read_kind_has_a_merged_root_floor() -> None:
    from fr.artifacts.view import registry_kinds

    assert set(MERGED_ROOT_FLOOR) == set(registry_kinds())


def test_every_hop_a_merged_root_may_need_runs_in_memory() -> None:
    """A hop for a view-read kind that retires, relocates or writes a companion cannot run in
    `migrate_text`, so a read across features would fail on every frozen root it meets."""
    from fr.artifacts.view import registry_kinds

    offenders: list[str] = []
    for kind in sorted(registry_kinds()):
        floor = MERGED_ROOT_FLOOR[kind]
        for step in runner.MIGRATIONS.schema_migrations(kind):
            if step.from_version < floor:
                continue
            if step.retires or step.relocates or step.companions is not None:
                offenders.append(f"{kind} {step.from_version}->{step.to_version}: {step.summary}")
        for repair in runner.MIGRATIONS.repairs(kind):
            if repair.companions is None:
                continue
            if (kind, repair.name) not in REPAIRS_KEYED_BY_FILE_NAME:
                offenders.append(f"{kind} repair {repair.name}: {repair.summary}")
    assert offenders == [], (
        "a hop for a kind the view reads must be in-memory migratable "
        "(.claude/rules/artifact-versioning.md): " + "; ".join(offenders)
    )


def test_a_hop_that_reads_the_file_name_gets_the_real_one() -> None:
    """`fr validate artifacts --allow-migratable` tries a stale file in memory; the `agents`
    hops re-render by the agent's name, so the scratch copy keeps the file's name (a product
    checkout older than an agents bump, as fr-branch-convert-real-copy validates)."""
    from fr.artifacts.registry import AGENTS_STAMP_KEY, artifact_kind

    agent = Path(__file__).resolve().parents[2] / ".claude" / "agents" / "fr-phase-executor.md"
    current = artifact_kind("agents").current_version
    now = f"{AGENTS_STAMP_KEY}: {current}\n"
    text = agent.read_text(encoding="utf-8")
    assert now in text
    stamped = text.replace(now, f"{AGENTS_STAMP_KEY}: {current - 1}\n", 1)
    with pytest.raises(Exception, match="not an agent fr ships"):
        runner.migrate_text("agents", stamped, suffix=".md")
    assert now in runner.migrate_text("agents", stamped, suffix=".md", name=agent.name)
