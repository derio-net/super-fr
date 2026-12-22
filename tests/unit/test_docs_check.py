"""The pure docs check (spec 2026-11-11-docs-currency R3, R4, R5), and the placement finding
in the one evaluation (spec 2026-12-docs-placement-accuracy R8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.docs import render
from fr.docs.check import Finding, check
from fr.docs.gate import evaluate
from fr.docs.load import DocsEnvError, load_config
from fr.docs.model import DocsConfig, Page, PageError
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
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), base, placement)
    assert [(f.kind, f.page, f.paths) for f in outcome.findings] == [
        ("placement", "docs/a.md", (PLANS,))
    ]
    assert outcome.findings[0].message.startswith("docs/a.md:6: names ")


def test_evaluate_under_the_repo_placement_reports_no_placement_finding(plain: Path) -> None:
    assert evaluate(plain, DocsConfig(pages=["docs/*.md"]), "origin/main", "repo").findings == []


def test_the_page_keeps_its_text_out_of_equality_and_status(plain: Path) -> None:
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "repo")
    (page,) = outcome.pages
    assert page.text == UNQUALIFIED
    assert page == Page("docs/a.md", ("src/*.py",), "2026-12-20 x")
    assert PLANS not in render.status_text(outcome.pages, [])
    assert PLANS not in render.status_json(outcome.pages, [])


def test_the_placement_finding_prints_with_both_fixes(plain: Path) -> None:
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "quiet")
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
    outcome = evaluate(plain, DocsConfig(pages=["docs/*.md"]), None, "quiet")
    assert len(outcome.findings) == 3 and calls == [1]
