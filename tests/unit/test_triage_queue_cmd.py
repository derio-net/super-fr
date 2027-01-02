"""`fr triage queue add|remove --pr N` (spec 2026-11-24-wave-queue-gaps R11, §C, §F 7).

Every state directory is tmp_path; the forge is a fake behind the command's `make_client`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_queue_cmd
from fr.commands.triage_cmd import _scope
from fr.gh import GhError
from fr.triage.errors import TriageError
from fr.triage.model import (
    Facts,
    Issue,
    PullRequest,
    QueueAddEvent,
    QueueRemoveEvent,
    TriageConfig,
    load_judgements,
)
from fr.triage.scope_config import scope_id
from typer.testing import CliRunner

from tests.unit.triage_writer import confirm_writer

REPO = "derio-net/super-fr"
FACTS_SCOPE = "derio-net--super-fr"


@pytest.fixture(autouse=True)
def _no_local_clone(monkeypatch: pytest.MonkeyPatch) -> None:
    """The commands read `ci none` from the clone they run in, here the suite's own."""
    monkeypatch.setattr(triage_queue_cmd, "local_ci_none", lambda facts: (frozenset(), []))


def _pr(number: int, head_ref: str, *, author: str = "operator", cross: bool = False,
        **over: Any) -> PullRequest:  # fmt: skip
    return PullRequest(
        repo=REPO, number=number, title=f"pr {number}", state="OPEN", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{number}", head_ref=head_ref, head_oid="h" * 40,
        author=author, cross_repo=cross, created_at="2026-11-20T09:30:00Z", **over,
    )  # fmt: skip


PRS = [
    _pr(10, "fix/typo"),
    _pr(11, "fix/fork", cross=True),
    _pr(12, "fix/stranger", author="mallory"),
    _pr(13, "chore/ops-deploy"),
    _pr(14, "chore/closeout-2026-11-24-1"),
    _pr(15, "chore/archive-foo"),
    _pr(16, "chore/triage-state-derio-net--super-fr-wave-1"),
    _pr(17, "feat/batch-a"),
    _pr(18, "fix/other-base"),
]


class FakeClient:
    def __init__(self, login: str = "operator") -> None:
        self.login = login
        self.views: dict[int, dict[str, Any]] = {
            p.number: {"state": "OPEN", "head_oid": "h" * 40, "head_ref": p.head_ref,
                       "base_ref": "main", "labels": [], "draft": False}
            for p in PRS
        }  # fmt: skip
        self.views[18]["base_ref"] = "release"
        self.reads: list[str] = []
        self.checks: dict[int, list[dict[str, Any]]] = {}

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        return []

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        return self.checks.get(number, [{"name": "test", "bucket": "pass"}])

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.reads.append(f"pr_view {number}")
        return self.views[number]

    def viewer_login(self) -> str:
        return self.login

    def repo_default_branch(self, repo: str) -> str:
        return "main"


def _facts(linked: list[PullRequest] | None = None) -> Facts:
    """The scope's facts. *linked* are PRs whose Closes lines name issue 1: collect files
    them under that issue's `prs`, never in the unlinked `facts.prs` (gh#1741)."""
    linked = linked or []
    numbers = {p.number for p in linked}
    return Facts(
        viewer="operator", schema=3, scope=FACTS_SCOPE, kind="repo",
        collected_at="2026-11-20T12:00:00+00:00", repos=[REPO],
        issues=[Issue(repo=REPO, number=1, title="issue 1", state="open",
                      url=f"https://github.com/{REPO}/issues/1", author_association="OWNER",
                      prs=linked)],
        prs=[p for p in PRS if p.number not in numbers], config={},
    )  # fmt: skip


def _state(
    tmp_path: Path,
    requests: list[dict[str, Any]] | None = None,
    linked: list[PullRequest] | None = None,
) -> Path:
    doc: dict[str, Any] = {
        "schema": 14,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"super-fr#1": {"tier": 1}},
        "batches": [
            {"id": "a", "title": "A", "ids": ["super-fr#1"], "wave": 1,
             "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                         "handle": "h", "branch": "feat/batch-a"}]},
        ],
    }  # fmt: skip
    if requests:
        doc["queue_requests"] = requests
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    (tmp_path / "facts.json").write_text(json.dumps(_facts(linked).to_json()), "utf-8")
    return confirm_writer(tmp_path, REPO)


def _sid() -> str:
    return scope_id(_scope(REPO, None))


def _run(monkeypatch: Any, tmp_path: Path, client: FakeClient, *args: str) -> tuple[int, str]:
    monkeypatch.setattr(triage_queue_cmd, "make_client", lambda url: client)
    result = CliRunner().invoke(
        app, ["triage", "queue", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, " ".join(result.output.split())


def _requests(tmp_path: Path) -> list[Any]:
    return list(load_judgements(tmp_path / "judgements.yaml").queue_requests)


def test_add_records_one_queue_add_by_the_authenticated_login(
    monkeypatch: Any, tmp_path: Path
) -> None:
    _state(tmp_path)

    code, out = _run(monkeypatch, tmp_path, FakeClient(login="alice"), "add", "--pr", "10")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert isinstance(event, QueueAddEvent)
    assert (event.repo, event.scope, event.pr, event.by, event.preapproved) == (
        REPO, _sid(), 10, "alice", False,
    )  # fmt: skip
    assert "added derio-net/super-fr#10" in out and "alice" in out


def test_add_preapproved_records_the_preapproval(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10", "--preapproved")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert isinstance(event, QueueAddEvent) and event.preapproved
    assert "preapproved" in out


@pytest.mark.parametrize("listed", [True, False])
def test_add_preapproved_says_the_approvers_label_is_needed_in_a_repo_with_a_list(
    monkeypatch: Any, tmp_path: Path, listed: bool
) -> None:
    _state(tmp_path)
    config = {REPO: TriageConfig(approvers=["op"] if listed else None)}
    facts = _facts().model_copy(update={"config": config})
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10", "--preapproved")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert event.preapproved
    assert ("preapproved-fr label" in out) is listed


@pytest.mark.parametrize(
    ("number", "why"),
    [
        (11, "fork"),
        (12, "not an allowed author"),
        (14, "close-out"),
        (15, "archive"),
        (16, "export"),
        (18, "not the default branch"),
    ],
)
def test_add_refuses_and_writes_nothing(
    monkeypatch: Any, tmp_path: Path, number: int, why: str
) -> None:
    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", str(number))

    assert code == 2 and why in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_add_takes_a_devops_pr_as_a_code_pr(monkeypatch: Any, tmp_path: Path) -> None:
    """gates-and-queue R29: a DevOps PR is a code PR like any other, never a housekeeping
    entry of its own."""
    _state(tmp_path)
    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "13")
    assert code == 0, out
    assert [e.pr for e in _requests(tmp_path)] == [13]


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
def test_add_refuses_a_pr_that_is_not_open(monkeypatch: Any, tmp_path: Path, state: str) -> None:
    _state(tmp_path)
    client = FakeClient()
    client.views[10]["state"] = state

    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "10")

    assert code == 2 and "not open" in out, out
    assert _requests(tmp_path) == []


def test_add_refuses_a_pr_collect_never_read(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    client = FakeClient()
    client.views[99] = dict(client.views[10])

    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "99")

    assert code == 2 and "re-collect" in out, out


def test_add_refuses_an_already_added_pr(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    assert _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")[0] == 0

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code == 2 and "already added" in out, out
    assert len(_requests(tmp_path)) == 1


def test_a_batch_pr_is_refused_without_preapproved(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "17")

    assert code == 2 and "batch a" in out and "--preapproved" in out, out
    assert _requests(tmp_path) == []


def test_a_batch_pr_with_preapproved_records_the_preapproval_alone(
    monkeypatch: Any, tmp_path: Path
) -> None:
    _state(tmp_path)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "17", "--preapproved")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert isinstance(event, QueueAddEvent) and event.preapproved and event.pr == 17
    assert "batch a" in out


def test_a_batch_pr_known_only_through_its_member_issue_is_preapproved(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """gh#1741: a batch PR whose Closes lines name its members is collected under those
    issues' `prs`, not the unlinked `facts.prs`; its trust is the batch's own verdict."""
    _state(tmp_path, linked=[_pr(17, "feat/batch-a")])

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "17", "--preapproved")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert isinstance(event, QueueAddEvent) and event.preapproved and event.pr == 17
    assert "batch a" in out


def test_a_linked_pr_that_is_no_batch_s_is_added(monkeypatch: Any, tmp_path: Path) -> None:
    """A PR known only through an issue's `prs`, on no batch's branch, is trusted on the
    same read as an unlinked one."""
    _state(tmp_path, linked=[_pr(10, "fix/typo")])

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code == 0, out
    (event,) = _requests(tmp_path)
    assert isinstance(event, QueueAddEvent) and event.pr == 10


@pytest.mark.parametrize(
    ("pr", "why"),
    [
        (_pr(17, "feat/batch-a", cross=True), "fork"),
        (_pr(17, "feat/batch-a", author="mallory"), "not an allowed author"),
        (_pr(11, "fix/fork", cross=True), "fork"),
        (_pr(12, "fix/stranger", author="mallory"), "not an allowed author"),
    ],
)
def test_a_linked_fork_or_foreign_pr_is_still_refused(
    monkeypatch: Any, tmp_path: Path, pr: PullRequest, why: str
) -> None:
    """Searching the member-linked PRs widens what is READ, never what is trusted: a fork
    or foreign PR on a batch branch is not the batch's, and is refused as itself."""
    _state(tmp_path, linked=[pr])
    before = (tmp_path / "judgements.yaml").read_bytes()

    code, out = _run(
        monkeypatch, tmp_path, FakeClient(), "add", "--pr", str(pr.number), "--preapproved"
    )

    assert code == 2 and why in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before


@pytest.mark.parametrize("held", ["judged_prs", "gated_prs"])
def test_a_pr_only_the_judged_or_gated_list_holds_is_known(
    monkeypatch: Any, tmp_path: Path, held: str
) -> None:
    """super-fr#1894: collect files a PR in one of several lists; `queue add` reads them all."""
    _state(tmp_path)
    facts = _facts()
    typo = next(p for p in facts.prs if p.number == 10)
    moved = facts.model_copy(
        update={"prs": [p for p in facts.prs if p is not typo], held: [typo]}
    )  # fmt: skip
    (tmp_path / "facts.json").write_text(json.dumps(moved.to_json()), "utf-8")

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code == 0, out


def test_the_adder_is_asked_of_the_repo_the_authority_names(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """super-fr#1913: the authority's client factory builds the client of the repo it is
    given, not the one the verb happens to hold."""
    _state(tmp_path)
    factories: list[Any] = []

    class Authority(triage_queue_cmd.ForgeLoginAuthority):
        def __init__(self, client_for: Any) -> None:
            factories.append(client_for)
            super().__init__(client_for)

    monkeypatch.setattr(triage_queue_cmd, "ForgeLoginAuthority", Authority)
    assert _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")[0] == 0
    urls: list[str] = []
    monkeypatch.setattr(triage_queue_cmd, "make_client", urls.append)
    factories[0]("o/other")
    assert urls == ["https://github.com/o/other"]


def test_remove_refuses_a_pr_not_added(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "remove", "--pr", "10")

    assert code == 2 and "not added" in out, out


def test_remove_records_queue_remove(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    assert _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")[0] == 0

    code, out = _run(monkeypatch, tmp_path, FakeClient(login="bob"), "remove", "--pr", "10")

    assert code == 0, out
    _, event = _requests(tmp_path)
    assert isinstance(event, QueueRemoveEvent) and event.by == "bob" and event.pr == 10
    assert "removed derio-net/super-fr#10" in out


def test_remove_of_a_batch_pr_withdraws_the_preapproval(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    assert _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "17", "--preapproved")[0] == 0

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "remove", "--pr", "17")

    assert code == 0 and "preapproval" in out, out


def test_a_state_changed_since_read_exits_2_and_says_to_run_again(
    monkeypatch: Any, tmp_path: Path
) -> None:
    _state(tmp_path)

    def refuse(*a: Any, **k: Any) -> None:
        raise TriageError("judgements.yaml changed since it was read; re-run")

    monkeypatch.setattr(triage_queue_cmd, "save_queue_requests", refuse)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code == 2 and "run the command again" in out, out


def test_a_refused_push_restores_the_file_and_exits_2(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()

    def refuse(*a: Any, **k: Any) -> None:
        raise TriageError("the state ref moved; fetch and retry")

    monkeypatch.setattr(triage_queue_cmd, "push_now", refuse)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code == 2 and "run the command again" in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_a_push_over_a_dead_connection_is_not_called_refused(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """gh#1959: the event may be on the ref, so the operator looks before repeating it."""
    from fr.triage.state_ref import StateRefPushFailed

    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()

    def dead(*a: Any, **k: Any) -> None:
        raise StateRefPushFailed("the push did not complete")

    monkeypatch.setattr(triage_queue_cmd, "push_now", dead)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    said = " ".join(out.split())
    assert code == 2 and "fr triage state fetch" in said, out
    assert "refused the write" not in said and "nothing changed" not in said
    assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_an_unreadable_default_branch_refuses(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    client = FakeClient()

    def boom(repo: str) -> str:
        raise GhError("HTTP 502")

    client.repo_default_branch = boom  # type: ignore[method-assign]

    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "10")

    assert code == 2 and "HTTP 502" in out, out
    assert _requests(tmp_path) == []


@pytest.mark.parametrize("verb", ["add", "remove"])
def test_a_forge_without_the_operation_refuses_cleanly(  # l-errors-r6
    monkeypatch: Any, tmp_path: Path, verb: str
) -> None:
    from fr.ghclient import UnsupportedForgeOperation

    add = {"kind": "queue_add", "at": "2026-11-20T10:00:00Z", "repo": REPO, "scope": _sid(),
           "pr": 10, "by": "operator"}  # fmt: skip
    requests = [add] if verb == "remove" else None
    _state(tmp_path, requests)
    client = FakeClient()

    def unsupported(*a: Any) -> str:
        raise UnsupportedForgeOperation("repo_default_branch", "gitlab")

    client.repo_default_branch = unsupported  # type: ignore[method-assign]
    client.viewer_login = unsupported  # type: ignore[method-assign]

    code, out = _run(monkeypatch, tmp_path, client, verb, "--pr", "10")

    assert code == 2, out
    assert f"the merge queue needs a GitHub repo ({REPO} is gitlab); nothing written" in out
    assert len(_requests(tmp_path)) == (1 if verb == "remove" else 0)


def test_remove_of_a_batch_pr_records_the_queue_remove_on_disk(
    monkeypatch: Any, tmp_path: Path
) -> None:
    _state(tmp_path)
    assert _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "17", "--preapproved")[0] == 0
    assert _run(monkeypatch, tmp_path, FakeClient(), "remove", "--pr", "17")[0] == 0
    added, removed = _requests(tmp_path)
    assert isinstance(added, QueueAddEvent) and added.preapproved
    assert isinstance(removed, QueueRemoveEvent) and removed.pr == 17 and removed.repo == REPO


def test_an_undecodable_default_branch_answer_is_a_gh_error(monkeypatch: Any) -> None:
    from fr import gh as _gh
    from fr.real_ghclient import RealGhClient

    monkeypatch.setattr(_gh, "_run_gh", lambda args: "<html>502</html>")
    with pytest.raises(GhError, match="repos/derio-net/super-fr"):
        RealGhClient().repo_default_branch(REPO)


def test_queue_add_help_says_requests_are_not_yet_operator_only() -> None:
    """spec 2026-11-29-queue-overlap-authority R11: the verb says who can use it today."""
    out = CliRunner().invoke(app, ["triage", "queue", "add", "--help"]).output
    flat = " ".join(out.split())
    assert "not operator-only" in flat and "a login on the list added last" in flat, out


# ------------------------------------------------ gates-and-queue R31, R32: states


def test_add_on_a_red_pr_adds_it_and_names_the_checks(monkeypatch: Any, tmp_path: Path) -> None:
    """R32: `queue add` on a PR whose own head is red adds it and says so at once."""
    _state(tmp_path)
    client = FakeClient()
    client.checks[10] = [{"name": "lint", "bucket": "fail"}, {"name": "test", "bucket": "pass"}]

    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "10")

    assert code == 0, out
    assert len(_requests(tmp_path)) == 1
    assert f"is red at {'h' * 12}: lint;" in out and "holds it out" in out


def test_add_on_a_conflicting_pr_adds_it_and_says_so(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    client = FakeClient()
    client.views[10]["mergeable"] = "CONFLICTING"

    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "10")

    assert code == 0, out
    assert len(_requests(tmp_path)) == 1
    assert "is conflicts: paths unknown;" in out


def test_add_on_a_green_clean_pr_says_nothing_more(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")
    assert code == 0, out
    assert "note:" not in out


def test_list_prints_each_known_pr_with_its_one_state(monkeypatch: Any, tmp_path: Path) -> None:
    """R31: `fr triage queue list` is read-only and prints the states the board and the queue
    line print, from the collected facts (its live answers, triage-board-fixes R4, are the
    facts' own here: `tests/conftest.py` reads none)."""
    from fr.triage.model import CursorPosition
    from fr.triage.wave_queue import state_kind

    done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    linked = [_pr(17, "feat/batch-a", checks={"pass": 0, "fail": 1, "pending": 0},
                  cursor=done, cursor_read="read")]  # fmt: skip
    add = {
        "kind": "queue_add",
        "at": "2026-11-20T10:00:00Z",
        "repo": REPO,
        "scope": _sid(),
        "pr": 10,
        "by": "operator",
    }  # p5-r2: added, not built
    _state(tmp_path, [add], linked=linked)
    (tmp_path / "facts.json").write_text(json.dumps({**_facts(linked).to_json(), "config": {
        REPO: {"queue": {"ci": "push"}}}}), "utf-8")  # fmt: skip
    before = (tmp_path / "judgements.yaml").read_bytes()
    client = FakeClient()

    code, out = _run(monkeypatch, tmp_path, client, "list")

    assert code == 0, out
    assert out.startswith(f"queue {REPO}: on ")
    assert f"a red at {'h' * 12}" in out
    assert "operator#10 unapproved" in out  # p5-r2: every PR the queue knows (R31)
    assert client.reads == []  # read-only, from facts alone
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert state_kind(f"red at {'h' * 12}: checks failing") == "red"


def test_an_unread_ci_none_is_said_by_add_and_list(monkeypatch: Any, tmp_path: Path) -> None:
    """Review d-r11: the PR is judged as one with CI, and the command says that it guessed."""
    _state(tmp_path)
    why = f"{REPO}: judged as a repo with CI: cannot read the `ci` service"
    monkeypatch.setattr(triage_queue_cmd, "local_ci_none", lambda facts: (frozenset(), [why]))
    for words in (("list",), ("add", "--pr", "10")):
        code, out = _run(monkeypatch, tmp_path, FakeClient(), *words)
        assert code == 0 and f"note: {why}" in out, out


def test_list_with_no_queue_says_so(monkeypatch: Any, tmp_path: Path) -> None:
    _state(tmp_path)
    code, out = _run(monkeypatch, tmp_path, FakeClient(), "list")
    assert code == 0, out
    assert out == "no merge queue in this scope"


def test_p5_r2_the_board_and_the_driver_line_show_an_added_unbuilt_pr(tmp_path: Path) -> None:
    """The facts-only snapshot folds the queue requests with the driver's own function, so the
    board's queue line names the added PR as the driver's pass does."""
    from dataclasses import replace

    from fr.triage.batch_drive import drive_pass
    from fr.triage.kanban import _default_plan
    from fr.triage.wave_queue import queue_line

    add = {"kind": "queue_add", "at": "2026-11-20T10:00:00Z", "repo": REPO, "scope": _sid(),
           "pr": 10, "by": "operator"}  # fmt: skip
    _state(tmp_path, [add])
    facts = Facts.model_validate(
        {**_facts().to_json(), "config": {REPO: {"queue": {"ci": "push"}}}}
    )
    judgements = load_judgements(tmp_path / "judgements.yaml")
    snapshot, board = _default_plan(facts, judgements)
    (line,) = [queue_line(q) for q in board.queues]
    assert "operator#10 unapproved" in line
    driver = drive_pass(replace(snapshot, queue_pending={REPO: dict(snapshot.queue_pending[REPO])}))
    assert [queue_line(q) for q in driver.queues] == [line]


def test_p5_r9_a_failed_checks_read_is_named_and_the_add_proceeds(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """The red/conflict note is advisory: its read failing never aborts the add."""
    _state(tmp_path)

    class Failing(FakeClient):
        def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            raise GhError("HTTP 502")

    code, out = _run(monkeypatch, tmp_path, Failing(), "add", "--pr", "10")

    assert code == 0, out
    assert [e.pr for e in _requests(tmp_path)] == [10]
    assert "could not read its checks" in out and "HTTP 502" in out


def test_p5_r9_a_head_that_moved_during_the_read_names_no_state(
    monkeypatch: Any, tmp_path: Path
) -> None:
    """Checks are read by PR number: when the head moved meanwhile they may be another
    head's, so no state is named for either."""
    _state(tmp_path)

    class Moving(FakeClient):
        def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            self.views[number] = {**self.views[number], "head_oid": "n" * 40}
            return [{"name": "lint", "bucket": "fail"}]

    code, out = _run(monkeypatch, tmp_path, Moving(), "add", "--pr", "10")

    assert code == 0, out
    assert "red at" not in out
    assert "its head moved" in out
