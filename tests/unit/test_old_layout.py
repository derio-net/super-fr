"""The reader of the old layout (spec 2026-12-12-fr-branch-layout R17, section E): what it says
of a branch is what the released fr said, and it does not move."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import fr
import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.placement import old_layout, unconverted
from fr.placement.old_layout import OldLayout
from fr.settings import SettingsError

from tests.unit import old_answers
from tests.unit.placement_product import _home

__all__ = ["_home"]

SOURCE = Path(fr.__file__).parent
RELEASED = Path(__file__).parents[1] / "fixtures" / "old_layout" / "answers-9.2.8.json"
PINNED = "209b21e4f393d47119c2e030e954efae6aaa437f7f89d5d05c077642a46cb03d"


def old(repo: Path) -> OldLayout:
    """The old layout over a copy of *repo*'s pushed branch."""
    tip = unconverted.commit_of(repo, "refs/remotes/origin/fr")
    return OldLayout(unconverted._copy(repo, tip, "", tip), None, repo)


def test_it_says_what_the_released_fr_said(tmp_path: Path) -> None:
    repo = tmp_path / "work"
    old_answers.world(repo)
    said = json.loads(json.dumps(old_answers.answers(repo, old(repo))))
    released = json.loads(RELEASED.read_text())
    assert set(released["matrix"]) == {"b1", "b2", "c1", "ra", "rd", "rt", "rw"}  # not `late`
    assert released["awaiting"].keys() == {"b1", "rt"} and released["contested"] == ["ra"]
    assert released["gates"]["r-a.yaml"].keys() == {"devops", "tester"}
    for question, answer in released.items():
        assert said[question] == answer, question
    assert said.keys() == released.keys()


def test_one_thing_changed_in_the_branch_is_another_answer(tmp_path: Path) -> None:
    """The comparison above sees a row, a debt line and a gate each."""
    released = json.loads(RELEASED.read_text())
    at = f"features/feat__a/{old_answers.FR}"
    for n, (path, text, question) in enumerate([
        (f"ledger/feat__a/{old_answers.ACC}/features/{old_answers.A}.yaml", None, "revisions"),
        (f"{at}/plans/{old_answers.A}/01.yaml", None, "debt"),
        (f"{at}/plans/{old_answers.A}/ops.yaml", None, "gates"),
    ]):  # fmt: skip
        clear_fold_cache()
        repo = tmp_path / str(n)
        old_answers.world(repo, {path: text})
        said = old_answers.answers(repo, old(repo))
        assert json.loads(json.dumps(said[question])) != released[question], question


def test_its_source_is_pinned() -> None:
    """It reads what is already written: a change here changes, for every old branch, what fr
    believes those bytes mean, and what a conversion is checked against."""
    found = hashlib.sha256((SOURCE / "placement" / "old_layout.py").read_bytes()).hexdigest()
    assert found == PINNED, (
        "fr.placement.old_layout is FROZEN: it is the old side of a conversion's check. If it is "
        "wrong, capture the released fr's answer that shows it (tests/unit/old_answers.py), "
        "then change it and this pin together"
    )


USERS = {
    "placement/convert_check.py",
    "placement/convert_run.py",
    "ops/placement_writes.py",
    # until phase 7 of plan 2026-12-12-fr-branch-layout these still make the old form
    "placement/move.py",
    "placement/drift.py",
    "spec_locate.py",  # names the file where a person finds it on a branch nobody converted
}


def test_only_the_check_and_the_ops_records_ask_it() -> None:
    asks = re.compile(r"^\s*(?:from fr\.placement\.old_layout|import fr\.placement\.old_layout)"
                      r"|from fr\.placement import [^\n]*\bold_layout\b", re.MULTILINE)  # fmt: skip
    found = {
        file.relative_to(SOURCE).as_posix()
        for file in SOURCE.rglob("*.py")
        if asks.search(re.sub(r"if TYPE_CHECKING:\n(?:    .*\n|\n)+", "", file.read_text()))
    }
    assert found == USERS


def test_it_takes_nothing_from_the_conversion_it_checks() -> None:
    text = (SOURCE / "placement" / "old_layout.py").read_text()
    for module in ("join", "convert", "pins", "unconverted", "clean_read", "as_merged"):
        assert f"fr.placement.{module} import" not in text
    assert "clean_" not in text.replace("from fr.artifacts.clean", "clean_")


def test_a_directory_that_is_a_link_out_is_refused(tmp_path: Path) -> None:
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "features").mkdir()
    (tmp_path / "features" / "feat__x").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(SettingsError, match="link outside"):
        OldLayout(tmp_path).features()
    with pytest.raises(SettingsError, match="not a feature id"):
        OldLayout(tmp_path).feature("../x")


def test_the_names_of_the_old_form() -> None:
    names = old_layout.OldNames("base")
    assert names.owner_file("feat__x") == "base/features/feat__x/OWNER"
    assert names.ledger("feat__x") == "base/ledger/feat__x"
    for rel, found in {
        "docs/superpowers/specs/s-design.md": ("spec", "s-design"),  # fr-captured-root
        "docs/fr/implemented/runs/r.records/x.yaml": ("records-archived", "r"),  # fr-captured-root
        "docs/fr/plans/p/01.yaml": ("plan", "p"),  # fr-captured-root
        "docs/acceptance/features/a.yaml": ("acceptance-fragment", "a"),
        "README.md": None,
    }.items():
        assert old_layout.old_id_of(rel) == found, rel
