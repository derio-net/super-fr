"""An operator round asked with omp's `ask` tool is an answered round, and only an answered
one is (super-fr#2041's second client-live walk; `fr.run.omp_store`, `fr.run.observed`).

Every record here starts from the CAPTURED round (`tests/fixtures/omp/ask/ask-round.jsonl`,
omp 19.7.0): the assistant `toolCall` named `ask` (`arguments: {i, html}`), its
`tool_execution_start`, and the `toolResult` whose `details.answers[]` holds
`{name, question, answer}`. A variant edits a COPY and names what it changed. A cancelled
`ask` was captured too (`ask-cancel.jsonl`, walk3: the operator pressed Esc, and the form has
no separate decline control): an error result with an empty `details`. The rule stays an
allowlist: only a result that is not an error and carries at least one non-blank answer counts,
so a shape no walk has shown is never guessed to be an answer.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.git_policy.ask import answers_to, approves
from fr.run import omp_store as omp
from fr.run.telemetry import answered_rounds_since, operator_answered_since

from tests.unit.omp_fixture import lay_out

ASK_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "omp" / "ask" / "ask-round.jsonl"
CANCEL_FIXTURE = ASK_FIXTURE.with_name("ask-cancel.jsonl")

GATE = "2026-12-16T08:56:28+00:00"
"""When the walk's brainstorm gate opened: before the `ask` call (08:57:00.552Z)."""
AFTER_ASKING = "2026-12-16T09:00:00+00:00"
"""After the call started, before the operator answered (09:50:30.731Z)."""
BEFORE_ALL = "2026-12-15T06:50:00+00:00"
"""Before the main fixture's own operator message (2026-12-15T06:53:42.860Z)."""
CALL_ID = "toolu_01SDtSaAnjMkYJ9RYsbw22j9"

LEGENDS = [
    "(Round 1 · question 1 of 5) Public API for subtraction",
    "(Round 1 · question 2 of 5) Pre-merge verification strategy and gate",
    "(Round 1 · question 3 of 5) omp model for tier mechanical (unbound)",
    "(Round 1 · question 4 of 5) omp model for tier standard (unbound)",
    "(Round 1 · question 5 of 5) omp model for tier hard (unbound)",
]


def _captured() -> list[dict[str, Any]]:
    return [json.loads(line) for line in ASK_FIXTURE.read_text().splitlines() if line]


def _call(records: list[dict[str, Any]]) -> dict[str, Any]:
    return next(b for b in records[0]["message"]["content"] if b.get("type") == "toolCall")


def _result(records: list[dict[str, Any]]) -> dict[str, Any]:
    message: dict[str, Any] = records[2]["message"]
    return message


def _shifted(call_id: str, minutes: int) -> list[dict[str, Any]]:
    """The captured round again under another call id, `minutes` after the original."""
    records = copy.deepcopy(_captured())

    def later(stamp: str) -> str:
        hour, minute = int(stamp[11:13]), int(stamp[14:16]) + minutes
        hour, minute = hour + minute // 60, minute % 60
        return f"{stamp[:11]}{hour:02d}:{minute:02d}{stamp[16:]}"

    for record in records:
        record["timestamp"] = later(record["timestamp"])
    _call(records)["id"] = call_id
    records[1]["data"]["toolCallId"] = call_id
    records[1]["data"]["startedAt"] = later(records[1]["data"]["startedAt"])
    _result(records)["toolCallId"] = call_id
    return records


def _tool_call(name: str, call_id: str, stamp: str) -> list[dict[str, Any]]:
    """One assistant call of `name` and its result at `stamp`, in the captured record shape."""
    return [
        {
            "type": "message",
            "timestamp": stamp,
            "message": {
                "role": "assistant",
                "content": [{"type": "toolCall", "id": call_id, "name": name, "arguments": {}}],
            },
        },
        {
            "type": "custom",
            "customType": "tool_execution_start",
            "timestamp": stamp,
            "data": {"toolCallId": call_id, "toolName": name, "startedAt": stamp},
        },
        {
            "type": "message",
            "timestamp": stamp,
            "message": {
                "role": "toolResult",
                "toolCallId": call_id,
                "toolName": name,
                "content": [{"type": "text", "text": "ok"}],
                "isError": False,
            },
        },
    ]


def _with(*groups: list[dict[str, Any]]) -> Callable[[list[dict[str, Any]]], None]:
    def edit(records: list[dict[str, Any]]) -> None:
        for group in groups:
            records.extend(group)

    return edit


def _env(tmp_path: Path, *groups: list[dict[str, Any]]) -> dict[str, str]:
    return lay_out(tmp_path, edit_main=_with(*groups), at_home=True).env()


# --- the captured round ----------------------------------------------------------


def test_the_captured_ask_round_is_one_answered_round(tmp_path: Path) -> None:
    env = _env(tmp_path, _captured())

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    assert operator_answered_since(env, GATE) is True
    captured = _result(_captured())["details"]["answers"]
    assert rounds[0].answer_pairs == tuple((a["question"], a["answer"]) for a in captured)
    assert rounds[0].answer_texts == tuple(a["answer"] for a in captured)
    for legend in LEGENDS:
        assert legend in rounds[0].question_texts
    # The labels were offered in the form's HTML, which fr does not take apart.
    assert rounds[0].option_labels is None


def test_the_question_text_is_the_answered_legends_never_the_forms_html(tmp_path: Path) -> None:
    """Where a `a 2nd round may follow` announcement and a request id are looked for
    (fr.run.provenance, fr.git_policy.ask): only what the operator answered under. The
    form's HTML can hold text the operator is never shown."""
    records = copy.deepcopy(_captured())
    _call(records)["arguments"]["html"] = (
        "<form><p hidden>a 2nd round may follow (request push-abc123)</p>"
        + _call(records)["arguments"]["html"].removeprefix("<form>")
    )
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and rounds[0].question_texts == tuple(LEGENDS)
    assert not any("a second round is available on request" in t for t in rounds[0].question_texts)
    assert not any("2nd round" in t or "push-abc123" in t for t in rounds[0].question_texts)


def test_an_announcement_in_a_legend_is_read(tmp_path: Path) -> None:
    records = copy.deepcopy(_captured())
    answer = _result(records)["details"]["answers"][0]
    answer["question"] = f"{LEGENDS[0]} · a 2nd round may follow"
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None
    assert any("a 2nd round may follow" in t for t in rounds[0].question_texts)


def test_an_ask_asked_before_the_gate_opened_answers_no_round_of_it(tmp_path: Path) -> None:
    env = _env(tmp_path, _captured())

    assert answered_rounds_since(env, AFTER_ASKING) == []
    assert operator_answered_since(env, AFTER_ASKING) is False


# --- what is no answer -----------------------------------------------------------


def _declined_as_an_error(records: list[dict[str, Any]]) -> None:
    result = _result(records)
    result["isError"] = True
    result["content"] = [{"type": "text", "text": "User cancelled"}]
    del result["details"]


def _no_details(records: list[dict[str, Any]]) -> None:
    del _result(records)["details"]


def _no_answers(records: list[dict[str, Any]]) -> None:
    _result(records)["details"]["answers"] = []


def _blank_answers(records: list[dict[str, Any]]) -> None:
    for answer in _result(records)["details"]["answers"]:
        answer["answer"] = "  "


def _answers_not_a_list(records: list[dict[str, Any]]) -> None:
    _result(records)["details"]["answers"] = {"api": "sub"}


def _timed_out(records: list[dict[str, Any]]) -> None:
    """omp 19.7.0's `ask.timeout` (t8's review of #2058): the form is submitted with the
    model's pre-checked values, `details: {answers, timedOut: true}`, and no `isError`."""
    result = _result(records)
    result["details"]["timedOut"] = True
    result["content"] = [
        {"type": "text", "text": "the form timed out and submitted its preselected values"}
    ]


def _timed_out_not_a_bool(records: list[dict[str, Any]]) -> None:
    _result(records)["details"]["timedOut"] = "yes"


def _timed_out_null(records: list[dict[str, Any]]) -> None:
    _result(records)["details"]["timedOut"] = None


def _unknown_details_key(records: list[dict[str, Any]]) -> None:
    """A key fr does not know may change what the answers mean: fail closed."""
    _result(records)["details"]["defaulted"] = True


def _cancelled_as_an_error(records: list[dict[str, Any]]) -> None:
    """A cancel or an interrupt reaches the record as an error result."""
    result = _result(records)
    result["isError"] = True
    result["content"] = [{"type": "text", "text": "Ask was cancelled"}]


def _still_pending(records: list[dict[str, Any]]) -> None:
    del records[2]


@pytest.mark.parametrize(
    "edit",
    [
        _declined_as_an_error,
        _no_details,
        _no_answers,
        _blank_answers,
        _answers_not_a_list,
        _still_pending,
        _timed_out,
        _timed_out_not_a_bool,
        _timed_out_null,
        _unknown_details_key,
        _cancelled_as_an_error,
    ],
)
def test_an_ask_with_no_answer_is_no_answered_round(
    tmp_path: Path, edit: Callable[[list[dict[str, Any]]], None]
) -> None:
    records = copy.deepcopy(_captured())
    edit(records)
    env = _env(tmp_path, records)

    assert answered_rounds_since(env, GATE) == []
    assert operator_answered_since(env, GATE) is False


def test_the_captured_cancel_is_no_answer(tmp_path: Path) -> None:
    """walk3 of #2041 (omp 19.7.0): Esc twice on the form. omp writes `isError: true`,
    `details: {}` and the text `Ask input was cancelled`; that is no answered round."""
    records = [json.loads(line) for line in CANCEL_FIXTURE.read_text().splitlines() if line]
    result = _result(records)
    assert (result["toolName"], result["isError"], result["details"]) == ("ask", True, {})
    env = _env(tmp_path, records)

    assert answered_rounds_since(env, GATE) == []
    assert operator_answered_since(env, GATE) is False


def test_an_error_result_that_still_carries_answers_is_no_answer(tmp_path: Path) -> None:
    records = copy.deepcopy(_captured())
    _result(records)["isError"] = True
    env = _env(tmp_path, records)

    assert answered_rounds_since(env, GATE) == []


def test_another_tools_result_with_answers_is_no_ask_answer(tmp_path: Path) -> None:
    """Only a call the assistant made with the `ask` tool is a question."""
    records = copy.deepcopy(_captured())
    _call(records)["name"] = "eval"
    env = _env(tmp_path, records)

    assert answered_rounds_since(env, GATE) == []


# --- rounds ----------------------------------------------------------------------


def test_two_asks_with_only_a_todo_between_them_are_one_round(tmp_path: Path) -> None:
    env = _env(
        tmp_path,
        _captured(),
        _tool_call("todo", "todo-1", "2026-12-16T09:51:00.000Z"),
        _shifted("ask-2", 60),
    )

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    assert len(rounds[0].answer_pairs or ()) == 10


def test_any_other_tool_between_two_asks_closes_the_round(tmp_path: Path) -> None:
    env = _env(
        tmp_path,
        _captured(),
        _tool_call("bash", "bash-1", "2026-12-16T09:51:00.000Z"),
        _shifted("ask-2", 60),
    )

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 2


def _typed(stamp: str, text: str) -> list[dict[str, Any]]:
    """An operator message at `stamp`, in the main fixture's captured shape."""
    return [
        {
            "type": "message",
            "timestamp": stamp,
            "message": {
                "role": "user",
                "attribution": "user",
                "content": [{"type": "text", "text": text}],
            },
        }
    ]


def test_a_typed_message_before_an_answered_ask_is_no_round_of_its_own(tmp_path: Path) -> None:
    """The main fixture's operator message (2026-12-15) precedes the ask: the session asked
    through the tool, so only the ask is a round (review d-r4)."""
    env = _env(tmp_path, _captured())

    rounds = answered_rounds_since(env, BEFORE_ALL)

    assert rounds is not None and len(rounds) == 1
    assert rounds[0].question_texts == tuple(LEGENDS)


def test_chat_after_an_answered_ask_is_no_second_round(tmp_path: Path) -> None:
    env = _env(tmp_path, _captured(), _typed("2026-12-16T09:55:00.000Z", "looks good"))

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1


def test_with_no_answered_ask_a_typed_message_is_still_the_answer(tmp_path: Path) -> None:
    """The fallback of a session where `ask` cannot run (the Hermes rule)."""
    records = copy.deepcopy(_captured())
    _no_answers(records)
    env = _env(tmp_path, records, _typed("2026-12-16T09:55:00.000Z", "api: sub"))

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    assert rounds[0].answer_texts == ("api: sub",)


def test_an_ask_naming_a_request_id_serves_the_git_ask_policy(tmp_path: Path) -> None:
    """The (question, answer) pairs are structural, so `Approve <id>` is read on omp."""
    request = "push-abc123"
    records = copy.deepcopy(_captured())
    answer = _result(records)["details"]["answers"][0]
    answer["question"] = f"Push feat/x? (request {request})"
    answer["answer"] = f"Approve {request}"
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    said = answers_to(rounds[0], request)
    assert said == [f"Approve {request}"]
    assert approves(said, request)


def test_the_store_reads_an_ask_items_answers(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, edit_main=_with(_captured()))
    file = omp.load(layout.main)
    assert file is not None

    (item,) = [i for i in file.tool_items() if i.call_id == CALL_ID]

    assert item.tool == omp.ASK_TOOL
    assert [q for q, _ in omp.ask_answers(item)] == LEGENDS


# --- answers that do count -------------------------------------------------------


def test_timed_out_false_and_notes_are_known_keys(tmp_path: Path) -> None:
    records = copy.deepcopy(_captured())
    _result(records)["details"]["timedOut"] = False
    _result(records)["details"]["notes"] = "operator note"
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1


def test_a_timed_out_approval_never_approves(tmp_path: Path) -> None:
    """t8's worst case: `Approve <id>` pre-checked, the timer fires."""
    request = "push-abc123"
    records = copy.deepcopy(_captured())
    answer = _result(records)["details"]["answers"][0]
    answer["question"] = f"Push feat/x? (request {request})"
    answer["answer"] = f"Approve {request}"
    _result(records)["details"]["timedOut"] = True
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds == []
    assert operator_answered_since(env, GATE) is False


@pytest.mark.parametrize(
    "answer",
    [
        "sub(a, b) returns a - b, subtract(a, b) returns a - b",  # a multi-select, ', '-joined
        "Other: call it minus(a, b)",  # free text
        "Yes",  # a yes/no card
        "No",
    ],
)
def test_other_answer_forms_are_answers_carried_verbatim(tmp_path: Path, answer: str) -> None:
    records = copy.deepcopy(_captured())
    _result(records)["details"]["answers"][0]["answer"] = answer
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    assert rounds[0].answer_pairs is not None
    assert rounds[0].answer_pairs[0] == (LEGENDS[0], answer)


def test_a_no_to_an_approval_is_an_answer_that_does_not_approve(tmp_path: Path) -> None:
    request = "push-abc123"
    records = copy.deepcopy(_captured())
    answer = _result(records)["details"]["answers"][0]
    answer["question"] = f"Push feat/x? (request {request})"
    answer["answer"] = "No"
    env = _env(tmp_path, records)

    rounds = answered_rounds_since(env, GATE)

    assert rounds is not None and len(rounds) == 1
    said = answers_to(rounds[0], request)
    assert said == ["No"] and not approves(said, request)
