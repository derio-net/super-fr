"""The reader of the old layout (spec 2026-12-12-fr-branch-layout R17, section E): what it says
of a branch is what the released fr said, and it does not move."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path

import fr
import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.layout import RowUnknownError
from fr.placement import old_layout, unconverted
from fr.placement.old_layout import OldLayout
from fr.settings import SettingsError

from tests.unit import old_answers
from tests.unit.placement_product import _home

__all__ = ["_home"]

SOURCE = Path(fr.__file__).parent
RELEASED = Path(__file__).parents[1] / "fixtures" / "old_layout" / "answers-9.2.8.json"
PINNED = "0716d0bfb829b00474bd8704bff05fbf5f83ea0575a307ad86967a5c79d94371"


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
    assert released["gate_passes"]["feat__a"] == [{"devops": "o/p#8"}, ["devops", "tester"]]
    assert released["gate_passes"][f"moved__{old_answers.B}"] == [{}, ["tester"]]
    # what the released fr named `devops` this fr reads as `ops-post` (spec
    # 2026-12-09-gates-and-queue R29b): the same answer under the gate's new name
    renamed = _renamed(released)
    for question, answer in renamed.items():
        assert said[question] == answer, question
    # `dropped` (gates-and-queue R29h) is a question the released fr never answered: the
    # features the fold left out unread, none in this world
    assert said.pop("dropped") == []
    assert said.keys() == released.keys()


def _renamed(value: object) -> object:
    """*value* with every gate name in it, as a key, a value or an item label's `(<gate>)`,
    read through `fr.gates.read_old_gate`."""
    from fr.gates import OLD_GATE_NAMES, read_old_gate

    if isinstance(value, dict):
        return {_renamed(k): _renamed(v) for k, v in value.items()}  # type: ignore[misc]
    if isinstance(value, list):
        return [_renamed(v) for v in value]
    if isinstance(value, str):
        for old, new in OLD_GATE_NAMES.items():
            value = value.replace(f"({old})", f"({new})").replace(f"({old}@", f"({new}@")
        return read_old_gate(value)
    return value


def test_one_thing_changed_in_the_branch_is_another_answer(tmp_path: Path) -> None:
    """The comparison above sees a row, a debt line and a gate each."""
    released = json.loads(RELEASED.read_text())
    at = f"features/feat__a/{old_answers.FR}"
    for n, (path, text, question) in enumerate([
        (f"ledger/feat__a/{old_answers.ACC}/features/{old_answers.A}.yaml", None, "revisions"),
        (f"{at}/plans/{old_answers.A}/01.yaml", None, "debt"),
        (f"{at}/plans/{old_answers.A}/ops.yaml", None, "gates"),
        ("ledger/feat__a/gate-passes.yaml", None, "gate_passes"),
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


BORROWED = {
    # what a thing is called
    "artifacts.layout": {"Home", "Recorded", "RowUnknownError", "Version", "AsMerged"},
    "artifacts.view": {
        "FileProblem",
        "NewerStamp",
        "ViewFileError",
        "ViewUnreachable",
        "_as_current",
        "_cat_each",
        "_ls",
        "_ls_each",
    },
    "acceptance.model": {"AcceptanceError"},
    "settings": {"SettingsError"},
    # how git is asked
    "placement.merged": {
        "MergedFeature",
        "MergedView",
        "_Git",
        "_rel",
        "files_at_each",
        "frozen_commit",
        "frozen_commits",
        "pushed_ref",
        "pushed_refs",
    },
    "placement.refhistory": {"history"},
    # what is written in the old form still
    "artifacts.bookkeeping": {"Bookkeeping", "bookkeeping_in"},
}


def test_no_rule_of_today_decides_what_it_says() -> None:
    """The pin holds this file alone: a helper it asks may change under it, so each is named
    here and in the file's own words, and none of them says what an old name or file means."""
    tree = ast.parse((SOURCE / "placement" / "old_layout.py").read_text())
    found: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        assert not isinstance(node, ast.Import) or not any(
            a.name.startswith("fr.") for a in node.names
        )
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "fr":
            found.setdefault(node.module[3:], set()).update(a.name for a in node.names)
    assert found == BORROWED


def test_a_branch_gives_the_directory_it_gave() -> None:
    for branch in ("feat/a-b", "moved/x", "a/b/c", "x.y"):
        assert old_layout.checked_id(branch) == branch.replace("/", "__")
    for branch in ("", "@", "-x", "/x", "x/", "x.", "a..b", "a@{b", "a b", "a~b", "a/.b", "a.lock",
                   "a//b", "a\nb", "ü"):  # fmt: skip
        with pytest.raises(SettingsError, match="cannot name a feature root"):
            old_layout.checked_id(branch)


def test_a_cursor_names_the_specs_it_named() -> None:
    spec = f"{old_answers.FR}/specs/s-design.md"
    text = (
        f"run: r\nworkflow: fr-goal@1\nsteps:\n  a: {{emitted: {{spec: {spec}}}}}\n"
        "  b: {emitted: null}\n  c: {}\n"
    )
    assert old_layout._emitted_specs(text) == ("fr-goal@1", {"s"})
    odd = text.replace(spec, "[1]")
    for wrong in ("steps: 3\n", "a: [", odd):
        with pytest.raises(RowUnknownError, match="a run cursor cannot be read"):
            old_layout._emitted_specs(wrong)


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


def test_a_cursor_a_newer_fr_wrote_is_named_and_the_rest_is_read(tmp_path: Path) -> None:
    """Per file, as the released readers read (`every(..., problems=)`): the run a newer fr
    stamped is named among the files not read, and every other answer stays as it was."""
    from fr.artifacts.registry import artifact_kind

    from tests.unit.old_branch import DAY, T0, commits, git

    repo = tmp_path / "work"
    old_answers.world(repo)
    before = json.loads(json.dumps(old_answers.answers(repo, old(repo))))
    clear_fold_cache()
    newer = artifact_kind("run").current_version + 1
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr").strip()
    commits(repo, "refs/heads/fr", [(T0 + 11 * DAY, {
        f"features/feat__a/{old_answers.FR}/runs/r-new.yaml":
            f"schema_version: {newer}\nrun: r-new\nbranch: feat/a\n",
    })], parent=tip)  # fmt: skip
    git(repo, "update-ref", "refs/remotes/origin/fr", "refs/heads/fr")
    git(repo, "update-ref", "-d", "refs/heads/fr")
    said = json.loads(json.dumps(old_answers.answers(repo, old(repo))))
    assert said["unread"] == {"run r-new.yaml": "newer"}
    assert said["gates"] == before["gates"] and said["matrix"] == before["matrix"]
