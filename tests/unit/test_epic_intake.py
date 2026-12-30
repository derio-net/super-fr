"""An issue number alone finds its epic child before a run starts (gh#2170)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.epic.intake import run_intake
from fr.run.model import load_run_state
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, charted, write_epic, write_spec
from tests.unit.epic_root_repos import (
    CLOSED_REL,
    EPIC_REL,
    FEATURE_YAML,
    Placed,
    commit_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
)
from tests.unit.fakes import FakeGhClient
from tests.unit.settings_repo import git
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


def _land(tmp_path: Path, root: Path) -> Path:
    """A bare origin whose `main` is *root*'s HEAD, fetched."""
    bare = tmp_path / "landed.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    return bare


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
    _land(tmp_path, root)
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
def test_the_placement_branch_is_read_at_its_tip(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    """Another host charted the child, then closed the epic. Nobody fetched here, and the product
    repo's own `git fetch origin` never reaches a stealth tracking clone (review d-r1)."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, EPIC)
    assert "not an epic child" in _child(fixture.root, "12").stdout
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {EPIC_REL: CHART})
    git(fixture.root, "fetch", "-q", "origin")
    found = _child(fixture.root, "12")
    assert found.exit_code == 0, found.output
    assert found.stdout.splitlines()[0] == "epic: demo#S2"
    push_from(other, fixture, {CLOSED_REL: "- epic: demo\n  closed: '2026-12-01'\n"})
    assert "not an epic child" in _child(fixture.root, "12").stdout


@pytest.mark.parametrize("parent", [True, False])
def test_stealth_intake_judges_a_chart_with_a_parent_offline(
    tmp_path: Path, forge: FakeGhClient, parent: bool
) -> None:
    fixture = placed(paths.STEALTH, tmp_path)
    head = f"fr_schema: 1\nissue: {REPO}#1" if parent else "fr_schema: 1"
    _seed(fixture, CHART.replace("fr_schema: 1", head))
    forge.issues[REPO, 11].state = "CLOSED"
    refusal, notice = run_intake(fixture.root, 12)
    hint = _child(fixture.root, "12").stdout.splitlines()[-1]
    assert hint.endswith("--ready S2 --offline" if parent else "--ready S2")
    if parent:
        assert "cannot read #11" in refusal
    else:
        assert not refusal and "epic: demo#S2" in notice


def test_charts_that_cannot_be_fetched_are_refused_unless_told(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    _commit(root)
    _land(tmp_path, root).rename(tmp_path / "gone.git")
    refused = _child(root, "12")
    assert refused.exit_code == 2 and "--no-fetch" in refused.output, refused.output
    told = CliRunner().invoke(
        app, ["epic", "child", "12", "--no-fetch"], env={"FR_REPO_ROOT": str(root)}
    )
    assert told.exit_code == 0 and "epic: demo#S2" in told.stdout, told.output


def test_a_needed_child_archived_at_the_ref_is_delivered_in_a_checkout_behind_it(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    """Review d-r2: the chart and the proof of delivery are read at the same place."""
    root = _repo(tmp_path)
    write_epic(root, text=CHART.replace("| #11 |", "| |"))
    _commit(root)
    behind = git(root, "rev-parse", "HEAD").strip()
    write_spec(root, "2026-10-01-first", "demo#S1", archived=True)
    _commit(root)
    _land(tmp_path, root)
    git(root, "reset", "-q", "--hard", behind)
    refusal, notice = run_intake(root, 12)
    assert not refusal and "epic: demo#S2" in notice


@pytest.mark.parametrize("bad", ["not-utf8", "nested"])
@pytest.mark.parametrize("landed", [True, False])
def test_a_chart_no_parser_takes_is_refused_by_name(
    tmp_path: Path, forge: FakeGhClient, bad: str, landed: bool
) -> None:
    """Review d-r5."""
    root = _repo(tmp_path)
    epic = write_epic(root, text=CHART)
    if bad == "nested":
        epic.write_text(CHART.replace("fr_schema: 1", "x: " + "[" * 100_000))
    else:
        epic.write_bytes(CHART.encode() + b"\xff\n")
    _commit(root)
    if landed:
        _land(tmp_path, root)
    result = _child(root, "12")
    assert result.exit_code == 2 and "epic demo" in result.output, result.output


def test_a_file_kept_beside_a_spec_is_no_spec(tmp_path: Path, forge: FakeGhClient) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    spec = write_spec(root, "2026-12-25-x", None)
    (spec.parent / "2026-12-25-x").mkdir()
    (spec.parent / "2026-12-25-x/shape.png").write_bytes(b"\x89PNG\xff\xfe")
    _commit(root)
    _land(tmp_path, root)
    result = _child(root, "11")
    assert result.exit_code == 0 and result.stdout.startswith("epic: demo#S1"), result.output


def test_a_file_below_the_charts_is_no_chart(tmp_path: Path, forge: FakeGhClient) -> None:
    """Review d-r6."""
    root = _repo(tmp_path)
    epic = write_epic(root, text=CHART)
    (epic.parent / "notes").mkdir()
    (epic.parent / "notes/README.md").write_text("Notes.\n")
    _commit(root)
    _land(tmp_path, root)
    assert _child(root, "12").stdout.startswith("epic: demo#S2")


OTHER = f"{paths.FEATURES_DIR}/2026-12/x"
SPEC = "---\nfr_schema: 2\nepic: demo#S1\n---\n# x\n\n## Implementation Plans\n"


def _push_feature(fixture: Placed, tmp_path: Path, files: dict[str, str]) -> None:
    """Another host pushes `feat/x`'s feature; nothing is fetched here."""
    clone = second_clone(fixture, tmp_path, name="starter")
    for rel, text in {"feature.yaml": FEATURE_YAML, **files}.items():
        path = clone / fixture.prefix / OTHER / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "feat/x")
    git(clone, "push", "-q", "origin", f"HEAD:{fixture.branch}")


@pytest.mark.parametrize("kind", KINDS)
def test_a_child_another_branch_started_is_resumed_not_started(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    """Review d-r3: the spec is only at the remote tip. Its own branch may go on; any other is
    refused until it merges."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART)
    _push_feature(fixture, tmp_path, {"spec.md": SPEC})
    found = _child(fixture.root, "11")
    assert "already started: resume 2026-12-x on branch feat/x" in found.stdout, found.output
    refusal, _ = run_intake(fixture.root, 11, "feat/new")
    assert "resume 2026-12-x on branch feat/x" in refusal
    assert run_intake(fixture.root, 11, "feat/x")[0] == ""
    clone = tmp_path / "starter"
    merged = clone / fixture.prefix / OTHER / "after-merge/merged.yaml"
    merged.parent.mkdir()
    merged.write_text(f"- merged: {'a' * 40}\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "merged")
    git(clone, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    refusal, notice = run_intake(fixture.root, 11, "feat/new")
    assert not refusal and "resume 2026-12-x" in notice


@pytest.mark.parametrize("kind", KINDS)
def test_a_live_spec_that_cannot_be_read_stops_intake(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART)
    _push_feature(fixture, tmp_path, {"spec.md": SPEC.replace("epic:", "made: 2026-13-45\nepic:")})
    result = _child(fixture.root, "11")
    assert result.exit_code == 2 and "2026-12-x" in result.output, result.output
    assert "not an epic child" in _child(fixture.root, "5").stdout


def _start_from_base(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch, *more: str):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)
    argv = ["run", "start", "cli-only", "--branch", "feat/new", "--issue", "11", *more]
    return _invoke(root, shipped, argv)


@pytest.mark.parametrize("blocked", [True, False])
def test_a_start_from_the_base_clone_judges_the_child_before_a_workspace(
    tmp_path: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    """Review d-r7: quiet, from a checkout that is no workspace."""
    fixture = placed(paths.QUIET, tmp_path)
    _seed(fixture, BLOCKED if blocked else CHART)
    result = _start_from_base(tmp_path, fixture.root, monkeypatch)
    trees = git(fixture.root, "worktree", "list")
    if blocked:
        assert result.exit_code == 2 and "Q1 blocks S1" in result.output, result.output
        assert "feat/new" not in trees
    else:
        assert result.exit_code == 0, result.output
        assert result.output.count("epic: demo#S1") == 1
        assert "feat/new" in trees


@pytest.mark.parametrize("blocked", [True, False])
def test_a_stealth_start_judges_the_child_in_the_workspace_it_made(
    tmp_path: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    fixture = placed(paths.STEALTH, tmp_path)
    _seed(fixture, BLOCKED if blocked else CHART)
    base = Path(git(fixture.root, "worktree", "list").split()[0])
    result = _start_from_base(
        tmp_path, base, monkeypatch, "--stealth", f"{fixture.remote}@{fixture.branch}"
    )
    if blocked:
        assert result.exit_code == 2 and "Q1 blocks S1" in result.output, result.output
        assert "is kept" in result.output
        assert not [f for f in fixture.files() if f.endswith("run.yaml")]
    else:
        assert result.exit_code == 0, result.output
        assert result.output.count("epic: demo#S1") == 1


def test_a_start_inside_a_stealth_workspace_that_names_its_ref_is_judged(
    tmp_path: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r8: the workspace is where the command already runs, so only one check can."""
    fixture = placed(paths.STEALTH, tmp_path)
    _seed(fixture, BLOCKED)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)
    argv = ["run", "start", "cli-only", "--branch", "feat/s", "--issue", "11"]
    argv += ["--stealth", f"{fixture.remote}@{fixture.branch}"]
    result = _invoke(fixture.root, shipped, argv)
    assert result.exit_code == 2 and "Q1 blocks S1" in result.output, result.output


CLOSED = f"- merged: {'a' * 40}\n  closeout: true\n"
BAD_DATE = SPEC.replace("epic:", "made: 2026-13-45\nepic:")


@pytest.mark.parametrize("kind", KINDS)
def test_an_unreadable_spec_of_a_closed_feature_blocks_nothing_but_proves_nothing(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    """Review d-r9: it is frozen, so nobody could correct it. A child that needs it is told."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART.replace("| #11 |", "| |"))
    _push_feature(fixture, tmp_path, {"spec.md": BAD_DATE, "after-merge/merged.yaml": CLOSED})
    found = _child(fixture.root, "12")
    assert found.exit_code == 0 and found.stdout.startswith("epic: demo#S2"), found.output
    refusal, _ = run_intake(fixture.root, 12)
    assert "S1 (first) is not delivered" in refusal
    assert "cannot read archived spec 2026-12-x" in refusal


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("theirs", ["removed", "rekeyed", "corrected"])
@pytest.mark.parametrize("edited", ["no", "uncommitted", "committed"])
def test_what_landed_replaces_a_stale_checkout_copy(
    kind: str, theirs: str, edited: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    """The checkout holds the old copy of a spec another host has changed, with an edit of its
    own that says nothing of the epic, or none."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART)
    _push_feature(fixture, tmp_path, {"spec.md": BAD_DATE if theirs == "corrected" else SPEC})
    wt = placement_worktree(fixture)
    git(wt, "fetch", "-q", "origin")
    git(wt, "merge", "-q", "--ff-only", f"origin/{fixture.branch}")
    assert run_intake(fixture.root, 11, "feat/new")[0]
    if edited != "no":
        mine = wt / fixture.prefix / OTHER / "spec.md"
        mine.write_text(mine.read_text() + "A typo corrected.\n")
    if edited == "committed":
        git(wt, "commit", "-qam", "typo")
    clone = tmp_path / "starter"
    spec = clone / fixture.prefix / OTHER / "spec.md"
    if theirs == "removed":
        spec.unlink()
    else:
        spec.write_text(SPEC.replace("epic: demo#S1\n", ""))
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", theirs)
    git(clone, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    refusal, notice = run_intake(fixture.root, 11, "feat/new")
    assert not refusal and "resume" not in notice


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("landed", [True, False])
@pytest.mark.parametrize("committed", [True, False])
def test_work_that_has_not_landed_is_still_found(
    kind: str, landed: bool, committed: bool, tmp_path: Path, forge: FakeGhClient
) -> None:
    """A new spec, and a key added to one that landed without it; `status.showUntrackedFiles`
    hides neither."""
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART)
    wt = placement_worktree(fixture)
    git(wt, "config", "status.showUntrackedFiles", "no")
    if landed:
        _push_feature(fixture, tmp_path, {"spec.md": SPEC.replace("epic: demo#S1\n", "")})
        git(wt, "fetch", "-q", "origin")
        git(wt, "merge", "-q", "--ff-only", f"origin/{fixture.branch}")
    for rel, text in {"feature.yaml": FEATURE_YAML, "spec.md": SPEC}.items():
        path = wt / fixture.prefix / OTHER / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if committed:
        git(wt, "add", "-A")
        git(wt, "commit", "-qm", "not pushed")
    assert "resume 2026-12-x on branch feat/x" in run_intake(fixture.root, 11, "feat/new")[0]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("landed", [True, False])
@pytest.mark.parametrize("line", ["epic: demo/S1", "made: 2026-13-45\nepic: demo#S1"])
def test_a_key_the_checkout_added_and_nobody_can_read_stops_intake(
    kind: str, landed: bool, line: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    fixture = placed(kind, tmp_path)
    _seed(fixture, CHART)
    wt = placement_worktree(fixture)
    if landed:
        _push_feature(fixture, tmp_path, {"spec.md": SPEC.replace("epic: demo#S1\n", "")})
        git(wt, "fetch", "-q", "origin")
        git(wt, "merge", "-q", "--ff-only", f"origin/{fixture.branch}")
    here = wt / fixture.prefix / OTHER
    here.mkdir(parents=True, exist_ok=True)
    (here / "feature.yaml").write_text(FEATURE_YAML)
    (here / "spec.md").write_text(SPEC.replace("epic: demo#S1", line))
    refusal, _ = run_intake(fixture.root, 11, "feat/new")
    assert "cannot tell whether demo#S1 is started: spec 2026-12-x" in refusal


def test_two_features_on_one_child_do_not_lock_each_other_out(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    """Review d-r11."""
    fixture = placed(paths.QUIET, tmp_path)
    _seed(fixture, CHART)
    twin = {"../y/feature.yaml": FEATURE_YAML.replace("feat/x", "feat/y"), "../y/spec.md": SPEC}
    _push_feature(fixture, tmp_path, {"spec.md": SPEC, **twin})
    for branch in ("feat/x", "feat/y"):
        refusal, notice = run_intake(fixture.root, 11, branch)
        assert not refusal and "2026-12-x, 2026-12-y" in notice
    refusal, _ = run_intake(fixture.root, 11, "feat/new")
    assert "2026-12-x on branch feat/x, 2026-12-y on branch feat/y" in refusal


def _started_notice(root: Path) -> str:
    """What the lookup of S1 says once S1 has an issue on the chart that landed."""
    chart = root / f"{ARTIFACT_ROOT}/epics/demo.md"
    clone = root.parent / "charter"
    git(root.parent, "clone", "-q", str(root.parent / "landed.git"), str(clone))
    git(clone, "config", "user.name", "o")
    git(clone, "config", "user.email", "o@example.invalid")
    (clone / chart.relative_to(root)).write_text(CHART)
    git(clone, "commit", "-qam", "S1 has an issue")
    git(clone, "push", "-q", "origin", "HEAD:main")
    return _child(root, "11").stdout


@pytest.mark.parametrize("committed", [True, False])
def test_an_archive_that_has_not_landed_proves_nothing(
    tmp_path: Path, forge: FakeGhClient, committed: bool
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART.replace("| #11 |", "| |"))
    live = write_spec(root, "2026-10-01-first", "demo#S1")
    _commit(root)
    _land(tmp_path, root)
    write_spec(root, "2026-10-01-first", "demo#S1", archived=True)
    live.unlink()
    if committed:
        _commit(root)
    assert "S1 (first) is not delivered" in run_intake(root, 12)[0]
    assert "resume 2026-10-01-first-design.md" in _started_notice(root)


def test_a_live_spec_with_a_malformed_key_stops_intake(tmp_path: Path, forge: FakeGhClient) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    spec = write_spec(root, "2026-12-25-x", "demo/S1")
    _commit(root)
    _land(tmp_path, root)
    result = _child(root, "11")
    assert result.exit_code == 2 and spec.name in result.output, result.output


# --- a binding prerequisite in another chart (spec 2026-12-batch-epic-relationships R4) -----

FREE = CHART.replace(f"| {REPO}#12 | S1 |", f"| {REPO}#12 | |")
BOUND = charted(FREE, "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n")
OBSERVE = EPIC.replace("| S2 | second | |", "| S2 | second | #22 |")


def test_run_start_holds_a_child_on_what_landed_not_an_unlanded_edit(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    forge.add_issue(REPO, 22)
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    write_epic(root, "observe", OBSERVE)
    _commit(root)
    _land(tmp_path, root)
    write_epic(root, text=FREE)  # drops the row, and has not landed
    held = _start(tmp_path, root, 12)
    assert held.exit_code == 2, held.output
    assert "L1: S2 needs observe#S2 (Reads its contract.): it is not delivered" in held.output
    assert _start(tmp_path, root, 11).exit_code == 0


def test_run_start_holds_a_child_whose_target_is_unknown(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    refusal, _ = run_intake(root, 12)
    assert "there is no chart observe" in refusal


def test_a_delivered_target_in_an_archived_chart_frees_the_child(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    forge.add_issue(REPO, 22, state="CLOSED")
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    write_epic(root, "observe", OBSERVE, archived=True)
    _commit(root)
    _land(tmp_path, root)
    refusal, notice = run_intake(root, 12)
    assert not refusal and "epic: demo#S2" in notice


def test_an_unreadable_closed_chart_holds_only_the_child_that_names_it(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    write_epic(root, "observe", "no front matter\n", archived=True)
    _commit(root)
    _land(tmp_path, root)
    assert run_intake(root, 11)[0] == ""
    refusal, _ = run_intake(root, 12)
    assert "chart observe cannot be read" in refusal


@pytest.mark.parametrize("kind", KINDS)
def test_a_target_in_a_closed_chart_counts_as_any_other(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    fixture = placed(kind, tmp_path)
    forge.add_issue(REPO, 22, state="CLOSED")
    top = paths.epic_write_root(fixture.root)
    commit_placement(
        fixture,
        {top / EPIC_REL: BOUND, top / "observe/epic.md": OBSERVE,
         top / "observe/closed.yaml": "- epic: observe\n  closed: '2026-12-01'\n"},
    )  # fmt: skip
    refusal, notice = run_intake(fixture.root, 12)
    assert not refusal and "epic: demo#S2" in notice
    forge.issues[REPO, 22].state = "OPEN"
    refusal, _ = run_intake(fixture.root, 12)
    assert "L1: S2 needs observe#S2" in refusal


def test_child_names_the_links_command_only_when_there_are_links(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=CHART)
    write_epic(root, "observe", OBSERVE)
    plain = _child(root, "12").stdout.splitlines()
    assert plain == ["epic: demo#S2", "before starting: fr epic check demo --ready S2"]
    named = charted(OBSERVE, "| L1 | related | | epic:demo#S2 | Shares a queue. | |\n")
    write_epic(root, "observe", named)
    assert _child(root, "12").stdout.splitlines()[2:] == ["relationships: fr epic links demo"]
    write_epic(root, "observe", OBSERVE)
    write_epic(root, text=BOUND)
    assert _child(root, "12").stdout.splitlines()[2:] == ["relationships: fr epic links demo"]


def test_an_unreadable_archived_chart_holds_only_the_child_that_names_it_with_no_remote(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    archived = write_epic(root, "observe", OBSERVE, archived=True)
    archived.chmod(0)
    try:
        assert run_intake(root, 11)[0] == ""
        refusal, _ = run_intake(root, 12)
        assert "L1: S2 needs observe#S2" in refusal and "chart observe cannot be read" in refusal
        assert _child(root, "11").exit_code == 0
    finally:
        archived.chmod(0o644)


def test_a_target_with_no_issue_is_freed_only_by_an_archive_that_landed(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    """The target child is judged by the specs that landed: an archive only in the checkout,
    committed or not, proves nothing."""
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    write_epic(root, "observe", EPIC)
    _commit(root)
    _land(tmp_path, root)
    write_spec(root, "2026-10-01-observe-two", "observe#S2", archived=True)
    assert "L1: S2 needs observe#S2" in run_intake(root, 12)[0], "an archive not committed"
    _commit(root)
    assert "L1: S2 needs observe#S2" in run_intake(root, 12)[0], "an archive not pushed"
    git(root, "push", "-q", "origin", "HEAD:main")
    refusal, notice = run_intake(root, 12)
    assert not refusal and "epic: demo#S2" in notice


BROKEN_SPEC = "---\nfr_schema: 2\nmade: 2026-13-45\nepic: observe#S2\n---\n# Broken\n"


def test_an_unreadable_archived_spec_leaves_a_target_with_no_issue_unknown(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    root = _repo(tmp_path)
    write_epic(root, text=BOUND)
    write_epic(root, "observe", EPIC)
    path = root / f"{ARTIFACT_ROOT}/implemented/specs/2026-10-01-broken-design.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BROKEN_SPEC)
    _commit(root)
    _land(tmp_path, root)
    refusal, _ = run_intake(root, 12)
    assert "L1: S2 needs observe#S2 (Reads its contract.): no readable spec delivers it" in refusal
    assert "2026-10-01-broken" in refusal.split("no readable spec delivers it", 1)[1]


@pytest.mark.parametrize("kind", KINDS)
def test_links_under_a_placement_marks_a_closed_chart_and_leaves_its_rows_out(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    import json

    fixture = placed(kind, tmp_path)
    top = paths.epic_write_root(fixture.root)
    gone = charted(OBSERVE, "| L1 | related | | epic:demo | Its own row. | |\n")
    commit_placement(
        fixture,
        {top / EPIC_REL: BOUND, top / "observe/epic.md": gone,
         top / "observe/closed.yaml": "- epic: observe\n  closed: '2026-12-01'\n"},
    )  # fmt: skip

    def links(*args: str):  # type: ignore[no-untyped-def]
        env = {"FR_REPO_ROOT": str(fixture.root)}
        return CliRunner().invoke(app, ["epic", "links", *args], env=env)

    doc = json.loads(links("demo", "--json", "--offline").stdout)
    assert {c["slug"]: c["closed"] for c in doc["charts"]} == {"demo": False, "observe": True}
    every = json.loads(links("--json", "--offline").stdout)
    assert "observe#L1" not in {k["id"] for k in every["links"]}
    assert "demo#L1" in {k["id"] for k in every["links"]}
    assert {c["slug"]: c["closed"] for c in every["charts"]} == {"demo": False, "observe": True}
    refused = links("observe", "--offline")
    assert refused.exit_code == 2 and "epic observe is closed" in refused.output


@pytest.mark.parametrize("kind", KINDS)
def test_a_target_with_no_issue_is_freed_by_a_closed_out_spec_under_a_placement(
    kind: str, tmp_path: Path, forge: FakeGhClient
) -> None:
    fixture = placed(kind, tmp_path)
    top = paths.epic_write_root(fixture.root)
    commit_placement(fixture, {top / EPIC_REL: BOUND, top / "observe/epic.md": EPIC})
    assert "L1: S2 needs observe#S2" in run_intake(fixture.root, 12)[0]
    spec = SPEC.replace("demo#S1", "observe#S2")
    _push_feature(fixture, tmp_path, {"spec.md": spec, "after-merge/merged.yaml": CLOSED})
    refusal, notice = run_intake(fixture.root, 12)
    assert not refusal and "epic: demo#S2" in notice
