"""Only a run's YAML files are stamped artifacts in a read across features.

A run directory also holds a run's shape file (`<run-id>.shape.md`) and a record's
rendered PR body (`<run-id>.records/pr-body.md`): Markdown, stamped by no kind. Read as a
cursor, every shape file failed as "not valid YAML" and was skipped on every read of a
quiet repo (rehearse-cutover)."""

from __future__ import annotations

import pytest
from fr.artifacts import view


@pytest.mark.parametrize(
    ("key", "kind"),
    [
        ("2026-12-07-cutover.yaml", "run"),
        ("2026-12-07-cutover.records/deliver.yaml", "record"),
    ],
)
def test_a_runs_yaml_files_are_its_cursor_and_records(key: str, kind: str) -> None:
    assert view._registry_kind("run", key) == (kind, ".yaml")


@pytest.mark.parametrize(
    "key", ["2026-12-07-cutover.shape.md", "2026-12-07-cutover.records/pr-body.md"]
)
def test_a_runs_markdown_files_are_no_stamped_artifact(key: str) -> None:
    assert view._registry_kind("run", key) is None


def test_a_shape_file_comes_back_as_it_is() -> None:
    text = "```text\nartifacts and\n  a: tree\n```\n"
    assert view._as_current("run", "2026-12-07-cutover.shape.md", text) == text
