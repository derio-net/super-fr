"""The pure docs check (spec 2026-11-11-docs-currency R3, R4, R5), and the placement finding
in the one evaluation (spec 2026-12-docs-placement-accuracy R8)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.docs import render
from fr.docs.check import Finding, check
from fr.docs.gate import evaluate
from fr.docs.load import DocsEnvError, load_config
from fr.docs.model import DocsConfig, Page, PageError
from fr.docs.placement import placement_findings
from fr.docs.stamps import Review, Stamp, StampError, latest, parse_stamps
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo

PLANS = f"{ARTIFACT_ROOT}/plans/x.yaml"

PAGE = Page("docs/a.md", ("src/*.py",), "2026-11-11 x")
TRACKED = ["docs/a.md", "src/x.py", "src/y.py", "other.txt"]


def kinds(findings: list[Finding]) -> list[str]:
    return [f.kind for f in findings]


def test_a_covered_change_without_the_page_is_stale() -> None:
    got = check([PAGE], [], TRACKED, ["src/x.py", "src/y.py", "other.txt"], [])
    assert kinds(got) == ["stale"]
    assert got[0].page == "docs/a.md"
    assert got[0].paths == ("src/x.py", "src/y.py")
    assert "docs/a.md" in got[0].message


def test_the_page_in_the_change_satisfies_it() -> None:
    assert check([PAGE], [], TRACKED, ["src/x.py", "docs/a.md"], []) == []


def test_a_page_never_counts_as_a_covered_change_against_itself() -> None:
    selfish = Page("docs/a.md", ("docs/*.md",), "2026-11-11 x")
    assert check([selfish], [], TRACKED, ["docs/a.md"], []) == []


def test_an_unrelated_change_is_clean() -> None:
    assert check([PAGE], [], TRACKED, ["other.txt"], []) == []


def test_a_glob_matching_no_tracked_file_is_dead() -> None:
    page = Page("docs/a.md", ("src/*.py", "gone/**"), "2026-11-11 x")
    got = check([page], [], TRACKED, None, [])
    assert kinds(got) == ["dead-glob"]
    assert got[0].paths == ("gone/**",)


def test_a_page_error_is_a_bad_page() -> None:
    got = check([], [PageError("docs/b.md", "lacks covers")], TRACKED, None, [])
    assert kinds(got) == ["bad-page"]
    assert got[0].page == "docs/b.md" and "lacks covers" in got[0].message


def test_an_uncovered_must_cover_file_is_named() -> None:
    got = check([PAGE], [], TRACKED, None, ["src/*.py", "other.txt"])
    assert kinds(got) == ["uncovered"]
    assert got[0].paths == ("other.txt",)


def test_changed_none_runs_only_the_structural_checks() -> None:
    assert check([PAGE], [], TRACKED, None, []) == []
    assert kinds(check([PAGE], [], TRACKED, None, ["other.txt"])) == ["uncovered"]


# --- review stamps (spec 2026-12-batch-reviewed-note-conflicts R2, R5, R6) ---

NEW = Stamp("docs/a.md", "2026-12-24", "still true after the cache fix", ".docs-reviews/f.yaml")
CHANGE = ["src/x.py"]


def test_a_new_stamp_for_the_page_makes_it_current() -> None:
    assert check([PAGE], [], TRACKED, CHANGE, [], stamps=Review(new=(NEW,))) == []


def test_a_new_stamp_for_another_page_does_not() -> None:
    other = Page("docs/b.md", (), None)
    stamps = Review(new=(Stamp("docs/b.md", NEW.date, NEW.note, NEW.file),))
    got = check([PAGE, other], [], TRACKED, CHANGE, [], stamps=stamps, one_change=True)
    assert kinds(got) == ["stale"]


def test_a_stamp_that_does_not_count_is_named_in_the_stale_finding() -> None:
    why = "its stamp in .docs-reviews/f.yaml was already there, in .docs-reviews/old.yaml"
    stamps = Review(void=((NEW, why),))
    (got,) = check([PAGE], [], TRACKED, CHANGE, [], stamps=stamps)
    assert got.kind == "stale" and got.notes == (why,)
    assert why in render.findings_text([got])


def test_a_void_stamp_of_a_current_page_says_nothing() -> None:
    stamps = Review(void=((NEW, "never shown"),))
    assert check([PAGE], [], TRACKED, ["other.txt"], [], stamps=stamps) == []


def test_a_new_stamp_for_no_page_is_bad_only_when_one_change_is_judged() -> None:
    gone = Stamp("docs/gone.md", NEW.date, NEW.note, NEW.file)
    stamps = Review(new=(gone,), stamps=(gone,))
    got = check([PAGE], [], TRACKED, ["other.txt"], [], stamps=stamps, one_change=True)
    assert kinds(got) == ["bad-stamp"]
    assert got[0].page == NEW.file and "docs/gone.md" in got[0].message
    assert check([PAGE], [], TRACKED, ["other.txt"], [], stamps=stamps) == []


def test_an_old_stamp_for_no_page_is_never_reported() -> None:
    gone = Stamp("docs/gone.md", NEW.date, NEW.note, NEW.file)
    for one_change in (True, False):
        stamps = Review(stamps=(gone,))
        assert check([PAGE], [], TRACKED, CHANGE + ["docs/a.md"], [], stamps=stamps,
                     one_change=one_change) == []  # fmt: skip
        assert check([PAGE], [], TRACKED, None, [], stamps=stamps, one_change=one_change) == []


def test_a_bad_stamp_file_is_reported_in_every_mode() -> None:
    stamps = Review(errors=(StampError(".docs-reviews/x.yaml", "lacks `pages`"),))
    for changed in (None, CHANGE + ["docs/a.md"]):
        got = check([PAGE], [], TRACKED, changed, [], stamps=stamps)
        assert kinds(got) == ["bad-stamp"]
        assert got[0].message == ".docs-reviews/x.yaml: lacks `pages`"


def test_a_mix_is_reported_only_when_one_change_is_judged() -> None:
    stamps = Review(new=(NEW,), mixed=((".docs-reviews/old.yaml",), (NEW.file,)))
    got = check([PAGE], [], TRACKED, CHANGE, [], stamps=stamps, one_change=True)
    assert kinds(got) == ["mixed-stamps"]
    assert got[0].paths == (".docs-reviews/old.yaml", NEW.file)
    text = render.findings_text(got)
    assert "pull request of their own" in text
    assert "revert" in text and "restore" in text
    assert check([PAGE], [], TRACKED, CHANGE, [], stamps=stamps) == []


def stamp_example(text: str) -> str:
    """The three-line stamp file the stale text shows, as written."""
    lines = text.splitlines()
    (start,) = [i for i, line in enumerate(lines) if line.strip().startswith("reviewed: ")]
    return textwrap.dedent("\n".join(lines[start : start + 3])) + "\n"


def test_the_stale_text_names_both_fixes_and_a_stamp_file_that_parses() -> None:
    (stale,) = check([PAGE], [], TRACKED, CHANGE, [])
    text = render.findings_text([stale])
    assert "edit the page" in text
    assert ".docs-reviews/<branch-slug>.yaml" in text
    assert "does not hold yet" in text and "suffix (-2)" in text
    assert "commit the file" in text
    stamps = parse_stamps(".docs-reviews/feat-a.yaml", stamp_example(text))
    assert isinstance(stamps, list), stamps
    ((only),) = stamps
    assert only.page == "docs/a.md" and "change" in only.note
    assert any(line.strip().startswith("a file of its own") for line in text.splitlines())


@pytest.mark.parametrize("path", ["docs/b #1: x.md", "docs/a: b.md", "[x].md", "docs/é.md"])
def test_the_example_parses_for_any_page_path(path: str) -> None:
    text = render.findings_text([Finding("stale", path, ("src/x.py",), "")])
    stamps = parse_stamps(".docs-reviews/feat-a.yaml", stamp_example(text))
    assert isinstance(stamps, list) and stamps[0].page == path


def test_a_stale_page_is_told_only_about_its_own_stamps() -> None:
    other = Page("docs/b.md", ("src/*.py",), "2026-12-01 its own line")
    stamps = Review(void=((NEW, "why a does not count"),))
    got = check([PAGE, other], [], TRACKED, CHANGE, [], stamps=stamps)
    assert {f.page: f.notes for f in got} == {
        "docs/a.md": ("why a does not count",),
        "docs/b.md": (),
    }


def test_a_mix_escapes_file_names_that_would_forge_a_line() -> None:
    forged = ".docs-reviews/a\n::error::forged\x1b[31m.yaml"
    stamps = Review(mixed=((".docs-reviews/old.yaml",), (forged,)))
    text = render.findings_text(check([PAGE], [], TRACKED, ["other.txt"], [], stamps=stamps,
                                      one_change=True))  # fmt: skip
    assert text.startswith("mixed-stamps: ")
    assert "\x1b" not in text and "\n::error" not in text


FORGED = "a\n::error::forged\x1b[31m\x9b2J.py"


@pytest.mark.parametrize("where", ["stale", "stale-page", "uncovered", "dead-glob", "bad-page"])
def test_no_finding_prints_a_control_character_of_a_name(where: str) -> None:
    """A pull request author names the files (super-fr#2221)."""
    src, bad = f"src/{FORGED}", f"docs/{FORGED}.md"
    page = Page(bad, ("src/*",), None)
    got = {
        "stale": lambda: check([Page("docs/a.md", ("src/*",), None)], [], [src], [src], []),
        "stale-page": lambda: check([page], [], [src], [src], []),
        "uncovered": lambda: check([], [], [src], None, ["src/*"]),
        "dead-glob": lambda: check([page], [], [bad], None, []),
        "bad-page": lambda: check([], [PageError(bad, f"no {FORGED}")], [bad], None, []),
    }[where]()
    assert got and got[0].kind == where.removesuffix("-page" if where == "stale-page" else "")
    for text in (render.findings_text(got), *(f.message for f in got)):
        assert "\x1b" not in text and "\x9b" not in text and "\n::error" not in text
        assert "forged" in text  # still named, escaped


def test_a_placement_finding_escapes_the_page_and_the_path() -> None:
    got = placement_findings(
        f"docs/{FORGED}.md", f"Read {ARTIFACT_ROOT}/x\x1b[31m.md.\n", "quiet", ()
    )
    assert kinds(got) == ["placement"]
    text = render.findings_text(got)
    assert "\x1b" not in text and "\x9b" not in text and "\n::error" not in text


def test_status_escapes_what_a_page_names() -> None:
    page = Page(f"docs/{FORGED}.md", (f"src/{FORGED}",), "2026-12-01 a \x1b[31mnote")
    text = render.status_text([page], [PageError(f"docs/{FORGED}", f"bad {FORGED}")], [])
    assert "\x1b" not in text and "\x9b" not in text and "\n::error" not in text


def test_a_page_with_only_old_stamps_names_the_latest_one() -> None:
    old = [Stamp("docs/a.md", f"2026-12-0{n}", "old", f".docs-reviews/{n}.yaml") for n in (1, 2)]
    (got,) = check([PAGE], [], TRACKED, CHANGE, [], stamps=Review(stamps=tuple(old)))
    (why,) = got.notes
    assert ".docs-reviews/2.yaml" in why and "already there" in why


def test_the_stamp_findings_print_their_message() -> None:
    bad = Finding("bad-stamp", ".docs-reviews/x.yaml", (), ".docs-reviews/x.yaml: lacks `pages`")
    stamps = Review(new=(NEW,), mixed=((".docs-reviews/o.yaml",), (NEW.file,)))
    mix = check([PAGE], [], TRACKED, CHANGE, [], stamps=stamps, one_change=True)
    text = render.findings_text([bad, *mix])
    assert "bad-stamp: .docs-reviews/x.yaml: lacks `pages`" in text
    assert f"mixed-stamps: {mix[0].message}" in text and ".docs-reviews/o.yaml" in text


def test_the_latest_stamp_is_by_date_then_file_name_then_a_file_over_the_line() -> None:
    page = Page("docs/a.md", (), "2026-12-20 the page's own line")
    later = Stamp("docs/a.md", "2026-12-20", "b", ".docs-reviews/b.yaml")
    earlier = Stamp("docs/a.md", "2026-12-20", "a", ".docs-reviews/a.yaml")
    old = Stamp("docs/a.md", "2026-12-01", "old", ".docs-reviews/z.yaml")
    other = Stamp("docs/b.md", "2026-12-30", "other page", ".docs-reviews/z.yaml")
    bare = Page("docs/b.md", (), None)
    none = Page("docs/c.md", (), None)
    got = latest([page, bare, none], [later, other, old, earlier])
    assert got == {"docs/a.md": later, "docs/b.md": other, "docs/c.md": None}
    assert latest([page], [old]) == {
        "docs/a.md": Stamp("docs/a.md", "2026-12-20", "the page's own line", "docs/a.md")
    }


# --- the placement finding in the one evaluation (spec 2026-12-docs-placement-accuracy R8) ---

UNQUALIFIED = f"---\ncovers:\n  - src/*.py\nreviewed: 2026-12-20 x\n---\nSee {PLANS}.\n"


@pytest.fixture
def plain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo on a feature branch whose one page names a `repo`-layout path unqualified."""
    root = make_repo(tmp_path)
    (root / "docs").mkdir()
    (root / "docs" / "a.md").write_text(UNQUALIFIED)
    (root / "src").mkdir()
    (root / "src" / "x.py").write_text("x = 1\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "page")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "feat/a")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return root


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
@pytest.mark.parametrize("base", [None, "origin/main"], ids=["structure-only", "base"])
def test_evaluate_adds_the_placement_finding_in_both_modes(
    plain: Path, placement: str, base: str | None
) -> None:
    outcome = evaluate(
        plain, DocsConfig(pages=["docs/*.md"]), base, placement, one_change=base is not None
    )
    assert [(f.kind, f.page, f.paths) for f in outcome.findings] == [
        ("placement", "docs/a.md", (PLANS,))
    ]
    assert outcome.findings[0].message.startswith("docs/a.md:6: names ")


def test_evaluate_under_the_repo_placement_reports_no_placement_finding(plain: Path) -> None:
    assert (
        evaluate(
            plain, DocsConfig(pages=["docs/*.md"]), "origin/main", "repo", one_change=True
        ).findings
        == []
    )


def test_the_page_keeps_its_text_out_of_equality_and_status(plain: Path) -> None:
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "repo", one_change=False)
    (page,) = outcome.pages
    assert page.text == UNQUALIFIED
    assert page == Page("docs/a.md", ("src/*.py",), "2026-12-20 x")
    assert PLANS not in render.status_text(outcome.pages, [], outcome.stamps.stamps)
    assert PLANS not in render.status_json(outcome.pages, [], outcome.stamps.stamps)


def test_the_placement_finding_prints_with_both_fixes(plain: Path) -> None:
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "quiet", one_change=False)
    text = render.findings_text(outcome.findings)
    assert text.startswith(f"placement: docs/a.md:6: names {PLANS}")
    assert "this repo is quiet" in text
    assert "say which placement it belongs to" in text and "`fr settings paths`" in text


def test_an_unreadable_placement_is_an_environment_error(
    plain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.evidence.derived import docs_witness
    from fr.settings import SettingsError

    def unreadable(_root: Path) -> object:
        raise SettingsError("origin/fr-config:.fr/settings.yaml: placement: [loud] is unknown")

    monkeypatch.setattr("fr.docs.load.config_space", unreadable)
    with pytest.raises(DocsEnvError, match="cannot read .fr/docs.yaml"):
        load_config(plain)
    done = CliRunner().invoke(app, ["docs", "check"])
    assert done.exit_code == 2 and "cannot read .fr/docs.yaml" in done.output, done.output
    verdict = docs_witness("docs", plain, announce=False)
    assert verdict.witness is None
    assert any("cannot read .fr/docs.yaml" in say.text for say in verdict.refusal)


def test_evaluate_reads_the_tracked_roots_once_however_many_pages(
    plain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r5: the tracked-root set is computed once per evaluation, not per page."""
    import fr.docs.gate
    import fr.docs.placement

    for name in ("b.md", "c.md"):
        (plain / "docs" / name).write_text(UNQUALIFIED)
    git(plain, "add", "-A")
    git(plain, "commit", "-qm", "pages")
    calls: list[int] = []

    def counted(tracked: object) -> frozenset[str]:
        calls.append(1)
        return fr.docs.placement.tracked_roots(tracked)  # type: ignore[arg-type]

    monkeypatch.setattr(fr.docs.gate, "tracked_roots", counted)
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "quiet", one_change=False)
    assert len(outcome.findings) == 3 and calls == [1]
