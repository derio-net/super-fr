"""An issue number alone finds its epic child before a run starts (gh#2170)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.run.model import load_run_state
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, write_epic, write_spec
from tests.unit.epic_root_repos import (
    CLOSED_REL,
    EPIC_REL,
    Placed,
    commit_placement,
    fetch_placement,
    placed,
    push_from,
    second_clone,
)
from tests.unit.fakes import FakeGhClient
from tests.unit.stealth_repo import stealth_home
from tests.unit.test_run_cli import _CLI_ONLY_SHAPE, _invoke, _repo, _write_shape

__all__ = ["stealth_home"]

REPO = "acme/widgets"
CHART = EPIC.replace("| S1 | first | |", "| S1 | first | #11 |").replace(
    "| S2 | second | |", f"| S2 | second | {REPO}#12 |"
)
BLOCKED = CHART.replace(
    "| ID | Question | Blocks |\n|----|----------|--------|\n",
    "| ID | Question | Blocks |\n|----|----------|--------|\n| Q1 | Which queue? | S1 |\n",
)


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    client = FakeGhClient()
    for number in (5, 11, 12):
        client.add_issue(REPO, number)
    monkeypatch.setattr("fr.triage.collect.read_config_lenient", lambda *_: (None, ()))
    monkeypatch.setattr("fr._hosts.origin_slug", lambda _: REPO)
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: client)
    return client


def _child(root: Path, issue: str):  # type: ignore[no-untyped-def]
    return CliRunner().invoke(app, ["epic", "child", issue], env={"FR_REPO_ROOT": str(root)})


def _start(tmp_path: Path, root: Path, issue: int):  # type: ignore[no-untyped-def]
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)
    argv = ["run", "start", "cli-only", "--branch", "b", "--run-id", "r1", "--issue", str(issue)]
    return _invoke(root, shipped, argv)


def _commit(root: Path) -> None:
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "chart"], check=True)


@pytest.mark.parametrize("issue", ["12", "#12", f"{REPO}#12", "Acme/Widgets#12"])
def test_an_issue_names_its_child(tmp_path: Path, forge: FakeGhClient, issue: str) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    result = _child(root, issue)
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0] == "epic: demo#S2"
    assert "fr epic check demo --ready S2" in result.stdout


def test_the_printed_line_links_the_spec(tmp_path: Path, forge: FakeGhClient) -> None:
    """The handoff itself: what the command prints is what the spec carries, and then epic
    status finds that spec and intake says to resume it."""
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    line = _child(root, "11").stdout.splitlines()[0]
    spec = write_spec(root, "2026-12-25-first", line.removeprefix("epic: "))
    assert line in spec.read_text().splitlines()
    status = CliRunner().invoke(
        app, ["epic", "status", "demo", "--offline"], env={"FR_REPO_ROOT": str(root)}
    )
    [row] = [ln for ln in status.stdout.splitlines() if ln.startswith("S1")]
    assert spec.name in row
    again = _child(root, "11")
    assert again.exit_code == 0 and f"resume {spec.name}" in again.stdout


def test_a_plain_issue_is_no_child(tmp_path: Path, forge: FakeGhClient) -> None:
    root = _repo(tmp_path)
    assert "not an epic child" in _child(root, "5").stdout, "a repo with no chart"
    write_epic(root, text=CHART)
    result = _child(root, "5")
    assert result.exit_code == 0 and "not an epic child" in result.stdout
    assert "epic: " not in result.stdout


def test_the_same_number_in_another_repo_is_another_issue(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART.replace("#11 |", "acme/other#5 |"))
    assert "not an epic child" in _child(root, "5").stdout
    elsewhere = _child(root, "acme/other#12")
    assert elsewhere.exit_code == 2 and "acme/other" in elsewhere.output


@pytest.mark.parametrize(
    ("charts", "why"),
    [
        ({"demo": CHART, "twin": CHART}, "demo#S2, twin#S2"),
        ({"demo": CHART, "broken": "no front matter\n"}, "broken"),
        ({"demo": CHART.replace("fr_schema: 1", "fr_schema: 1\nmade: 2026-13-45")}, "demo"),
        ({"demo": CHART.replace("#11 |", "eleven |")}, "eleven"),
        ({"demo": EPIC.replace("fr_schema: 1", "fr_schema: 1\nissue: acme/widgets#12")}, "parent"),
    ],
)
def test_membership_it_cannot_tell_is_refused(
    tmp_path: Path, forge: FakeGhClient, charts: dict[str, str], why: str
) -> None:
    root = _repo(tmp_path)
    for slug, text in charts.items():
        write_epic(root, slug, text)
    result = _child(root, "12")
    assert result.exit_code == 2 and why in result.output, result.output
    assert "epic: " not in result.stdout
    started = _start(tmp_path, root, 12)
    assert started.exit_code == 2 and why in started.output, started.output


def test_run_start_refuses_a_blocked_child_and_writes_no_run(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BLOCKED)
    held = _start(tmp_path, root, 11)
    assert held.exit_code == 2, held.output
    assert "demo#S1" in held.output and "Q1 blocks S1: Which queue?" in held.output
    needing = _start(tmp_path, root, 12)
    assert needing.exit_code == 2 and "S2 needs S1 (first) is not delivered" in needing.output
    assert not (root / f"{ARTIFACT_ROOT}/runs/r1.yaml").exists()


def test_run_start_takes_a_ready_child_and_says_its_epic(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    forge.issues[REPO, 11].state = "CLOSED"
    result = _start(tmp_path, root, 12)
    assert result.exit_code == 0, result.output
    assert "epic: demo#S2" in result.output
    assert load_run_state(root, "r1").issue == 12


def test_run_start_leaves_a_plain_issue_alone(tmp_path: Path, forge: FakeGhClient) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BLOCKED)
    result = _start(tmp_path, root, 5)
    assert result.exit_code == 0, result.output
    assert "epic" not in result.output


def test_repo_placement_reads_the_landed_chart_not_an_unlanded_edit(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    _commit(root)
    git = ["git", "-C", str(root)]
    subprocess.run([*git, "remote", "add", "origin", "https://example.invalid/x.git"], check=True)
    subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    subprocess.run(
        [*git, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"], check=True
    )
    write_epic(root, text=EPIC)
    write_epic(root, "draft", CHART)
    result = _child(root, "12")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0] == "epic: demo#S2"


KINDS = [paths.QUIET, paths.STEALTH]


def _seed(fixture: Placed, text: str) -> Path:
    epic = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {epic: text}, "chart")
    return epic


@pytest.mark.parametrize("kind", KINDS)
def test_the_placement_branch_is_read_at_its_fetched_tip(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    """Another host charted the child, then closed the epic; the worktree here never moved."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, EPIC)
    assert "not an epic child" in _child(fixture.root, "12").stdout
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {EPIC_REL: CHART})
    fetch_placement(fixture)
    found = _child(fixture.root, "12")
    assert found.exit_code == 0, found.output
    assert found.stdout.splitlines()[0] == "epic: demo#S2"
    push_from(other, fixture, {CLOSED_REL: "- epic: demo\n  closed: '2026-12-01'\n"})
    fetch_placement(fixture)
    assert "not an epic child" in _child(fixture.root, "12").stdout


@pytest.mark.parametrize("parent", [True, False])
def test_stealth_intake_judges_a_chart_with_a_parent_offline(
    tmp_path: Path, forge: FakeGhClient, parent: bool
) -> None:
    from fr.epic.intake import run_intake

    fixture = placed(paths.STEALTH, tmp_path)
    head = f"fr_schema: 1\nissue: {REPO}#1" if parent else "fr_schema: 1"
    _seed(fixture, CHART.replace("fr_schema: 1", head))
    forge.issues[REPO, 11].state = "CLOSED"
    refusal, notice = run_intake(fixture.root, 12)
    if parent:
        assert "cannot read #11" in refusal
    else:
        assert not refusal and "epic: demo#S2" in notice
