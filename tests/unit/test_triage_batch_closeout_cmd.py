"""`fr triage batch closeout [<id>...] [--yes]` (spec 2026-10-14-exit-gates R15, §E).

The verb over the drive tests' in-memory forge (`World`) and clone (`DriveCheckout`):
the default branch's read (`closeout_read`) and the scratch worktree are faked, so no
git, `fr` process or network is reached.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.triage import wave_driver_snapshot
from fr.triage.ledger import CloseoutRead
from fr.triage.model import load_judgements
from typer.testing import CliRunner

from tests.unit.test_triage_batch_closeout import FakeTree
from tests.unit.test_triage_batch_drive_cmd import (
    NOW,
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _sandbox,  # noqa: F401 - the drive tests' autouse sandbox
    _state,
    checkout_fixture,  # noqa: F401 - registered as `checkout`
    world_fixture,  # noqa: F401 - registered as `world`
)

BRANCH = "chore/closeout-2026-10-02-1"


@pytest.fixture(name="tree")
def tree_fixture(monkeypatch: pytest.MonkeyPatch, checkout: DriveCheckout) -> FakeTree:
    tree = FakeTree()
    monkeypatch.setattr(checkout, "add_worktree", lambda where, ref: tree, raising=False)
    tree.start_branch = lambda branch: None  # type: ignore[attr-defined]
    return tree


def _reads(monkeypatch: pytest.MonkeyPatch, by_branch: dict[str, CloseoutRead]) -> None:
    def fake(checkout: object, ref: str, branch: str, repo: str) -> CloseoutRead:
        return by_branch.get(branch, CloseoutRead(f"r-{branch}"))

    # both readers: the command module's and the moved snapshot's (spec R9)
    monkeypatch.setattr(triage_batch_cmd, "closeout_read", fake)
    monkeypatch.setattr(wave_driver_snapshot, "closeout_read", fake)


def _landed(world: World, tmp_path: Path, *bids: str) -> Path:
    batches = []
    for i, bid in enumerate(bids, 1):
        world.issues[i] = "closed"
        world.pr(100 + i, f"feat/batch-{bid}", [i], state="MERGED",
                 merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
        batches.append(_batch(bid, i, events=_dispatch_event(bid)))
    return _state(tmp_path, world, *batches)


def _label_merged(target: Path, number: int, labels: list[str]) -> None:
    """The merged PR's labels as a collect reads them (the gate ledger, R14)."""
    path = target / "facts.json"
    raw = json.loads(path.read_text("utf-8"))
    for issue in raw["issues"]:
        for pr in issue["prs"]:
            if pr["number"] == number:
                pr["labels"] = labels
    path.write_text(json.dumps(raw), "utf-8")


def _closeout(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "batch", "closeout", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, result.output


def _closeouts(tmp_path: Path) -> dict[str, list[Any]]:
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    return {b.id: [e for e in b.events if e.kind == "closeout"] for b in batches}


def test_without_yes_the_verb_prints_every_batchs_steps_and_writes_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1", "b2")

    code, out = _closeout(tmp_path)

    assert code == 0, out
    assert BRANCH in out
    assert "b1: fr archive --branch feat/batch-b1 --no-issues" in out
    assert "b2: fr archive --branch feat/batch-b2 --no-issues" in out
    assert tree.calls == [] and _closeouts(tmp_path) == {"b1": [], "b2": []}


def test_with_yes_one_pr_closes_out_every_batch_on_the_shared_branch(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {"feat/batch-b2": CloseoutRead(None)})  # b2: a debug batch, no run
    _landed(world, tmp_path, "b1", "b2")

    code, out = _closeout(tmp_path, "--yes")

    assert code == 0, out
    assert [c for c in world.calls if c.startswith("pr_create")] == [f"pr_create {BRANCH} -> main"]
    events = _closeouts(tmp_path)
    assert [e.archive for e in events["b1"]] == [BRANCH] and events["b1"][
        0
    ].run == "r-feat/batch-b1"
    assert [e.archive for e in events["b2"]] == [BRANCH] and events["b2"][0].run is None


def test_a_held_batch_is_named_gets_no_event_and_the_verb_exits_1(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    tree.codes[("archive", "feat/batch-b2")] = 2
    _landed(world, tmp_path, "b1", "b2")

    code, out = _closeout(tmp_path, "--yes")

    assert code == 1
    assert "b2: held" in out
    assert [len(v) for v in _closeouts(tmp_path).values()] == [1, 0]


def test_a_gated_batch_is_not_closed_out(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _label_merged(_landed(world, tmp_path, "b1", "b2"), 102, ["gate:tester"])

    code, out = _closeout(tmp_path)

    assert code == 0, out
    assert "b1: fr archive" in out and "b2: fr" not in out


def test_naming_a_batch_that_is_not_owed_a_closeout_is_refused(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    code, out = _closeout(tmp_path, "nope")
    assert code == 2 and "nope" in out


def test_a_passed_gate_records_outcomes_and_its_pr_closes_its_rows_issues_not_a_narrowed_one(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    from fr.triage.batch_closeout import closes_from_body
    from fr.triage.batch_drive import GatedRow

    rows = (GatedRow("r", "tester", True, (f"{REPO}#7", f"{REPO}#8")),)
    _reads(monkeypatch, {"feat/batch-b1": CloseoutRead("r1", (1,), rows, (f"{REPO}#8",))})
    _label_merged(_landed(world, tmp_path, "b1"), 101, ["gate:tester-passed"])
    world.comments[101] = [
        {
            "body": "<!-- fr:gate-pass tester -->\npassed",
            "id": 55,
            "author": "operator",
            "association": "OWNER",
        }
    ]

    code, out = _closeout(tmp_path, "--yes")

    assert code == 0, out
    outcome = next(c for c in tree.calls if c[0] == "closeout")
    assert outcome[-1] == f"https://github.com/{REPO}/pull/101#issuecomment-55"
    (pr,) = [p for p in world.prs.values() if p["head_ref"] == BRANCH]
    assert closes_from_body(pr["body"]) == (f"{REPO}#7",)  # p6-r8: closed by the merge


def _holds(tmp_path: Path) -> dict[str, list[Any]]:
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    return {b.id: [(e.item, e.reason) for e in b.events if e.kind == "closeout_hold"]  # type: ignore[union-attr]
            for b in batches}  # fmt: skip


def test_p6_r2_a_held_batch_gets_a_durable_hold_and_the_pr_carries_only_the_rest(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    tree.codes[("archive", "feat/batch-b2")] = 2
    _landed(world, tmp_path, "b1", "b2")

    code, _ = _closeout(tmp_path, "--yes")

    assert code == 1
    item = f"{REPO}/run/closeout-2026-10-02-1"
    holds = _holds(tmp_path)
    assert holds["b1"] == [] and [i for i, _ in holds["b2"]] == [item]
    judgements = load_judgements(tmp_path / "judgements.yaml")
    (marker,) = judgements.closeouts
    assert (marker.branch, marker.item, marker.pr) == (BRANCH, item, 200)
    # once that close-out merged: b2 is never collected again; naming it retries it
    from fr.triage.batch import save_closeouts

    save_closeouts(tmp_path / "judgements.yaml", [marker.model_copy(update={"merged": True})],
                   read=[marker])  # fmt: skip
    code, out = _closeout(tmp_path)
    assert "nothing to close out" in out
    code, out = _closeout(tmp_path, "b2")
    assert code == 0 and "b2: fr archive" in out


def test_p6_r4_an_unreadable_batch_is_held_with_its_reason_and_the_rest_close_out(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    from fr.triage.errors import TriageError

    def _read(checkout: Any, ref: str, branch: str, repo: str) -> CloseoutRead:
        if branch == "feat/batch-b2":
            raise TriageError("the exit of run r2 cannot be read")
        return CloseoutRead("r1")

    monkeypatch.setattr(triage_batch_cmd, "closeout_read", _read)
    monkeypatch.setattr(wave_driver_snapshot, "closeout_read", _read)  # R9
    _landed(world, tmp_path, "b1", "b2")

    code, out = _closeout(tmp_path, "--yes")

    assert code == 1, out
    assert [len(v) for v in _closeouts(tmp_path).values()] == [1, 0]
    ((_, reason),) = _holds(tmp_path)["b2"]
    assert "cannot be read" in reason and "run r2" in reason


def test_p6_r9_a_rerun_on_a_branch_with_its_own_pr_resumes_and_records_the_anchor(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1", "b2")
    world.pr(300, BRANCH, [], body="<!-- fr:closeout-members zz -->")  # pushed, then a crash
    checkout.status["sha-300"] = frozenset({f"D\t{ARTIFACT_ROOT}/runs/r.yaml"})

    code, out = _closeout(tmp_path, "--yes", "--branch", BRANCH)

    assert code == 0, out
    assert "resumed PR #300" in out and tree.calls == []  # nothing re-run, nothing re-pushed
    (marker,) = load_judgements(tmp_path / "judgements.yaml").closeouts
    # p6b-r3: membership recomputed (planned ∩ owed), never read from the body's "zz"
    assert (marker.head, marker.members, marker.files) == (
        "sha-300", ["b1", "b2"], [f"D\t{ARTIFACT_ROOT}/runs/r.yaml"])  # fmt: skip


def test_p6b_r3_a_rerun_never_resumes_a_pr_that_is_not_the_repos_own(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Attack: a fork opens a PR on the predictable branch name before the verb runs."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    world.pr(300, BRANCH, [], cross_repo=True, author="mallory")

    code, out = _closeout(tmp_path, "--yes", "--branch", BRANCH)

    assert code == 2 and "PR #300" in out and "not the repo's own" in " ".join(out.split())
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []


def test_p6b_r6_a_verb_that_fails_after_its_marker_closes_it(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Attack: make the verb die mid-run (here, the forge refuses the PR): the repo must
    not stay wedged behind an open marker that no PR will ever finish."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    world.refuse_create = "HTTP 422"

    code, _ = _closeout(tmp_path, "--yes")

    assert code != 0
    (marker,) = load_judgements(tmp_path / "judgements.yaml").closeouts
    assert marker.closed


def _open_marker(tmp_path: Path, planned: list[str]) -> None:
    from fr.triage.batch import save_closeouts
    from fr.triage.model import CollectedCloseout

    item = f"{REPO}/run/closeout-2026-10-02-1"
    marker = CollectedCloseout(repo=REPO, item=item, branch=BRANCH, at=NOW, runner="fake",
                               planned=planned)  # fmt: skip
    save_closeouts(tmp_path / "judgements.yaml", [marker], read=[])


def test_p6b_r7_a_hand_run_while_a_closeout_is_under_way_is_refused(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Attack: a second, hand-run close-out of the same batches while the driver's runs:
    two PRs archiving the same plans."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1", "b2")
    _open_marker(tmp_path, ["b1"])

    for args in ((), ("b1",), ("b2",)):
        code, out = _closeout(tmp_path, *args, "--yes")
        said = " ".join(out.split())
        assert (
            code == 2 and f"closeout-2026-10-02-1 is under way ({BRANCH}, not yet pushed)" in said
        )
    assert tree.calls == []


def test_p6b_r8_a_branch_that_is_not_a_collected_close_out_branch_is_refused(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Attack: `--branch main` (or a batch branch) would push the archive over it."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    for branch in ("main", "feat/batch-b1", "chore/closeout-x"):
        code, out = _closeout(tmp_path, "--yes", "--branch", branch)
        assert code == 2 and "not a collected close-out branch" in " ".join(out.split())
    assert tree.calls == [] and load_judgements(tmp_path / "judgements.yaml").closeouts == []


def test_p6b_r9_a_transient_git_failure_never_becomes_a_durable_hold(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Attack: a network blip while reading b2 must not park it for good."""
    from fr.triage.gitseam import GitError

    def _read(checkout: Any, ref: str, branch: str, repo: str) -> CloseoutRead:
        if branch == "feat/batch-b2":
            raise GitError("`git show` timed out")
        return CloseoutRead("r1")

    monkeypatch.setattr(triage_batch_cmd, "closeout_read", _read)
    monkeypatch.setattr(wave_driver_snapshot, "closeout_read", _read)  # R9
    _landed(world, tmp_path, "b1", "b2")

    code, out = _closeout(tmp_path, "--yes")

    assert code == 1, out
    assert _holds(tmp_path)["b2"] == []  # still owed: the next run takes it
    code, out = _closeout(tmp_path)
    assert "nothing to close out" in out or "b2: fr archive" in out


def test_gh1496_the_markers_own_session_re_records_a_handed_back_head(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """The close-out recorded at head A, was handed back, and its session pushed head B:
    `--branch <its branch> --yes` records B (members, diff, closes), never 'nothing to
    close out'."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1", "b2")
    world.pr(300, BRANCH, [])
    archive = frozenset({f"D\t{ARTIFACT_ROOT}/runs/r.yaml"})
    checkout.status["sha-300"] = archive
    code, out = _closeout(tmp_path, "--yes", "--branch", BRANCH)
    assert code == 0 and "resumed PR #300" in out, out
    assert {b: len(e) for b, e in _closeouts(tmp_path).items()} == {"b1": 1, "b2": 1}
    world.prs[300]["head_oid"] = "sha-301"  # the session's rebased fix
    checkout.status["sha-301"] = archive | {f"A\t{ARTIFACT_ROOT}/implemented/runs/r.yaml"}

    code, out = _closeout(tmp_path, "--yes", "--branch", BRANCH)

    assert code == 0, out
    assert "nothing to close out" not in out and "at sha-301" in out
    (marker,) = load_judgements(tmp_path / "judgements.yaml").closeouts
    assert (marker.head, marker.members) == ("sha-301", ["b1", "b2"])
    assert f"A\t{ARTIFACT_ROOT}/implemented/runs/r.yaml" in marker.files
    assert {b: len(e) for b, e in _closeouts(tmp_path).items()} == {"b1": 1, "b2": 1}


def test_gh1496_another_markers_batches_stay_closed_out(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Only the resuming marker's OWN planned batches are re-recorded."""
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    world.pr(300, BRANCH, [])
    checkout.status["sha-300"] = frozenset({f"D\t{ARTIFACT_ROOT}/runs/r.yaml"})
    assert _closeout(tmp_path, "--yes", "--branch", BRANCH)[0] == 0

    code, out = _closeout(tmp_path, "--yes")  # no --branch: not that marker's session

    assert code == 0 and "nothing to close out" in out, out
    (marker,) = load_judgements(tmp_path / "judgements.yaml").closeouts
    assert marker.head == "sha-300"


def test_gh1569_a_branch_retry_on_an_ended_closeout_is_refused_with_the_retry_command(
    tmp_path: Path, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A held close-out's marker is closed: reusing its branch would put a new PR on a
    closed marker, which the driver reads as closed and reopened (and collects again)."""
    from fr.triage.batch import save_closeouts
    from fr.triage.model import CollectedCloseout

    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    item = f"{REPO}/run/closeout-2026-10-02-1"
    ended = CollectedCloseout(repo=REPO, item=item, branch=BRANCH, at=NOW, runner="fake",
                              planned=["b1"], closed=True)  # fmt: skip
    save_closeouts(tmp_path / "judgements.yaml", [ended], read=[])

    code, out = _closeout(tmp_path, "b1", "--branch", BRANCH, "--yes")

    assert code == 2, out
    assert "fr triage batch closeout b1 --yes" in " ".join(out.split())
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == [ended]
    assert tree.calls == [] and 300 not in world.prs


def test_gh1496_the_hand_back_brief_asks_for_a_rebase_never_a_merge() -> None:
    """A merged-in base puts a second commit past the base, which the trust anchor
    (exit-gates R15 (3)) never merges unapproved: the brief asks for what can merge."""
    from fr.triage.batch_closeout import handback_brief

    brief = handback_brief(pr=900, branch=BRANCH, base="main", checks=("lint",))
    flat = " ".join(brief.split())
    assert "rebase its commits onto origin/main" in flat and "--force-with-lease" in flat
    assert "merge origin/main in," not in flat
    assert f"fr triage batch closeout --branch {BRANCH} --yes" in flat
