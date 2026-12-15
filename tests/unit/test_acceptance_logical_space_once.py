"""A batch of logical refs reads the artifact space once, not once per ref (p2-r4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance import logical
from fr.artifacts import paths
from fr.artifacts.layout import layout_over


def test_path_view_computes_the_space_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.acceptance.model import Matrix, Row

    calls: list[Path] = []
    real = paths.space_for
    monkeypatch.setattr(paths, "space_for", lambda r: (calls.append(r), real(r))[1])
    refs = tuple(f"spec:s{i}" for i in range(5))
    row = Row.model_construct(
        id="a", capability="c", acceptance="x", origin=refs, levels={}, status="ci", notes=""
    )
    matrix = Matrix.model_construct(rows=(row,))
    logical.path_view(matrix, tmp_path, "o/r")
    assert len(calls) == 1
    layout = layout_over(tmp_path, "repo")
    assert logical.resolution_problem("spec:zz", tmp_path, layout) is not None
    assert len(calls) == 1  # a layout given: no space read at all
