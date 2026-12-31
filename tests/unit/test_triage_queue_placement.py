"""The batch engine serves only a repo off the `repo` placement (spec
2026-12-09-gates-and-queue R30).

A repo read as placement `repo` is refused with one line naming `fr placement move --to
quiet`: the pure pass dispatches nothing and plans no queue there, and the dispatch and adopt
preflight and `fr triage queue add` refuse before they write. A repo whose placement cannot
be read is refused as unread, with the reason, never as `repo`. In a scope with one quiet
repo and one `repo` repo, the first is driven and the second is one Need."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.triage import placement_gate
from fr.triage.approval import First
from fr.triage.batch import QueueEntry
from fr.triage.batch_drive import LivePr, Snapshot, drive_pass
from fr.triage.batch_preflight import _placement_gate
from fr.triage.model import Batch, CursorPosition, PullRequest
from fr.triage.placement_gate import MOVE, read_placement, refusal
from fr.triage.wave_queue import QueueConfig

pytestmark = pytest.mark.placement_strict

QUIET = "derio-net/quiet-one"
PLAIN = "derio-net/plain-one"
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
DELIVERED = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)


def _batch(bid: str, n: int, repo: str, **kw: Any) -> Batch:
    name = repo.split("/")[1]
    return Batch.model_validate(
        {"id": bid, "title": bid, "ids": [f"{name}#{n}"], "wave": kw.pop("wave", 1), **kw}
    )


def _snap(
    batches: Sequence[Batch],
    stages: dict[str, str],
    repos: dict[str, str],
    placements: dict[str, str],
    **kw: Any,
) -> Snapshot:
    queue = tuple(
        QueueEntry(batch=b, pr=PullRequest(
            repo=repos[b.id], number=100 + i, title=b.id, state="OPEN", is_draft=False,
            url=f"https://github.com/{repos[b.id]}/pull/{100 + i}", head_ref=f"feat/batch-{b.id}",
            head_oid=f"head-{b.id}"))
        for i, b in enumerate(batches) if stages.get(b.id) == "pr-open"
    )  # fmt: skip
    live = {e.batch.id: LivePr(number=e.pr.number, state="OPEN", draft=False,
                               head=e.pr.head_oid, checks="green") for e in queue}  # fmt: skip
    return Snapshot(
        batches=tuple(batches), stages=stages, queue=queue, live=live,  # type: ignore[arg-type]
        repos=repos, now=NOW, scope_id="s-1", placements=placements,
        wave_queues={r: QueueConfig() for r in sorted(set(repos.values()))},
        approvals={e.batch.id: First(e.pr.head_oid) for e in queue},
        cursors={bid: (p.head, DELIVERED, "read") for bid, p in live.items()},
        default_branch={r: "main" for r in set(repos.values())}, **kw,
    )  # fmt: skip


def _needs(actions: Sequence[Any]) -> list[str]:
    return [a.detail for a in actions if a.kind == "blocked"]


# ------------------------------------------------------------ the rule


def test_the_rule_serves_quiet_and_stealth_refuses_repo_naming_the_move() -> None:
    assert refusal(QUIET, "quiet") is None
    assert refusal(QUIET, "stealth") is None
    said = refusal(PLAIN, "repo") or ""
    assert MOVE in said and PLAIN in said and "`repo`" in said


@pytest.mark.parametrize(
    ("placement", "why"),
    [
        ("unread: settings.yaml: invalid placement", "settings.yaml: invalid placement"),
        ("unread clone: fetch failed", "fetch failed"),
        (None, "not read this pass"),
    ],
)
def test_an_unread_placement_is_refused_as_unread_never_as_repo(
    placement: str | None, why: str
) -> None:
    said = refusal(PLAIN, placement) or ""
    assert "unread" in said and why in said
    assert MOVE not in said and "placement `repo`" not in said


def test_read_placement_reads_a_plain_clone_as_repo(tmp_path: Path) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    assert read_placement(tmp_path) == "repo"


# ------------------------------------------------------------ the pure pass


def test_a_repo_repo_dispatches_nothing_plans_no_queue_and_is_one_need() -> None:
    batches = [_batch("p1", 1, PLAIN), _batch("p2", 2, PLAIN)]
    snap = _snap(batches, {"p1": "proposed", "p2": "pr-open"}, {"p1": PLAIN, "p2": PLAIN},
                 {PLAIN: "repo"})  # fmt: skip
    got = drive_pass(snap)
    assert not [a for a in got.actions if a.kind == "dispatch"]
    assert got.queues == ()
    needs = _needs(got.actions)
    assert len(needs) == 1 and MOVE in needs[0] and PLAIN in needs[0]
    assert got.summary.blocked == 1


def test_an_unread_placement_is_one_need_naming_the_reason() -> None:
    batches = [_batch("p1", 1, PLAIN)]
    snap = _snap(batches, {"p1": "proposed"}, {"p1": PLAIN},
                 {PLAIN: "unread: settings.yaml: bad"})  # fmt: skip
    got = drive_pass(snap)
    assert not [a for a in got.actions if a.kind == "dispatch"]
    needs = _needs(got.actions)
    assert len(needs) == 1 and "settings.yaml: bad" in needs[0] and MOVE not in needs[0]


def test_a_repo_the_pass_did_not_read_is_refused_as_unread_not_as_repo() -> None:
    batches = [_batch("p1", 1, PLAIN)]
    got = drive_pass(_snap(batches, {"p1": "proposed"}, {"p1": PLAIN}, {}))
    assert not [a for a in got.actions if a.kind == "dispatch"]
    needs = _needs(got.actions)
    assert len(needs) == 1 and "unread" in needs[0] and MOVE not in needs[0]


def test_the_boards_offline_pass_judges_no_placement_and_shows_its_own_needs() -> None:
    """The board's snapshot is built from the facts alone, with no clone: it read no
    placement, so it refuses none (it acts on nothing) and shows the Needs the driver would
    show past the gate. Only a driver pass, which reads each placement, refuses."""
    from dataclasses import replace

    batches = [_batch("p1", 1, PLAIN)]
    snap = replace(_snap(batches, {"p1": "proposed"}, {"p1": PLAIN}, {}), placements_read=False)
    got = drive_pass(snap)
    assert [a.batch for a in got.actions if a.kind == "dispatch"] == ["p1"]
    assert _needs(got.actions) == []


def test_a_healthy_board_needs_nothing_with_the_refusal_on() -> None:
    """End to end on the board: `fr triage overview` reads no clone, so no placement Need."""
    from fr.triage.render import render_overview

    from tests.unit.test_triage_board_views import _needs as board_needs
    from tests.unit.triage_board_fixtures import healthy

    assert board_needs(render_overview(*healthy())) == []


def test_a_scope_drives_its_quiet_repo_and_shows_one_need_for_the_repo_one() -> None:
    batches = [_batch("q1", 1, QUIET), _batch("q2", 2, QUIET, wave=2),
               _batch("p1", 3, PLAIN), _batch("p2", 4, PLAIN)]  # fmt: skip
    repos = {"q1": QUIET, "q2": QUIET, "p1": PLAIN, "p2": PLAIN}
    stages = {"q1": "proposed", "q2": "pr-open", "p1": "proposed", "p2": "pr-open"}
    got = drive_pass(_snap(batches, stages, repos, {QUIET: "quiet", PLAIN: "repo"}))
    assert [a.batch for a in got.actions if a.kind == "dispatch"] == ["q1"]
    assert [q.repo for q in got.queues] == [QUIET]
    needs = _needs(got.actions)
    assert len(needs) == 1 and PLAIN in needs[0] and MOVE in needs[0]


def test_a_repo_repo_with_only_settled_batches_says_nothing() -> None:
    batches = [_batch("q1", 1, QUIET), _batch("p1", 2, PLAIN)]
    repos = {"q1": QUIET, "p1": PLAIN}
    got = drive_pass(_snap(batches, {"q1": "proposed", "p1": "cancelled"}, repos,
                           {QUIET: "quiet", PLAIN: "repo"}))  # fmt: skip
    assert _needs(got.actions) == []


# ------------------------------------------------------------ dispatch and adopt


class _RefusedError(Exception):
    pass


def _ports(path: Path) -> Any:
    def fail(message: str, code: int = 2) -> Any:
        raise _RefusedError(message)

    def console(*a: Any, **k: Any) -> None:
        said.append(str(a[0]) if a else "")

    said: list[str] = []
    checkout = SimpleNamespace(path=path)
    return SimpleNamespace(
        fail=fail, console=console, said=said,
        open_checkout=lambda p, repo: checkout, make_checkout=lambda p: checkout,
        checkout_refusal=lambda p, repo: None,
    )  # fmt: skip


@pytest.mark.parametrize("yes", [True, False])
def test_the_preflight_refuses_a_repo_repo_naming_the_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, yes: bool
) -> None:
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: "repo")
    with pytest.raises(_RefusedError) as got:
        _placement_gate(_ports(tmp_path), tmp_path, PLAIN, yes=yes)
    assert MOVE in str(got.value)


def test_the_preflight_refuses_an_unread_placement_with_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: "unread: broken")
    with pytest.raises(_RefusedError) as got:
        _placement_gate(_ports(tmp_path), tmp_path, PLAIN, yes=True)
    assert "broken" in str(got.value) and MOVE not in str(got.value)


def test_the_preflight_lets_a_quiet_repo_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: "quiet")
    _placement_gate(_ports(tmp_path), tmp_path, QUIET, yes=True)


def test_dispatch_and_adopt_run_the_placement_gate_before_any_forge_call() -> None:
    """Both verbs refuse before the first forge client or claim write (R30)."""
    import inspect

    from fr.triage import batch_adopt, batch_dispatch

    for fn, before in ((batch_dispatch.dispatch_batch, "claim_env"),
                       (batch_adopt.adopt_batch, "make_client")):  # fmt: skip
        source = inspect.getsource(fn)
        assert "_placement_gate(" in source, fn.__name__
        assert source.index("_placement_gate(") < source.index(before), fn.__name__


@pytest.mark.parametrize("verb", ["dispatch", "adopt"])
def test_workflow_release_refuses_batch_entry_points_before_checkout(
    tmp_path: Path, verb: str
) -> None:
    from fr.triage.batch_adopt import adopt_batch
    from fr.triage.batch_dispatch import dispatch_batch
    from fr.triage.model import FACTS_SCHEMA, Facts, Judgements

    facts = Facts.model_validate(
        {
            "schema": FACTS_SCHEMA,
            "scope": QUIET,
            "kind": "repo",
            "repos": [QUIET],
            "collected_at": NOW.isoformat(),
            "issues": [],
            "config": {QUIET: {"queue": {"ci": "push", "release": "workflow"}}},
        }
    )
    batch = _batch("retired", 1, QUIET, launch={"runner": "fake"})
    judgements = Judgements.model_validate(
        {
            "schema": 3,
            "tiers": [{"n": 1, "title": "Now"}],
            "issues": {batch.ids[0]: {"tier": 1}},
            "batches": [batch],
        }
    )
    ports = _ports(tmp_path)

    def unexpected(*args: object) -> None:
        pytest.fail(f"{verb} tried to start work in a held repo")

    ports.open_checkout = ports.claim_env = ports.make_client = ports.load_runner = unexpected
    with pytest.raises(_RefusedError, match=r"release: train.*release: none.*nothing written"):
        if verb == "dispatch":
            dispatch_batch(tmp_path, facts, judgements, batch, yes=True, ports=ports)
        else:
            adopt_batch(tmp_path, facts, judgements, batch, tab="t", branch="feat/old",
                        yes=True, ports=ports)  # fmt: skip


# ------------------------------------------------------------ fr triage queue add


@pytest.mark.parametrize(
    ("placement", "said"),
    [("repo", MOVE), ("unread: no clone of it here", "no clone of it here")],
)
def test_queue_add_refuses_a_repo_off_the_served_placements_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, placement: str, said: str
) -> None:
    from tests.unit.test_triage_queue_cmd import FakeClient, _requests, _run, _state

    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()
    monkeypatch.setattr(placement_gate, "placement_here", lambda repo, **_kw: placement)

    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")

    assert code != 0 and said in out, out
    assert _requests(tmp_path) == []
    assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_queue_add_refuses_workflow_release_without_reading_the_pr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import json

    from tests.unit.test_triage_queue_cmd import REPO, FakeClient, _requests, _run, _state

    _state(tmp_path)
    facts = tmp_path / "facts.json"
    doc = json.loads(facts.read_text())
    doc["config"] = {REPO: {"queue": {"ci": "push", "release": "workflow"}}}
    facts.write_text(json.dumps(doc))
    client = FakeClient()

    def unexpected(*args: object) -> None:
        pytest.fail("queue add contacted the forge for a held repo")

    monkeypatch.setattr(client, "pr_view", unexpected)
    code, out = _run(monkeypatch, tmp_path, client, "add", "--pr", "10")
    assert code == 2 and "release: train" in out and "release: none" in out
    assert _requests(tmp_path) == []


def test_placement_here_is_unread_outside_a_clone_of_the_repo(tmp_path: Path) -> None:
    got = placement_gate.placement_here(PLAIN, tmp_path)
    assert got.startswith("unread: ") and PLAIN in got


def _clone_of(monkeypatch: pytest.MonkeyPatch, clones: dict[Path, tuple[str, str]]) -> None:
    """Each path of *clones* a clone of (origin, placement); any other path is in no clone."""

    def clone_at(start: Path) -> tuple[Path | None, str | None]:
        found = clones.get(Path(start))
        return (Path(start), found[0]) if found else (None, None)

    monkeypatch.setattr(placement_gate, "clone_at", clone_at)
    monkeypatch.setattr(placement_gate, "read_placement", lambda root: clones[Path(root)][1])


@pytest.mark.parametrize(
    ("origin", "placement", "said"),
    [
        (None, "quiet", None),  # the scope's clone of the PR's repo, quiet: served
        (None, "repo", MOVE),
        ("derio-net/other", "quiet", "not a clone of"),  # a clone of another repo: unread
    ],
)
def test_queue_add_reads_the_placement_of_the_repos_clone_named_by_checkout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    origin: str | None,
    placement: str,
    said: str | None,
) -> None:
    """p4-r9: `queue add` judges the placement of the PR's repo at the clone the driver would
    use (`--checkout REPO=PATH`, as `batch drive` takes it), wherever it runs: a quiet clone
    is served from a working directory in no clone, and only `repo` or an unread placement
    refuses."""
    from tests.unit.test_triage_queue_cmd import REPO, FakeClient, _requests, _run, _state

    state = tmp_path / "state"
    state.mkdir()
    _state(state)
    clone = tmp_path / "clone"
    clone.mkdir()
    _clone_of(monkeypatch, {clone: (origin or REPO, placement)})
    monkeypatch.chdir(tmp_path)  # in no clone: the working directory is not what is read

    code, out = _run(monkeypatch, state, FakeClient(), "add", "--pr", "10",
                     "--checkout", f"{REPO}={clone}")  # fmt: skip

    if said is None:
        assert code == 0, out
        assert len(_requests(state)) == 1
    else:
        assert code != 0 and said in out, out
        assert _requests(state) == []


def test_queue_add_with_no_clone_names_the_checkout_option(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from tests.unit.test_triage_queue_cmd import REPO, FakeClient, _requests, _run, _state

    _state(tmp_path)
    _clone_of(monkeypatch, {})
    monkeypatch.chdir(tmp_path)
    code, out = _run(monkeypatch, tmp_path, FakeClient(), "add", "--pr", "10")
    assert code != 0 and f"--checkout {REPO}=PATH" in out, out
    assert _requests(tmp_path) == []
