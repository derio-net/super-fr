"""`fr triage batch adopt` (spec 2026-10-06-triage-batch-adopt §A, §C, §D; R1–R12).

Nothing here reaches a real forge, runner, clone or isolation record: the
adapter is `FakeGhClient`, the runner a `FakeRunner` that also adopts and
messages, the clone a `FakeCheckout` that also knows its local branches and
worktrees, and `rename_branch` a fake acting on that clone (the real one is
`tests/unit/test_isolation_branch_rename.py`'s).
"""

from __future__ import annotations

import subprocess
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.isolation.types import IsolationError
from fr.triage import batch_adopt, wave_driver_snapshot
from fr.triage.batch import of_dispatch
from fr.triage.batch_dispatch import NO_APPROVAL_LINE
from fr.triage.gitseam import GitError
from fr.triage.model import DispatchEvent, PullRequest, load_judgements
from fr_dispatch.protocols import AdoptTarget
from fr_dispatch.work_item import WorkItem
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_batch_dispatch import (
    DISPATCHED,
    ITEM,
    MEMBERS,
    REPO,
    VERSION_CONFIG,
    FakeCheckout,
    FakeRunner,
    _facts,
    _pr,
    _state,
)

OLD = "feat/hand-started"
NEW = "feat/batch-lifecycle"
TAB = "w7:t5"
AGENT = "w7:p5"


class AdoptRunner(FakeRunner):
    """`FakeRunner`, also a `SessionAdopter` and a `SessionMessenger`."""

    def __init__(self) -> None:
        super().__init__()
        self.targets: dict[str, AdoptTarget] = {
            TAB: AdoptTarget(
                tab=TAB, label="super-fr#577 fr-goal", group="super-fr", agent=AGENT, status="idle"
            ),  # fmt: skip
            "w7:t1": AdoptTarget(
                tab="w7:t1",
                label="frank#551 fr-goal finish",
                group="frank",
                agent="w7:p1",
                status="working",
            ),  # fmt: skip
        }
        # tab -> the agents it holds, when a test sets them: describe reports the
        # single one, or None for none or several (the protocol's contract).
        self.tab_agents: dict[str, list[str]] = {}
        self.adopted: list[tuple[str, str]] = []
        self.messages: list[tuple[str, str]] = []
        self.fail_adopt: Exception | None = None
        self.fail_message: Exception | None = None

    def describe(self, tab: str) -> AdoptTarget | None:
        self.calls.append("describe")
        target = self.targets.get(tab)
        if target is not None and tab in self.tab_agents:
            held = self.tab_agents[tab]
            target = replace(target, agent=held[0] if len(held) == 1 else None)
        return target

    def list_sessions(self) -> list[AdoptTarget]:
        self.calls.append("list_sessions")
        return list(self.targets.values())

    def adopt(self, item: WorkItem, tab: str) -> str:
        self.calls.append("adopt")
        if self.fail_adopt is not None:
            raise self.fail_adopt
        t = self.targets[tab]
        if t.label == item.id:
            return tab  # adopted already: a no-op, as the protocol says
        self.targets[tab] = AdoptTarget(tab=tab, label=item.id, group=t.group,
                                        agent=f"b-{item.id[-9:]}", status=t.status)  # fmt: skip
        self.adopted.append((item.id, tab))
        return tab

    def message(self, item: WorkItem, text: str) -> None:
        self.calls.append("message")
        if self.fail_message is not None:
            raise self.fail_message
        self.messages.append((item.id, text))


class PlainRunner(FakeRunner):
    """A runner that cannot adopt sessions."""


class AdoptCheckout(FakeCheckout):
    """`FakeCheckout`, with local branches, worktrees and a publish that pushes; its
    remote is the fake forge's branch set, so a forge delete shows in `ls-remote`."""

    def __init__(self, path: Path, remote: set[tuple[str, str]]) -> None:
        super().__init__(path)
        self.remote = remote
        self.local: set[str] = {"main", OLD}
        self.worktrees: dict[str, Path] = {OLD: path.parent / "wt"}
        self.published: list[str] = []
        self.fail_publish: Exception | None = None

    def has_branch(self, branch: str) -> bool:
        return branch in self.local

    def worktree_of(self, branch: str) -> Path | None:
        return self.worktrees.get(branch)

    def main_worktree(self) -> Path:
        return self.path

    def remote_branch_exists(self, branch: str) -> bool:
        return (REPO, branch) in self.remote

    def publish_branch(self, branch: str) -> None:
        if self.fail_publish is not None:
            raise self.fail_publish
        self.published.append(branch)
        self.remote.add((REPO, branch))


class FakeRename:
    """`rename_branch` over the fake clone: refuses with *refusal*, else moves the
    branch between the clone's local set and its worktrees."""

    def __init__(self, checkout: AdoptCheckout) -> None:
        self.checkout = checkout
        self.calls: list[tuple[str, str, bool]] = []
        self.refusal: str | None = None
        self.fail: Exception | None = None

    def __call__(
        self, repo_root: Path, worktree: Path, old: str, new: str, *, dry_run: bool = False
    ) -> list[str]:
        self.calls.append((old, new, dry_run))
        if self.refusal:
            raise IsolationError(self.refusal)
        local = self.checkout.local
        if old == new:  # nothing to move: only the refusals apply
            if old not in local:
                raise IsolationError(f"no branch {old}")
            return []
        if old in local and new in local:
            raise IsolationError(f"branch {new} already exists and is not {old} renamed")
        if old not in local and new not in local:
            raise IsolationError(f"no branch {old} (nor {new})")
        steps = [f"git branch -m {old} {new}"] if old in local else []
        if dry_run or not steps:
            return steps
        if self.fail is not None:
            raise self.fail
        local.discard(old)
        local.add(new)
        self.checkout.worktrees[new] = self.checkout.worktrees.pop(old)
        return steps


@pytest.fixture(autouse=True)
def _isolate_models_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home" / ".config"))


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    client = FakeGhClient()
    client.comment_author = "operator"  # the facts' viewer: the authenticated user
    for n in (*MEMBERS, 420):
        client.add_issue(REPO, n)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    return client


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> AdoptRunner:
    fake = AdoptRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


@pytest.fixture
def checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, gh: FakeGhClient) -> AdoptCheckout:
    fake = AdoptCheckout(tmp_path / "clone", gh.remote_branches)
    # a repository: dispatch and adopt read the branch's record of landings (p2-r12)
    subprocess.run(["git", "init", "-q", str(fake.path)], check=True)
    gh.remote_branches.add((REPO, OLD))
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: fake)
    return fake


@pytest.fixture
def rename(monkeypatch: pytest.MonkeyPatch, checkout: AdoptCheckout) -> FakeRename:
    fake = FakeRename(checkout)
    monkeypatch.setattr(batch_adopt, "rename_branch", fake)  # R9: the moved body reads it here
    return fake


@pytest.fixture
def old_pr(gh: FakeGhClient) -> dict[str, Any]:
    return gh.add_pr(REPO, 90, title="Lifecycle work", body="Closes #577\n\nnotes",
                     draft=True, head_ref=OLD, base_ref="main")  # fmt: skip


def _adopt(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "batch", "adopt", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, result.output


def _args(*extra: str, tab: str = TAB, branch: str = OLD) -> list[str]:
    return ["lifecycle", "--tab", tab, "--branch", branch, *extra]


def _writes(gh: FakeGhClient) -> list[str]:
    return [n for n, _ in gh.calls if n not in ("list_issue_comments", "list_prs_by_head",
                                                "pr_view")]  # fmt: skip


def _events(tmp_path: Path) -> list[Any]:
    j = load_judgements(tmp_path / "judgements.yaml")
    return list(j.batches[0].events)


# ------------------------------------------------------------------ dry run (R8)


def test_without_yes_the_full_plan_prints_and_nothing_changes(
    tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, checkout: AdoptCheckout,
    rename: FakeRename, old_pr: dict[str, Any],
) -> None:  # fmt: skip
    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    for needle in (f"git branch -m {OLD} {NEW}", f"publish {NEW}", "supersede PR #90",
                   f"delete remote branch {OLD}", f"rename tab {TAB}", ITEM,
                   "dispatch event", "fr:in-progress", "nothing written"):  # fmt: skip
        assert needle in out, needle
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert _writes(gh) == []
    assert all(dry for _, _, dry in rename.calls)
    assert checkout.published == [] and checkout.local == {"main", OLD}
    assert runner.adopted == [] and runner.messages == []


# ----------------------------------------------------------------- refusals (R9)


def _refused(tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, checkout: AdoptCheckout,
             rename: FakeRename, *args: str, match: str) -> None:  # fmt: skip
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _adopt(tmp_path, *args)
    assert code == 2, out
    assert match in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert _writes(gh) == []
    assert all(dry for _, _, dry in rename.calls)
    assert checkout.published == [] and checkout.local == {"main", OLD}
    assert runner.adopted == [] and runner.messages == []
    assert "dispatch" not in runner.calls


@pytest.fixture
def world(
    tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, checkout: AdoptCheckout,
    rename: FakeRename,
) -> tuple[Path, FakeGhClient, AdoptRunner, AdoptCheckout, FakeRename]:  # fmt: skip
    _state(tmp_path)
    return tmp_path, gh, runner, checkout, rename


def test_an_unknown_batch_is_refused(world: Any) -> None:
    _refused(*world, "nope", "--tab", TAB, "--branch", OLD, "--yes", match="no batch 'nope'")


def test_a_merged_batch_is_refused(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(triage_batch_cmd, "derive_batch_stage", lambda b, f: "merged")
    monkeypatch.setattr(wave_driver_snapshot, "derive_batch_stage", lambda b, f: "merged")  # R9
    monkeypatch.setattr(
        batch_adopt, "derive_batch_stage", lambda b, f: "merged"
    )  # R9, #1520 step 6
    _refused(*world, *_args("--yes"), match="is merged")


def test_a_runner_that_cannot_adopt_is_refused(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: PlainRunner())
    _refused(*world, *_args("--yes"), match="cannot adopt")


def test_an_unknown_tab_is_refused(world: Any) -> None:
    _refused(*world, *_args("--yes", tab="w9:t9"), match="no tab w9:t9")


def test_a_tab_labelled_with_another_batchs_item_id_is_refused(world: Any) -> None:
    runner = world[2]
    runner.targets[TAB] = AdoptTarget(tab=TAB, label=f"{REPO}/run/batch-other", group=None,
                                      agent=AGENT, status="idle")  # fmt: skip
    _refused(*world, *_args("--yes"), match="batch-other")


@pytest.mark.parametrize("agents", [[], ["w7:p5", "w7:p6"]], ids=["no agent", "several agents"])
def test_a_tab_without_exactly_one_agent_is_refused(world: Any, agents: list[str]) -> None:
    runner = world[2]
    runner.tab_agents[TAB] = agents
    assert runner.describe(TAB).agent is None
    _refused(*world, *_args("--yes"), match="exactly one agent")


def test_a_working_agent_is_refused(world: Any) -> None:
    _refused(*world, *_args("--yes", tab="w7:t1"), match="working")


def test_an_unknown_branch_is_refused(world: Any) -> None:
    _refused(*world, *_args("--yes", branch="feat/nope"), match="feat/nope")


@pytest.mark.parametrize(
    "refusal", ["wt is mid-rebase", "wt is mid-merge", "run cursor x.yaml is modified"]
)
def test_a_worktree_rename_refuses_is_refused(world: Any, refusal: str) -> None:
    world[4].refusal = refusal
    _refused(*world, *_args("--yes"), match=refusal)


def test_an_unrelated_local_batch_branch_is_refused(world: Any) -> None:
    checkout = world[3]
    checkout.local.add(NEW)
    before_local = set(checkout.local)
    code, out = _adopt(world[0], *_args("--yes"))
    assert code == 2 and "already exists" in out
    assert checkout.local == before_local and checkout.published == []
    assert _writes(world[1]) == []


def test_an_unrelated_remote_batch_branch_is_refused(world: Any) -> None:
    world[1].remote_branches.add((REPO, NEW))
    _refused(*world, *_args("--yes"), match=f"{NEW} is already on origin")


# --------------------------------------------------------------- happy path (R1–R7, R11)


def test_adopt_with_an_open_pr_moves_everything_in_order(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out

    assert [c for c in rename.calls if not c[2]] == [(OLD, NEW, False)]
    assert checkout.published == [NEW]
    (create,) = [kw for n, kw in gh.calls if n == "create_pr"]
    assert create == {"repo": REPO, "head": NEW, "base": "main", "title": "Lifecycle work",
                      "body": "Closes #577\n\nnotes", "draft": True}  # fmt: skip
    new_number = gh.prs[(REPO, 100)]["number"]
    comment = next(kw for n, kw in gh.calls if n == "comment_issue" and kw["number"] == 90)
    assert comment["body"].startswith(f"Superseded by #{new_number}")
    assert "batch lifecycle" in comment["body"]
    assert gh.prs[(REPO, 90)]["state"] == "CLOSED"
    assert (REPO, OLD) not in gh.remote_branches
    order = [n for n, _ in gh.calls if n in ("create_pr", "close_pr", "delete_branch")]
    assert order == ["create_pr", "close_pr", "delete_branch"]
    assert runner.adopted == [(ITEM, TAB)]

    (event,) = _events(tmp_path)
    assert isinstance(event, DispatchEvent)
    assert (event.runner, event.handle, event.branch) == ("fake", TAB, NEW)
    created = datetime.fromisoformat(gh.prs[(REPO, 100)]["created_at"])
    assert event.at <= created

    for n in MEMBERS:
        assert "fr:in-progress" in gh.issues[(REPO, n)].labels
        assert any(ITEM in c["body"] for c in gh.issue_comments[(REPO, n)])
    ((item, text),) = runner.messages
    assert item == ITEM
    for needle in (OLD, NEW, f"#{new_number}", f"git push origin {NEW}"):
        assert needle in text, needle
    assert runner.calls.index("adopt") < runner.calls.index("message")


def test_a_repo_that_reserves_versions_reserves_one_and_says_so(
    tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, checkout: AdoptCheckout,
    rename: FakeRename,
) -> None:  # fmt: skip
    _state(tmp_path, _facts(config=VERSION_CONFIG))
    checkout.serve(VERSION_CONFIG)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    (event,) = _events(tmp_path)
    assert event.reserved_version == "4.22.0"
    assert "4.22.0" in runner.messages[0][1]


def test_without_a_remote_branch_the_pr_and_remote_steps_are_skipped(world: Any) -> None:
    tmp_path, gh, runner, checkout, rename = world
    gh.remote_branches.discard((REPO, OLD))
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert checkout.published == []
    assert [n for n, _ in gh.calls if n in ("create_pr", "close_pr", "delete_branch")] == []
    (event,) = _events(tmp_path)
    assert event.branch == NEW
    assert runner.adopted == [(ITEM, TAB)] and len(runner.messages) == 1


def test_a_pushed_branch_without_a_pr_is_published_and_the_old_one_deleted(world: Any) -> None:
    tmp_path, gh, runner, checkout, rename = world
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert checkout.published == [NEW]
    assert [n for n, _ in gh.calls if n in ("create_pr", "close_pr", "delete_branch")] == [
        "delete_branch"
    ]


# --------------------------------------------------------------- resumable (R10)


def _fail_at(world: Any, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    tmp_path, gh, runner, checkout, rename = world
    boom = {
        "rename": lambda: setattr(rename, "fail", IsolationError("disk full")),
        "publish": lambda: setattr(checkout, "fail_publish", GitError("push refused")),
        "adopt": lambda: setattr(runner, "fail_adopt", RuntimeError("herdr down")),
        "message": lambda: setattr(runner, "fail_message", RuntimeError("herdr down")),
    }
    if step in boom:
        boom[step]()
        return
    if step == "event":
        real = triage_batch_cmd._save

        def once(*a: Any, **kw: Any) -> None:
            if kw.get("dry_run"):
                return real(*a, **kw)
            monkeypatch.setattr(triage_batch_cmd, "_save", real)
            from fr.triage.errors import TriageError

            raise TriageError("judgements.yaml changed since it was read")

        monkeypatch.setattr(triage_batch_cmd, "_save", once)
        return
    forge = {"create_pr": 0, "comment": 1, "close_pr": 2, "delete_branch": 3, "labels": 5}
    gh.fail_on_mutation = forge[step]


def _heal(world: Any) -> None:
    tmp_path, gh, runner, checkout, rename = world
    rename.fail = None
    checkout.fail_publish = None
    runner.fail_adopt = runner.fail_message = None
    gh.fail_on_mutation = None


@pytest.mark.parametrize(
    "step",
    ["rename", "publish", "create_pr", "comment", "close_pr", "delete_branch", "adopt",
     "event", "labels", "message"],
)  # fmt: skip
def test_a_failure_at_each_step_exits_1_and_the_same_command_finishes_it(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    _fail_at(world, step, monkeypatch)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 1, out
    assert "re-run" in out.lower() and "remain" in out

    _heal(world)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out

    real_renames = [c for c in rename.calls if not c[2] and c[0] == OLD]
    assert len(real_renames) == (2 if step == "rename" else 1)
    assert checkout.local == {"main", NEW}
    assert checkout.published.count(NEW) == 1
    creates = [n for n, _ in gh.calls if n == "create_pr"]
    assert creates == ["create_pr"]
    supersedes = [kw for n, kw in gh.calls if n == "comment_issue" and kw["number"] == 90]
    assert len(supersedes) == 1
    assert gh.prs[(REPO, 90)]["state"] == "CLOSED"
    assert [n for n, _ in gh.calls if n == "close_pr"] == ["close_pr"]
    assert [n for n, _ in gh.calls if n == "delete_branch"] == ["delete_branch"]
    assert runner.adopted == [(ITEM, TAB)]
    events = _events(tmp_path)
    assert len(events) == 1 and events[0].branch == NEW
    created = datetime.fromisoformat(gh.prs[(REPO, 100)]["created_at"])
    assert events[0].at <= created
    for n in MEMBERS:
        markers = [c for c in gh.issue_comments[(REPO, n)] if ITEM in c["body"]]
        assert len(markers) == 1
    assert len(runner.messages) == 1


# ------------------------------------------------------------------- --list (R12)


def test_list_prints_every_session_with_its_issue_refs_and_writes_nothing(
    world: Any,
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _adopt(tmp_path, "--list")
    assert code == 0, out
    lines = out.splitlines()
    tab5 = next(line for line in lines if line.startswith(TAB))
    assert "super-fr" in tab5 and "idle" in tab5 and "super-fr#577" in tab5
    tab1 = next(line for line in lines if line.startswith("w7:t1"))
    assert "working" in tab1 and "frank#551" in tab1
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert gh.calls == [] and rename.calls == []
    assert runner.adopted == [] and runner.messages == []


def test_label_refs_parses_repo_issue_refs() -> None:
    from fr.triage.batch import label_refs

    assert label_refs("frank#551 fr-goal finish") == ["frank#551"]
    assert label_refs("5 · frank › claude › frank#813") == ["frank#813"]
    assert label_refs("8 · frank › claude › Merge #820") == []
    assert label_refs("cnc-fr#97 and willikins#422") == ["cnc-fr#97", "willikins#422"]


def test_the_help_says_it_is_not_the_drivers_closeout_adopt() -> None:
    result = CliRunner().invoke(app, ["triage", "batch", "adopt", "--help"])
    assert "close-out" in result.output


# ------------------------------------------------------- review findings (phase 1)


@pytest.mark.parametrize("stage", ["dispatched", "pr-open"])
def test_a_dispatched_or_pr_open_batch_is_refused(
    tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, checkout: AdoptCheckout,
    rename: FakeRename, stage: str,
) -> None:  # fmt: skip
    """p1-r10: the real stages, not a monkeypatched one (its event names another tab)."""
    _state(tmp_path, _facts(prs=[_pr()]) if stage == "pr-open" else _facts(), DISPATCHED)
    _refused(tmp_path, gh, runner, checkout, rename, *_args("--yes"), match=f"is {stage}")


UNTRUSTED = {
    "fork": {"cross_repo": True},
    "foreign author": {"author": "mallory"},
    "never read": {"author": None},
}


@pytest.mark.parametrize("how", sorted(UNTRUSTED))
def test_an_untrusted_open_pr_on_the_old_branch_is_refused(world: Any, how: str) -> None:
    """p1-r1: a head-name match is not trust — never copy, comment on or close it."""
    gh = world[1]
    gh.add_pr(REPO, 90, title="evil", body="pwn", head_ref=OLD, **UNTRUSTED[how])
    _refused(*world, *_args("--yes"), match="#90")
    assert ("pr_view", {"repo": REPO, "number": 90}) not in gh.calls


@pytest.mark.parametrize("how", sorted(UNTRUSTED))
def test_an_untrusted_open_pr_on_the_batch_branch_is_refused(
    world: Any, old_pr: dict[str, Any], how: str
) -> None:
    """p1-r1: only a trusted PR on the batch branch is this adoption's own."""
    world[1].add_pr(REPO, 95, head_ref=NEW, **UNTRUSTED[how])
    _refused(*world, *_args("--yes"), match="#95")


def test_an_allowed_author_in_another_case_is_trusted(world: Any, old_pr: dict[str, Any]) -> None:
    old_pr["author"] = "Operator"
    code, out = _adopt(world[0], *_args("--yes"))
    assert code == 0, out


def test_a_pr_opened_in_the_same_second_still_belongs_to_the_dispatch(
    world: Any, old_pr: dict[str, Any]
) -> None:
    """p1-r2: GitHub's createdAt is whole seconds; the event must not be later."""
    tmp_path, gh = world[0], world[1]
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    (event,) = _events(tmp_path)
    assert event.at.microsecond == 0
    rec = gh.prs[(REPO, 100)]
    pr = PullRequest(repo=REPO, number=100, title="t", state="OPEN", is_draft=True,
                     url=rec["url"], head_ref=NEW, created_at=rec["created_at"])  # fmt: skip
    assert of_dispatch(pr, event)


def test_a_forge_clock_behind_ours_clamps_the_event_to_the_prs_creation(
    world: Any, old_pr: dict[str, Any]
) -> None:
    """p1-r2: the created PR's createdAt, when earlier, is the event's time."""
    tmp_path, gh = world[0], world[1]
    behind = (datetime.now(UTC) - timedelta(seconds=30)).replace(microsecond=0)
    gh.pr_created_at = behind.isoformat()
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    (event,) = _events(tmp_path)
    assert event.at == behind


def test_a_branch_checked_out_in_the_main_worktree_is_refused(world: Any) -> None:
    """p1-r3: only a linked worktree's branch is renamed."""
    checkout = world[3]
    checkout.worktrees[OLD] = checkout.path
    _refused(*world, *_args("--yes"), match="main worktree")


def test_a_supersede_comment_by_someone_else_does_not_count(world: Any) -> None:
    """p1-r6: only the authenticated user's comment marks the step done."""
    tmp_path, gh = world[0], world[1]
    gh.add_pr(REPO, 90, title="Lifecycle work", head_ref=OLD)
    gh.add_pr(REPO, 101, head_ref=NEW)
    gh.issue_comments[(REPO, 90)] = [
        {"author": "mallory", "body": "Superseded by #101 — fake", "created_at": "x"}
    ]
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    mine = [kw for n, kw in gh.calls if n == "comment_issue" and kw["number"] == 90]
    assert len(mine) == 1 and mine[0]["body"].startswith("Superseded by #101")


def test_a_refusal_raised_inside_a_step_reports_and_exits_1(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r8: after the first write, every failure is the Done / remain report."""
    real = triage_batch_cmd._save

    def refusing(*a: Any, **kw: Any) -> None:
        if kw.get("dry_run"):
            return real(*a, **kw)
        triage_batch_cmd._fail("judgements.yaml changed since it was read")

    monkeypatch.setattr(triage_batch_cmd, "_save", refusing)
    code, out = _adopt(world[0], *_args("--yes"))
    assert code == 1, out
    assert "Done:" in out and "remain" in out and "re-run" in out.lower()


def test_the_batch_branch_as_branch_still_gets_the_worktree_refusals(world: Any) -> None:
    """p1-r9: --branch already the batch branch skips the rename, not R9."""
    tmp_path, gh, runner, checkout, rename = world
    checkout.local = {"main", NEW}
    checkout.worktrees = {NEW: tmp_path / "wt"}
    rename.refusal = "wt is mid-rebase"
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _adopt(tmp_path, *_args("--yes", branch=NEW))
    assert code == 2 and "mid-rebase" in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert _writes(gh) == [] and runner.adopted == []


# ------------------------------------------- the held message (2026-10-11 R1-R4, R9)

HOLD_LINES = [
    "HOLD: acknowledge this message only. Make no commits, merges, rebases, artifact",
    "migrations, pushes or PR edits, and start no skill or pipeline run. Wait for the",
    "operator's go-ahead.",
]


def _batch_for_message(tmp_path: Path) -> Any:
    _state(tmp_path)
    return load_judgements(tmp_path / "judgements.yaml").batches[0]


def test_adopt_message_names_the_batch_id(tmp_path: Path) -> None:
    batch = _batch_for_message(tmp_path)
    text = batch_adopt.adopt_message(batch, ITEM, OLD, NEW, None, None)
    assert batch.id in text


def test_the_held_message_pins_every_line(tmp_path: Path) -> None:
    batch = _batch_for_message(tmp_path)
    text = batch_adopt.adopt_message(batch, ITEM, OLD, NEW, "#101 (https://x/101)", "4.22.0")
    assert text.splitlines() == [
        f"fr triage batch adopt: this session is now tracked as batch {batch.id} ({ITEM}).",
        f"Your branch {OLD} was renamed to {NEW}; push to it from now on with "
        f"`git push origin {NEW}` (its upstream is set). Your push target changed: "
        f"never push {OLD} again.",
        "The PR is now #101 (https://x/101); the earlier one was closed as superseded.",
        "Reserved version for this batch: 4.22.0.",
        NO_APPROVAL_LINE,
        *HOLD_LINES,
    ]
    assert "driven" not in text


def test_the_kept_branch_line_and_no_hold_omits_the_block(tmp_path: Path) -> None:
    batch = _batch_for_message(tmp_path)
    held = batch_adopt.adopt_message(batch, ITEM, NEW, NEW, None, None)
    assert f"Your branch is {NEW}; keep pushing to it." in held.splitlines()
    assert held.splitlines()[-3:] == HOLD_LINES
    free = batch_adopt.adopt_message(batch, ITEM, NEW, NEW, None, None, hold=False)
    assert "HOLD" not in free and free == "\n".join(held.splitlines()[:-3])


def test_the_plan_prints_the_held_message_with_the_pr_to_be_opened(
    world: Any, old_pr: dict[str, Any]
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    lines = out.splitlines()
    at = lines.index("  runner: message the agent (held)")
    shown = [ln[6:] for ln in lines[at + 1 :] if ln.startswith("    | ")]
    assert any("The PR is now #<new PR>" in ln for ln in shown)
    assert shown[-3:] == HOLD_LINES
    assert runner.messages == []


def test_no_hold_prints_not_held_and_sends_no_hold_block(
    world: Any, old_pr: dict[str, Any]
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    code, out = _adopt(tmp_path, *_args("--no-hold"))
    assert code == 0, out
    assert "  runner: message the agent (not held)" in out and "HOLD" not in out
    code, out = _adopt(tmp_path, *_args("--no-hold", "--yes"))
    assert code == 0, out
    ((_, text),) = runner.messages
    assert "HOLD" not in text


def test_a_held_adoption_sends_the_hold_by_default(world: Any, old_pr: dict[str, Any]) -> None:
    tmp_path, gh, runner, checkout, rename = world
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert runner.messages[0][1].splitlines()[-3:] == HOLD_LINES


def test_the_stop_report_echoes_neither_flag_when_not_given(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r2: an always-echoed `--no-hold` would silently un-hold the re-run."""
    _fail_at(world, "adopt", monkeypatch)
    code, out = _adopt(world[0], *_args("--yes"))
    assert code == 1, out
    flat = " ".join(out.split())
    assert "Re-run the same command" in flat
    assert "--no-hold" not in flat and "--checkout" not in flat


def test_the_stop_report_reruns_with_no_hold_and_checkout_when_given(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fail_at(world, "adopt", monkeypatch)
    clone = world[0] / "clone"
    code, out = _adopt(world[0], *_args("--yes", "--no-hold", "--checkout", str(clone)))
    assert code == 1, out
    flat = " ".join(out.split())
    assert "--no-hold" in flat and f"--checkout {clone}" in flat
    _heal(world)
    code, out = _adopt(world[0], *_args("--yes"))
    assert code == 0, out


def test_an_obsolete_batch_is_refused_with_its_cancel_command(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T3: every member closed; adopt names why and how to retire it."""
    monkeypatch.setattr(triage_batch_cmd, "derive_batch_stage", lambda b, f: "obsolete")
    monkeypatch.setattr(wave_driver_snapshot, "derive_batch_stage", lambda b, f: "obsolete")  # R9
    monkeypatch.setattr(
        batch_adopt, "derive_batch_stage", lambda b, f: "obsolete"
    )  # R9, #1520 step 6
    tmp_path = world[0]
    code, out = _adopt(tmp_path, *_args("--yes"))
    flat = " ".join(out.split())
    assert code == 2, out
    assert "obsolete: every member is closed" in flat
    assert "fr triage batch cancel" in flat and "--yes" in flat
    _refused(*world, *_args("--yes"), match="obsolete")


@pytest.mark.placement_strict
@pytest.mark.parametrize("placement", ["quiet", "stealth"])
@pytest.mark.parametrize("yes", [False, True])
def test_a_real_rename_off_the_repo_placement_is_refused_before_any_forge_or_runner_call(
    world: Any, monkeypatch: pytest.MonkeyPatch, placement: str, yes: bool
) -> None:
    """p4-r5 (gates-and-queue R30): the batch engine serves only quiet and stealth, where a
    branch rename moves the feature's path and is not built yet; adopt says so before its
    first forge call, preview or not, instead of failing late in `plan_rename`."""
    from fr.triage import placement_gate

    tmp_path, gh, runner, checkout, rename = world
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: placement)
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _adopt(tmp_path, *_args(*(("--yes",) if yes else ())))
    text = " ".join(out.split())
    assert code == 2, text
    assert f"cannot rename {OLD} to {NEW} under placement {placement}" in text, text
    assert "adopt a session already on" in text and "nothing written" in text, text
    assert gh.calls == [] and rename.calls == [] and runner.calls == []
    assert (tmp_path / "judgements.yaml").read_bytes() == before


@pytest.mark.placement_strict
def test_a_session_already_on_the_batch_branch_is_adopted_under_quiet(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import placement_gate

    tmp_path, *_ = world
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: "quiet")
    code, out = _adopt(tmp_path, *_args(branch=NEW))
    assert "cannot rename" not in out, out


# ------------------------------------- prerequisites (2026-12-batch-prerequisite-ancestry R14)


def _proof(hold: Any = None) -> Any:
    from fr.isolation.requires import Landing
    from fr.triage.prerequisites import StartProof

    sha = "a" * 40
    return StartProof("lifecycle", NEW, True, landings=(Landing(sha, "pre"),), default=sha,
                      hold=hold)  # fmt: skip


def test_a_batch_whose_prerequisites_are_not_proven_is_not_adopted(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2b-r3: the proof is read before the first write; a hold refuses with its reason."""
    from fr.triage.prerequisites import COMMAND_AGAIN, Hold

    hold = Hold("not-landed", "pre", "m on origin/main", "it is not in the clone", COMMAND_AGAIN)
    monkeypatch.setattr(batch_adopt, "adopt_proof", lambda *a, **k: _proof(hold))
    _refused(*world, *_args("--yes"),
             match="cannot be adopted: prerequisite pre is not proven (not-landed)")  # fmt: skip


def test_the_landings_are_recorded_after_the_rename_and_again_on_a_rerun(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2b-r3: on the batch's branch the record follows the rename and precedes the publish;
    a stop at the publish leaves it, and the re-run records again and finishes."""
    tmp_path, gh, runner, checkout, rename = world
    recorded: list[tuple[bool, list[str]]] = []

    def ensure(proof: Any, clone: Any, again: str) -> Any:
        recorded.append(((OLD, NEW, False) in rename.calls, list(checkout.published)))
        return proof

    monkeypatch.setattr(batch_adopt, "adopt_proof", lambda *a, **k: _proof())
    monkeypatch.setattr(batch_adopt, "ensure_start", ensure)
    _fail_at(world, "publish", monkeypatch)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 1, out
    assert recorded == [(True, [])]
    _heal(world)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert recorded == [(True, []), (True, [])] and checkout.published == [NEW]


def test_a_waived_landing_alone_still_runs_the_record_step(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r2: every prerequisite waived, one landing still in the record: the step that takes
    it out runs."""
    from fr.isolation.requires import Landing
    from fr.triage.prerequisites import StartProof

    tmp_path, gh, runner, checkout, rename = world
    calls: list[Any] = []
    proof = StartProof("lifecycle", NEW, True, waived=("pre",), dropped=(Landing("a" * 40, "pre"),))
    monkeypatch.setattr(batch_adopt, "adopt_proof", lambda *a, **k: proof)
    monkeypatch.setattr(batch_adopt, "ensure_start", lambda p, c, again: calls.append(p) or p)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert calls == [proof]


def test_a_refused_adoption_prints_its_way_out_with_the_scope(world: Any) -> None:
    """p2-r23: a prerequisite that can never be met refuses the adoption with the waive and the
    edit that recover it, each with the options of the state it read, so it runs as printed."""
    tmp_path = world[0]
    path = tmp_path / "judgements.yaml"
    text = (
        path.read_text()
        .replace(
            '    ids: ["super-fr#577", "super-fr#575"]\n',
            '    ids: ["super-fr#577", "super-fr#575"]\n    after: [gone]\n',
            1,
        )
        .replace("schema: 2\n", "schema: 21\n", 1)
    )
    text += (
        '  - id: gone\n    title: Gone\n    ids: ["super-fr#420"]\n    events:\n'
        "      - {kind: dispatch, at: '2026-09-25T10:00:00Z', runner: fake, handle: h,"
        " branch: feat/batch-gone}\n"
        "      - {kind: cancel, at: '2026-09-25T11:00:00Z', reason: dropped}\n"
    )
    path.write_text(text)
    code, out = _adopt(tmp_path, *_args("--yes"))
    flat = " ".join(out.split())
    assert code == 2, out
    assert (
        f"fr triage batch waive lifecycle --after gone --reason '<why>' --repo {REPO} --dir" in flat
    )


def test_a_session_whose_own_worktree_lacks_the_landing_is_not_adopted(
    tmp_path: Path, gh: FakeGhClient, runner: AdoptRunner, rename: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-tests-r5, R14: over a real clone and the real proof, the session's worktree (on its
    own branch) was cut before the prerequisite's landing, which origin's default branch holds:
    the adoption is refused by that worktree's HEAD, and nothing is written."""
    from fr.triage.gitseam import Checkout

    from tests.unit.test_triage_batch_dispatch import JUDGEMENTS, _issue
    from tests.unit.test_triage_prerequisites import git, origin

    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@t")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    o = origin(tmp_path)
    before = git(o.clone, "rev-parse", "HEAD")
    _, landing = o.land("feat/batch-pre")
    worktree = tmp_path / "wt"
    git(o.clone, "worktree", "add", "-q", "-b", OLD, str(worktree), before)  # stale
    real = Checkout(o.clone)

    class Clone(AdoptCheckout):  # the fake's branches and forge, git's own reads
        def fetch(self) -> None:
            real.fetch()

        def default_branch(self) -> str:
            return real.default_branch()

        def rev_parse(self, ref: str) -> str:
            return real.rev_parse(ref)

    clone = Clone(o.clone, gh.remote_branches)
    clone.worktrees = {OLD: worktree}
    rename.checkout = clone
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: clone)
    gh.add_pr(REPO, 95, state="MERGED", merge_commit=landing, head_ref="feat/batch-pre",
              base_ref="main")  # fmt: skip
    merged = PullRequest(repo=REPO, number=95, title="pre", state="MERGED", is_draft=False,
                         url=f"https://github.com/{REPO}/pull/95", head_ref="feat/batch-pre",
                         author="operator", cross_repo=False, created_at="2026-09-25T09:00:00Z",
                         merged_at="2026-09-25T09:30:00Z")  # fmt: skip
    facts = _facts(issues=[_issue(577), _issue(575), _issue(420, state="closed", prs=[merged])])
    judgements = (
        JUDGEMENTS.replace("schema: 2\n", "schema: 21\n", 1).replace(
            '    ids: ["super-fr#577", "super-fr#575"]\n',
            '    ids: ["super-fr#577", "super-fr#575"]\n    after: [pre]\n',
            1,
        )
        + '  - id: pre\n    title: Pre\n    ids: ["super-fr#420"]\n    events:\n'
        "      - {kind: dispatch, at: '2026-09-25T08:00:00Z', runner: fake, handle: h,"
        " branch: feat/batch-pre}\n"
    )
    _state(tmp_path, facts, judgements)
    _refused(tmp_path, gh, runner, clone, rename, *_args("--yes"),
             match="cannot be adopted: prerequisite pre is not proven (stale-start)")  # fmt: skip
    assert git(o.clone, "config", "--local", "--list").count("fr-requires") == 0
