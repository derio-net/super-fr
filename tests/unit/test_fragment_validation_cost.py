"""Validating every acceptance fragment reads each sibling's `repo:` once, not once per
fragment: the folder check was quadratic in the fragment count (183 fragments took
33,737 YAML parses, 200 s in CI's artifact-tests job)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts import structure
from fr.artifacts.structure import validate_fragment

BODY = """\
feature: {name}
repo: {repo}
rows:
  - id: {name}-r1
    capability: C
    acceptance: a
    origin: []
    levels: {{}}
    status: unwired
    notes: n
"""


def _fragments(root: Path, n: int, repo: str = "o/demo") -> list[Path]:
    folder = root / "docs" / "acceptance" / "features"
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(n):
        path = folder / f"f{i:02d}.yaml"
        path.write_text(BODY.format(name=f"f{i:02d}", repo=repo))
        paths.append(path)
    return paths


def _counting_safe_load(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls = [0]
    real = yaml.safe_load

    def counted(text: str) -> object:
        calls[0] += 1
        return real(text)

    monkeypatch.setattr(structure.yaml, "safe_load", counted)
    return calls


def test_validating_every_fragment_reads_each_sibling_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _fragments(tmp_path, 12)
    calls = _counting_safe_load(monkeypatch)
    for path in paths:
        assert validate_fragment(path) == []
    assert calls[0] <= len(paths)  # was len(paths) * (len(paths) - 1)


def test_a_disagreeing_repo_is_still_named(tmp_path: Path) -> None:
    paths = _fragments(tmp_path, 3)
    paths[1].write_text(BODY.format(name="f01", repo="o/other"))
    problems = validate_fragment(paths[0])
    assert any("disagrees with f01.yaml (`repo: o/other`)" in p for p in problems)


def test_an_edited_sibling_is_read_again(tmp_path: Path) -> None:
    paths = _fragments(tmp_path, 3)
    assert validate_fragment(paths[0]) == []
    paths[2].write_text(BODY.format(name="f02", repo="o/elsewhere") + "\n")
    problems = validate_fragment(paths[0])
    assert any("disagrees with f02.yaml (`repo: o/elsewhere`)" in p for p in problems)
