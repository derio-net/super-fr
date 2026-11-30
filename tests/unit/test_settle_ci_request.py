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
    v = _eval(CiRequestNote(label="ci:run", changed=True, did="label added"))
    assert v.ci_state == "pending" and v.exit_code == 75
    assert "fr requested CI (label added)" in v.lines[1]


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
    [(RequestReport(label="added"), True), (RequestReport(label="present"), False),
     (CiRequestError("HTTP 502"), False)],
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
