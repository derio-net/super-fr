"""The board and the driver read a repo's environments the same way (gates-and-queue R36a,
R36b; review p8-r4): `fr.triage.final_envs.read_final_envs` is the one reader, the driver
calls it on each repo's clone and the board on the clone its command runs in. Where the
board read nothing, its waiting line says so instead of guessing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fr.triage.batch_drive import queue_snapshot
from fr.triage.gated_merged import GatedInputs
from fr.triage.views import drive_snapshot
from fr.triage.wave_queue import plan_queue, states

from tests.unit.settings_repo import land_on_main, make_repo
from tests.unit.triage_board_fixtures import (
    DELIVERED,
    REPO,
    dispatch,
    facts,
    issue,
    j,
    judgements,
    pr,
)
from tests.unit.triage_board_fixtures import batch as mk_batch

PROD_OFF = {"staging": True, "prod": False}
NO_FINAL = GatedInputs(since={REPO: None})  # the window read: no final yet, every merge counts


def _world() -> Any:
    """Batch m (wave 1) merged and still holding `gate:tester@prod`; batch a (wave 2) open,
    approved, delivered and holding `gate:tester@prod` too."""
    merged = pr(10, "feat/batch-m", state="MERGED", merged_at="2026-10-02T11:00:00Z",
                labels=["gate:tester@prod"])  # fmt: skip
    open_ = pr(11, "feat/batch-a", labels=["approved-fr", "gate:tester@prod"], **DELIVERED)
    f = facts([issue(1, prs=[merged]), issue(2, prs=[open_])], schema=13,
              config={REPO: {"queue": {"ci": "push"}}}, gated_prs=[merged])  # fmt: skip
    jd = judgements(
        {"widgets#1": j(1), "widgets#2": j(1)},
        [mk_batch("m", [1], wave=1, events=[dispatch("m")]),
         mk_batch("a", [2], wave=2, events=[dispatch("a")])],
    )  # fmt: skip
    return f, jd


def _queue(snap: Any) -> Any:
    return queue_snapshot(snap, REPO)


def test_with_prod_holding_no_final_the_board_and_the_driver_both_admit_the_pr() -> None:
    f, jd = _world()
    board = drive_snapshot(f, jd, final_envs={REPO: PROD_OFF})
    assert board.final_envs == {REPO: PROD_OFF} and board.envs_unread == {}
    plan = plan_queue(_queue(board))
    assert "a" not in plan.waiting
    # the driver's snapshot carries the same read, from the same reader
    from dataclasses import replace

    driver = replace(board, final_envs={REPO: PROD_OFF}, envs_unread={})
    assert plan_queue(_queue(driver)).waiting == plan.waiting


def test_a_board_that_read_no_environments_says_so_on_the_waiting_line() -> None:
    f, jd = _world()
    board = drive_snapshot(f, jd, gated=NO_FINAL)  # no environments read
    qs = _queue(board)
    assert "a" in plan_queue(qs).waiting  # fail closed: every instance holds
    line = states(qs)["a"]
    assert line.startswith("waiting: gates of wave 1") and "tester@prod" in line
    assert "not read" in line


def test_with_no_list_read_every_instance_holds_and_nothing_is_said() -> None:
    f, jd = _world()
    board = drive_snapshot(f, jd, final_envs={REPO: None}, gated=NO_FINAL)  # read: lists none
    qs = _queue(board)
    assert "a" in plan_queue(qs).waiting and "not read" not in states(qs)["a"]


def test_the_one_reader_reads_a_clones_settings(tmp_path: Path) -> None:
    from fr.triage.final_envs import read_final_envs

    root = make_repo(tmp_path)
    assert read_final_envs(root) == (None, None)  # read: no list
    land_on_main(root, "schema: 4\nenvironments:\n  staging: {holds_final: true}\n"
                       "  prod: {holds_final: false}\n")  # fmt: skip
    assert read_final_envs(root) == (PROD_OFF, None)
    land_on_main(root, "schema: 4\nenvironments: [nope]\n")
    envs, why = read_final_envs(root)
    assert envs is None and why and "environments" in why


def test_the_driver_reads_environments_through_the_one_reader() -> None:
    import inspect

    from fr.triage import wave_driver_reads

    assert "read_final_envs(" in inspect.getsource(wave_driver_reads.ReadsMixin._final_envs)


def test_an_unreadable_clone_keeps_its_error_in_the_environments_read() -> None:
    """Lens l-errors-r6: the reason the clone could not be read is kept, not replaced."""
    from fr.triage import wave_driver_reads
    from fr.triage.gitseam import GitError

    class Stub:
        def _placement_of(self, repo: str) -> str:
            return "repo"

        def _fetched_reader(self, repo: str) -> object:
            raise GitError("fatal: couldn't find remote ref main")

    read, unread = wave_driver_reads.ReadsMixin._final_envs(Stub(), {"o/r"})  # type: ignore[arg-type]
    assert read == {} and "couldn't find remote ref main" in unread["o/r"]
