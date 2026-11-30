"""`fr pr settle` requests CI on a cancelled gate (spec 2026-11-29-run-state-ci-cost R9).

The engine stays pure: the poll asks the injected request once, when the read is the
`cancelled` hint, and passes what it did to `evaluate`, which changes only the hint.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.ci_request import CiRequestError, RequestReport
from fr.settle.evaluate import evaluate, stranded_cancelled
from fr.settle.model import CiRequestNote
from fr.settle.read import ci_requester

from tests.unit.test_settle_evaluate import NOW, OLD, _check, _modes, _view
from tests.unit.test_settle_poll import Clock, ReadOnlyForge, _settle

CANCELLED = [_check("ci-ok", "cancel"), _check("lint", "pass")]


def _eval(note: CiRequestNote | None) -> Any:
    return evaluate(
        _view(), CANCELLED, ["ci-ok"], _modes(),
        ci_none=False, head_committed_at=OLD, now=NOW, ci_request=note,
    )  # fmt: skip


def test_a_request_that_changed_something_is_pending_and_says_so() -> None:
    v = _eval(CiRequestNote(label="ci:run", changed=True, did="re-run 5 started"))
    assert v.ci_state == "pending" and v.exit_code == 75
    assert "fr requested CI (re-run 5 started)" in v.lines[1]


def test_a_request_that_changed_nothing_names_the_label_and_request_ci() -> None:
    v = _eval(CiRequestNote(label="ci:run", changed=False, did="nothing changed"))
    assert v.ci_state == "pending" and v.exit_code == 75
    assert "ci:run" in v.lines[1] and "fr pr request-ci" in v.lines[1]


def test_no_request_keeps_todays_advice_byte_for_byte() -> None:
    v = _eval(None)
    assert v.lines[1] == (
        "ci (fix, default): pending — cancelled with no newer run: ci-ok; re-run the workflow "
        "(the PR's checks page), then run `fr pr settle` again"
    )


def test_stranded_cancelled_is_the_cancelled_hint_only() -> None:
    assert stranded_cancelled(_view(), CANCELLED, ["ci-ok"], ci_none=False)
    running = [_check("ci-ok", "cancel"), _check("lint", "pending")]
    assert not stranded_cancelled(_view(), running, None, ci_none=False)
    assert not stranded_cancelled(_view(), [_check("ci-ok", "pass")], None, ci_none=False)


class _Asked:
    def __init__(self, note: CiRequestNote | None) -> None:
        self.note, self.calls = note, 0

    def __call__(self) -> CiRequestNote | None:
        self.calls += 1
        return self.note


def test_the_poll_requests_once_and_keeps_polling_after_a_change() -> None:
    forge = ReadOnlyForge(
        [(_view(), CANCELLED), (_view(), CANCELLED), (_view(), [_check("ci-ok", "pass")])]
    )
    clock = Clock()
    asked = _Asked(CiRequestNote(label="ci:run", changed=True, did="label added"))

    v = _settle(forge, clock, _modes(), request=asked)

    assert asked.calls == 1
    assert v.ci_state == "green" and v.exit_code == 0


def test_the_poll_never_requests_on_a_green_read() -> None:
    asked = _Asked(None)
    _settle(ReadOnlyForge([(_view(), [_check("ci-ok", "pass")])]), Clock(), _modes(), request=asked)
    assert asked.calls == 0


def test_the_requester_reads_nothing_without_a_declared_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fr.run.ci_evidence.declared_request_label", lambda root: None)

    def never(*a: Any, **kw: Any) -> RequestReport:
        raise AssertionError("requested without a label")

    assert ci_requester(tmp_path, object(), 7, never)() is None


@pytest.mark.parametrize(
    ("outcome", "changed"),
    [(RequestReport(label="added", rerun=5), True), (RequestReport(label="present"), False),
     (RequestReport(label="added"), False), (CiRequestError("HTTP 502"), False)],
)  # fmt: skip
def test_the_requester_reports_what_the_request_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: Any, changed: bool
) -> None:
    monkeypatch.setattr("fr.run.ci_evidence.declared_request_label", lambda root: "ci:run")

    def request(repo_root: Path, pr: int, client: Any) -> RequestReport:
        assert pr == 7
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    note = ci_requester(tmp_path, object(), 7, request)()
    assert note is not None and note.label == "ci:run" and note.changed is changed


# --- review p3 ------------------------------------------------------------------------------

MISMATCH = (
    "this branch's .fr/ci.yaml defers on `ci:run`, which the default branch does not declare: "
    "mark the PR ready, or add `ci:run` by hand and re-run"
)


def test_a_label_added_with_no_re_run_is_not_on_its_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r2: a `labeled` event starts no run, so settle never says one is coming."""
    monkeypatch.setattr("fr.run.ci_evidence.declared_request_label", lambda root: "ci:run")
    monkeypatch.setattr("fr.run.ci_evidence.branch_request_label", lambda root: "ci:run")

    note = ci_requester(tmp_path, object(), 7, lambda *a, **k: RequestReport(label="added"))()

    assert note is not None and note.changed is False
    line = _eval(note).lines[1]
    assert "on its way" not in line and "label added" in line and "fr pr request-ci" in line


@pytest.mark.parametrize("declared", [None, "ci:old"])
def test_a_branch_label_the_default_lacks_is_named_and_not_requested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, declared: str | None
) -> None:
    """p3-r1: the run defers on the branch's label; a re-run would only defer again."""
    from fr.ci_request import CiRequestMismatchError

    monkeypatch.setattr("fr.run.ci_evidence.declared_request_label", lambda root: declared)
    monkeypatch.setattr("fr.run.ci_evidence.branch_request_label", lambda root: "ci:run")

    def request(*a: Any, **kw: Any) -> RequestReport:
        raise CiRequestMismatchError(MISMATCH)

    note = ci_requester(tmp_path, object(), 7, request)()

    assert note is not None and note.mismatch and not note.changed
    v = _eval(note)
    assert v.exit_code == 75
    assert v.lines[1] == (
        f"ci (fix, default): pending — cancelled with no newer run: ci-ok; {MISMATCH}, then "
        "run `fr pr settle` again"
    )


# --- p3-absent-ci-ok-not-requested: the deferred run reported no gate ------------------------

DEFERRED = [_check("classify", "pass"), _check("defer", "cancel"), _check("lint", "skipping")]
"""The bucket view of PR 1807's deferred head (commit 8a5d0c746's check runs)."""


def _gated(forge: Any, asked: Any) -> Any:
    """`settle` with the gate `ci-ok` declared and a head older than the no-CI wait."""
    from fr.settle.poll import settle
    from fr.settle.target import HeadTime

    clock = Clock()
    return settle(
        forge, "o/r", 7, gate_names=["ci-ok"], modes=_modes(), ci_none=False, wait=300,
        clock=clock.now, sleep=clock.sleep, committed_at=lambda _sha: HeadTime(OLD),
        request=asked,
    )  # fmt: skip


def _eval_absent(note: CiRequestNote | None, checks: Any = DEFERRED) -> Any:
    return evaluate(
        _view(), checks, ["ci-ok"], _modes(),
        ci_none=False, head_committed_at=OLD, now=NOW, ci_request=note,
    )  # fmt: skip


def test_an_absent_gate_on_a_deferred_run_whose_request_re_ran_is_pending() -> None:
    v = _eval_absent(CiRequestNote(label="ci:run", changed=True, did="re-run 5 started"))

    assert v.ci_state == "pending" and v.exit_code == 75
    assert "fr requested CI (re-run 5 started)" in v.lines[1] and "on its way" in v.lines[1]


def test_an_absent_gate_whose_request_started_nothing_reads_as_today() -> None:
    """A cancelled check beside an absent gate reads as pending (ci-economy review p1-r2):
    a request that re-ran nothing leaves that line, never "on its way"."""
    today = _eval_absent(None)
    v = _eval_absent(CiRequestNote(label="ci:run", changed=False, did="label added"))
    assert v.lines == today.lines and v.exit_code == today.exit_code
    assert "on its way" not in v.lines[1]


def test_an_absent_gate_with_no_cancelled_check_stays_absent_and_is_not_requested() -> None:
    finished = [_check("classify", "pass"), _check("lint", "pass")]
    assert _eval_absent(None, finished).ci_state == "missing"
    asked = _Asked(CiRequestNote(label="ci:run", changed=True, did="re-run 5 started"))
    _gated(ReadOnlyForge([(_view(), finished)]), asked)

    assert asked.calls == 0


def test_the_poll_requests_on_an_absent_gate_beside_a_cancelled_check() -> None:
    forge = ReadOnlyForge([(_view(), DEFERRED), (_view(), [_check("ci-ok", "pass")])])
    asked = _Asked(CiRequestNote(label="ci:run", changed=True, did="re-run 5 started"))

    v = _gated(forge, asked)

    assert asked.calls == 1
    assert v.ci_state == "green"
