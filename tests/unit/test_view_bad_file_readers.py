"""p7-r1: one bad file of one feature root on `fr` never halts a reader of every feature.

Informational readers (the wave driver's cursors, `fr debt`'s run branches, every cursor,
usage) skip it and name the feature and the file on stderr; a reader gating one feature
(adopt of plan X, close-out of merged feature A) fails only on that feature's own file.
Every repo is a local sandbox with a bare origin, built by the placement tests' fixtures.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.artifacts import view as view_mod
from fr.artifacts.layout import layout_as_written
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.settings import SettingsError

from tests.unit.test_artifact_view import _push
from tests.unit.test_placement_merged import Product, _home, quiet

__all__ = ["_home", "quiet"]

CURRENT = ARTIFACT_KINDS["run"].current_version
GOOD_RUN = (
    f"schema_version: {CURRENT}\nrun: r-a\nbranch: feat/a\n"
    f"steps:\n  plan:\n    emitted:\n      plan: {KIND_DIRS['plan']}/p-a/\n"
)
BAD_RUN = f"schema_version: {CURRENT - 1}\nrun: [unterminated\n"
NEWER_RUN = "schema_version: 9999\nrun: r-new\n"


@pytest.fixture
def one_bad(quiet: Product) -> Product:
    """Feature A holds a good cursor; feature B a cursor no migration can read and one
    written by a newer fr."""
    quiet.feature("a")
    quiet.feature("b")
    _push(quiet, "a", {f"{KIND_DIRS['run']}/r-a.yaml": GOOD_RUN})
    _push(
        quiet,
        "b",
        {f"{KIND_DIRS['run']}/r-bad.yaml": BAD_RUN, f"{KIND_DIRS['run']}/r-new.yaml": NEWER_RUN},
    )
    return quiet


def _named(err: str) -> None:
    assert "feat__b" in err and "r-bad.yaml" in err and "r-new.yaml" in err


def test_the_wave_driver_still_reads_the_other_features_cursors(
    one_bad: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.wave_driver_items import _cursors

    got = _cursors(view_mod.view_for(one_bad.root))

    assert [d["run"] for d in got if isinstance(d, dict)] == ["r-a"]
    _named(capsys.readouterr().err)


def test_debt_run_branches_still_reads_the_other_features(
    one_bad: Product, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.debt import engine

    monkeypatch.setattr(engine, "_safe_branch", lambda root, branch: True)
    written = layout_as_written(one_bad.root)  # a reader's conversion refuses it by its name
    assert engine._run_branches(one_bad.root, layout=written) == {"p-a": "feat/a"}
    _named(capsys.readouterr().err)
    with pytest.raises(SettingsError, match=r"feat__b/.*r-bad\.yaml"):
        engine._run_branches(one_bad.root)


def test_every_cursor_keeps_a_bad_one_as_unreadable_and_names_it(
    one_bad: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.run.cursors import every_cursor

    got = {(fid, run): text for fid, run, text in every_cursor(one_bad.root)}

    assert got[("feat__a", "r-a")] == GOOD_RUN
    assert got[("feat__b", "r-bad")] is None and got[("feat__b", "r-new")] is None
    _named(capsys.readouterr().err)


def test_usage_features_still_reads_the_other_features(
    one_bad: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.usage import features

    features._memo.clear()
    assert set(features.every(one_bad.root, "run")) == {"feat__a"}
    _named(capsys.readouterr().err)


# --- readers gating ONE feature ---------------------------------------------------------


class _View:
    """A view whose `every` returns *read* and reports *problems* (the real view's contract)."""

    def __init__(self, read: dict[str, dict[str, str]], problems: list[Any]) -> None:
        self.read, self.problems = read, problems

    def every(self, kind: str, *, problems: list[Any] | None = None) -> dict[str, dict[str, str]]:
        if problems is None:
            if self.problems:
                raise view_mod.ViewFileError("bad")
        else:
            problems.extend(self.problems)
        return self.read


def test_adopt_is_not_refused_by_another_features_bad_cursor(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from fr.run.adopt import _emitted_plans

    other = view_mod.FileProblem("feat__b", "r-bad.yaml", "YAMLError: x")
    view = _View({"feat__a": {"r-a.yaml": GOOD_RUN}}, [other])

    assert _emitted_plans(view, "moved__x") == {f"{KIND_DIRS['plan']}/p-a": "r-a"}
    assert "r-bad.yaml" in capsys.readouterr().err


def test_adopt_is_refused_by_a_bad_cursor_of_the_plans_own_root() -> None:
    from fr.run.adopt import AdoptError, _emitted_plans

    own = view_mod.FileProblem("moved__x", "r-bad.yaml", "YAMLError: x")
    with pytest.raises(AdoptError, match="moved__x"):
        _emitted_plans(_View({}, [own]), "moved__x")


def test_closeout_reads_a_merged_feature_past_another_features_bad_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr import closeout
    from fr.artifacts import paths

    feature = SimpleNamespace(feature="feat__a", cached=False)
    monkeypatch.setattr(paths, "space_for", lambda root: None)
    monkeypatch.setattr(
        "fr.placement.merged.merged_features",
        lambda space, root: SimpleNamespace(features=[feature]),
    )
    other = view_mod.FileProblem("feat__b", "r-bad.yaml", "YAMLError: x")
    monkeypatch.setattr(
        view_mod, "view_for", lambda root: _View({"feat__a": {"r-a.yaml": GOOD_RUN}}, [other])
    )

    got = closeout._merged_feature_trees(tmp_path)

    assert got[0][0] is feature and f"{KIND_DIRS['run']}/r-a.yaml" in got[0][1]
    assert "r-bad.yaml" in capsys.readouterr().err

    own = view_mod.FileProblem("feat__a", "r-bad.yaml", "YAMLError: x")
    monkeypatch.setattr(view_mod, "view_for", lambda root: _View({}, [own]))
    with pytest.raises(view_mod.ViewFileError, match="feat__a"):
        closeout._merged_feature_trees(tmp_path)
