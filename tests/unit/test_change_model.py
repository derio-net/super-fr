"""`fr.change.model` and `scripts/changes.py` agree (spec 2026-12-09-quiet-cutover R54).

The script copy runs with no project installed (CI's `--no-project`), so it cannot import
`fr`; one table of cases pins both to the same rules.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fr.change import model

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
_spec = importlib.util.spec_from_file_location("changes_script", REPO / "scripts" / "changes.py")
assert _spec and _spec.loader
changes = importlib.util.module_from_spec(_spec)
sys.modules["changes_script"] = changes
_spec.loader.exec_module(changes)

TEXTS = [
    ("bump: patch\nsummary: fix it\n", ("patch", "fix it")),
    ("bump: minor\nsummary: 'quoted: yes'\n", ("minor", "quoted: yes")),
    ("bump: major\nsummary: a # trailing\n", ("major", "a")),
    ("bump: huge\nsummary: x\n", None),
    ("bump: patch\nsummary:\n", None),
    ("bump: patch\n", None),
    ("summary: x\n", None),
    ("bump: patch\nsummary: x\nextra: 1\n", None),
    ("bump: patch\nsummary: |\n  two\n  lines\n", None),
    ("bump: patch\nsummary: a\nbump: minor\n", None),
]


@pytest.mark.parametrize(("text", "want"), TEXTS)
def test_both_parsers_agree_on_a_table_of_fragments(
    text: str, want: tuple[str, str] | None
) -> None:
    if want is None:
        with pytest.raises(model.ChangeError):
            model.parse(text, "x.yaml")
        with pytest.raises(changes.FragmentError):
            changes.parse_text(text, "x.yaml")
        return
    got = model.parse(text, "x.yaml")
    assert (got.bump, got.summary) == want
    assert changes.parse_text(text, "x.yaml") == want


@pytest.mark.parametrize(
    ("version", "bump", "new"),
    [("4.23.0", "patch", "4.23.1"), ("4.23.7", "minor", "4.24.0"), ("4.23.0", "major", "5.0.0"),
     ("4.23.0", None, "4.23.0")],
)  # fmt: skip
def test_both_bumps_agree(version: str, bump: str | None, new: str) -> None:
    assert model.bumped(version, bump) == new
    assert changes.bumped(version, bump) == new


def test_both_aggregate_to_the_highest_bump() -> None:
    frags = [
        model.Fragment("patch", "a"),
        model.Fragment("major", "b"),
        model.Fragment("minor", "c"),
    ]
    assert model.aggregate(frags) == "major"
    assert model.aggregate([]) is None


def test_the_stored_form_carries_its_stamp_and_both_readers_take_it() -> None:
    text = model.dump(model.Fragment("minor", "one line"))
    assert text.startswith("schema_version: 1\n")
    assert model.parse(text, "f").bump == "minor"
    assert changes.parse_fr_text(text, "f") == ("minor", "one line")


def test_a_summary_that_needs_quoting_survives_the_round_trip() -> None:
    frag = model.Fragment("patch", "fix: the 'thing' # really")
    assert model.parse(model.dump(frag), "f") == frag
    assert changes.parse_fr_text(model.dump(frag), "f") == ("patch", frag.summary)


def test_feature_ids_agree_with_the_artifact_resolver() -> None:
    from fr.artifacts import paths

    for branch in ("feat/a", "fix/x-y", "plain", "a/b/c"):
        assert changes.feature_id(branch) == paths.feature_id(branch)
    assert changes.ARTIFACT_ROOT == paths.ARTIFACT_ROOT
    assert changes.fr_fragment_path("feat/a") == (
        f"{paths.FEATURES_DIR}/feat__a/{paths.KIND_DIRS['change']}/feat__a.yaml"
    )


def test_the_kind_is_registered_born_at_one_and_validates(tmp_path: Path) -> None:
    from fr.artifacts.registry import ARTIFACT_KINDS

    kind = ARTIFACT_KINDS["change-fragment"]
    assert kind.current_version == 1
    from fr.artifacts.paths import KIND_DIRS

    good = tmp_path / "features" / "feat__a" / KIND_DIRS["change"] / "feat__a.yaml"
    good.parent.mkdir(parents=True)
    good.write_text(model.dump(model.Fragment("patch", "fix it")))
    assert kind.validate(good) == []
    good.write_text("schema_version: 1\nbump: patch\nsummary: x\nnote: no\n")
    assert any("unknown key" in p for p in kind.validate(good))
    other = good.with_name("feat__b.yaml")
    other.write_text(model.dump(model.Fragment("patch", "x")))
    assert any("named for its feature" in p for p in kind.validate(other))


# p5-r3..r5: a quiet summary renders as one inert code span, by one rule in both copies.

NASTY = [
    "https://evil.example",
    "www.evil.example",
    "$x$",
    "[a](b)",
    "@user",
    "#1",
    "<!-- x -->",
]


@pytest.mark.parametrize("text", NASTY)
def test_a_summary_renders_literally_inside_a_code_span(text: str) -> None:
    for inert in (model.inert_summary, changes.inert_summary):
        got = inert(f"see {text} now")
        assert got == f"` see {text} now `"


def test_a_backtick_run_gets_a_longer_fence_and_a_newline_is_a_space() -> None:
    for inert in (model.inert_summary, changes.inert_summary):
        assert inert("a `b` c") == "`` a `b` c ``"
        assert inert("a ``b`` c\nd") == "``` a ``b`` c d ```"
        assert inert("x\x00\r y") == "` x y `"


def test_both_copies_of_the_inert_rule_are_the_same_source() -> None:
    import inspect

    assert inspect.getsource(model.inert_summary) == inspect.getsource(changes.inert_summary)


# p5-r1: a fork's head is filed under `<owner>..<id>` by both copies.


@pytest.mark.parametrize(
    ("key", "fid"),
    [("feat/a", "feat__a"), ("alice:feat/a", "alice..feat__a"), ("a-1:x", "a-1..x"),
     ("-a:x", None), ("a.b:x", None), ("a:../x", None), ("a:b:c", None), ("a b", None)],
)  # fmt: skip
def test_both_copies_file_a_head_under_one_id(key: str, fid: str | None) -> None:
    from fr.change import write
    from fr.settings import SettingsError

    if fid is None:
        with pytest.raises(SettingsError):
            write.fragment_id(key)
        with pytest.raises(changes.FragmentError):
            changes.fragment_id(key)
        return
    assert write.fragment_id(key) == changes.fragment_id(key) == fid
    assert write.FORK_SEPARATOR == changes.FORK_SEPARATOR


def test_a_merged_pr_s_key_is_its_branch_here_and_owner_branch_from_a_fork() -> None:
    here = {"headRefName": "feat/a", "isCrossRepository": False}
    fork = {"headRefName": "feat/a", "isCrossRepository": True,
            "headRepositoryOwner": {"login": "alice"}}  # fmt: skip
    assert changes.head_key(here) == "feat/a"
    assert changes.head_key(fork) == "alice:feat/a"
    assert changes.head_key({"headRefName": "feat/a", "isCrossRepository": True}) is None
    assert changes.head_key({"headRefName": "feat/a"}) is None
