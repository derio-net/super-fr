"""`fr_herdr.hc_alert`: a notice to the orchestrator over hc (spec
2026-12-batch-operator-wait-alerts R11-R14, R17).

hc is faked at `fr_herdr._hc._run_hc`, the one subprocess seam; every terminal answer and
screen is a live capture under `tests/fixtures/hc/` (see the README there), with only the
address, labels and parent put in. No hc is driven.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.protocols import OrchestratorAlerter
from fr_herdr import _hc, hc_alert, hc_session
from fr_herdr.hc_runner import HerdrCoreRunner

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "hc"
SCOPE = "s-1a2b3c4d"
TEXT = "fr driver (scope s-1a2b3c4d): 1 worker waits for the operator.\n- line"
QUESTION = json.loads((FIXTURES / "omp-blocked-question.json").read_text())["status"]["msg"]


def _capture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _screen(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _timeout() -> _hc.HcError:
    """A timeout as the seam raises it: no kind, from `subprocess.TimeoutExpired`."""
    error = _hc.HcError("hc send t9 timed out; inspect before retry")
    error.__cause__ = subprocess.TimeoutExpired(["hc", "send"], 62)
    return error


def _envelope(name: str) -> _hc.HcError:
    error = _capture(name)["error"]
    return _hc.HcError(error["message"], error["kind"], error.get("hint"))


class FakeHc:
    """hc as the captures answer it: `ls --label`, `get`, `read` and `send`. It refuses
    `keys` and `--force` outright: a notice never types a key and never forces a dialog."""

    def __init__(self) -> None:
        self.terms: dict[str, dict[str, Any]] = {}
        self.screens: dict[str, str] = {}
        self.calls: list[list[str]] = []
        self.send_reply: dict[str, Any] = _capture("send-started-omp.json")
        self.send_error: _hc.HcError | None = None
        self.after_get: dict[str, list[dict[str, Any]]] = {}  # later answers of one get
        self.since_ls: dict[str, dict[str, Any] | None] = {}  # what changed after `ls` answered

    def add(
        self,
        address: str,
        capture: str,
        *,
        screen: str | None = None,
        parent: str | None = None,
        **labels: str,
    ) -> None:
        info = _capture(capture)
        info.update(address=address, parent=parent, labels=labels)
        self.terms[address] = info
        if screen is not None:
            self.screens[address] = _screen(screen)

    def __call__(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        assert args[0] != "keys" and "--force" not in args, args
        self.calls.append(list(args))
        verb = args[0]
        if verb == "ls":
            key, _, value = args[args.index("--label") + 1].partition("=")
            return {
                "terminals": [
                    {"address": a, "name": i.get("name"), "state": i["state"]}
                    for a, i in self.terms.items()
                    if i.get("labels", {}).get(key) == value
                ]
            }
        if verb == "get":
            if args[1] in self.since_ls:
                now = self.since_ls[args[1]]
                if now is None:
                    raise _envelope("error-not-found.json")
                return now
            later = self.after_get.get(args[1])
            if later and sum(c[:2] == ["get", args[1]] for c in self.calls) > 1:
                return later.pop(0)
            if args[1] not in self.terms:
                raise _envelope("error-not-found.json")
            return dict(self.terms[args[1]])
        if verb == "read":
            if args[1] not in self.screens:
                raise _hc.HcError("hc read printed output that is not a JSON object", "unreadable")
            return {"text": self.screens[args[1]]}
        if verb == "send":
            if self.send_error is not None:
                raise self.send_error
            return self.send_reply
        raise AssertionError(f"unexpected hc call {args}")

    def verbs(self, address: str) -> set[str]:
        return {c[0] for c in self.calls if len(c) > 1 and c[1] == address}

    def sends(self) -> list[list[str]]:
        return [c for c in self.calls if c[0] == "send"]


@pytest.fixture
def hc(monkeypatch: pytest.MonkeyPatch) -> FakeHc:
    fake = FakeHc()
    monkeypatch.setattr(_hc, "_run_hc", fake)
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
    return fake


def _own(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    monkeypatch.setenv("HC_TERMINAL_ID", address)


# --- the target (R11) ------------------------------------------------------------------------


def test_the_one_labelled_terminal_is_the_target(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t5", "omp-ready.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t9", "omp-working.json", screen="omp-working.txt")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal, got.note) == ("delivered", "t5", None)
    assert hc.sends() == [["send", "t5", TEXT, "--if", "idle"]]


@pytest.mark.parametrize(
    ("capture", "screen"),
    [("omp-ready.json", "omp-done.txt"), ("omp-working.json", "omp-working.txt")],
)
def test_a_shell_in_front_gets_nothing_while_hc_still_reports_the_agent(
    hc: FakeHc, capture: str, screen: str
) -> None:
    """omp exited and left its last status and its empty box: a send would run the notice as
    a command line, and `--if idle` would not stop it."""
    hc.add("t5", capture, screen=screen, fr_orchestrator=SCOPE)
    shell = _capture("shell.json")
    hc.terms["t5"].update(foreground=shell["foreground"], pid=shell["pid"])
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("undelivered", None)
    assert got.reason is not None and "no coding agent" in got.reason
    assert hc.verbs("t5") == {"get"}


def test_a_label_of_another_scope_is_not_the_target(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t5", "omp-ready.json", screen="omp-done.txt", fr_orchestrator="s-other")
    hc.add("t9", "omp-working.json", screen="omp-working.txt")
    _own(monkeypatch, "t9")
    assert hc_alert.alert(SCOPE, TEXT).terminal == "t9"


def test_the_drivers_own_terminal_when_an_agent_runs_in_front_there(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-working.json", screen="omp-working.txt", parent="t5")
    hc.add("t5", "omp-ready.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("delivered", "t9")
    assert hc.sends() == [["send", "t9", TEXT, "--if", "working"]]


def test_else_the_parent_of_the_drivers_terminal(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "shell.json", parent="t5")
    hc.add("t5", "omp-ready.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("delivered", "t5")
    assert hc.verbs("t9") == {"get"}


def test_two_labels_do_not_decide_and_each_notice_says_so(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t5", "omp-ready.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t6", "omp-ready.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t9", "shell.json", parent="t7")
    hc.add("t7", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("delivered", "t7")
    assert got.note is not None and "t5" in got.note and "t6" in got.note
    assert "does not decide" in got.note
    assert "send" not in hc.verbs("t5") | hc.verbs("t6")


def _shell_with_item(hc: FakeHc) -> None:
    hc.add("t5", "omp-ready.json", screen="omp-done.txt", fr_item="example/alpha/run/batch-x")


@pytest.mark.parametrize(
    ("parent", "why"),
    [
        (None, "no parent"),
        ("finished", "finished"),
        ("shell", "no coding agent"),
        ("item", "batch item"),
        ("missing", "no terminal t5"),
    ],
)
def test_no_target_is_undelivered_and_nothing_is_typed(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, parent: str | None, why: str
) -> None:
    hc.add("t9", "shell.json", parent=None if parent is None else "t5")
    if parent == "finished":
        hc.add("t5", "finished.json")
    elif parent == "shell":
        hc.add("t5", "shell.json")
        hc.terms["t5"]["labels"] = {}
    elif parent == "item":
        _shell_with_item(hc)
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered"
    assert got.reason is not None and why in got.reason, got.reason
    assert not hc.sends()
    assert not [c for c in hc.calls if c[0] == "read"]


def test_a_driver_in_no_terminal_with_no_label_has_no_target(hc: FakeHc) -> None:
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered"
    assert got.reason is not None and "HC_TERMINAL_ID" in got.reason
    assert hc.calls == [["ls", "--label", f"fr_orchestrator={SCOPE}"]]


def test_a_labelled_terminal_that_carries_a_batch_item_is_never_the_target(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add(
        "t5", "omp-ready.json", screen="omp-done.txt", fr_orchestrator=SCOPE, fr_item="a/b/run/c"
    )
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("delivered", "t9")
    assert hc.verbs("t5") == {"get"}


# --- the box (R12) -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("harness", "screen", "empty"),
    [
        ("omp", "omp-idle.txt", None),  # a fresh omp's hint, far right
        ("omp", "omp-done.txt", True),
        ("omp", "omp-working.txt", True),
        ("omp", "omp-question.txt", True),  # blank with a form open: the status decides
        ("omp", "omp-draft-box.txt", False),
        ("omp", "omp-draft.txt", False),
        ("omp", "omp-draft-second-row.txt", False),  # it starts with a newline: row 1 is blank
        ("omp", "omp-prediction.txt", False),  # its prediction reads as text: never typed over
        ("omp", "omp-ready.txt", None),  # omp 19.7's hint, the same
        # with fr's own omp extension active: its footer stands below omp's status line
        ("omp", "omp-fr-empty.txt", True),
        ("omp", "omp-fr-workspace-working.txt", True),
        ("omp", "omp-fr-question.txt", True),  # as without it: the status decides
        ("omp", "omp-fr-draft.txt", False),
        ("omp", "omp-fr-draft-second-row.txt", False),
        ("omp", "omp-fr-slash-menu.txt", None),
        ("omp", "omp-fr-fresh.txt", None),
        ("claude", "claude-empty-box.txt", True),
        ("claude", "claude-suggestion.txt", None),  # a suggestion reads as text
        ("claude", "claude-draft.txt", None),
        ("opencode", "opencode-ready.txt", True),
        ("opencode", "opencode-draft.txt", False),
        ("cursor", "omp-done.txt", None),
        ("omp", "opencode-ready.txt", None),
        ("claude", "omp-draft-box.txt", None),
    ],
)
def test_input_empty_says_yes_no_or_unknown(harness: str, screen: str, empty: bool | None) -> None:
    assert hc_session.input_empty(harness, _screen(screen)) is empty


_FOOTERS = [
    case["text"]
    for case in json.loads((FIXTURES.parent / "fr-status-segment.json").read_text(encoding="utf-8"))
]


@pytest.mark.parametrize("footer", _FOOTERS)
def test_every_footer_of_frs_extension_is_known_below_any_box(footer: str) -> None:
    """The extension's own test holds `formatSegment` to the same cases."""
    for screen, empty in (
        ("omp-done.txt", True),
        ("omp-draft-box.txt", False),
        ("omp-prediction.txt", False),
    ):
        assert hc_session.input_empty("omp", f"{_screen(screen).rstrip()}\n{footer}") is empty


@pytest.mark.parametrize(
    "below",
    [
        "3 prompts scheduled",
        "3 prompts scheduled main · no fr-isolation",
        "main · no fr-isolation 3 prompts scheduled",
        "fr ⎇ feat/x 3 prompts scheduled",
        "— · — 3 prompts scheduled",
        "3 prompts scheduled\nmain · no fr-isolation",  # another extension's row, omp's way
        "main · no fr-isolation\n3 prompts scheduled",
        "fr: pipeline not armed: session id unreadable",
        "main · no fr-iso…",
        "main · no fr-isolation\nmain · no fr-isolation",
        "  /settings  Open settings menu\nmain · no fr-isolation",
    ],
)
def test_any_other_text_below_the_status_line_is_an_unknown_layout(below: str) -> None:
    screen = f"{_screen('omp-done.txt').rstrip()}\n{below}"
    assert hc_session.input_empty("omp", screen) is None


def test_a_notice_reaches_an_omp_orchestrator_with_frs_extension_active(hc: FakeHc) -> None:
    hc.add("t5", "omp-done.json", screen="omp-fr-empty.txt", fr_orchestrator=SCOPE)
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("delivered", "t5")


def test_a_draft_row_that_starts_far_in_is_unknown_never_an_empty_box() -> None:
    screen = _screen("omp-draft-second-row.txt")
    assert screen.count("\n my draft\n") == 1
    indented = screen.replace("\n my draft\n", "\n     my draft\n")
    assert hc_session.input_empty("omp", indented) is None


def test_a_screen_with_no_box_is_unknown() -> None:
    for harness in ("omp", "claude", "opencode"):
        assert hc_session.input_empty(harness, "no box here") is None


@pytest.mark.parametrize(
    ("capture", "screen", "why"),
    [
        ("omp-done.json", "omp-draft-box.txt", "draft"),
        ("claude-done-or-idle.json", "claude-suggestion.txt", "cannot see"),
        ("claude-done-or-idle.json", "claude-draft.txt", "cannot see"),
    ],
)
def test_only_an_empty_box_is_typed_into(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, capture: str, screen: str, why: str
) -> None:
    hc.add("t9", capture, screen=screen)
    hc.terms["t9"]["labels"] = {}
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and got.terminal == "t9"
    assert got.reason is not None and why in got.reason, got.reason
    assert not hc.sends()


def test_a_screen_that_cannot_be_read_is_undelivered(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-done.json")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)  # no screen: the fake's read raises
    assert got.outcome == "undelivered" and not hc.sends()


def test_an_unknown_harness_is_never_typed_into(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    hc.terms["t9"]["status"] = {"app": "cursor", "state": "done"}
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and not hc.sends()


@pytest.mark.parametrize(
    ("capture", "state"), [("omp-blocked-question.json", "blocked"), ("omp-done.json", "error")]
)
def test_a_form_or_an_error_in_the_orchestrators_terminal_is_undelivered(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, capture: str, state: str
) -> None:
    hc.add("t9", capture, screen="omp-question.txt")
    hc.terms["t9"]["status"] = {**hc.terms["t9"]["status"], "state": state, "msg": QUESTION}
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and not hc.sends()
    assert not [c for c in hc.calls if c[0] == "read"]
    assert QUESTION not in f"{got.reason} {got.note}"


# --- the guard per status --------------------------------------------------------------------


def test_a_done_terminal_is_read_again_and_sent_with_no_guard_of_hcs(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    assert hc_alert.alert(SCOPE, TEXT).outcome == "delivered"
    assert hc.sends() == [["send", "t9", TEXT]]
    assert sum(c[:2] == ["get", "t9"] for c in hc.calls) == 2  # done_still read it again


def test_a_done_terminal_that_started_working_meanwhile_is_undelivered(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    working = _capture("omp-working.json")
    working.update(address="t9", labels={})
    hc.after_get["t9"] = [working]
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and not hc.sends()
    assert got.reason is not None and "working now" in got.reason


# --- the reply (R14) ---------------------------------------------------------------------------


def _ready(hc: FakeHc, monkeypatch: pytest.MonkeyPatch) -> None:
    hc.add("t9", "omp-ready.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")


@pytest.mark.parametrize(
    "error",
    [
        _envelope("error-blocked.json"),
        _envelope("error-status-mismatch.json"),
        _envelope("error-not-found.json"),
        _envelope("error-finished.json"),
    ],
)
def test_hcs_refusals_are_undelivered(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, error: _hc.HcError
) -> None:
    _ready(hc, monkeypatch)
    hc.send_error = error
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and got.terminal == "t9"
    assert got.reason is not None and str(error.kind) in got.reason


@pytest.mark.parametrize(
    ("error", "reply"),
    [
        (_timeout(), None),
        (_hc.HcError("hc send failed: exit 1"), None),
        (_hc.HcError("hc send failed: busy", "internal"), None),
        (None, _capture("send-plain-shell.json")),
        (None, {}),
    ],
)
def test_a_timeout_another_error_or_another_reply_is_uncertain(
    hc: FakeHc,
    monkeypatch: pytest.MonkeyPatch,
    error: _hc.HcError | None,
    reply: dict[str, Any] | None,
) -> None:
    _ready(hc, monkeypatch)
    hc.send_error = error
    if reply is not None:
        hc.send_reply = reply
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "uncertain" and got.terminal == "t9"
    assert got.reason
    if error is not None and error.__cause__ is not None:
        assert "no answer in time" in got.reason


def test_an_error_text_never_reaches_the_reason(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    """hc's message may quote what a terminal shows: only its kind is kept (R17)."""
    _ready(hc, monkeypatch)
    hc.send_error = _hc.HcError(f"hc send failed: {QUESTION}", "blocked")
    got = hc_alert.alert(SCOPE, TEXT)
    assert QUESTION not in str(got.reason)


def test_the_send_may_wait_out_hcs_draft_hold(hc: FakeHc, monkeypatch: pytest.MonkeyPatch) -> None:
    """hc holds a send up to 60 s while a person types: fr waits a little longer."""
    _ready(hc, monkeypatch)
    timeouts: list[float] = []
    real = hc.__call__

    def spy(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[0] == "send":
            timeouts.append(timeout)
        return real(args, timeout=timeout)

    monkeypatch.setattr(_hc, "_run_hc", spy)
    hc_alert.alert(SCOPE, TEXT)
    assert timeouts and timeouts[0] > 60


def test_a_failing_lookup_is_undelivered_never_raised(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        raise _hc.HcError("hc is not on PATH")

    monkeypatch.setattr(_hc, "_run_hc", broken)
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered"


def test_the_herdr_core_runner_alerts_through_hc_alert(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(hc, monkeypatch)
    runner = HerdrCoreRunner()
    assert isinstance(runner, OrchestratorAlerter)
    assert runner.alert_orchestrator(SCOPE, TEXT).outcome == "delivered"


# --- review p2-r4, r7, r8, r9 -------------------------------------------------------------------


def test_a_draft_that_ends_in_a_pasted_rule_is_never_an_empty_box() -> None:
    """p2-r4: only a rule from column 0 across the full width, directly above the status
    line, borders the box."""
    lines = _screen("omp-draft-box.txt").splitlines()
    at = next(i for i, line in enumerate(lines) if line.strip() == "my draft")
    width = max(len(line.rstrip()) for line in lines)
    pasted = [*lines[: at + 1], " " + "─" * (width - 1), "", *lines[at + 1 :]]
    assert hc_session.input_empty("omp", "\n".join(pasted)) is not True
    no_status = [*lines[: at + 1], *lines[at + 1 :][:-1]]  # no status line below the box
    assert hc_session.input_empty("omp", "\n".join(no_status)) is None


def test_a_labelled_terminal_that_cannot_be_read_is_undelivered_never_skipped(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r7: only a finished or missing labelled terminal is passed over."""
    hc.add("t5", "omp-done.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t6", "omp-done.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    real = hc.__call__

    def times_out(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[:2] == ["get", "t6"]:
            raise _hc.HcError("hc get t6 timed out", "internal")
        return real(args, timeout=timeout)

    monkeypatch.setattr(_hc, "_run_hc", times_out)
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and not hc.sends()
    assert got.reason is not None and "t6" in got.reason


def test_a_finished_labelled_terminal_is_passed_over(hc: FakeHc) -> None:
    hc.add("t5", "finished.json", fr_orchestrator=SCOPE)
    hc.add("t6", "omp-done.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal, got.note) == ("delivered", "t6", None)
    assert hc.verbs("t5") == set()  # the listing already said so


@pytest.mark.parametrize("how", ["finished", "removed"])
def test_a_labelled_terminal_that_ends_after_the_listing_is_passed_over(
    hc: FakeHc, how: str
) -> None:
    hc.add("t5", "omp-done.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.add("t6", "omp-done.json", screen="omp-done.txt", fr_orchestrator=SCOPE)
    hc.since_ls["t5"] = _capture("finished.json") if how == "finished" else None
    got = hc_alert.alert(SCOPE, TEXT)
    assert hc.verbs("t5") == {"get"}
    assert (got.outcome, got.terminal, got.note) == ("delivered", "t6", None)


@pytest.mark.parametrize(
    ("capture", "screen", "setting"),
    [
        ("omp-done.json", "omp-prediction.txt", "composer.predictions: false"),
        ("claude-done-or-idle.json", "claude-suggestion.txt", "promptSuggestionEnabled: false"),
    ],
)
def test_text_in_the_box_names_the_setting_that_turns_predictions_off(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, capture: str, screen: str, setting: str
) -> None:
    """p2-r8."""
    hc.add("t9", capture, screen=screen)
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and got.reason is not None and setting in got.reason


@pytest.mark.parametrize("parent", ["missing", "shell"])
def test_no_valid_target_names_no_terminal(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, parent: str
) -> None:
    """p2-r9: a terminal that is gone, or runs no coding agent, is no orchestrator."""
    hc.add("t9", "shell.json", parent="t5")
    if parent == "shell":
        hc.add("t5", "shell.json")
    _own(monkeypatch, "t9")
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("undelivered", None)


@pytest.mark.parametrize("char", ["\x1b", "\x03", "\t", "\r", "\x9b"])
def test_a_control_character_other_than_a_newline_is_never_typed(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, char: str
) -> None:
    """l-security-r1: a harness's input box may read one as a key, or as the paste's end."""
    _ready(hc, monkeypatch)
    got = hc_alert.alert(SCOPE, f"{TEXT}{char}[201~")
    assert (got.outcome, got.terminal) == ("undelivered", "t9") and not hc.sends()
    assert got.reason is not None and f"U+{ord(char):04X}" in got.reason
    assert char not in got.reason


# --- a failure before the send, and its cause (l-errors-r4, r6) -----------------------------------


def _breaks(hc: FakeHc, monkeypatch: pytest.MonkeyPatch, call: int, error: Exception) -> None:
    """The *call*-th hc call of a notice to a done terminal raises *error*: ls, get, read, the
    second get, send."""
    real, made = hc.__call__, [0]

    def spy(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        made[0] += 1
        if made[0] == call:
            raise error
        return real(args, timeout=timeout)

    monkeypatch.setattr(_hc, "_run_hc", spy)


@pytest.mark.parametrize("call", [1, 2, 3, 4], ids=["ls", "get", "read", "get again"])
@pytest.mark.parametrize(
    ("error", "why"),
    [
        (BlockingIOError(35, "Resource temporarily unavailable"), "temporarily unavailable"),
        (ValueError(QUESTION), "ValueError"),
    ],
)
def test_any_failure_before_the_send_is_undelivered_with_its_cause(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, call: int, error: Exception, why: str
) -> None:
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    _breaks(hc, monkeypatch, call, error)
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered" and not hc.sends()
    assert got.reason is not None and why in got.reason, got.reason
    assert QUESTION not in got.reason  # an error may quote what a terminal shows (R17)


def test_a_failure_of_the_send_itself_is_uncertain(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    _breaks(hc, monkeypatch, 5, BlockingIOError(35, "Resource temporarily unavailable"))
    got = hc_alert.alert(SCOPE, TEXT)
    assert (got.outcome, got.terminal) == ("uncertain", "t9")
    assert got.reason is not None and "temporarily unavailable" in got.reason


@pytest.mark.parametrize("call", [1, 2, 3, 4], ids=["ls", "get", "read", "get again"])
@pytest.mark.parametrize(
    ("under", "why"),
    [
        (FileNotFoundError(2, "No such file or directory", "hc"), "hc is not on PATH"),
        (subprocess.TimeoutExpired(["hc"], 60), "no answer in time"),
    ],
)
def test_a_missing_or_silent_hc_is_named(
    hc: FakeHc, monkeypatch: pytest.MonkeyPatch, call: int, under: Exception, why: str
) -> None:
    """l-errors-r6: neither has a kind of hc's."""
    hc.add("t9", "omp-done.json", screen="omp-done.txt")
    _own(monkeypatch, "t9")
    error = _hc.HcError("hc failed")
    error.__cause__ = under
    _breaks(hc, monkeypatch, call, error)
    got = hc_alert.alert(SCOPE, TEXT)
    assert got.outcome == "undelivered"
    assert got.reason is not None and why in got.reason, got.reason
