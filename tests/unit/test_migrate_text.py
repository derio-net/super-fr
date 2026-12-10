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
