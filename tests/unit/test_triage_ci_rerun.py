"""The wave driver re-runs a cancelled-only gate once before it hands a PR back red (spec
2026-11-30-batch-driver-resilience R10-R14, super-fr#1837)."""

from __future__ import annotations

from typing import Any

import pytest
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.triage.batch_drive_types import Action
from fr.triage.ci_rerun import RerunMemo, RerunVerdict, execute, read_verdict, rerun_verdict

GATES = ["ci-ok"]
CI = ".github/workflows/ci.yml"


def check(
    name: str,
    conclusion: str,
    run_id: int = 1,
    attempt: int = 1,
    status: str = "completed",
    event: str = "pull_request",
    path: str = CI,
) -> dict[str, Any]:
    return {
        "name": name,
        "workflow": "CI",
        "status": status,
        "conclusion": conclusion if status == "completed" else "",
        "url": "",
        "base_sha": "",
        "run_id": run_id,
        "run_event": event,
        "run_path": path,
        "run_conclusion": "",
        "run_attempt": attempt,
    }


CANCELLED_ONLY = [check("ci-ok", "failure"), check("test", "cancelled")]


# --- the pure decision (R11, R13) ------------------------------------------------------


def test_a_failing_gate_with_a_cancelled_sibling_is_rerun() -> None:
    assert rerun_verdict(CANCELLED_ONLY, GATES) == RerunVerdict("rerun", (1,))


def test_a_real_failure_beside_it_is_red() -> None:
    checks = [*CANCELLED_ONLY, check("lint", "failure")]
    assert rerun_verdict(checks, GATES).kind == "red"


def test_a_non_gate_failing_check_is_red() -> None:
    assert rerun_verdict([check("lint", "failure"), check("test", "cancelled")], GATES).kind == (
        "red"
    )


def test_attempt_two_finished_is_red() -> None:
    checks = [check("ci-ok", "failure", attempt=2), check("test", "cancelled", attempt=2)]
    assert rerun_verdict(checks, GATES).kind == "red"


def test_attempt_two_running_waits() -> None:
    checks = [
        check("ci-ok", "failure", attempt=2),
        check("test", "", attempt=2, status="in_progress"),
    ]
    assert rerun_verdict(checks, GATES) == RerunVerdict("wait")


def test_an_unfinished_run_at_attempt_one_is_red_not_rerun() -> None:
    checks = [*CANCELLED_ONLY, check("slow", "", status="in_progress")]
    assert rerun_verdict(checks, GATES).kind == "red"
    going = [{**c, "run_status": "in_progress"} for c in checks]  # as the forge says it (d-r12)
    assert rerun_verdict(going, GATES).kind == "red"


def test_no_cancelled_sibling_is_red() -> None:
    assert rerun_verdict([check("ci-ok", "failure"), check("test", "success")], GATES).kind == (
        "red"
    )


@pytest.mark.parametrize(
    ("event", "path"),
    [("push", CI), ("pull_request", ".github/workflows/other.yml")],
)
def test_a_run_fr_may_not_rerun_is_red(event: str, path: str) -> None:
    checks = [
        check("ci-ok", "failure", event=event, path=path),
        check("test", "cancelled", event=event, path=path),
    ]
    assert rerun_verdict(checks, GATES).kind == "red"


def test_gates_from_required_checks_when_none_declared() -> None:
    checks = [check("build", "failure"), check("test", "cancelled")]
    assert rerun_verdict(checks, ["build"]) == RerunVerdict("rerun", (1,))
    assert rerun_verdict(checks, []).kind == "red"  # no gate named: nothing is re-run


def test_two_runs_both_cancelled_only_are_both_rerun() -> None:
    checks = [
        *CANCELLED_ONLY,
        check("other-gate", "failure", run_id=2),
        check("test", "cancelled", run_id=2),
    ]
    assert rerun_verdict(checks, ["ci-ok", "other-gate"]) == RerunVerdict("rerun", (1, 2))


def test_one_run_not_cancelled_only_makes_the_head_red() -> None:
    checks = [
        *CANCELLED_ONLY,
        check("other-gate", "failure", run_id=2),
        check("test", "success", run_id=2),
    ]
    assert rerun_verdict(checks, ["ci-ok", "other-gate"]).kind == "red"


def test_a_gate_whose_run_is_still_going_waits_though_every_check_finished() -> None:
    """Review d-r10: a re-run's last job is done and its new gate has not started, so the
    commit still shows the first attempt's gate, under the run's own status."""
    checks = [
        {**check("ci-ok", "failure", attempt=2), "run_status": "in_progress"},
        {**check("test", "success", attempt=2), "run_status": "in_progress"},
    ]
    assert rerun_verdict(checks, GATES) == RerunVerdict("wait")
    ended = [{**c, "run_status": "completed"} for c in checks]
    assert rerun_verdict(ended, GATES).kind == "red"


def test_a_red_read_while_the_run_goes_on_is_not_kept_as_final() -> None:
    going = [{**c, "run_status": "in_progress"} for c in CANCELLED_ONLY]
    client, memo, said = Client([*going, check("lint", "failure")]), RerunMemo(), []
    assert _read(client, memo, said) == RerunVerdict("red")
    _read(client, memo, said)
    assert client.reads == ["h1", "h1"]


# --- the read (R14) ---------------------------------------------------------------------


class Client:
    def __init__(self, checks: list[dict[str, Any]], *, read: Exception | None = None,
                 rerun: Exception | None = None) -> None:  # fmt: skip
        self.checks, self.read_error, self.rerun_error = checks, read, rerun
        self.reads: list[str] = []
        self.reruns: list[int] = []

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        self.reads.append(sha)
        if self.read_error is not None:
            raise self.read_error
        return self.checks

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        if self.rerun_error is not None:
            raise self.rerun_error
        self.reruns.append(run_id)


def _read(client: Client, memo: RerunMemo, said: list[str], head: str = "h1") -> Any:
    return read_verdict(client, "o/r", head, lambda: GATES, memo, said.append)


def test_the_read_fills_rerun_for_a_failing_unhanded_head() -> None:
    client, said = Client(CANCELLED_ONLY), []
    assert _read(client, RerunMemo(), said) == RerunVerdict("rerun", (1,))
    assert client.reads == ["h1"]


def test_a_head_already_handed_back_is_not_read() -> None:
    client, memo = Client(CANCELLED_ONLY), RerunMemo()
    assert read_verdict(client, "o/r", "h1", lambda: GATES, memo, print, handed=True) is None
    assert client.reads == []


def test_a_finished_verdict_is_not_read_again_for_the_same_head_and_attempt() -> None:
    finished = [check("ci-ok", "failure", attempt=2), check("test", "cancelled", attempt=2)]
    client, memo, said = Client(finished), RerunMemo(), []
    assert _read(client, memo, said) == RerunVerdict("red")
    assert _read(client, memo, said) == RerunVerdict("red")
    assert client.reads == ["h1"]


@pytest.mark.parametrize(
    "error", [GhError("boom"), UnsupportedForgeOperation("commit_checks", "gitlab")]
)
def test_a_refused_read_falls_back_to_red_and_is_said_once(error: Exception) -> None:
    client, memo, said = Client([], read=error), RerunMemo(), []
    assert _read(client, memo, said) is None
    assert _read(client, memo, said) is None
    assert len(said) == 1
    assert "h1"[:12] in said[0]


def test_a_gate_list_that_cannot_be_read_falls_back_to_red() -> None:
    def broken() -> list[str]:
        raise GhError("no gates")

    said: list[str] = []
    assert (
        read_verdict(Client(CANCELLED_ONLY), "o/r", "h1", broken, RerunMemo(), said.append) is None
    )
    assert len(said) == 1


# --- the executor (R12, R14) ------------------------------------------------------------


def _action(*runs: int) -> Action:
    return Action("ci-rerun", "b1", "re-run", pr=7, head="h1" * 6, runs=runs)


def test_the_executor_reruns_each_run_and_says_so() -> None:
    client, said = Client([]), []
    assert execute(client, "o/r", _action(1, 2), said.append, RerunMemo()) is True
    assert client.reruns == [1, 2]
    assert len(said) == 2
    assert "PR #7" in said[0] and "run 1" in said[0] and "cancelled" in said[0]


@pytest.mark.parametrize(
    "error", [GhError("403"), UnsupportedForgeOperation("rerun_failed_jobs", "gitlab")]
)
def test_a_refused_rerun_is_said_once_and_the_next_pass_hands_back(error: Exception) -> None:
    client, memo, said = Client(CANCELLED_ONLY, rerun=error), RerunMemo(), []
    action = _action(1)
    assert execute(client, "o/r", action, said.append, memo) is False  # nothing escapes
    assert len(said) == 1
    # the next pass reads no more and plans no re-run: the head is red
    assert read_verdict(client, "o/r", action.head, lambda: GATES, memo, said.append) == (
        RerunVerdict("red")
    )
    assert client.reads == []


def test_a_run_re_run_already_waits_instead_of_being_re_run_again() -> None:
    client, memo, said = Client(CANCELLED_ONLY), RerunMemo(), []
    action = _action(1)
    assert execute(client, "o/r", action, said.append, memo) is True
    # the forge still shows attempt 1 for a moment: the head waits, never a second re-run
    verdict = read_verdict(client, "o/r", action.head, lambda: GATES, memo, said.append)
    assert verdict == RerunVerdict("wait")


# --- the driver's read (R14) ------------------------------------------------------------


def _driver(client: Client, said: list[str]) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(
        path_of=lambda repo: None,
        _rerun_memo=RerunMemo(),
        ports=SimpleNamespace(say=said.append),
    )


def _failing(**kw: Any) -> Any:
    from fr.triage.batch_drive_types import LivePr

    return LivePr(number=7, state="OPEN", draft=False, head="h" * 40, checks="failing",
                  base="main", **kw)  # fmt: skip


def test_the_driver_fills_rerun_only_for_a_failing_unhanded_head() -> None:
    from fr.triage.wave_driver_reads import ReadsMixin

    client = Client(CANCELLED_ONLY)
    client.required_check_names = lambda repo, base: GATES  # type: ignore[attr-defined]
    driver = _driver(client, [])
    read = ReadsMixin._cancelled_only
    assert read(driver, client, "o/r", _failing(), False).rerun == RerunVerdict("rerun", (1,))
    assert read(driver, client, "o/r", _failing(), True).rerun is None
    from dataclasses import replace

    assert read(driver, client, "o/r", replace(_failing(), checks="green"), False).rerun is None


# --- review fixes (phase 3) -------------------------------------------------------------


def test_a_red_read_of_an_unsettled_run_is_not_final() -> None:
    """p3-r1: red over a run still going is not memoised; once it settles cancelled-only, the
    head is re-run."""
    busy = [check("ci-ok", "failure"), check("test", "", status="in_progress")]
    client, memo, said = Client(busy), RerunMemo(), []
    assert _read(client, memo, said).kind == "red"
    client.checks = CANCELLED_ONLY
    assert _read(client, memo, said) == RerunVerdict("rerun", (1,))
    assert client.reads == ["h1", "h1"]


def test_a_live_read_with_no_failing_gate_is_not_final() -> None:
    """p3-r1: collected facts said failing, the live checks show no failing gate yet."""
    client, memo, said = Client([check("ci-ok", "", status="queued")]), RerunMemo(), []
    assert _read(client, memo, said).kind == "red"
    assert ("o/r", "h1") not in memo.red


def test_the_wait_after_a_rerun_is_bounded() -> None:
    """p3-r2: a re-run the forge never shows is handed back after RERUN_SHOWN_S, said once."""
    from fr.triage.ci_rerun import RERUN_SHOWN_S

    client, memo, said = Client(CANCELLED_ONLY), RerunMemo(), []
    action = _action(1)
    assert execute(client, "o/r", action, said.append, memo, clock=lambda: 0.0)
    read = lambda at: read_verdict(  # noqa: E731
        client, "o/r", action.head, lambda: GATES, memo, said.append, clock=lambda: at
    )
    assert read(60.0) == RerunVerdict("wait")
    assert read(RERUN_SHOWN_S + 1.0) == RerunVerdict("red")
    assert read(RERUN_SHOWN_S + 2.0) == RerunVerdict("red")
    assert sum("never showed" in line for line in said) == 1


def test_an_already_running_refusal_waits_instead_of_handing_back() -> None:
    """p3-r2: after a restart lost the memo, the forge refuses a second re-run as already
    running: that is a wait, never a red hand-back."""
    client = Client(CANCELLED_ONLY, rerun=GhError("HTTP 403: This workflow is already running"))
    memo, said = RerunMemo(), []
    action = _action(1)
    assert execute(client, "o/r", action, said.append, memo) is True  # a re-run is going
    assert action.head and ("o/r", action.head) not in memo.red
    verdict = read_verdict(client, "o/r", action.head, lambda: GATES, memo, said.append)
    assert verdict == RerunVerdict("wait")
    assert any("already re-running" in line for line in said)


# --- a queue combination's run (super-fr#1816) ------------------------------------------


def _pushed() -> list[dict[str, Any]]:
    """`ci.yml` on a push to `fr-queue/**`: its gate failed only because a job was cancelled."""
    return [check("ci-ok", "failure", event="push"), check("test", "cancelled", event="push")]


def test_a_push_run_is_rerun_only_for_a_caller_that_asks_for_push_runs() -> None:
    assert rerun_verdict(_pushed(), GATES).kind == "red"
    assert rerun_verdict(_pushed(), GATES, event="push") == RerunVerdict("rerun", (1,))
    assert rerun_verdict(CANCELLED_ONLY, GATES, event="push").kind == "red"
