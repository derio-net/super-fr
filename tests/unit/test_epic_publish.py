"""Publication via the root CLI, disposable git repositories and an in-memory forge."""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from fr import _hosts, tea
from fr.artifacts import paths, trigger
from fr.cli import app
from fr.commands import epic_cmd
from fr.epic import index, publication, publish
from fr.epic.index import find_index
from fr.epic.links import Disclosed
from fr.epic.model import parse_epic
from fr.epic.publication import creation_marker
from fr.ghclient import ListingCapped, PublicationProject, UnsupportedBatchOps
from fr.issue_relations import QualifiedIssue
from fr.real_ghrestclient import RealGhRestClient
from fr.real_glabclient import RealGlabClient
from fr.real_teaclient import RealTeaClient
from typer.testing import CliRunner

from tests.unit.config_paths import fr_file, profiles_file
from tests.unit.epic_helpers import EPIC, add_entries, charted, decision, write_epic
from tests.unit.epic_root_repos import (
    EPIC_REL,
    Placed,
    commit_placement,
    fetch_placement,
    placed,
    push_from,
    second_clone,
    shared_work,
    unpublished_commit,
)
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


def test_archived_chart_checks_original_link_but_still_rejects_drift(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(epic_cmd, "origin_slug", lambda root: REPO)
    invoke(*PUBLISH)
    for n in (2, 3):
        forge.issues[REPO, n].state = "CLOSED"
    invoke("close", "demo", "--yes")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    invoke("check", "demo")
    assert "closed epic" in invoke(*PUBLISH, code=2)
    parent = forge.issues[REPO, 1]
    parent.body = parent.body.replace("The brief.", "Changed.")
    message = invoke("check", "demo", code=1)
    # No history was searched, and a closed epic cannot be rendered or published again.
    assert "closed" in message and "+Changed." in message
    assert "no saved version" not in message and "fr epic render" not in message


@pytest.mark.parametrize(
    "text",
    [
        EPIC.replace("The first.", "<!-- fr-technical-debt -->"),
        EPIC.replace("The first.", "<!-- fr-acceptance-digest -->"),
        EPIC.replace("S1", "S1٢"),
        EPIC.replace("Demo epic", "token=private-title"),
        EPIC.replace("The first.", "token=private-child"),
        EPIC.replace("The brief.", "token:\n  private-brief"),
    ],
)
def test_invalid_publication_content_never_reaches_the_forge(
    repo: Path, forge: FakeGhClient, text: str
) -> None:
    write_epic(repo, text=text)
    git(repo, "commit", "-qam", "charted")
    invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations and (repo / REL).read_text() == text


def _project_default(
    monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient, branch: str | None
) -> None:
    client = RealGhRestClient()

    def project(route: str) -> dict[str, Any]:
        assert route == f"repos/{REPO}"
        return {
            "html_url": f"https://github.com/{REPO}",
            "has_issues": True,
            "permissions": {"push": True},
            "default_branch": branch,
        }

    monkeypatch.setattr(client, "_api", project)
    monkeypatch.setattr(forge, "publication_project", client.publication_project)


@pytest.mark.parametrize("branch", ["feat/x", None])
def test_missing_ids_require_agreement_with_live_default(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, branch: str | None
) -> None:
    _project_default(monkeypatch, forge, branch)
    before = git(repo, "rev-parse", "HEAD")
    for args in (("publish", "demo"), PUBLISH):
        assert "default branch" in invoke(*args, code=2)
    assert not forge.attempted_mutations and (repo / REL).read_text() == EPIC
    assert git(repo, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("during", ["scan_issue_bodies", "create_issue"])
def test_default_rename_during_publication_stops_before_next_write(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, during: str
) -> None:
    original = getattr(forge, during)

    def rename(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        _project_default(monkeypatch, forge, "feat/x")
        return result

    monkeypatch.setattr(forge, during, rename)
    before = git(repo, "rev-parse", "HEAD")
    out = invoke(*PUBLISH, code=2)
    assert "default branch" in out
    assert (repo / REL).read_text() == EPIC and git(repo, "rev-parse", "HEAD") == before
    if during == "create_issue":
        assert "org/demo#1" in out and forge.attempted_mutations == 1
    else:
        assert not forge.attempted_mutations


def test_complete_ids_can_refresh_after_default_rename(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke(*PUBLISH)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _project_default(monkeypatch, forge, "feat/x")
    path = repo / REL
    revised = path.read_text().replace("The brief.", "Revised brief.")
    path.write_text(revised)
    before = git(repo, "rev-parse", "HEAD")
    invoke(*PUBLISH)
    assert "Revised brief." in forge.issues[REPO, 1].body
    assert git(repo, "rev-parse", "HEAD") == before and path.read_text() == revised


@pytest.mark.parametrize("destination", ["other.example/org/demo", "github.com/other/demo"])
def test_github_destination_is_checked_before_creating_the_first_issue(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    monkeypatch.setattr(
        forge,
        "publication_project",
        lambda _: PublicationProject("https://" + destination, True, True, "main"),
    )
    assert "project URL" in invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations and (repo / REL).read_text() == EPIC


@pytest.mark.parametrize("inspectable", [True, False])
def test_commit_timeout_never_restores_a_committed_parent(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, inspectable: bool
) -> None:
    original = publish._git
    advanced = False

    def late(root: Path, *args: str) -> str:
        nonlocal advanced
        if advanced and not inspectable:
            raise publish.EpicError("HEAD unreadable")
        result = original(root, *args)
        if args[0] == "commit":
            advanced = True
            raise publish.EpicError("commit timed out")
        return result

    with monkeypatch.context() as patch:
        patch.setattr(publish, "_git", late)
        message = invoke(*PUBLISH, code=2)
    assert ("committed org/demo#1" if inspectable else "cannot confirm commit") in message
    assert (repo / REL).read_text() == git(repo, "show", f"HEAD:{REL}")
    assert len(forge.issues) == 1
    invoke(*PUBLISH)
    assert len(forge.issues) == 3 and parse_epic((repo / REL).read_text()).issue == str(PARENT)


@pytest.mark.parametrize("status", [403, 429])
def test_rate_limit_is_not_a_permission_failure(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    from fr.glab import GlabError

    def limited(*args: Any, **kwargs: Any) -> None:
        if status == 403:
            raise FakeGhError("API rate limit exceeded (HTTP 403)")
        raise GlabError("HTTP 429 private request")

    monkeypatch.setattr(forge, "create_issue", limited)
    out = invoke(*PUBLISH, code=2)
    assert "rate limit" in out and "access denied" not in out and "private" not in out
    assert creation_marker(REPO, "demo", "parent") in out


def test_failed_atomic_id_save_leaves_original_chart_for_recovery(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    replace = os.replace

    def full(src: Path, dst: Path) -> None:
        if dst == repo / REL:
            raise OSError("disk full")
        replace(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", full)
        assert "disk full" in invoke(*PUBLISH, code=2)
    assert (repo / REL).read_bytes() == EPIC.encode() and len(forge.issues) == 1
    invoke(*PUBLISH)
    assert len(forge.issues) == 3 and parse_epic((repo / REL).read_text()).issue == str(PARENT)


@pytest.mark.parametrize("op", ["create_issue", "edit_issue_body"])
def test_failed_publication_never_echoes_write_arguments(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, op: str
) -> None:
    def timeout(*args: Any, **kwargs: Any) -> None:
        raise FakeGhError("`gh api -f body=private-text` timed out after 60s")

    monkeypatch.setattr(forge, op, timeout)
    out = invoke(*PUBLISH, code=2)
    assert "private-text" not in out and "timeout" in out
    if op == "create_issue":
        assert creation_marker(REPO, "demo", "parent") in out
    else:
        assert str(PARENT) in out and "preview" in out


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
    monkeypatch.setattr(_hosts, "detect_backend", lambda root: "gitlab")
    monkeypatch.setattr(
        forge,
        "publication_project",
        lambda repo: PublicationProject(f"https://github.com/{repo}", True, True, "main"),
        raising=False,
    )
    unsupported = UnsupportedBatchOps()
    for name in (
        "list_sub_issues",
        "parent_issue",
        "attach_sub_issue",
        "repo_permission",
        "ref_kind",
    ):
        monkeypatch.setattr(forge, name, getattr(unsupported, name))


def test_wrong_fallback_host_cannot_receive_an_epic(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fallback(forge, monkeypatch)
    monkeypatch.setattr(_hosts, "origin_hostname", lambda root: "gitlab.example.com")
    assert "project URL" in invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations


@pytest.mark.parametrize("bad", ["wrong", "ambiguous", "unreadable", "none"])
def test_saved_fallback_ids_use_only_the_single_issue_route(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    fallback(forge, monkeypatch)
    invoke(*PUBLISH)
    original = forge.view_issue_record
    before = forge.attempted_mutations

    def get(slug: str, n: int) -> Any:
        if bad == "wrong":
            return original(slug, 2)
        if bad == "ambiguous":
            return [original(slug, n)] * 2
        if bad == "unreadable":
            raise FakeGhError("forbidden")
        return original(slug, n)

    monkeypatch.setattr(forge, "view_issue_record", UnsupportedBatchOps().view_issue_record)
    monkeypatch.setattr(forge, "admission_issue", get, raising=False)
    monkeypatch.setattr(forge, "scan_issue_bodies", lambda *a, **k: pytest.fail("recovery scan"))
    invoke("check", "demo", code=0 if bad == "none" else 1)
    invoke(*PUBLISH, code=0 if bad == "none" else 2)
    assert forge.attempted_mutations == before


@pytest.mark.parametrize("author", ["trusted", "branch-only", "malformed"])
def test_plain_forge_admission_uses_only_default_trust(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, author: str
) -> None:
    from fr.epic.guards import run_issue_refusal

    from tests.unit.fakes import valid_epic_index

    class Plain(UnsupportedBatchOps):
        def authenticated_login(self) -> str:
            return "operator"

        def admission_issue(self, repo: str, number: int) -> dict[str, Any]:
            return forge.view_issue_record(repo, number)

    forge.add_issue(REPO, 123, body=valid_epic_index())
    forge.issue_authors[REPO, 123] = author
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: Plain())
    cfg = fr_file(repo, "triage.yaml")
    cfg.write_text("pr_authors: [trusted]" if author != "malformed" else "pr_authors: private")
    git(repo, "add", str(cfg))
    git(repo, "commit", "-qm", "default trust")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    cfg.write_text("pr_authors: [branch-only]")
    reason = run_issue_refusal(repo, 123)
    if author == "malformed":
        assert "triage.yaml" in reason and "private" not in reason
    elif author == "trusted":
        assert "trusted epic index" in reason
    else:
        assert not reason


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


def test_complete_quiet_chart_cannot_overwrite_a_newer_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    enter(fixture.root, monkeypatch)
    invoke(*PUBLISH)
    count = forge.attempted_mutations
    new = path.read_text().replace("The brief.", "Newer brief.")
    push_from(second_clone(fixture, tmp_path), fixture, {EPIC_REL: new})
    parent = forge.issues[REPO, 1]
    parent.body = parent.body.replace("The brief.", "Newer brief.")
    assert "stale" in invoke(*PUBLISH, code=2)
    invoke("check", "demo")
    # That fetched the newer chart, and it is the one read from then on.
    assert "nothing to change" in invoke(*PUBLISH)
    assert "Newer brief." in parent.body and forge.attempted_mutations == count


@pytest.fixture
def quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> tuple[Placed, Path]:
    """A quiet chart published once, at its first saved version."""
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    enter(fixture.root, monkeypatch)
    invoke(*PUBLISH)
    return fixture, path


def _save(quiet: tuple[Placed, Path], old: str, new: str) -> str:
    fixture, path = quiet
    return commit_placement(fixture, {path: path.read_text().replace(old, new)}, "edit")


def test_saved_quiet_edits_refresh_the_published_index(
    quiet: tuple[Placed, Path], forge: FakeGhClient
) -> None:
    parent = forge.issues[REPO, 1]
    parent.body = "before\r\n" + parent.body.replace("\n", "\r\n") + "\r\nafter"
    published, count = parent.body, forge.attempted_mutations
    revision = git(quiet[0].remote, "rev-parse", "fr").strip()[:12]
    _save(quiet, "The brief.", "Second brief.")
    _save(quiet, "Second brief.", "Third brief.")
    stale = invoke("check", "demo", code=1)
    assert "index-behind" in stale and revision in stale and "reconcile" not in stale
    preview = invoke("publish", "demo")
    assert "update parent index" in preview and revision in preview and "--yes" in preview
    assert parent.body == published and forge.attempted_mutations == count
    invoke(*PUBLISH)
    assert parent.body.startswith("before\r\n") and parent.body.endswith("\r\nafter")
    assert "Third brief." in parent.body and "The brief." not in parent.body
    assert forge.attempted_mutations == count + 1
    invoke("check", "demo")
    assert "nothing to change" in invoke(*PUBLISH)


def test_outside_edit_still_refuses_after_a_saved_edit(
    quiet: tuple[Placed, Path], forge: FakeGhClient
) -> None:
    parent = forge.issues[REPO, 1]
    parent.body = parent.body.replace("The brief.", "The brief!")
    edited, count = parent.body, forge.attempted_mutations
    _save(quiet, "The brief.", "Second brief.")
    for command, code in ((PUBLISH, 2), (("check", "demo"), 1)):
        message = invoke(*command, code=code)
        assert "reconcile" in message and "+The brief!" in message
    assert parent.body == edited and forge.attempted_mutations == count


def test_edit_between_preview_and_refresh_is_kept(
    quiet: tuple[Placed, Path], forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _save(quiet, "The brief.", "Second brief.")
    parent = forge.issues[REPO, 1]
    count = forge.attempted_mutations
    original = forge.view_issue_record

    def race(repo: str, number: int) -> dict[str, Any]:
        raw = original(repo, number)
        parent.body = parent.body.replace("The brief.", "Edited meanwhile.")
        return raw

    monkeypatch.setattr(forge, "view_issue_record", race)
    assert "since preview" in invoke(*PUBLISH, code=2)
    assert "Edited meanwhile." in parent.body and forge.attempted_mutations == count


def test_unmerged_repo_chart_refreshes_only_from_its_own_committed_history(
    repo: Path, forge: FakeGhClient
) -> None:
    invoke(*PUBLISH)
    parent, path = forge.issues[REPO, 1], repo / REL
    first = git(repo, "rev-parse", "HEAD").strip()
    path.write_text(path.read_text().replace("The brief.", "Second brief."))
    count = forge.attempted_mutations
    assert f"commit {REL} first" in invoke(*PUBLISH, code=2)
    assert "The brief." in parent.body and forge.attempted_mutations == count
    git(repo, "commit", "-qam", "edit the chart")
    invoke(*PUBLISH)
    assert "Second brief." in parent.body
    invoke("check", "demo")
    # Another branch holds the older chart: the published version is not in its past.
    git(repo, "switch", "-qc", "feat/older", first)
    assert "reconcile" in invoke(*PUBLISH, code=2)
    assert "Second brief." in parent.body


@pytest.mark.parametrize("why", ["shallow", "unreadable"])
def test_history_that_cannot_be_read_whole_refuses_with_the_reason(
    why: str, repo: Path, forge: FakeGhClient
) -> None:
    invoke(*PUBLISH)
    blob = git(repo, "rev-parse", f"HEAD:{REL}").strip()
    path = repo / REL
    path.write_text(path.read_text().replace("The brief.", "Second brief."))
    git(repo, "commit", "-qam", "edit the chart")
    if why == "shallow":
        # The published version is still in reach: a cut history is refused, never searched.
        cut = git(repo, "rev-parse", "HEAD~2").strip()
        (repo / ".git" / "shallow").write_text(cut + "\n")
    else:
        (repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
    count = forge.attempted_mutations
    assert why in invoke(*PUBLISH, code=2)
    assert why in invoke("check", "demo", code=1)
    assert "The brief." in forge.issues[REPO, 1].body and forge.attempted_mutations == count


@pytest.mark.parametrize("merges", ["combined", "off"])
def test_a_version_written_by_a_merge_is_found_under_any_git_config(
    merges: str, repo: Path, forge: FakeGhClient
) -> None:
    invoke(*PUBLISH)
    path = repo / REL
    first = path.read_text()
    git(repo, "switch", "-qc", "feat/side")
    path.write_text(first.replace("The brief.", "Side brief."))
    git(repo, "commit", "-qam", "side")
    git(repo, "switch", "-q", "feat/x")
    path.write_text(first.replace("The brief.", "Main brief."))
    git(repo, "commit", "-qam", "main")
    git(repo, "merge", "-q", "-s", "ours", "--no-commit", "feat/side")
    path.write_text(first.replace("The brief.", "Merged brief."))
    git(repo, "commit", "-qam", "merge")
    invoke(*PUBLISH)
    assert "Merged brief." in forge.issues[REPO, 1].body
    path.write_text(first.replace("The brief.", "Last brief."))
    git(repo, "commit", "-qam", "edit")
    git(repo, "config", "log.diffMerges", merges)
    git(repo, "config", "log.showRoot", "false")
    invoke(*PUBLISH)
    assert "Last brief." in forge.issues[REPO, 1].body


def test_renamed_default_branch_refuses_and_names_the_changed_link(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke(*PUBLISH)
    body = forge.issues[REPO, 1].body
    _project_default(monkeypatch, forge, "trunk")
    git(repo, "update-ref", "refs/remotes/origin/trunk", "refs/remotes/origin/main")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    message = invoke(*PUBLISH, code=2)
    assert "default branch renamed" in message and "+[Demo epic]" in message
    assert forge.issues[REPO, 1].body == body


def test_another_epics_chart_is_never_a_match(repo: Path, forge: FakeGhClient) -> None:
    """A copy of this chart saved under another slug is not this epic's history."""
    invoke(*PUBLISH)
    path = repo / REL
    text = path.read_text().replace("The brief.", "Other brief.")
    write_epic(repo, "other", text=text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "another epic")
    parent = forge.issues[REPO, 1]
    parent.body = parent.body.replace("The brief.", "Other brief.")
    assert "reconcile" in invoke(*PUBLISH, code=2)
    assert "Other brief." in parent.body


def test_index_of_another_renderer_refuses_and_names_the_recovery(
    quiet: tuple[Placed, Path], forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _save(quiet, "The brief.", "Second brief.")
    older = index.render_index
    for module in (publish, publication):
        monkeypatch.setattr(
            module, "render_index", lambda *a, **k: older(*a, **k).replace("**Decisions**", "**D**")
        )
    parent = forge.issues[REPO, 1]
    message = invoke(*PUBLISH, code=2)
    assert "another fr version" in message and "fr epic render demo" in message
    assert "fr epic render demo" in invoke("check", "demo", code=1)
    # The recovery: paste the render over the block, then check.
    block = find_index(parent.body, "demo")
    assert block
    parent.body = parent.body.replace(block.body, invoke("render", "demo").strip())
    invoke("check", "demo")


def test_unknown_prior_version_refuses(repo: Path, forge: FakeGhClient) -> None:
    invoke(*PUBLISH)
    path = repo / REL
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    path.write_text(path.read_text().replace("The brief.", "Never committed."))
    invoke(*PUBLISH)  # the index holds the fetched default branch's version
    path.write_text(path.read_text().replace("Never committed.", "Second brief."))
    git(repo, "commit", "-qam", "edit the chart")
    assert "reconcile" in invoke(*PUBLISH, code=2)
    assert "Never committed." in forge.issues[REPO, 1].body


@pytest.mark.parametrize("unsafe", ["default", "renamed", "dirty", "stale"])
def test_quiet_preflight_checks_product_branch_and_fetched_source(
    unsafe: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    if unsafe == "default":
        git(fixture.root, "switch", "-q", "main")
    elif unsafe == "renamed":
        _project_default(monkeypatch, forge, git(fixture.root, "branch", "--show-current").strip())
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


@pytest.mark.parametrize("kind", [paths.REPO, paths.QUIET])
def test_conventional_branch_is_not_evidence_for_id_writes(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    if kind == paths.QUIET:
        fixture = placed(kind, tmp_path)
        root = fixture.root
        commit_placement(fixture, {paths.epic_write_root(root) / EPIC_REL: SIMPLE})
    else:
        root = make_repo(tmp_path)
        write_epic(root, text=SIMPLE)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "charted")
    git(root, "switch", "-qc", "release")
    git(root, "push", "-q", "origin", "release")
    git(tmp_path / "origin.git", "symbolic-ref", "HEAD", "refs/heads/release")
    git(root, "remote", "set-head", "origin", "-d")
    enter(root, monkeypatch)
    assert "cannot verify" in invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations


@pytest.mark.parametrize(
    "fields", ["empty: &blank null\nissue: *blank", "issue: null\nissue: null"]
)
def test_unsavable_parent_refused_before_any_create(
    repo: Path, forge: FakeGhClient, fields: str
) -> None:
    write_epic(repo, text=EPIC.replace("fr_schema", fields + "\nfr_schema"))
    git(repo, "commit", "-qam", "uneditable issue")
    assert "issue" in invoke(*PUBLISH, code=2)
    assert not forge.attempted_mutations


@pytest.mark.parametrize("ancestor", ["child", "repeated", "unreadable", "unrelated"])
def test_native_ancestry_checked_before_creation(
    repo: Path, forge: FakeGhClient, ancestor: str
) -> None:
    text = EPIC.replace("fr_schema", "issue: org/demo#40\nfr_schema").replace(
        "first | |", "first | #42 |"
    )
    write_epic(repo, text=text)
    git(repo, "commit", "-qam", "existing")
    other = QualifiedIssue("other/project", 41)
    forge.add_issue(REPO, 40, parent=other)
    forge.add_issue(REPO, 42)
    if ancestor != "unreadable":
        parent = {"child": QualifiedIssue(REPO, 42), "repeated": other, "unrelated": None}[ancestor]
        forge.add_issue(other.repo, other.number, parent=parent)
    if ancestor == "unrelated":
        invoke(*PUBLISH)
        assert forge.issues[REPO, 42].parent == QualifiedIssue(REPO, 40)
    else:
        assert ("404" if ancestor == "unreadable" else "cycle") in invoke(*PUBLISH, code=2)
        assert not forge.attempted_mutations


def test_declared_forge_not_ssh_alias_used_for_creation_and_link(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_hosts, "origin_hostname", lambda root: "ssh-alias")
    monkeypatch.setattr(_hosts, "declared_host", lambda root: "github.com")
    invoke(*PUBLISH)
    assert f"https://github.com/{REPO}/blob/main/{REL}" in forge.issues[REPO, 1].body


@pytest.mark.parametrize("backend", ["gitlab", "gitea"])
@pytest.mark.parametrize("problem", ["disabled", "unknown", "read-only", "invalid body", "ok"])
def test_real_fallback_project_preflight(
    repo: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient, backend: str, problem: str
) -> None:
    monkeypatch.setattr(_hosts, "detect_backend", lambda root: backend)
    client: RealTeaClient | RealGlabClient
    if backend == "gitea":
        client = RealTeaClient()
        project = json.loads((Path(__file__).parents[1] / "fixtures/gitea/repo.json").read_text())
        slug = "walker/fr-walk-scratch"
        monkeypatch.setattr(_hosts, "origin_hostname", lambda root: "gitea.example.com")
        if problem == "read-only":
            project["permissions"]["push"] = False
        if problem == "unknown":
            del project["has_issues"]
        if problem == "disabled":
            project["has_issues"] = False

        def tea_api(route: str) -> Any:
            if route == "/user":
                return {"login": "walker"}
            if route == f"/repos/{slug}":
                return project
            assert "type=issues" in route
            return (
                [{"number": 44, "body": False}]
                if problem == "invalid body" and route.endswith("page=1")
                else []
            )

        monkeypatch.setattr(tea, "api_json", tea_api)
        link = f"http://gitea.example.com:3000/{slug}/src/branch/main/{REL}"
    else:
        client = RealGlabClient()
        slug = REPO
        monkeypatch.setattr(_hosts, "origin_hostname", lambda root: "gitlab.example.com")

        def gitlab_api(route: str) -> str:
            if route == "user":
                return '{"username":"operator"}'
            if route == "projects/org%2Fdemo":
                return json.dumps(
                    {
                        "web_url": f"https://gitlab.example.com/{slug}",
                        "default_branch": "main",
                        "issues_enabled": problem != "disabled",
                        "permissions": {}
                        if problem == "unknown"
                        else {
                            "group_access": {"access_level": 20 if problem == "read-only" else 30}
                        },
                    }
                )
            assert "issues?" in route
            return '[{"iid":44,"description":[]}]' if problem == "invalid body" else "[]"

        monkeypatch.setattr(client, "_api", gitlab_api)
        link = f"https://gitlab.example.com/{slug}/-/blob/main/{REL}"
    monkeypatch.setattr(_hosts, "origin_slug", lambda root: slug)
    monkeypatch.setattr(epic_cmd, "_make_gh_client", lambda: client)

    def create(*args: Any, **kwargs: Any) -> str:
        pytest.fail("unexpected create during preflight")

    monkeypatch.setattr(client, "create_issue", create)
    if problem == "ok":
        assert "create parent" in invoke("publish", "demo")
        assert link in invoke("render", "demo")
        # A local commit refusal isolates the first create acknowledgement:
        # only a recognized web URL may reach the save and report its identity.
        hook = repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        url = (
            f"http://gitea.example.com:3000/{slug}/issues/45"
            if backend == "gitea"
            else f"https://gitlab.example.com/{slug}/-/issues/45"
        )
        monkeypatch.setattr(client, "create_issue", lambda *a, **kw: url)
        assert f"created parent {slug}#45" in invoke(*PUBLISH, code=2)
    else:
        message = invoke(*PUBLISH, code=2)
        assert any(word in message for word in ("write permission", "disabled", "listing", "body"))
    assert (repo / REL).read_text() == EPIC


@pytest.mark.parametrize("invalid", ["missing", "false", "null"])
def test_rest_fresh_read_never_drops_unread_author_text(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, invalid: str
) -> None:
    invoke(*PUBLISH)
    parent = forge.issues[REPO, 1]
    parent.body = "Author text" if invalid != "null" else ""
    client = RealGhRestClient()
    original = forge.view_issue_record
    calls = 0

    def record(slug: str, number: int) -> dict[str, Any]:
        nonlocal calls
        if number == 1:
            calls += 1
            if calls == 2:
                return client.view_issue_record(slug, number)
        return original(slug, number)

    def raw(route: str) -> dict[str, Any]:
        assert route == "repos/org/demo/issues/1"
        row = original(REPO, 1)
        if invalid == "missing":
            del row["body"]
        else:
            row["body"] = None if invalid == "null" else False
        row["html_url"] = row["url"]
        return row

    monkeypatch.setattr(client, "_api", raw)
    monkeypatch.setattr(forge, "view_issue_record", record)
    if invalid == "null":
        invoke(*PUBLISH)
        assert "fr-epic:demo" in parent.body
    else:
        assert "issue body" in invoke(*PUBLISH, code=2)
        assert parent.body == "Author text" and forge.attempted_mutations == 6


def test_detached_online_check_uses_quiet_snapshot_without_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    root = fixture.root
    text = SIMPLE.replace("fr_schema", "issue: org/demo#1\nfr_schema")
    push_from(second_clone(fixture, tmp_path), fixture, {EPIC_REL: text})
    git(root, "fetch", "-q", "origin", "fr")
    git(root, "switch", "--detach", "-q")
    enter(root, monkeypatch)
    before = git(root, "worktree", "list")
    forge.add_issue(REPO, 1, body=invoke("render", "demo").strip())
    invoke("check", "demo")
    assert git(root, "worktree", "list") == before
    assert any(op == "list_sub_issues" for op, _ in forge.calls)


@pytest.mark.parametrize("context", ["interactive", "ci", "refuse"])
@pytest.mark.parametrize(
    "args",
    [
        ("render", "demo"),
        ("links", "demo"),
        ("links", "--json"),
        ("publish", "demo"),
        ("publish", "--", "--yes"),
        ("--", "publish", "demo", "--", "--yes"),
    ],
)
def test_stale_epic_preview_refuses_without_migration(
    repo: Path,
    forge: FakeGhClient,
    monkeypatch: pytest.MonkeyPatch,
    context: str,
    args: tuple[str, ...],
) -> None:
    from tests.unit.test_migration_trigger import _plan

    path = _plan(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "stale")
    head = git(repo, "rev-parse", "HEAD")
    before = path.read_bytes()
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    monkeypatch.setattr(sys, "argv", ["fr", "epic", *args])
    monkeypatch.setattr(trigger, "classify", lambda env: context)
    assert "writes nothing" in invoke(*args, code=2)
    assert path.read_bytes() == before and not forge.calls
    assert git(repo, "rev-parse", "HEAD") == head and not git(repo, "status", "--porcelain")


@pytest.mark.parametrize(
    "args", [PUBLISH, ("publish", "--yes", "--", "demo"), ("check", "--offline")]
)
def test_real_publish_and_other_verbs_still_migrate_stale_artifacts(
    repo: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]
) -> None:
    from tests.unit.test_migration_trigger import _plan

    path = _plan(repo)
    write_epic(repo, text=EPIC.replace("fr_schema: 1", "fr_schema: 2"))  # only the plan is stale
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "stale")
    before = path.read_bytes()
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    monkeypatch.setattr(sys, "argv", ["fr", "epic", *args])
    monkeypatch.setattr(trigger, "classify", lambda env: "ci")
    invoke(*args)
    assert path.read_bytes() != before
    assert bool(forge.attempted_mutations) == (args[0] == "publish")


def test_publication_lands_beside_another_sessions_unpublished_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    """Spec 2026-12-batch-epic-write-isolation R1, R9: each number is its own commit, checked on
    the tip the one before it made, which the shared worktree never holds."""
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    work = shared_work(fixture)
    before, base = work.state(), fixture.tip()
    enter(fixture.root, monkeypatch)
    invoke("publish", "demo")
    assert not forge.attempted_mutations
    invoke(*PUBLISH)
    assert git(fixture.remote, "rev-list", "--count", f"{base}..fr").strip() == "3"
    assert "issue: org/demo#1" in fixture.show(fixture.rel(EPIC_REL))
    assert "nothing to change" in invoke(*PUBLISH)
    invoke("check", "demo")
    assert work.state() == before


@pytest.mark.parametrize("how", ["file", "commit"])
@pytest.mark.parametrize("yes", [False, True], ids=["preview", "--yes"])
def test_an_unpublished_change_of_the_epic_is_named(
    yes: bool,
    how: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    forge: FakeGhClient,
) -> None:
    """Review p1-r2 of batch-epic-write-isolation (its R5): never just "stale"."""
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    mine = SIMPLE.replace("The brief.", "Begun here.")
    if how == "commit":
        named = unpublished_commit(fixture, {path: mine})[:7]
    else:
        path.write_text(mine)
        named = f"epics/{EPIC_REL}"
    enter(fixture.root, monkeypatch)
    message = invoke(*(PUBLISH if yes else ("publish", "demo")), code=2)
    assert "epic demo has an unpublished change" in message and named in message
    assert not forge.attempted_mutations


def test_a_change_begun_during_publication_is_named_before_an_issue_is_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    """The chart moved on the remote as well: the change here is still the one to name."""
    fixture = placed(paths.QUIET, tmp_path)
    path = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {path: SIMPLE})
    other = second_clone(fixture, tmp_path)
    login = forge.authenticated_login

    def meanwhile() -> str:
        push_from(other, fixture, {EPIC_REL: SIMPLE.replace("The brief.", "Theirs.")})
        fetch_placement(fixture)
        path.write_text(SIMPLE.replace("The brief.", "Begun here."))
        return login()

    monkeypatch.setattr(forge, "authenticated_login", meanwhile)
    enter(fixture.root, monkeypatch)
    message = invoke(*PUBLISH, code=2)
    assert f"epics/{EPIC_REL} is uncommitted" in message, message
    assert not forge.attempted_mutations


# --- an index behind its related charts (spec 2026-12-batch-epic-relationships R11) --------

OTHER_REL = f"{paths.ARTIFACT_ROOT}/epics/other.md"
OTHER = SIMPLE.replace("fr_schema: 1", "fr_schema: 2")
LINKED = (
    "| L1 | needs | S2 | epic:other#S1 | Reads its contract. | D1 |\n"
    "| L2 | related | | epic:other | Same queue. | |\n"
)
OTHER_PARENT = ("fr_schema: 2\n", f"fr_schema: 2\nissue: {REPO}#9\n")


@pytest.fixture
def linked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`demo`, which needs a child of `other`, a chart with no parent issue yet."""
    root = make_repo(tmp_path)
    git(root, "switch", "-qc", "feat/x")
    write_epic(root, text=charted(EPIC, LINKED))
    add_entries(root, "demo", decision("d1"), decision("d2"))
    write_epic(root, "other", text=OTHER)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charted")
    enter(root, monkeypatch)
    return root


def _commit(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    path.write_text(path.read_text().replace(old, new, 1))
    git(repo, "commit", "-qam", f"edit {rel}")


@pytest.mark.parametrize("change", ["parent", "child"])
def test_a_changed_related_issue_leaves_the_index_behind_not_drifted(
    change: str, linked: Path, forge: FakeGhClient
) -> None:
    if change == "child":
        _commit(linked, OTHER_REL, *OTHER_PARENT)
    invoke(*PUBLISH)
    parent = forge.issues[REPO, 1]
    if change == "parent":
        assert "- 2 relationships to charts with no issue, 1 of them a prerequisite" in parent.body
        _commit(linked, OTHER_REL, *OTHER_PARENT)
        after = "S2 needs S1 of #9 (no issue yet) · prerequisite: Reads its contract."
    else:
        assert "S2 needs S1 of #9 (no issue yet)" in parent.body
        _commit(linked, OTHER_REL, "| first | |", "| first | #10 |")
        after = "S2 needs S1 of #9 (#10) · prerequisite: Reads its contract."
    published, count = parent.body, forge.attempted_mutations
    stale = invoke("check", "demo", code=1)
    assert "index-behind" in stale and "related chart" in stale
    assert "reconcile" not in stale and "saved chart" not in stale
    preview = invoke("publish", "demo")
    assert "update parent index (it holds" in preview and "related chart" in preview
    assert parent.body == published and forge.attempted_mutations == count
    invoke(*PUBLISH)
    assert after in parent.body and "- L2 · related #9: Same queue." in parent.body
    assert forge.attempted_mutations == count + 1
    invoke("check", "demo")
    assert "nothing to change" in invoke(*PUBLISH)


def test_an_older_chart_with_its_older_disclosure_is_still_proven(
    linked: Path, forge: FakeGhClient
) -> None:
    invoke(*PUBLISH)
    revision = git(linked, "rev-parse", "HEAD").strip()[:12]
    _commit(linked, REL, "The brief.", "Second brief.")
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    stale = invoke("check", "demo", code=1)
    assert "index-behind" in stale and revision in stale and "reconcile" not in stale
    invoke(*PUBLISH)
    parent = forge.issues[REPO, 1]
    assert "Second brief." in parent.body and "S2 needs S1 of #9" in parent.body
    invoke("check", "demo")


def _forge_block(parent: Any, raw: tuple[str, str], text: tuple[str, str]) -> None:
    """Edit the index in *parent* as a person would: the same change in the text and in the
    decoded machine line."""
    block = find_index(parent.body, "demo")
    assert block
    *human, data, close = block.body.split("\n")
    encoded = data.removeprefix("<!-- fr-epic-data: ").removesuffix(" -->")
    decoded = base64.b64decode(encoded).decode()
    assert raw[0] in decoded and text[0] in "\n".join(human)
    line = base64.b64encode(decoded.replace(*raw).encode()).decode()
    edited = "\n".join(["\n".join(human).replace(*text), f"<!-- fr-epic-data: {line} -->", close])
    parent.body = parent.body.replace(block.body, edited)


@pytest.mark.parametrize(
    "raw,text",
    [
        (('"epic":"#9"', '"epic":"#99"'), ("of #9 (", "of #99 (")),
        (('"issue":"#10"', '"issue":"#11"'), ("(#10)", "(#11)")),
        (('"child":"S1"', '"child":"S2"'), ("S1 of #9", "S2 of #9")),
    ],
    ids=["parent-number", "child-issue", "child-id"],
)
def test_a_target_number_edited_in_the_index_stays_drift(
    raw: tuple[str, str], text: tuple[str, str], linked: Path, forge: FakeGhClient
) -> None:
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    _commit(linked, OTHER_REL, "| first | |", "| first | #10 |")
    invoke(*PUBLISH)
    parent = forge.issues[REPO, 1]
    assert "S2 needs S1 of #9 (#10)" in parent.body
    _forge_block(parent, raw, text)
    body, count = parent.body, forge.attempted_mutations
    assert "reconcile" in invoke("check", "demo", code=1)
    assert "reconcile" in invoke(*PUBLISH, code=2)
    assert parent.body == body and forge.attempted_mutations == count


def test_a_related_number_that_changed_is_named_as_a_cause_of_drift(
    linked: Path, forge: FakeGhClient
) -> None:
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    _commit(linked, OTHER_REL, "| first | |", "| first | #10 |")
    invoke(*PUBLISH)
    _commit(linked, OTHER_REL, "| first | #10 |", "| first | #11 |")
    message = invoke("check", "demo", code=1)
    assert "reconcile" in message and "a chart it names changed" in message


def test_an_older_branch_accepts_the_index_the_default_branch_renders(
    linked: Path, forge: FakeGhClient
) -> None:
    invoke(*PUBLISH)
    git(linked, "switch", "-qc", "later")
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    invoke(*PUBLISH)
    assert "S2 needs S1 of #9" in forge.issues[REPO, 1].body
    git(linked, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(linked, "switch", "-q", "feat/x")
    invoke("check", "demo")


def test_a_closed_chart_behind_a_related_chart_is_a_note_not_a_problem(
    linked: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(epic_cmd, "origin_slug", lambda root: REPO)
    invoke(*PUBLISH)
    for n in (2, 3):
        forge.issues[REPO, n].state = "CLOSED"
    invoke("close", "demo", "--yes")
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    git(linked, "update-ref", "refs/remotes/origin/main", "HEAD")
    body = forge.issues[REPO, 1].body
    assert "related chart" in invoke("check", "demo")
    assert forge.issues[REPO, 1].body == body


def test_an_uncommitted_related_chart_is_never_disclosed(linked: Path, forge: FakeGhClient) -> None:
    invoke(*PUBLISH)
    parent = forge.issues[REPO, 1]
    body, count = parent.body, forge.attempted_mutations
    path = linked / OTHER_REL
    path.write_text(path.read_text().replace(*OTHER_PARENT))
    for command in (("publish", "demo"), PUBLISH):
        assert f"commit {OTHER_REL} first" in invoke(*command, code=2)
    assert parent.body == body and forge.attempted_mutations == count
    git(linked, "commit", "-qam", "other has its parent")
    invoke(*PUBLISH)
    assert "S2 needs S1 of #9" in parent.body


def test_one_check_builds_the_charts_once_per_ref(
    linked: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_epic(linked, "third", text=charted(EPIC, "| L1 | related | | epic:other | Same. | |\n"))
    add_entries(linked, "third", decision("d1"), decision("d2"))
    git(linked, "add", "-A")
    git(linked, "commit", "-qm", "third")
    invoke(*PUBLISH)
    invoke("publish", "third", "--yes")
    git(linked, "update-ref", "refs/remotes/origin/main", "HEAD")
    builds: list[str | None] = []
    checkout, landed = publish.checkout_charts, publish.landed

    def at_checkout(root: Path, *rest: Any) -> Any:
        builds.append(None)
        return checkout(root, *rest)

    def at_ref(root: Path, view: Any) -> Any:
        builds.append(view.ref)
        return landed(root, view)

    monkeypatch.setattr(publish, "checkout_charts", at_checkout)
    monkeypatch.setattr(publish, "landed", at_ref)
    invoke("check")
    assert builds == [None, "refs/remotes/origin/main"]


QUIET_ROWS = "| L1 | needs | S2 | epic:other#S1 | Reads its contract. | |\n"


@pytest.fixture
def quiet_linked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> tuple[Placed, Path]:
    """A quiet `demo`, published, which suggests a child of `other`, a chart with no parent;
    then another host publishes `other` on `fr`, and this one has not fetched it."""
    fixture = placed(paths.QUIET, tmp_path)
    home = paths.epic_write_root(fixture.root)
    commit_placement(
        fixture, {home / EPIC_REL: charted(SIMPLE, QUIET_ROWS), home / OTHER_EPIC: OTHER}
    )
    enter(fixture.root, monkeypatch)
    invoke(*PUBLISH)
    clone = second_clone(fixture, tmp_path)
    push_from(clone, fixture, {OTHER_EPIC: OTHER.replace(*OTHER_PARENT)})
    return fixture, home / EPIC_REL


OTHER_EPIC = "other/epic.md"
SHOWN = "- L1 · S2 needs S1 of #9 (no issue yet) · suggestion: Reads its contract."


def test_quiet_publish_reads_related_charts_at_the_fetched_fr(
    quiet_linked: tuple[Placed, Path], forge: FakeGhClient
) -> None:
    parent = forge.issues[REPO, 1]
    assert SHOWN not in parent.body
    assert "update parent index" in invoke("publish", "demo")
    invoke(*PUBLISH)
    assert SHOWN in parent.body
    assert "nothing to change" in invoke(*PUBLISH)


def test_quiet_check_of_an_index_another_host_refreshed_is_clean(
    quiet_linked: tuple[Placed, Path], forge: FakeGhClient
) -> None:
    parent = forge.issues[REPO, 1]
    block = find_index(parent.body, "demo")
    assert block
    link = re.search(r"\]\(([^)]*)\)", block.body)
    assert link
    told = {"L1": Disclosed("#9", "S1")}
    epic = parse_epic(quiet_linked[1].read_text())
    refreshed = index.render_index(epic, "demo", link[1], repo=REPO, disclosure=told)
    assert SHOWN in refreshed
    parent.body = parent.body.replace(block.body, refreshed)
    invoke("check", "demo")
    assert "nothing to change" in invoke(*PUBLISH)


def test_a_quiet_chart_with_relationships_publishes_to_nothing_left_to_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    home = paths.epic_write_root(fixture.root)
    rows = "| L1 | needs | S2 | epic:other#S1 | Reads its contract. | |\n"
    other = OTHER.replace(*OTHER_PARENT)
    commit_placement(
        fixture, {home / EPIC_REL: charted(SIMPLE, rows), home / "other/epic.md": other}
    )
    enter(fixture.root, monkeypatch)
    invoke(*PUBLISH)
    body = forge.issues[REPO, 1].body
    assert "- L1 · S2 needs S1 of #9 (no issue yet) · suggestion: Reads its contract." in body
    assert "nothing to change" in invoke(*PUBLISH)
    invoke("check", "demo")


ROWS = "| S1 | first | | | The first. |\n| S2 | second | | S1 | The second. |\n"
BARE = EPIC.replace(ROWS, "")
PARENT_ONLY = ("publish", "demo", "--parent-only")


@pytest.fixture
def bare(repo: Path) -> Path:
    write_epic(repo, text=BARE)
    git(repo, "commit", "-qam", "no sub-features yet")
    return repo


def _creates(forge: FakeGhClient) -> int:
    return sum(op == "create_issue" for op, _ in forge.calls)


def test_parent_only_previews_then_creates_one_parent_with_an_empty_index(
    bare: Path, forge: FakeGhClient
) -> None:
    preview = invoke(*PARENT_ONLY)
    assert "create parent issue" in preview and "initialize parent index" in preview
    assert not forge.attempted_mutations and (bare / REL).read_text() == BARE
    invoke(*PARENT_ONLY, "--yes")
    epic = parse_epic((bare / REL).read_text())
    assert epic.issue == str(PARENT) and not epic.sub_features
    assert len(forge.issues) == 1
    block = find_index(forge.issues[REPO, 1].body, "demo")
    assert block is not None and block.data.sub_features == ()
    invoke("check", "demo")
    mutations = forge.attempted_mutations
    assert "nothing to change" in invoke(*PARENT_ONLY, "--yes")
    assert forge.attempted_mutations == mutations


@pytest.mark.parametrize("yes", [False, True])
def test_parent_only_refuses_a_chart_with_a_child_before_any_forge_write(
    repo: Path, forge: FakeGhClient, yes: bool
) -> None:
    message = invoke(*PARENT_ONLY, *(("--yes",) if yes else ()), code=2)
    assert "--parent-only" in message and "S1, S2" in message
    assert not forge.attempted_mutations and (repo / REL).read_text() == EPIC


def test_a_child_added_after_the_preview_stops_the_parent_only_approval(
    bare: Path, forge: FakeGhClient
) -> None:
    assert "create parent issue" in invoke(*PARENT_ONLY)
    write_epic(bare, text=EPIC)
    git(bare, "commit", "-qam", "split")
    assert "--parent-only" in invoke(*PARENT_ONLY, "--yes", code=2)
    assert not forge.attempted_mutations and parse_epic((bare / REL).read_text()).issue is None


def test_parent_only_is_still_refused_under_stealth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: FakeGhClient
) -> None:
    fixture = placed(paths.STEALTH, tmp_path)
    base = commit_placement(fixture, {paths.epic_write_root(fixture.root) / EPIC_REL: BARE})
    enter(fixture.root, monkeypatch)
    assert "stealth" in invoke(*PARENT_ONLY, "--yes", code=2)
    assert not forge.calls and fixture.tip() == base


def test_an_interrupted_parent_only_creation_is_recovered_by_its_marker(
    bare: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    create = forge.create_issue

    def lost(*args: Any, **kwargs: Any) -> str:
        create(*args, **kwargs)
        raise FakeGhError("response lost")

    monkeypatch.setattr(forge, "create_issue", lost)
    assert "uncertain create of parent" in invoke(*PARENT_ONLY, "--yes", code=2)
    monkeypatch.setattr(forge, "create_issue", create)
    assert "recover parent" in invoke(*PARENT_ONLY)
    invoke(*PARENT_ONLY, "--yes")
    assert parse_epic((bare / REL).read_text()).issue == str(PARENT)
    assert len(forge.issues) == 1 and _creates(forge) == 1


def test_after_the_split_the_ordinary_publication_keeps_the_parent(
    bare: Path, forge: FakeGhClient
) -> None:
    invoke(*PARENT_ONLY, "--yes")
    published = (bare / REL).read_text()
    head = "|----|------|-------|-------|--------|\n"
    write_epic(bare, text=published.replace(head, head + ROWS, 1))
    git(bare, "commit", "-qam", "split")
    preview = invoke("publish", "demo")
    assert "create parent issue" not in preview and "create S1 issue" in preview
    invoke(*PUBLISH)
    epic = parse_epic((bare / REL).read_text())
    assert epic.issue == str(PARENT) and [s.issue for s in epic.sub_features] == ["#2", "#3"]
    assert all(forge.issues[REPO, n].parent == PARENT for n in (2, 3))
    assert _creates(forge) == 3
    invoke("check", "demo")


def test_an_unreadable_related_chart_is_named_not_reported_as_an_edited_index(
    linked: Path, forge: FakeGhClient
) -> None:
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    invoke(*PUBLISH)
    (linked / OTHER_REL).write_text("no front matter\n")
    git(linked, "commit", "-qam", "break other")
    count = forge.attempted_mutations
    message = invoke("check", "demo", code=1)
    assert "publication: cannot read epic other" in message and "reconcile" not in message
    message = invoke(*PUBLISH, code=2)
    assert "other, which cannot be read" in message and "reconcile" not in message
    assert forge.attempted_mutations == count


def test_an_unreadable_chart_that_only_an_older_version_names_is_named_too(
    linked: Path, forge: FakeGhClient
) -> None:
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    invoke(*PUBLISH)
    chart = (linked / REL).read_text()
    kept = [line for line in chart.splitlines(keepends=True) if "epic:other" not in line]
    (linked / REL).write_text("".join(kept))
    git(linked, "commit", "-qam", "drop the rows to other")
    assert "index-behind" in invoke("check", "demo", code=1)
    (linked / OTHER_REL).write_text("no front matter\n")
    git(linked, "commit", "-qam", "break other")
    message = invoke("check", "demo", code=1)
    assert "cannot read epic other" in message and "reconcile" not in message


def test_a_closed_chart_whose_index_holds_its_own_older_chart_is_a_problem(
    quiet: tuple[Placed, Path], forge: FakeGhClient
) -> None:
    """Under quiet a closed chart keeps its file, and so its history: an older saved version in
    the index is still not a note, since fr publishes no closed epic again."""
    fixture, path = quiet
    _save(quiet, "The brief.", "Second brief.")
    closed = path.parent / "closed.yaml"
    commit_placement(fixture, {closed: "- epic: demo\n  closed: '2026-12-01'\n"}, "close")
    message = invoke("check", "demo", code=1)
    assert "fr publishes no closed epic again" in message and "saved chart" not in message


def test_a_closed_chart_behind_a_related_chart_keeps_its_note_without_sub_issues(
    linked: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(epic_cmd, "origin_slug", lambda root: REPO)
    fallback(forge, monkeypatch)
    invoke(*PUBLISH)
    for n in (2, 3):
        forge.issues[REPO, n].state = "CLOSED"
    invoke("close", "demo", "--yes")
    _commit(linked, OTHER_REL, *OTHER_PARENT)
    git(linked, "update-ref", "refs/remotes/origin/main", "HEAD")
    shown = invoke("check", "demo")
    assert "related chart" in shown and "native links unchecked" in shown
