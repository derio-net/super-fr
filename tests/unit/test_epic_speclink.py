"""The spec's `epic: <slug>#S<n>` key (spec 2026-11-29-epics-architect R9)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import _read_spec_stamp
from fr.artifacts.structure import validate_spec
from fr.epic.model import EpicError
from fr.epic.speclink import malformed_keys, spec_epic, specs_naming
from fr.spec import parse_spec

from tests.unit.epic_helpers import write, write_spec

SPEC_BODY = (
    "# A spec\n\n## Requirements\n\n| ID | Requirement |\n|----|-------------|\n| R1 | x |\n"
)


def _spec_with_key(root: Path, key: str) -> Path:
    return write(
        root,
        f"{ARTIFACT_ROOT}/specs/2026-11-30-x-design.md",
        f"---\nfr_schema: 2\nepic: {key}\n---\n{SPEC_BODY}",
    )


def test_the_three_spec_readers_accept_the_key(tmp_path: Path) -> None:
    path = _spec_with_key(tmp_path, "demo#S1")
    assert _read_spec_stamp(path) == 2
    meta = parse_spec(path)
    assert meta.warnings == () and meta.title == "A spec"
    assert not [p for p in validate_spec(path) if "epic" in p.lower()]


def test_spec_epic_reads_the_key(tmp_path: Path) -> None:
    assert spec_epic(_spec_with_key(tmp_path, "demo#S1")) == ("demo", "S1")


def test_a_spec_without_the_key_has_none(tmp_path: Path) -> None:
    assert spec_epic(write_spec(tmp_path, "2026-11-30-y", None)) is None
    bare = write(tmp_path, f"{ARTIFACT_ROOT}/specs/z-design.md", "# no front matter\n")
    assert spec_epic(bare) is None


@pytest.mark.parametrize("value", ["demo", "demo#R1", "demo#S", "#S1", "a/b#S1", "demo#S0", "3"])
def test_a_value_that_is_not_slug_hash_s_n_is_refused(tmp_path: Path, value: str) -> None:
    with pytest.raises(EpicError):
        spec_epic(_spec_with_key(tmp_path, f"'{value}'"))


def test_specs_naming_finds_live_and_archived_specs(tmp_path: Path) -> None:
    write_spec(tmp_path, "2026-11-30-live", "demo#S2")
    write_spec(tmp_path, "2026-10-01-old", "demo#S1", archived=True)
    write_spec(tmp_path, "2026-11-30-other", "else#S1")
    write_spec(tmp_path, "2026-11-30-none", None)
    found = specs_naming(tmp_path, "demo")
    assert sorted((link.sub_feature, link.archived, link.path.name) for link in found) == [
        ("S1", True, "2026-10-01-old-design.md"),
        ("S2", False, "2026-11-30-live-design.md"),
    ]


def test_a_malformed_key_is_listed_apart_and_never_named(tmp_path: Path) -> None:
    _spec_with_key(tmp_path, "'demo'")
    assert specs_naming(tmp_path, "demo") == []
    assert [p.name for p, _ in malformed_keys(tmp_path)] == ["2026-11-30-x-design.md"]
