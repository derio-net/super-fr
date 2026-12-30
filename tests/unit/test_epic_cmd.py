"""`fr epic create|check|status|close` through the root app (spec 2026-11-29-epics-architect
R1, R10, R11, R19, R26)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.artifacts.structure import validate_epic
from fr.cli import app
from fr.git import pinned_head_on_default_branch
from typer.testing import CliRunner

from tests.unit.epic_helpers import (
    EPIC,
    add_entries,
    decision,
    git_repo,
    write_epic,
    write_spec,
)

runner = CliRunner()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    git_repo(tmp_path)
    (tmp_path / "README.md").write_text("x\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "init"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "switch", "-qc", "feat/x"], check=True)
    monkeypatch.setenv("FR_REPO_ROOT", str(tmp_path))
    return tmp_path


def _invoke(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, ["epic", *args])


def _full(root: Path) -> None:
    write_epic(root)
    add_entries(root, "demo", decision("d1"), decision("d2"))


def test_render_and_offline_check_do_not_need_a_forge(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import epic_cmd

    monkeypatch.setattr(epic_cmd, "_make_gh_client", lambda: pytest.fail("forge read"))
    _full(repo)
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "remote", "add", "origin", "git@github.com:org/demo.git"], check=True)
    subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "main"], check=True)
    text = EPIC.replace("fr_schema", "issue: org/demo#1\nfr_schema")
    write_epic(repo, text=text)
    before = _git_state(repo)
    rendered = _invoke("render", "demo")
    assert rendered.exit_code == 0, rendered.output
    assert rendered.output.startswith("<!-- fr-epic:demo -->\nThe brief.")
    assert f"github.com/org/demo/blob/main/{ARTIFACT_ROOT}/epics/demo.md" in rendered.output
    assert rendered.output.rstrip().endswith("<!-- /fr-epic -->")
    assert _invoke("check", "--offline").exit_code == 0
    assert _git_state(repo) == before
    write_epic(repo, text=text.replace("The brief.", "<!-- /fr-epic -->"))
    assert _invoke("render", "demo").exit_code == 2


def test_create_writes_a_valid_empty_epic_and_its_journal(repo: Path) -> None:
    result = _invoke("create", "demo", "--title", "Demo")
    assert result.exit_code == 0, result.output
    epic = repo / f"{ARTIFACT_ROOT}/epics/demo.md"
    text = epic.read_text()
    current = ARTIFACT_KINDS["epic"].current_version
    assert text.startswith(f"---\nfr_schema: {current}\n---\n# Demo\n")
    assert [h for h in text.splitlines() if h.startswith("## ")] == [
        "## Brief",
        "## Vocabulary",
        "## Decisions",
        "## Sub-features",
        "## Open questions",
        "## Non-goals",
    ]
    assert validate_epic(epic) == []
    journal = (repo / f"{ARTIFACT_ROOT}/journals/epics/demo.md").read_text()
    stamp = ARTIFACT_KINDS["journal"].current_version  # the live stamp, never a literal
    assert journal.startswith(f"<!-- fr:journal-schema={stamp} -->\n# Journal: demo\n")
    assert _invoke("check", "demo", "--offline").exit_code == 0


@pytest.mark.parametrize("slug", ["2026-11-30-demo", "a/b", "Demo", "..", "a b"])
def test_create_refuses_a_bad_slug(repo: Path, slug: str) -> None:
    result = _invoke("create", slug)
    assert result.exit_code == 2
    assert not (repo / f"{ARTIFACT_ROOT}/epics").exists()


def test_create_refuses_an_existing_slug_live_or_archived(repo: Path) -> None:
    assert _invoke("create", "demo").exit_code == 0
    assert _invoke("create", "demo").exit_code == 2
    write_epic(repo, "old", archived=True)
    assert _invoke("create", "old").exit_code == 2


def test_check_passes_a_clean_epic_and_prints_one_line_per_problem(repo: Path) -> None:
    _full(repo)
    clean = _invoke("check", "demo", "--offline")
    assert clean.exit_code == 0 and "demo" in clean.output
    write_epic(repo, text=EPIC.replace("| d2 |", "| nope |"))
    broken = _invoke("check", "demo", "--offline")
    assert broken.exit_code == 1
    lines = [ln for ln in broken.output.splitlines() if ln.strip()]
    assert len(lines) == 2 and lines[0].startswith("demo: decision-entry-missing")


def test_check_with_no_slug_checks_every_live_epic(repo: Path) -> None:
    _full(repo)
    write_epic(repo, "other", text=EPIC.replace("## Non-goals\nNone.\n", ""))
    add_entries(repo, "other", decision("d1"), decision("d2"))
    result = _invoke("check", "--offline")
    assert result.exit_code == 1
    assert "other: structure" in result.output and "demo:" not in result.output


def test_check_refuses_a_spec_key_naming_no_epic_once(repo: Path) -> None:
    _full(repo)
    write_epic(repo, "other")
    add_entries(repo, "other", decision("d1"), decision("d2"))
    write_spec(repo, "2026-11-30-a", "nosuch#S1")
    result = _invoke("check", "--offline")
    assert result.exit_code == 1, result.output
    assert result.output.count("spec-link-unresolved") == 1
    assert "specs: spec-link-unresolved: 2026-11-30-a-design.md names epic nosuch" in result.output
    assert "demo:" not in result.output and "other:" not in result.output


def test_check_reports_a_bad_spec_key_with_no_live_epic(repo: Path) -> None:
    write_spec(repo, "2026-11-30-a", "'bad'")
    result = _invoke("check", "--offline")
    assert result.exit_code == 1 and "specs: spec-link-malformed" in result.output


def test_create_never_replaces_an_existing_journal(repo: Path) -> None:
    journal = add_entries(repo, "demo", decision("d1"))
    before = journal.read_text()
    result = _invoke("create", "demo")
    assert result.exit_code == 2 and "journal" in result.output
    assert journal.read_text() == before
    assert not (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()


def test_create_refuses_a_title_of_more_than_one_line(repo: Path) -> None:
    result = _invoke("create", "demo", "--title", "T\n## Non-goals")
    assert result.exit_code == 2 and "one line" in result.output
    assert not (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()
    assert not (repo / f"{ARTIFACT_ROOT}/journals/epics/demo.md").exists()


def test_check_ready_refuses_with_the_reasons(repo: Path) -> None:
    _full(repo)
    result = _invoke("check", "demo", "--ready", "S2", "--offline")
    assert result.exit_code == 1 and "S2 needs S1 (first) is not delivered" in result.output
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    assert _invoke("check", "demo", "--ready", "S2", "--offline").exit_code == 0


def test_check_ready_needs_a_slug(repo: Path) -> None:
    assert _invoke("check", "--ready", "S1", "--offline").exit_code == 2


def test_an_unknown_epic_is_a_usage_error(repo: Path) -> None:
    assert _invoke("check", "absent").exit_code == 2
    assert _invoke("status", "absent", "--offline").exit_code == 2


def test_status_offline_prints_a_dash_for_the_issue_state(repo: Path) -> None:
    write_epic(repo, text=EPIC.replace("| S1 | first | |", "| S1 | first | #11 |"))
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    rows = [ln.split() for ln in result.output.splitlines() if ln.startswith("S")]
    assert [r[:3] for r in rows] == [["S1", "first", "—"], ["S2", "second", "no"]]
    assert "awaiting design" not in result.output


def test_status_of_a_chart_with_no_child_says_awaiting_design(repo: Path) -> None:
    assert _invoke("create", "demo").exit_code == 0
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    assert "no sub-features yet: awaiting design" in result.output


@pytest.mark.parametrize(
    ("cursor", "why"),
    [
        (b"steps: [unclosed", "while parsing"),
        (b"\xff\xfe", "can't decode"),
        (b"", "no `steps` mapping"),
        (b"run: broken\n", "no `steps` mapping"),
        (b"created: 2026-13-45\nsteps: {}\n", "month must be in 1..12"),
        (b"x: " + b"[" * 100_000, "recursion"),
    ],
    ids=["unclosed", "not-utf8", "empty", "no-steps", "impossible-date", "nested"],
)
def test_status_names_a_run_it_cannot_read(repo: Path, cursor: bytes, why: str) -> None:
    write_epic(repo)
    runs = repo / f"{ARTIFACT_ROOT}/runs"
    runs.mkdir(parents=True)
    (runs / "broken.yaml").write_bytes(cursor)
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    assert "S1" in result.stdout and "cannot read run" not in result.stdout
    [line] = [ln for ln in result.stderr.splitlines() if "cannot read run broken" in ln]
    assert why in line and "a sub-feature shown without a run may have this one" in line


def test_a_spec_with_a_malformed_key_is_named(repo: Path) -> None:
    write_epic(repo)
    spec = write_spec(repo, "2026-12-26-bad", "demo/S1")
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    [said] = [ln for ln in result.stderr.splitlines() if "cannot read spec" in ln]
    assert spec.name in said and "demo/S1" in said


def test_a_chart_that_is_not_utf8_is_refused_by_name(repo: Path) -> None:
    write_epic(repo).write_bytes(EPIC.encode() + b"\xff\n")
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 2 and "cannot read" in result.output, result.output


def test_a_damaged_run_and_a_valid_one_are_both_reported(repo: Path) -> None:
    write_epic(repo)
    spec = write_spec(repo, "2026-12-25-first", "demo#S1")
    runs = repo / f"{ARTIFACT_ROOT}/runs"
    runs.mkdir(parents=True)
    (runs / "a-damaged.yaml").write_text("created: 2026-13-45\nsteps: {}\n")
    (runs / "b-valid.yaml").write_text(
        f"steps:\n  brainstorm:\n    emitted:\n      spec: {ARTIFACT_ROOT}/specs/{spec.name}\n"
    )
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    [first] = [ln for ln in result.stdout.splitlines() if ln.startswith("S1")]
    assert first.endswith("b-valid")
    [line] = [ln for ln in result.stderr.splitlines() if "cannot read run" in ln]
    assert "a-damaged" in line and "month must be in 1..12" in line


@pytest.mark.parametrize(
    ("line", "why"),
    [("made: 2026-13-45", "month must be in 1..12"), ("x: " + "[" * 100_000, "recursion")],
    ids=["impossible-date", "nested"],
)
def test_a_spec_that_cannot_be_read_hides_no_row(repo: Path, line: str, why: str) -> None:
    write_epic(repo)
    spec = write_spec(repo, "2026-12-25-first", "demo#S1")
    bad = write_spec(repo, "2026-12-26-bad", "demo#S2")
    bad.write_text(bad.read_text().replace("fr_schema: 2", f"fr_schema: 2\n{line}"))
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 0, result.output
    assert spec.name in result.stdout
    [said] = [ln for ln in result.stderr.splitlines() if "cannot read spec" in ln]
    assert bad.name in said and why in said, "S2 is never just unstarted"


def test_a_chart_with_an_impossible_date_is_refused_without_a_traceback(repo: Path) -> None:
    write_epic(repo, text=EPIC.replace("fr_schema: 1", "fr_schema: 1\nmade: 2026-13-45"))
    result = _invoke("status", "demo", "--offline")
    assert result.exit_code == 2 and "month must be in 1..12" in result.output, result.output


def test_status_reads_the_forge_through_the_client(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.commands.epic_cmd as epic_cmd

    write_epic(repo, text=EPIC.replace("| S1 | first | |", "| S1 | first | #11 |"))
    seen: list[tuple[str, int]] = []

    class Client:
        def view_issue(self, repo_slug: str, number: int) -> dict[str, str]:
            seen.append((repo_slug, number))
            return {"state": "CLOSED"}

    monkeypatch.setattr(epic_cmd, "_make_gh_client", lambda: Client())
    monkeypatch.setattr(epic_cmd, "origin_slug", lambda root: "acme/widgets")
    result = _invoke("status", "demo")
    assert result.exit_code == 0 and "closed" in result.output
    assert seen == [("acme/widgets", 11)]


def test_close_previews_then_moves_and_commits(repo: Path) -> None:
    _full(repo)
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    write_spec(repo, "2026-10-02-b", "demo#S2", archived=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "epic"], check=True)

    preview = _invoke("close", "demo", "--offline")
    assert preview.exit_code == 0 and "--yes" in preview.output
    assert (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()

    with pinned_head_on_default_branch(repo, False):
        done = _invoke("close", "demo", "--offline", "--yes")
    assert done.exit_code == 0, done.output
    assert (repo / f"{ARTIFACT_ROOT}/implemented/epics/demo.md").exists()
    assert (repo / f"{ARTIFACT_ROOT}/implemented/journals/epics/demo.md").exists()
    assert not (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()
    last = subprocess.run(
        ["git", "-C", str(repo), "log", "-1", "--format=%s", "--name-status"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert last.splitlines()[0].startswith("chore(epic): close demo")
    assert (
        subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True
        ).stdout.strip()
        == ""
    )


def _delivered_and_committed(repo: Path, *, journal: bool = True) -> None:
    _full(repo)
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    write_spec(repo, "2026-10-02-b", "demo#S2", archived=True)
    paths = [f"{ARTIFACT_ROOT}/epics", f"{ARTIFACT_ROOT}/implemented"]
    if journal:
        paths.append(f"{ARTIFACT_ROOT}/journals")
    subprocess.run(["git", "-C", str(repo), "add", "--", *paths], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "epic"], check=True)


def _git_state(repo: Path) -> tuple[str, str]:
    def out(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
        ).stdout

    return out("rev-parse", "HEAD"), out("status", "--porcelain")


@pytest.mark.parametrize("answer", [True, None])
def test_close_refuses_on_the_default_branch_and_when_it_cannot_tell(
    repo: Path, answer: bool | None
) -> None:
    _delivered_and_committed(repo)
    before = _git_state(repo)
    with pinned_head_on_default_branch(repo, answer):
        result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "default branch" in result.output
    assert _git_state(repo) == before


def test_close_with_no_remote_cannot_tell_and_moves_nothing(repo: Path) -> None:
    _delivered_and_committed(repo)
    before = _git_state(repo)
    result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "cannot tell" in result.output
    assert _git_state(repo) == before


def test_close_refuses_an_uncommitted_journal_before_any_move(repo: Path) -> None:
    _delivered_and_committed(repo, journal=False)
    before = _git_state(repo)
    with pinned_head_on_default_branch(repo, False):
        result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "is not committed" in result.output
    assert _git_state(repo) == before
    assert (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()


def test_close_refuses_an_epic_with_uncommitted_changes(repo: Path) -> None:
    _delivered_and_committed(repo)
    epic = repo / f"{ARTIFACT_ROOT}/epics/demo.md"
    epic.write_text(epic.read_text() + "\nA late note.\n")
    before = _git_state(repo)
    with pinned_head_on_default_branch(repo, False):
        result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "uncommitted changes" in result.output
    assert _git_state(repo) == before


def test_close_undoes_its_moves_when_the_commit_fails(repo: Path) -> None:
    _delivered_and_committed(repo)
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    before = _git_state(repo)
    with pinned_head_on_default_branch(repo, False):
        result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "git commit failed" in result.output
    assert _git_state(repo) == before
    assert (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()
    assert not (repo / f"{ARTIFACT_ROOT}/implemented/epics/demo.md").exists()


def test_close_refuses_while_a_sub_feature_is_undelivered(repo: Path) -> None:
    _full(repo)
    result = _invoke("close", "demo", "--offline", "--yes")
    assert result.exit_code == 2 and "S1" in result.output
    assert (repo / f"{ARTIFACT_ROOT}/epics/demo.md").exists()


def test_check_of_every_live_chart_reads_the_charts_once(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.epic import check

    _full(repo)
    write_epic(repo, "observe")
    add_entries(repo, "observe", decision("d1"), decision("d2"))
    built: list[int] = []
    real = check.charts_from
    monkeypatch.setattr(check, "charts_from", lambda *a, **k: built.append(1) or real(*a, **k))
    result = _invoke("check", "--offline")
    assert result.exit_code == 0, result.output
    assert "demo, observe ok" in result.output and built == [1]


def test_check_ready_holds_a_child_on_another_chart_and_frees_its_sibling(repo: Path) -> None:
    from tests.unit.epic_helpers import charted

    free = EPIC.replace("| S2 | second | | S1 |", "| S2 | second | | |")
    rows = "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n"
    write_epic(repo, text=charted(free, rows))
    add_entries(repo, "demo", decision("d1"), decision("d2"))
    write_epic(repo, "observe")
    held = _invoke("check", "demo", "--ready", "S2", "--offline")
    assert held.exit_code == 1
    assert "not-ready: L1: S2 needs observe#S2 (Reads its contract.)" in held.output
    assert _invoke("check", "demo", "--ready", "S1", "--offline").exit_code == 0


# --- fr epic links (spec 2026-12-batch-epic-relationships R5, R6) ----------------------------


def _titled(title: str, rows: str = "", *, s2: str = "", head: str = "") -> str:
    from tests.unit.epic_helpers import charted

    text = EPIC.replace("# Demo epic", f"# {title}").replace(
        "| S2 | second | |", f"| S2 | second | {s2} |"
    )
    text = text.replace("fr_schema: 1\n", f"fr_schema: 1\n{head}")
    return charted(text, rows) if rows else text


def _fleet(repo: Path) -> None:
    """ops, an overview with a parent issue; triage and observe, its parts, triage needing
    observe#S2 on decision D1."""
    write_epic(repo, "ops", _titled("Ops", head="issue: org/demo#1\n"))
    write_epic(
        repo,
        "triage",
        _titled(
            "Triage",
            "| L1 | part-of | | epic:ops | The overview explains the split. | |\n"
            "| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |\n"
            "| L3 | related | | #1730 | Existing owner. | |\n",
            s2="#12",
        ),
    )
    write_epic(
        repo,
        "observe",
        _titled(
            "Observe", "| L1 | part-of | | epic:ops | Observation is one part. | |\n", s2="#22"
        ),
    )


def _file(slug: str) -> str:
    return f"{ARTIFACT_ROOT}/epics/{slug}.md"


def test_links_shows_each_group_with_its_charts_and_no_empty_one(repo: Path) -> None:
    _fleet(repo)
    before = _git_state(repo)
    result = _invoke("links", "triage", "--offline")
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0] == f"triage: Triage ({_file('triage')}, no issue)"
    assert [ln for ln in lines[1:] if not ln.startswith(" ")] == [
        "overview:",
        "other charts of ops:",
        "prerequisites:",
        "needs within the chart:",
        "related:",
    ]
    assert (
        "  triage#L2: triage#S2 (#12) needs observe#S2 (#22) [unknown] — Reads its observation "
        "contract. (decision D1: One.)"
    ) in lines
    assert f"    observe: Observe ({_file('observe')}, no issue)" in lines
    assert f"    ops: Ops ({_file('ops')}, issue org/demo#1)" in lines
    ops = _invoke("links", "ops", "--offline").stdout.splitlines()
    assert [ln for ln in ops[1:] if not ln.startswith(" ")] == ["parts:", "needs within the chart:"]
    observe = _invoke("links", "observe", "--offline").stdout
    assert "dependents:\n  triage#L2: triage#S2 (#12) needs observe#S2 (#22) [unknown]" in observe
    assert _git_state(repo) == before


def test_links_refuses_an_unknown_or_closed_chart(repo: Path) -> None:
    _fleet(repo)
    write_epic(repo, "gone", archived=True)
    assert _invoke("links", "absent").exit_code == 2
    closed = _invoke("links", "gone")
    assert closed.exit_code == 2 and "closed" in closed.output


def test_links_without_a_slug_lists_every_live_chart(repo: Path) -> None:
    _fleet(repo)
    result = _invoke("links", "--offline")
    assert result.exit_code == 0, result.output
    heads = [ln.split(":")[0] for ln in result.stdout.splitlines() if re.match(r"\S+: ", ln)]
    assert heads == ["observe", "ops", "triage"]


def test_links_warns_of_a_chart_it_cannot_read(repo: Path) -> None:
    _fleet(repo)
    write_epic(repo, "broken", "no front matter\n")
    result = _invoke("links", "triage", "--offline")
    assert result.exit_code == 0, result.output
    assert "cannot read epic broken" in result.stderr
    assert "a relationship from it may be missing" in result.stderr


def test_links_json_is_the_versioned_contract(repo: Path) -> None:
    import json

    _fleet(repo)
    doc = json.loads(_invoke("links", "triage", "--json", "--offline").stdout)

    def end(epic: str | None, child: str | None, issue: str | None) -> dict[str, str | None]:
        return {"epic": epic, "child": child, "issue": issue}

    def chart(slug: str, title: str, issue: str | None, overview: str | None) -> dict:  # type: ignore[type-arg]
        return {"slug": slug, "title": title, "file": _file(slug), "issue": issue,
                "closed": False, "overview": overview}  # fmt: skip

    assert doc == {
        "schema": 1,
        "charts": [
            chart("observe", "Observe", None, "ops"),
            chart("ops", "Ops", "org/demo#1", None),
            chart("triage", "Triage", None, "ops"),
        ],
        "links": [
            {"id": "triage#L1", "kind": "part-of", "origin": "relationship",
             "from": end("triage", None, None), "to": end("ops", None, "org/demo#1"),
             "state": None, "why": "The overview explains the split.", "decision": None},
            {"id": "observe#L1", "kind": "part-of", "origin": "relationship",
             "from": end("observe", None, None), "to": end("ops", None, "org/demo#1"),
             "state": None, "why": "Observation is one part.", "decision": None},
            {"id": "triage#L2", "kind": "needs", "origin": "relationship",
             "from": end("triage", "S2", "#12"), "to": end("observe", "S2", "#22"),
             "state": "unknown", "why": "Reads its observation contract.",
             "decision": {"id": "D1", "text": "One.", "journal": "d1"}},
            {"id": "triage#S2>S1", "kind": "needs", "origin": "needs",
             "from": end("triage", "S2", "#12"), "to": end("triage", "S1", None),
             "state": "blocking", "why": None, "decision": None},
            {"id": "triage#L3", "kind": "related", "origin": "relationship",
             "from": end("triage", None, None), "to": end(None, None, "#1730"),
             "state": None, "why": "Existing owner.", "decision": None},
        ],
        "unread": [],
    }  # fmt: skip
    every = json.loads(_invoke("links", "--json", "--offline").stdout)
    assert [c["slug"] for c in every["charts"]] == ["observe", "ops", "triage"]
    assert {link["id"] for link in every["links"]} >= {"observe#S2>S1", "ops#S2>S1"}


def test_links_says_that_a_chart_is_closed(repo: Path) -> None:
    _fleet(repo)
    write_epic(repo, "observe", _titled("Observe", s2="#22"), archived=True)
    (repo / _file("observe")).unlink()
    shown = _invoke("links", "triage", "--offline").stdout
    assert (
        f"    observe: Observe ({ARTIFACT_ROOT}/implemented/epics/observe.md, no issue, closed)"
        in shown
    )


def test_check_reads_the_specs_and_closed_records_as_often_for_one_chart_as_for_three(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Charts without relationships pay for no extra read: the specs are read as often for one
    chart as for three, and the closed records no more than before relationships (once to list
    the charts, once to locate each)."""
    from fr.epic import root as epic_root
    from fr.epic import speclink

    def reads(*slugs: str) -> tuple[int, int]:
        for slug in slugs:
            write_epic(repo, slug)
            add_entries(repo, slug, decision("d1"), decision("d2"))
        counted = {"specs": 0, "closed": 0}
        real_specs, real_closed = speclink.read_specs, epic_root.closed

        def specs(root: Path) -> speclink.Specs:
            counted["specs"] += 1
            return real_specs(root)

        def shut(root: Path) -> dict[str, str]:
            counted["closed"] += 1
            return real_closed(root)

        with monkeypatch.context() as m:
            m.setattr(speclink, "read_specs", specs)
            m.setattr(epic_root, "closed", shut)
            assert _invoke("check", "--offline").exit_code == 0
        return counted["specs"], counted["closed"]

    one = reads("a")
    three = reads("b", "c")
    assert three[0] == one[0]
    assert (one[1], three[1]) == (1 + 1, 1 + 3)


@pytest.mark.parametrize(("state", "shown"), [("OPEN", "blocking"), ("CLOSED", "satisfied")])
def test_links_reads_a_prerequisite_through_the_forge(
    repo: Path, monkeypatch: pytest.MonkeyPatch, state: str, shown: str
) -> None:
    import json

    import fr.commands.epic_cmd as epic_cmd

    _fleet(repo)
    seen: list[tuple[str, int]] = []

    class Client:
        def view_issue(self, repo_slug: str, number: int) -> dict[str, str]:
            seen.append((repo_slug, number))
            return {"state": state}

    monkeypatch.setattr(epic_cmd, "_make_gh_client", lambda: Client())
    monkeypatch.setattr(epic_cmd, "origin_slug", lambda root: "org/demo")
    text = _invoke("links", "triage")
    assert text.exit_code == 0, text.output
    assert f"needs observe#S2 (#22) [{shown}] — Reads its observation contract." in text.stdout
    doc = json.loads(_invoke("links", "triage", "--json").stdout)
    assert next(k["state"] for k in doc["links"] if k["id"] == "triage#L2") == shown
    assert set(seen) == {("org/demo", 22)}
