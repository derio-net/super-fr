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
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import ARTIFACT_KINDS

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, git

__all__ = ["_home", "quiet"]

A, B = feature_id_of("a"), feature_id_of("b")
CURRENT = ARTIFACT_KINDS["run"].current_version
GOOD_RUN = (
    f"schema_version: {CURRENT}\nrun: {A}\nbranch: feat/a\n"
    "steps:\n  plan:\n    emitted:\n      plan: plans/p-a\n"
)
BAD_RUN = f"schema_version: {CURRENT - 1}\nrun: [unterminated\n"
NEWER_RUN = "schema_version: 9999\nrun: r-new\n"


@pytest.fixture
def one_bad(quiet: CleanProduct) -> CleanProduct:
    """Feature A holds a good cursor; feature B a cursor no migration can read and one
    written by a newer fr."""
    quiet.feature("a")
    quiet.feature("b")
    quiet.write("a", {"runs/a/run.yaml": GOOD_RUN})
    quiet.write("b", {"runs/bad/run.yaml": BAD_RUN, "runs/new/run.yaml": NEWER_RUN})
    git(quiet.root, "fetch", "-q", "origin")
    return quiet


def _named(err: str) -> None:
    assert B in err and feature_id_of("bad") in err and feature_id_of("new") in err


def test_the_wave_driver_still_reads_the_other_features_cursors(
    one_bad: CleanProduct, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.triage.wave_driver_items import _cursors

    got = _cursors(view_mod.view_for(one_bad.root))

    assert [d["run"] for _, d in got if isinstance(d, dict)] == [A]
    _named(capsys.readouterr().err)


def test_debt_run_branches_still_reads_the_other_features(
    one_bad: CleanProduct, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.debt import engine

    monkeypatch.setattr(engine, "_safe_branch", lambda root, branch: True)
    assert engine._run_branches(one_bad.root) == {f"{A}--p-a": "feat/a"}
    _named(capsys.readouterr().err)


def test_every_cursor_keeps_a_bad_one_as_unreadable_and_names_it(
    one_bad: CleanProduct, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.run.cursors import every_cursor

    got = {(fid, run): text for fid, run, text in every_cursor(one_bad.root)}

    assert got[(A, A)] == GOOD_RUN
    assert got[(B, feature_id_of("bad"))] is None and got[(B, feature_id_of("new"))] is None
    _named(capsys.readouterr().err)


def test_usage_features_still_reads_the_other_features(
    one_bad: CleanProduct, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.usage import features

    features._memo.clear()
    assert set(features.every(one_bad.root, "run")) == {A}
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


def test_a_run_that_cannot_be_read_may_drive_the_spec_being_adopted(
    one_bad: CleanProduct,
) -> None:
    """Adoption reads the runs of the feature it adopts alone, and takes one it cannot read
    for a run of the plan: "cannot tell" is not "nobody started it"."""
    from fr.run.adopt import _drives

    layout = one_bad.layout()
    plan = one_bad.at("b", "plan", "p")
    assert _drives(one_bad.feature_root("b") / "runs/bad/run.yaml", plan, layout)
    good = one_bad.feature_root("a") / "runs/a/run.yaml"
    assert _drives(good, one_bad.at("a", "plan", "p-a"), layout)
    assert not _drives(good, one_bad.at("a", "plan", "another"), layout)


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

    got = closeout._merged_feature_trees(tmp_path, [])

    assert got[0][0] is feature and f"{KIND_DIRS['run']}/r-a.yaml" in got[0][1]
    assert "r-bad.yaml" in capsys.readouterr().err

    own = view_mod.FileProblem("feat__a", "r-bad.yaml", "YAMLError: x")
    monkeypatch.setattr(view_mod, "view_for", lambda root: _View({}, [own]))
    with pytest.raises(view_mod.ViewFileError, match="feat__a"):
        closeout._merged_feature_trees(tmp_path, [])
