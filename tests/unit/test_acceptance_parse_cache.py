"""parse_matrix memoizes parses without sharing results (spec 2026-11-01-ci-speed R1/R2)."""

from __future__ import annotations

from pathlib import Path

import fr.yamlio
import pytest
import yaml
from fr.acceptance import model
from fr.acceptance.model import AcceptanceError, parse_matrix

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]

ROW = """\
  - id: {id}
    capability: cap
    acceptance: acc
    origin: ["r:x.md"]
    levels:
      unit: ["r:tests/x.py#test_y"]
    status: ci
    notes: n
"""


def _text(*ids: str) -> str:
    return "rows:\n" + "".join(ROW.format(id=i) for i in ids)


@pytest.fixture(autouse=True)
def _clear():
    model._parse_matrix_cached.cache_clear()
    yield
    model._parse_matrix_cached.cache_clear()


def test_same_text_parses_once(monkeypatch):
    calls = []
    real = fr.yamlio.safe_load

    def counting(text):
        calls.append(1)
        return real(text)

    monkeypatch.setattr(fr.yamlio, "safe_load", counting)
    text = _text("a")
    parse_matrix(text)
    parse_matrix(text)
    assert len(calls) == 1


def test_results_are_equal_but_independent():
    text = _text("a")
    r1 = parse_matrix(text)
    r2 = parse_matrix(text)
    assert r1 == r2 and r1 is not r2
    r1.rows[0].levels["extra"] = ["r:z"]
    assert "extra" not in r2.rows[0].levels
    assert "extra" not in parse_matrix(text).rows[0].levels


def test_invalid_yaml_raises_every_time():
    for _ in range(2):
        with pytest.raises(AcceptanceError, match="matrix is not valid YAML"):
            parse_matrix("rows: [unclosed\n")


def test_duplicate_ids_raise_every_time():
    text = _text("a", "a")
    for _ in range(2):
        with pytest.raises(AcceptanceError, match="duplicate row ids"):
            parse_matrix(text)


@pytest.mark.reads_records
def test_real_fragments_equal_plain_pyyaml_builds():
    """Every fragment of this repo parses (through the cache) to what a plain PyYAML
    build validates to (spec 2026-11-04 R16: the rows moved out of matrix.yaml)."""
    from fr.acceptance.fragment import Fragment, parse_fragment

    paths = sorted((REPO / "docs/acceptance/features").glob("*.yaml"))
    assert paths
    for path in paths:
        text = path.read_text()
        assert parse_fragment(text, source=path.name) == Fragment.model_validate(
            yaml.safe_load(text)
        ), path.name
