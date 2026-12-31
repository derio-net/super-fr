"""The CPU budget and the most one command gets (spec 2026-12-batch-compute-admission R2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.capacity.compute_config import default_compute_path, read_budget
from fr.capacity.model import CapacityError


def _cpus(n: int | None):  # noqa: ANN202
    return lambda: n


@pytest.mark.parametrize(
    ("cpus", "budget", "share"), [(12, 9, 5), (8, 6, 3), (2, 1, 1), (1, 1, 1), (None, 1, 1)]
)
def test_without_the_file_three_quarters_and_half_of_that(
    tmp_path: Path, cpus: int | None, budget: int, share: int
) -> None:
    path = tmp_path / "compute.yaml"
    got = read_budget(path, _cpus(cpus))
    assert (got.budget, got.per_command) == (budget, share)
    assert str(path) in got.budget_source and str(path) in got.per_command_source
    assert ("three quarters" if cpus else "unknown") in got.budget_source
    assert "half the budget" in got.per_command_source


def test_the_budget_alone_sets_the_share(tmp_path: Path) -> None:
    path = tmp_path / "compute.yaml"
    path.write_text("schema_version: 1\nbudget: 7\n")
    got = read_budget(path, _cpus(12))
    assert (got.budget, got.per_command) == (7, 4)
    assert got.budget_source == f"`budget` in {path}"
    assert f"no `per_command` in {path}" in got.per_command_source


def test_both_keys(tmp_path: Path) -> None:
    path = tmp_path / "compute.yaml"
    path.write_text("schema_version: 1\nbudget: 6\nper_command: 6\n")
    got = read_budget(path, _cpus(12))
    assert (got.budget, got.per_command) == (6, 6)
    assert got.per_command_source == f"`per_command` in {path}"
    assert got.path == path


def test_per_command_alone_within_the_default_budget(tmp_path: Path) -> None:
    path = tmp_path / "compute.yaml"
    path.write_text("schema_version: 1\nper_command: 2\n")
    got = read_budget(path, _cpus(12))
    assert (got.budget, got.per_command) == (9, 2)


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("budget: 0\n", "budget"),
        ("budget: true\n", "budget"),
        ('budget: "4"\n', "budget"),
        ("budget: 2.5\n", "budget"),
        ("per_command: 0\n", "per_command"),
        ("budget: 4\nper_command: 5\n", "per_command"),
        ("per_command: 10\n", "per_command"),
        ("budget: 4\nbudget: 5\n", "budget"),
        ("budget: 4\nslots: 2\n", "slots"),
        ("budget: [\n", "YAML"),
        ("- budget\n", "mapping"),
    ],
)
def test_a_wrong_value_raises_naming_the_file_and_the_key(
    tmp_path: Path, text: str, key: str
) -> None:
    path = tmp_path / "compute.yaml"
    path.write_text(text if text.startswith("-") else f"schema_version: 1\n{text}")
    with pytest.raises(CapacityError, match=str(path)) as caught:
        read_budget(path, _cpus(12))
    assert key in str(caught.value)


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("budget: 4\n", "schema_version"),
        ("schema_version: 2\n", "newer"),
        (b"\xff", "UTF-8"),
        ("schema_version: 1\n3: 4\n", "key `3` is not text; quote it"),
        ("schema_version: 1\nbudget: 4\nbudget: 5\n", "line 3: repeated key `budget`"),
    ],
)
def test_a_file_fr_cannot_read(tmp_path: Path, text: str | bytes, said: str) -> None:
    path = tmp_path / "compute.yaml"
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    with pytest.raises(CapacityError, match=said):
        read_budget(path, _cpus(12))


def test_the_file_is_beside_hosts_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert default_compute_path() == tmp_path / "xdg" / "fr" / "compute.yaml"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert default_compute_path() == tmp_path / "home" / ".config" / "fr" / "compute.yaml"
