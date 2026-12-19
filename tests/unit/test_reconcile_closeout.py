"""One legacy collected close-out, with a synthetic forge and local-only state refs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.commands import triage_cmd, triage_state_cmd
from fr.commands.placement_cmd import _inventory
from fr.triage import gitseam, state_ref
from fr.triage.errors import TriageError
from fr.triage.model import Scope, load_judgements
from fr.triage.move_blockers import busy, judged
from fr.triage.scope_config import scope_id
from typer.testing import CliRunner

from tests.unit.settings_repo import make_repo
from tests.unit.test_triage_state_ref import _git, _Private

REPO = "derio-net/widgets"
SCOPE = Scope(kind="org", target="derio-net")
NAME = "closeout-2026-01-02-1"
ITEM = f"{REPO}/run/{NAME}"
ARCHIVE = f"chore/{NAME}"
AT = "2026-01-02T00:00:00Z"


def _doc() -> dict[str, Any]:
    return {
        "schema": 16,
        "tiers": [{"n": 1, "title": "now"}],
        "issues": {f"widgets#{n}": {"tier": 1} for n in (1, 2, 3)},
        "batches": [
            {
                "id": f"b{n}",
                "title": "fix",
                "ids": [f"widgets#{n}"],
                "events": [
                    {
                        "kind": "dispatch",
                        "at": "2026-01-01T00:00:00Z",
                        "runner": "hand",
                        "handle": "h",
                        "branch": f"fix/{n}",
                    },
                    {
                        "kind": "closeout",
                        "at": AT,
                        "runner": "hand",
                        "handle": "h",
                        "archive": ARCHIVE if n != 3 else "chore/archive-other",
                    },
                ],
            }
            for n in (1, 2, 3)
        ],
        "closeouts": [
            {"repo": REPO, "item": ITEM, "branch": ARCHIVE, "at": AT, "planned": ["b1", "b2"]}
        ],
    }


class Forge(_Private):
    def __init__(self) -> None:
        self.views: list[int] = []
        self.rows: dict[str, list[dict[str, Any]]] = {}
        for number, branch in enumerate(("fix/1", "fix/2", ARCHIVE), start=11):
            date = "2026-01-02" if branch == ARCHIVE else "2026-01-01"
            self.rows[branch] = [
                {
                    "number": number,
                    "author": {"login": "maintainer"},
                    "state": "MERGED",
                    "isCrossRepository": False,
                    "headRefName": branch,
                    "headRefOid": f"{number:040x}",
                    "createdAt": date + "T01:00:00Z",
                    "mergedAt": date + "T02:00:00Z",
                    "url": f"https://github.com/{REPO}/pull/{number}",
                }
            ]

    def viewer_login(self) -> str:
        return "maintainer"

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        return "schema: 1" if path.endswith("settings.yaml") else "{}"

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        assert repo == REPO
        return self.rows[branch]

    def repo_default_branch(self, repo: str) -> str:
        assert repo == REPO
        return "main"

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        assert repo == REPO
        self.views.append(number)
        return {
            "state": "MERGED",
            "head_repo": REPO,
            "merge_commit": "c" * 40,
            "base_ref": "main",
            "head_ref": {11: "fix/1", 12: "fix/2", 13: ARCHIVE}[number],
            "head_oid": f"{number:040x}",
        }


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Forge]:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FR_HOST_ID", "test-host")
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    target = tmp_path / ".cache/fr/triage/derio-net"
    target.mkdir(parents=True)
    _git(target, "init", "-q")
    path = target / "judgements.yaml"
    path.write_text(yaml.safe_dump(_doc(), sort_keys=False))
    client = Forge()
    monkeypatch.setattr(triage_state_cmd, "client_for_backend", lambda backend: client)
    monkeypatch.setattr(triage_cmd, "state_remote", lambda repo: str(tmp_path / "remote.git"))
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: None)
    return path, client


def _run(*flags: str, ok: bool = True, item: str = ITEM) -> str:
    result = CliRunner().invoke(
        triage_cmd.triage_app,
        ["reconcile-closeout", "--org", "derio-net", "--item", item, *flags],
        catch_exceptions=False,
    )
    assert result.exit_code == (0 if ok else 2), result.output
    if not ok:
        assert "No such command" not in result.output
    return result.output


def _lines(path: Path) -> list[str]:
    lines = busy(REPO)
    assert _inventory({"repo": REPO, "state": path.read_text()})["busy"] == lines
    return lines


@pytest.mark.parametrize("recorded", [True, False])
def test_exact_merged_archive_or_discovery_only_releases_its_members(
    world: tuple[Path, Forge], recorded: bool
) -> None:
    path, client = world
    doc = _doc()
    if recorded:
        doc["closeouts"][0].update(pr=13, head=f"{13:040x}", members=["b1", "b2"])
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    before = path.read_bytes()
    assert any("fr triage reconcile-closeout" in line and ITEM in line for line in _lines(path))
    assert "--yes" in _run()
    assert path.read_bytes() == before
    assert sorted(client.views) == [11, 12, 13]
    client.views.clear()
    assert "merged" in _run("--yes")
    assert sorted(client.views) == [11, 12, 13]
    state = load_judgements(path)
    assert state.closeouts[0].merged and state.closeouts[0].pr == 13
    assert _lines(path) == ["batch b3's close-out is under way"]
    saved = path.read_bytes()
    assert "already" in _run("--yes")
    assert path.read_bytes() == saved


def test_no_archive_is_closed_only_after_inactivity_and_absence_proof(
    world: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, client = world
    client.rows[ARCHIVE] = []
    before = path.read_bytes()
    assert "--inactive" in _run("--yes", ok=False)
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: "d" * 40)
    _run("--yes", "--inactive", ok=False)
    assert path.read_bytes() == before
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: None)
    assert "closed" in _run("--inactive", "--yes")
    state = load_judgements(path)
    marker = state.closeouts[0]
    assert marker.closed and not marker.merged and marker.pr is None
    assert all(getattr(e, "archived", None) is None for b in state.batches for e in b.events)
    assert _lines(path) == ["batch b3's close-out is under way"]


@pytest.mark.parametrize(
    "case",
    [
        "member-open",
        "archive-open",
        "closed",
        "fork",
        "repo",
        "wrong-head",
        "missing",
        "mixed",
        "partial",
        "ambiguous",
        "unreadable",
        "number",
        "sha",
        "old",
        "branch-only",
        "empty",
        "duplicate",
        "driver",
        "lease",
        "redispatch",
        "handback",
    ],
)
def test_no_proof_leaves_state_byte_identical(
    world: tuple[Path, Forge], case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, client = world
    doc = _doc()
    marker = doc["closeouts"][0]
    archive = client.rows[ARCHIVE][0]
    if case == "member-open":
        client.rows["fix/2"][0]["state"] = "OPEN"
    elif case == "archive-open":
        archive["state"] = "OPEN"
    elif case == "closed":
        archive["state"] = "CLOSED"
    elif case == "fork":
        archive["isCrossRepository"] = True
    elif case == "repo":
        marker["repo"] = "other/widgets"
    elif case == "wrong-head":
        archive["headRefName"] = "chore/other"
    elif case == "missing":
        marker["pr"] = 13
        client.rows[ARCHIVE] = []
    elif case == "mixed":
        marker["members"] = ["b1", "b3"]
    elif case == "partial":
        client.rows["fix/2"] = []
    elif case == "ambiguous":
        client.rows[ARCHIVE].append(dict(archive, number=14))
    elif case == "unreadable":

        def fail(*args: Any) -> None:
            raise TriageError("forge unreadable")

        monkeypatch.setattr(client, "pr_view", fail)
    elif case == "number":
        marker["pr"] = 14
    elif case == "sha":
        marker["head"] = "e" * 40
    elif case == "old":
        archive["createdAt"] = "2025-01-01T00:00:00Z"
    elif case == "branch-only":
        marker["head"] = "d" * 40
        client.rows[ARCHIVE] = []
    elif case == "empty":
        doc["batches"] = []
        marker["planned"] = []
    elif case == "duplicate":
        doc["closeouts"].append(dict(marker))
    elif case == "driver":
        (path.parent / "drive.lock").write_text(json.dumps({"pid": os.getpid()}))
    elif case == "lease":
        (path.parent / "lease.yaml").write_text(
            f"holder: busy\nstarted: {AT}\nexpires: 2099-01-01T00:00:00Z\n"
        )
    elif case == "redispatch":
        events = doc["batches"][0]["events"]
        events.append(dict(events[0], at="2026-01-03T00:00:00Z"))
    elif case == "handback":
        doc["batches"][0]["events"].append(
            dict(kind="closeout_handback", at=AT, item=ITEM, pr=14, head="h")
        )
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    before = path.read_bytes()
    _run("--yes", "--inactive", ok=False)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "case",
    [
        "missing-handback",
        "other-handback",
        "earlier-start",
        "before-start",
        "shared-branch",
        "shared-pr",
    ],
)
def test_conflicting_scope_evidence_refuses_even_outside_the_selected_members(
    world: tuple[Path, Forge], case: str
) -> None:
    path, client = world
    doc = _doc()
    other = doc["batches"][2]["events"]
    if case.endswith("handback"):
        other.append(dict(kind="closeout_handback", at=AT, item=ITEM, pr=14, head="h"))
        if case == "missing-handback":
            client.rows[ARCHIVE] = []
    elif case == "earlier-start":
        events = doc["batches"][0]["events"]
        events.insert(1, dict(events[-1], archive="chore/archive-own"))
    elif case == "before-start":
        doc["closeouts"][0]["at"] = "2026-01-02T00:00:00.500Z"
        for b in doc["batches"][:2]:
            b["events"][-1]["at"] = "2026-01-02T00:00:01Z"
        client.rows[ARCHIVE][0].update(createdAt=AT, mergedAt=AT)
    elif case == "shared-branch":
        other[0]["branch"] = "fix/1"
    else:
        other.append(dict(kind="approval", at=AT, pr=11, head="a" * 40))
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    before = path.read_bytes()
    _run("--yes", "--inactive", ok=False)
    assert path.read_bytes() == before


@pytest.mark.parametrize("case", ["bad-head", "closed-handback", "independent"])
def test_a_terminal_flag_cannot_hide_a_contradictory_batch_start(
    world: tuple[Path, Forge], case: str
) -> None:
    path, _ = world
    doc = _doc()
    marker = doc["closeouts"][0]
    if case == "closed-handback":
        marker["closed"] = True
        doc["batches"][2]["events"].append(
            dict(kind="closeout_handback", at=AT, item=ITEM, pr=14, head="h")
        )
    else:
        marker.update(merged=True, members=["b1", "b2"], pr=13, head="a" * 40)
        if case == "bad-head":
            marker["head"] = "bad"
        else:
            events = doc["batches"][0]["events"]
            events.insert(1, dict(events[-1], archive="chore/archive-own"))
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert "batch b1's close-out is under way" in _lines(path)


def test_same_archive_branch_in_another_repo_cannot_release_both(
    world: tuple[Path, Forge],
) -> None:
    path, client = world
    doc = _doc()
    doc["issues"]["other#3"] = {"tier": 1}
    doc["batches"][2]["ids"] = ["other#3"]
    doc["batches"][2]["events"][-1]["archive"] = ARCHIVE
    doc["closeouts"].append(
        dict(
            doc["closeouts"][0],
            repo="derio-net/other",
            item=ITEM.replace("widgets", "other"),
            planned=["b3"],
        )
    )
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    before = path.read_bytes()
    client.rows[ARCHIVE] = []
    _run("--inactive", "--yes", ok=False)
    assert path.read_bytes() == before


@pytest.mark.parametrize("number", [11, 13])
@pytest.mark.parametrize("source", ["event", "marker"])
def test_a_merge_cannot_belong_to_another_archive(
    world: tuple[Path, Forge], number: int, source: str
) -> None:
    path, _ = world
    doc = _doc()
    if source == "event":
        doc["batches"][2]["events"][-1]["archived"] = number
    else:
        doc["closeouts"].append(
            dict(doc["closeouts"][0], branch=ARCHIVE + "2", item=ITEM + "2", pr=number, closed=True)
        )
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    before = path.read_bytes()
    _run("--yes", ok=False)
    assert path.read_bytes() == before


@pytest.mark.parametrize("prior", ["cancel", "closed"])
def test_superseded_work_does_not_prevent_a_verified_retry(
    world: tuple[Path, Forge], prior: str
) -> None:
    path, client = world
    doc = _doc()
    events = doc["batches"][0]["events"]
    if prior == "cancel":
        events[:0] = [
            dict(events[0], at="2025-12-30T00:00:00Z", branch="fix/old"),
            dict(kind="cancel", at="2025-12-31T00:00:00Z"),
        ]
    else:
        old = "2026-01-01T22:00:00Z"
        events.insert(1, dict(events[-1], archive=ARCHIVE + "2", at=old))
        doc["closeouts"].insert(
            0,
            dict(
                doc["closeouts"][0],
                branch=ARCHIVE + "2",
                item=ITEM + "2",
                at=old,
                closed=True,
                pr=10,
                planned=["b1"],
            ),
        )
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    _run("--yes")
    assert sorted(client.views) == [11, 12, 13]
    assert _lines(path) == ["batch b3's close-out is under way"]


def test_start_only_requires_all_planned_merges_and_scope(world: tuple[Path, Forge]) -> None:
    path, client = world
    doc = _doc()
    for batch in doc["batches"][:2]:
        batch["events"].pop()
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    client.rows[ARCHIVE] = []
    _run("--inactive", "--yes", item=ITEM.replace("derio-net", "other"), ok=False)
    assert not client.views
    _run("--inactive", "--yes")
    assert sorted(client.views) == [11, 12]
    assert _lines(path) == ["batch b3's close-out is under way"]


@pytest.mark.parametrize("branch", ["fix/1", ARCHIVE])
def test_pr_authors_must_be_known_and_trusted(world: tuple[Path, Forge], branch: str) -> None:
    path, client = world
    before = path.read_bytes()
    client.rows[branch][0]["author"] = None
    _run("--yes", ok=False)
    client.rows[branch][0]["author"] = {"login": "outsider"}
    _run("--yes", ok=False)
    assert path.read_bytes() == before


def test_a_dead_driver_lock_is_reclaimed_only_on_apply(
    world: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, _ = world
    lock = path.parent / "drive.lock"
    lock.write_text(json.dumps({"pid": 42}))
    monkeypatch.setattr("fr.triage.drive_lock.pid_alive", lambda pid: False)
    _run()
    assert lock.is_file()
    _run("--yes")
    assert not lock.exists()
    assert load_judgements(path).closeouts[0].merged


def test_pre_s1_cache_needs_explicit_directory(world: tuple[Path, Forge]) -> None:
    path, _ = world
    (path.parent / ".git").rename(path.parents[1] / "saved.git")
    before = path.read_bytes()
    assert "--dir" in _run("--yes", ok=False)
    assert path.read_bytes() == before
    assert "merged" in _run("--dir", str(path.parent), "--yes")


def test_a_trailing_newline_cannot_hide_a_live_archive(world: tuple[Path, Forge]) -> None:
    path, client = world
    doc = _doc()
    doc["closeouts"][0].update(item=ITEM + "\n", branch=ARCHIVE + "\n")
    for batch in doc["batches"][:2]:
        batch["events"][-1]["archive"] += "\n"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    client.rows[ARCHIVE][0]["state"] = "OPEN"
    client.rows[ARCHIVE + "\n"] = []
    _run("--yes", "--inactive", item=ITEM + "\n", ok=False)
    assert not client.views


@pytest.mark.parametrize("race", ["judgements", "origins", "deleted", "base-write"])
def test_publish_is_exact_and_a_landed_result_is_never_rolled_back(
    tmp_path: Path, world: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch, race: str
) -> None:
    path, client = world
    target = path.parent
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(remote))
    (target / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    sid = scope_id(SCOPE)
    ref = state_ref.ref_name(sid)
    base = state_ref.push_state(
        target, str(remote), sid, expected_old=None, scope=SCOPE, state_repo=REPO, client=client
    )
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: base)
    before = path.read_bytes()
    if race in ("judgements", "origins"):
        commit = gitseam.commit_tree_from_paths

        def intervening(*args: Any, **kwargs: Any) -> str:
            if race == "judgements":
                path.write_bytes(before + b"# operator edit\n")
            else:
                (target / "origins.yaml").write_text("schema: 1\n")
            return commit(*args, **kwargs)

        monkeypatch.setattr(gitseam, "commit_tree_from_paths", intervening)
    elif race == "deleted":

        def deleted(*args: Any, **kwargs: Any) -> bool:
            assert kwargs["expected_old"] == base
            monkeypatch.setattr(gitseam, "remote_ref", lambda *args: None)
            return False

        monkeypatch.setattr(gitseam, "push_ref_cas", deleted)
    else:

        def fail(*args: Any, **kwargs: Any) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(state_ref, "_write_base", fail)
    message = _run("--yes", ok=False)
    if race == "base-write":
        assert "fr triage state fetch" in message
        assert _git(remote, "show", f"{ref}:judgements.yaml") == path.read_text()
        assert load_judgements(path).closeouts[0].merged
    else:
        assert _git(remote, "rev-parse", ref).strip() == base
        assert path.read_bytes() == (
            before + b"# operator edit\n" if race == "judgements" else before
        )


def test_lost_acknowledgement_after_real_push_keeps_the_landed_result(
    tmp_path: Path, world: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, client = world
    target = path.parent
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(remote))
    (target / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    sid = scope_id(SCOPE)
    ref = state_ref.ref_name(sid)
    state_ref.push_state(
        target, str(remote), sid, expected_old=None, scope=SCOPE, state_repo=REPO, client=client
    )
    git = gitseam.git

    def lost_ack(args: list[str], cwd: Path) -> str:
        out = git(args, cwd)
        if args[0] == "push":
            raise gitseam.GitError("lost reply")
        return out

    monkeypatch.setattr(gitseam, "git", lost_ack)
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: _git(remote, "rev-parse", ref).strip())
    _run("--yes")
    assert _git(remote, "show", f"{ref}:judgements.yaml") == path.read_text()
    assert state_ref.read_base(target) == _git(remote, "rev-parse", ref).strip()
    assert load_judgements(path).closeouts[0].merged


def test_durable_scope_must_match_then_publishes_one_reconciled_marker(
    tmp_path: Path, world: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, client = world
    target = path.parent
    product = make_repo(tmp_path)
    remote = tmp_path / "origin.git"
    monkeypatch.setattr(triage_cmd, "state_remote", lambda repo: str(remote))
    (target / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    sid = scope_id(SCOPE)
    base = state_ref.push_state(
        target, str(remote), sid, expected_old=None, scope=SCOPE, state_repo=REPO, client=client
    )
    before = path.read_bytes()
    _run("--yes", ok=False)  # remote_ref says absent
    assert path.read_bytes() == before
    monkeypatch.setattr(gitseam, "remote_ref", lambda *args: base)
    with monkeypatch.context() as patch:

        def refuse(*args: Any, **kwargs: Any) -> None:
            raise state_ref.StateRefConflict("another writer")

        patch.setattr(triage_state_cmd, "push_state", refuse)
        assert "another writer" in _run("--yes", ok=False)
        assert path.read_bytes() == before
    _run("--yes")
    data = _git(remote, "show", f"{state_ref.ref_name(sid)}:judgements.yaml")
    assert data == path.read_text()
    assert judged(load_judgements(path), REPO) == ["batch b3's close-out is under way"]
    # A different host sees the durable branch alone, never the first host's cache.
    monkeypatch.setenv("HOME", str(tmp_path / "reader"))
    assert busy(REPO, product=product, state_remote=lambda repo: str(remote)) == [
        "batch b3's close-out is under way"
    ]
