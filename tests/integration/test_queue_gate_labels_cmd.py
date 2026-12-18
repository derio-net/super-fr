"""The two ops gates through `fr triage batch drive` itself (spec 2026-12-09-gates-and-queue
R29c, R29g; 2026-11-19-wave-merge-queue R26).

Over the same real bare origin as `test_queue_drive_cmd.py`. A `gate:ops-pre` PR is no entry
until the pre-merge unit's `gate:ops-pre-passed` label is settled into a `queue_release` at
the patch-id it has; it then lands like any entry, and the wave drains with its post-merge
ops still owed: no train waits for them.
"""

from __future__ import annotations

from pathlib import Path

from fr.triage.model import (
    QueueLandEvent,
    QueueReleaseEvent,
    load_judgements,
)

from tests.integration.test_queue_drive_cmd import (  # noqa: F401 - fixtures
    Origin,
    QueueWorld,
    _closed_out_by_hand,
    _drive,
    _passes,
    queue_fixture,
    runner_fixture,
    world_fixture,
)


def _mark(origin: Origin, qw: QueueWorld, number: int, branch: str) -> None:
    """What stage 2 writes: the marker comment naming the head and patch-id it verified."""
    from fr.triage.approval import release_marker
    from fr.triage.gitseam import Checkout

    from tests.integration.test_queue_drive_cmd import _git

    _git(origin.clone, "fetch", "--quiet", "origin")
    head = origin.sha(f"refs/heads/{branch}")
    pid = Checkout(origin.clone).patch_id(head, "origin/main")
    qw.comments[number] = [
        {"association": "OWNER", "author": "operator", "id": 1, "body": release_marker(head, pid)}
    ]


def _events(tmp_path: Path, kind: type) -> list:
    return [e for q in load_judgements(tmp_path / "judgements.yaml").queues
            for e in q.events if isinstance(e, kind)]  # fmt: skip


def _landed(tmp_path: Path) -> list[list[str | None]]:
    return [[e.batch for e in land.entries] for land in _events(tmp_path, QueueLandEvent)]


def test_a_passed_ops_pre_pr_lands_and_the_queue_runs_on_with_its_post_merge_ops_owed(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    origin, qw, _ = queue
    _closed_out_by_hand(tmp_path)  # R15: nothing else keeps the wave open
    qw.prs[101]["labels"] = ["approved-fr", "gate:ops-pre", "gate:ops-post"]
    _passes(tmp_path, 5)
    # b1 is held by gate:ops-pre and no pass is settled: only b2 was queued and landed
    assert _landed(tmp_path) == [["b2"]] and _events(tmp_path, QueueReleaseEvent) == []

    qw.prs[101]["labels"] = ["approved-fr", "gate:ops-pre", "gate:ops-post", "gate:ops-pre-passed"]
    _passes(tmp_path, 1)
    assert _events(tmp_path, QueueReleaseEvent) == [], "a label with no unit marker is none"
    _mark(origin, qw, 101, "feat/batch-b1")
    _passes(tmp_path, 3)
    (release,) = _events(tmp_path, QueueReleaseEvent)
    assert release.entry.batch == "b1" and release.patch_id and release.head
    assert _landed(tmp_path) == [["b2"], ["b1"]], "the pass makes b1 an entry; it lands"
    _passes(tmp_path, 2)
    # R29g: gate:ops-post holds no merge; R28: the queue has no drain, and nothing halts it
    events = [e for q in load_judgements(tmp_path / "judgements.yaml").queues for e in q.events]
    assert not [e for e in events if e.kind in ("queue_halt", "queue_drain")], events
    assert _landed(tmp_path) == [["b2"], ["b1"]], "nothing lands twice"


def test_a_diff_that_changes_after_the_release_voids_it_and_removes_the_label(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    origin, qw, _ = queue
    qw.prs[101]["labels"] = ["approved-fr", "gate:ops-pre", "gate:ops-pre-passed"]
    # b2 goes first; stop before b1 builds by never letting it be ready: release, then change
    # the diff on its branch before the next pass settles anything further
    _mark(origin, qw, 101, "feat/batch-b1")
    _passes(tmp_path, 1)  # settles the release at the current diff
    (release,) = _events(tmp_path, QueueReleaseEvent)
    origin.branch("feat/batch-b1", {"b1.txt": "changed after the release\n"})
    qw.sync()
    _passes(tmp_path, 1)
    assert "gate:ops-pre-passed" not in qw.prs[101]["labels"], "the stale pass is removed"
    voids = [e for e in _events(tmp_path, QueueReleaseEvent) if e.voided]
    assert len(voids) == 1 and voids[0].head != release.head


def _planted(qw: QueueWorld, number: int, body: str, cid: int) -> None:
    """A marker a read-permission collaborator (`tri`) posted (lens l-errors-r1)."""
    qw.trust_perms = {"tri": "read"}
    qw.comments[number] = [*qw.comments.get(number, []),
                           {"association": "COLLABORATOR", "author": "tri", "id": cid,
                            "body": body}]  # fmt: skip


def test_a_release_marker_by_a_read_collaborator_is_said_once_and_releases_nothing(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """Lens l-errors-r1 on the driver's release settle: the marker is dropped for its author,
    and the pass says so, naming the login, its permission and the remedy, once."""
    from fr.triage.approval import release_marker

    origin, qw, _ = queue
    qw.prs[101]["labels"] = ["approved-fr", "gate:devops", "fr-queue:release"]
    _planted(qw, 101, release_marker(origin.sha("refs/heads/feat/batch-b1"), "ab"), 7)
    (out,) = _passes(tmp_path, 1)
    assert _events(tmp_path, QueueReleaseEvent) == []
    line = "a gate:ops-pre-passed marker comment by tri is not counted: tri holds read permission"
    assert out.count(line) == 1, out
    assert "run `fr ops gate` for its run so the stage writes its own" in out
