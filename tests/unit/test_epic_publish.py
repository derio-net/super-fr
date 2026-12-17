"""Publication via the root CLI, disposable git repositories and an in-memory forge."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr import _hosts, tea
from fr.artifacts import paths
from fr.cli import app
from fr.commands import epic_cmd
from fr.epic.index import find_index
from fr.epic.model import parse_epic
from fr.epic.publication import creation_marker
from fr.ghclient import ListingCapped, UnsupportedBatchOps
from fr.issue_relations import QualifiedIssue
from fr.real_glabclient import RealGlabClient
from fr.real_teaclient import RealTeaClient
from typer.testing import CliRunner

from tests.unit.config_paths import profiles_file
from tests.unit.epic_helpers import EPIC, add_entries, decision, write_epic
from tests.unit.epic_root_repos import EPIC_REL, commit_placement, placed, push_from, second_clone
from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.settings_repo import git, land_on_main, make_repo
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]
REPO = "org/demo"
REL = f"{paths.ARTIFACT_ROOT}/epics/demo.md"
PARENT = QualifiedIssue(REPO, 1)
PUBLISH = ("publish", "demo", "--yes")
SIMPLE = EPIC.replace("| D1 | One. | d1 |\n| D2 | Two. | d2 |\n", "")


def invoke(*args: str, code: int = 0) -> str:
    result = CliRunner().invoke(app, ["epic", *args])
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, result.output
    return result.output


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    client = FakeGhClient()
    monkeypatch.setattr(epic_cmd, "_make_gh_client", lambda: client)
    monkeypatch.setattr(_hosts, "origin_slug", lambda root: REPO)
    monkeypatch.setattr(_hosts, "origin_hostname", lambda root: "github.com")
    return client


def enter(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_REPO_ROOT", str(repo))
    monkeypatch.chdir(repo)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    git(root, "switch", "-qc", "feat/x")
    write_epic(root)
    add_entries(root, "demo", decision("d1"), decision("d2"))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charted")
    enter(root, monkeypatch)
    return root


def test_preview_then_one_commit_per_id_no_collateral_and_repeat(
    repo: Path, forge: FakeGhClient
) -> None:
    base = git(repo, "rev-parse", "HEAD").strip()
    (repo / "unrelated").write_text("leave staged")
    git(repo, "add", "unrelated")
    preview = invoke("publish", "demo")
    for word in ("parent", "S1", "S2", "attach", "initialize", "commit", "--yes", "abandon"):
        assert word.lower() in preview.lower()
    assert not [name for name, _ in forge.calls if name == "create_issue"]
    assert (repo / REL).read_text() == EPIC
    done = invoke(*PUBLISH)
    assert all(f"{REPO}#{n}" in done for n in (1, 2, 3))
    assert git(repo, "diff", "--cached", "--name-only").strip() == "unrelated"
    assert git(repo, "log", "--format=", "--name-only", f"{base}..HEAD").split() == [REL] * 3
    epic = parse_epic((repo / REL).read_text())
    assert epic.issue == str(PARENT) and [s.issue for s in epic.sub_features] == ["#2", "#3"]
    assert all(forge.issues[REPO, n].parent == PARENT for n in (2, 3))
    assert invoke("render", "demo").strip() in forge.issues[REPO, 1].body
    assert forge.attempted_mutations == 6
    git(repo, "switch", "-qC", "main")
    invoke(*PUBLISH)
    invoke("check")
    assert forge.attempted_mutations == 6


@pytest.mark.parametrize("failed", range(6))
def test_retry_each_create_link_and_index_failure(
    repo: Path, forge: FakeGhClient, failed: int
) -> None:
    forge.fail_on_mutation = failed
    invoke(*PUBLISH, code=2)
    if failed == 5:
        assert "missing index" in invoke("check", "demo", code=1)
    invoke(*PUBLISH)
    invoke("check", "demo")
    assert len(forge.issues) == 3 and forge.attempted_mutations == 7


@pytest.mark.parametrize("native", [True, False])
def test_closed_after_interrupted_save_recovered_beyond_first_page_without_reopen(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, native: bool
) -> None:
    if not native:
        fallback(forge, monkeypatch)
    for n in range(10, 112):
        forge.add_issue(REPO, n)
    forge._next_issue_number[REPO] = 112
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert f"{REPO}#112" in invoke(*PUBLISH, code=2)
    assert git(repo, "status", "--porcelain") == ""
    hook.unlink()
    forge.issues[REPO, 112].state = "CLOSED"
    invoke(*PUBLISH)
    assert parse_epic((repo / REL).read_text()).issue == f"{REPO}#112"
    assert forge.issues[REPO, 112].state == "CLOSED"
    assert sum(op == "create_issue" for op, _ in forge.calls) == 3


def test_uncertain_create_stops_then_recovers_the_closed_child(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    create = forge.create_issue

    def interrupted(*args: Any, **kwargs: Any) -> str:
        url = create(*args, **kwargs)
        if url.endswith("/2"):
            raise FakeGhError("response lost")
        return url

    monkeypatch.setattr(forge, "create_issue", interrupted)
    assert "uncertain create of S1" in invoke(*PUBLISH, code=2)
    assert len(forge.issues) == 2
    partial = parse_epic((repo / REL).read_text())
    assert partial.issue == str(PARENT) and partial.sub_features[0].issue is None
    forge.issues[REPO, 2].state = "CLOSED"
    invoke(*PUBLISH)
    assert forge.issues[REPO, 2].state == "CLOSED"
    assert parse_epic((repo / REL).read_text()).sub_features[0].issue == "#2"
    assert sum(op == "create_issue" for op, _ in forge.calls) == 3


@pytest.mark.parametrize("bad", ["ambiguous", "untrusted", "pr", "capped", "read failure"])
def test_incomplete_or_ambiguous_recovery_never_creates(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    marker = creation_marker(REPO, "demo", "S2")
    forge.add_issue(REPO, 40, body=marker, state="CLOSED")
    if bad == "ambiguous":
        forge.add_issue(REPO, 41, body=marker)
    elif bad == "untrusted":
        forge.issue_authors[REPO, 40] = "stranger"
        forge.trust_perms = {"stranger": "read"}
    elif bad == "pr":
        monkeypatch.setattr(forge, "ref_kind", lambda repo, n: "pr")
    else:

        def fail(*args: Any, **kwargs: Any) -> None:
            if bad == "capped":
                raise ListingCapped([], 100)
            raise FakeGhError("page two failed")

        monkeypatch.setattr(forge, "scan_issue_bodies", fail)
    invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations and (repo / REL).read_text() == EPIC


@pytest.mark.parametrize(
    "why",
    [
        "default",
        "unknown",
        "detached",
        "dirty",
        "staged",
        "permission",
        "disabled",
        "foreign",
        "conflict",
        "invalid",
    ],
)
def test_publication_refusal_precedes_writes(repo: Path, forge: FakeGhClient, why: str) -> None:
    if why == "default":
        git(repo, "switch", "-qC", "main")
    elif why == "unknown":
        git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    elif why == "detached":
        git(repo, "switch", "--detach", "-q")
    elif why == "permission":
        forge.trust_perms = {"operator": "read"}
    elif why == "disabled":
        forge.has_issues = False
    elif why in ("dirty", "staged"):
        write_epic(repo, text=EPIC + "\nnotes\n")
        if why == "staged":
            git(repo, "add", REL)
            write_epic(repo)
    else:
        ref = "other/repo#11" if why == "foreign" else "#11"
        forge.add_issue(REPO, 11, parent=QualifiedIssue(REPO, 12))
        text = (
            EPIC.replace("d1", "missing")
            if why == "invalid"
            else EPIC.replace("first | |", f"first | {ref} |")
        )
        write_epic(repo, text=text)
        git(repo, "commit", "-qam", "change")
    before = (repo / REL).read_bytes()
    invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations and (repo / REL).read_bytes() == before


@pytest.mark.parametrize("off", ["forge.issues: off", "tracking: none"])
def test_settings_gate_precedes_forge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient, off: str
) -> None:
    root = make_repo(tmp_path)
    if off.startswith("tracking"):
        (root / ".devcontainer").mkdir(exist_ok=True)
        profiles_file(root).write_text("schema_version: 2\ntracking: {type: none}\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "no tracking")
        git(root, "push", "-q", "origin", "main")
    else:
        land_on_main(root, "forge:\n  issues: 'off'\n")
    git(root, "switch", "-qc", "feat/x")
    write_epic(root, text=SIMPLE)
    enter(root, monkeypatch)
    assert off in invoke(*PUBLISH, code=2)
    assert not forge.calls


def test_online_check_all_extra_missing_and_drift(repo: Path, forge: FakeGhClient) -> None:
    invoke(*PUBLISH)
    forge.add_issue("other/repo", 2, parent=PARENT)
    assert "other/repo#2" in invoke("check")
    forge.issues[REPO, 2].parent = None
    assert "org/demo#2" in invoke("check", "demo", code=1)
    assert "org/demo#2" in invoke("check", code=1)
    invoke("check", "--offline")
    invoke(*PUBLISH)
    body = forge.issues[REPO, 1].body.replace("The brief.", "Edited online")
    forge.issues[REPO, 1].body = body
    for command, code in ((PUBLISH, 2), (("check",), 1)):
        message = invoke(*command, code=code)
        assert "reconcile" in message and "+Edited online" in message
    assert forge.issues[REPO, 1].body == body


def test_authoritative_block_and_fresh_outside_text(repo: Path, forge: FakeGhClient) -> None:
    invoke(*PUBLISH)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    path = repo / REL
    path.write_text(path.read_text().replace("The brief.", "Updated"))
    parent = forge.issues[REPO, 1]
    parent.body = "before\r\n" + parent.body + "\r\nafter"
    invoke("check")
    invoke(*PUBLISH)
    assert parent.body.startswith("before\r\n") and parent.body.endswith("\r\nafter")
    assert "Updated" in parent.body and "The brief." not in parent.body
    invoke("check")


def test_edited_index_and_unreadable_supported_links_block_all_writes(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke(*PUBLISH)
    forge.issues[REPO, 2].parent = None
    body = forge.issues[REPO, 1].body
    forge.issues[REPO, 1].body = body.removesuffix("<!-- /fr-epic -->")
    assert "malformed" in invoke(*PUBLISH, code=2)
    forge.issues[REPO, 1].body = body

    def fail(repo: str, number: int) -> None:
        raise FakeGhError("forbidden")

    monkeypatch.setattr(forge, "list_sub_issues", fail)
    assert "forbidden" in invoke("check", code=1)
    assert "forbidden" in invoke(*PUBLISH, code=2)
    assert forge.attempted_mutations == 6


def test_read_back_catches_an_unacknowledged_index_change(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    edit = forge.edit_issue_body

    def lost(repo: str, number: int, body: str) -> None:
        edit(repo, number, body)
        forge.issues[repo, number].body = "replaced by another writer"

    monkeypatch.setattr(forge, "edit_issue_body", lost)
    assert "verification failed" in invoke(*PUBLISH, code=2)
    assert forge.issues[REPO, 1].body == "replaced by another writer"


def test_index_removed_between_preview_and_edit_is_not_reinitialized(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke(*PUBLISH)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    path = repo / REL
    path.write_text(path.read_text().replace("The brief.", "Updated"))
    parent = forge.issues[REPO, 1]
    original = forge.view_issue_record

    def lose_block(repo: str, number: int) -> dict[str, Any]:
        raw = original(repo, number)
        if number == 1:
            parent.body = "author only"
        return raw

    monkeypatch.setattr(forge, "view_issue_record", lose_block)
    invoke(*PUBLISH, code=2)
    assert parent.body == "author only" and forge.attempted_mutations == 6


def fallback(forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch) -> None:
    unsupported = UnsupportedBatchOps()
    for name in (
        "list_sub_issues",
        "parent_issue",
        "attach_sub_issue",
        "repo_permission",
        "ref_kind",
    ):
        monkeypatch.setattr(forge, name, getattr(unsupported, name))


def test_plain_parent_line_once_and_conflict_before_creation(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fallback(forge, monkeypatch)
    write_epic(repo, text=EPIC.replace("first | |", "first | #42 |"))
    git(repo, "commit", "-qam", "existing")
    child = forge.add_issue(REPO, 42, body="Part of #9")
    assert "conflicting" in invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations
    child.body = "other prose"
    assert "unchecked" in invoke(*PUBLISH)
    invoke(*PUBLISH)
    assert "unchecked" in invoke("check")
    assert child.body.startswith("other prose")
    assert all(forge.issues[REPO, n].body.count("Part of org/demo#1") == 1 for n in (42, 2))
    assert not any(name == "attach_sub_issue" for name, _ in forge.calls)


def test_gitea_all_states_scan_reaches_closed_issue_on_second_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captures = Path(__file__).parents[1] / "fixtures/gitea"
    issues = json.loads((captures / "issues_all.json").read_text())
    pages = [issues[:1], issues[1:], json.loads((captures / "issues_page_empty.json").read_text())]

    def page(route: str) -> Any:
        assert "state=all" in route and "type=issues" in route
        return pages[int(route.split("page=")[-1]) - 1]

    monkeypatch.setattr(tea, "api_json", page)
    records = RealTeaClient().scan_issue_bodies("walker/fr-walk-scratch", limit=1000)
    assert [(i["number"], i["author"]["login"]) for i in records] == [(3, "walker"), (1, "walker")]
    assert records[1]["body"] == "edited body <!-- fr-walk -->"


def test_gitlab_recovery_propagates_all_state_read_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.glab import GlabError

    def denied(route: str) -> str:
        assert "state=all" in route and "projects/org%2Fdemo/issues" in route
        raise GlabError("access denied")

    client = RealGlabClient()
    monkeypatch.setattr(client, "_api", denied)
    with pytest.raises(GlabError, match="access denied"):
        client.scan_issue_bodies(REPO, limit=1000)


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
def test_quiet_commits_on_fr_or_stealth_refuses_without_leak(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(kind, tmp_path)
    root = fixture.root
    path = paths.epic_write_root(root) / EPIC_REL
    base = commit_placement(fixture, {path: SIMPLE})
    enter(root, monkeypatch)
    if kind == paths.STEALTH:
        for command in (PUBLISH, ("render", "demo")):
            message = invoke(*command, code=2)
            assert "stealth" in message and str(fixture.remote) not in message
        assert not forge.calls and fixture.tip() == base
        return
    product = git(root, "rev-parse", "HEAD")
    invoke(*PUBLISH)
    assert git(root, "rev-parse", "HEAD") == product
    assert git(fixture.remote, "rev-list", "--count", f"{base}..fr").strip() == "3"
    assert "issue: org/demo#1" in fixture.show(fixture.rel(EPIC_REL))
    block = find_index(forge.issues[REPO, 1].body, "demo")
    assert block and f"/blob/fr/{fixture.rel(EPIC_REL)}" in block.body
    invoke("check")
    invoke(*PUBLISH)


@pytest.mark.parametrize("unsafe", ["default", "dirty", "stale"])
def test_quiet_preflight_checks_product_branch_and_fetched_source(
    unsafe: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    if unsafe == "default":
        git(fixture.root, "switch", "-q", "main")
    elif unsafe == "dirty":
        path.write_text(SIMPLE + "unsaved\\n")
    else:
        push_from(second_clone(fixture, tmp_path), fixture, {EPIC_REL: SIMPLE + "other\\n"})
    enter(fixture.root, monkeypatch)
    before = fixture.tip()
    invoke(*PUBLISH, code=2)
    assert fixture.tip() == before and not forge.attempted_mutations


def test_quiet_changed_under_lock_never_replays_network_create(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    other = second_clone(fixture, tmp_path)
    enter(fixture.root, monkeypatch)
    create = forge.create_issue

    def race(*args: Any, **kwargs: Any) -> str:
        url = create(*args, **kwargs)
        push_from(other, fixture, {EPIC_REL: SIMPLE + "\nnew text\n"})
        return url

    monkeypatch.setattr(forge, "create_issue", race)
    assert "org/demo#1" in invoke(*PUBLISH, code=2)
    assert fixture.show(fixture.rel(EPIC_REL)).endswith("new text\n")
    assert forge.attempted_mutations == 1
