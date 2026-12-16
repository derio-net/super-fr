"""On omp a dispatched attempt's `model` is what its child's own file says ran (gh#637's
rule, `fr.run.brief.observed_model`, extended to omp; super-fr#2041 walk3).

Walk3 on omp 19.7.0: the mechanical-tier executor was claimed with `--model
anthropic/claude-haiku-4-5` (the tier's), its child file named only
`anthropic/claude-opus-5-5`, and `fr run status` showed the claim, a model that never ran,
because `subagent_model` read Claude Code alone. The child's assistant messages carry
`provider` and `model` apart (`anthropic`, `claude-opus-5-5`), so fr names the model as omp
names it in `model_change` and `session_init.resolvedModel`, and as tier bindings are
written: `provider/id`.

Over omp's CAPTURED session files (`tests.unit.omp_fixture`), whose child runs on
`anthropic/claude-haiku-4-5`; a test that needs another model edits the copy.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fr.run.telemetry import subagent_model

from tests.unit.omp_fixture import AGENT, MAIN_ID, lay_out


def _assistants(records: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for record in records:
        message = record.get("message")
        if record.get("type") == "message" and isinstance(message, dict):
            if message.get("role") == "assistant":
                yield message


def _ran_on(model: str) -> Any:
    def edit(records: list[dict[str, Any]]) -> None:
        for message in _assistants(records):
            message["model"] = model

    return edit


def test_the_child_file_names_the_model_that_ran(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "anthropic/claude-haiku-4-5"


def test_a_child_that_ran_on_the_session_model_is_observed_so(tmp_path: Path) -> None:
    """Walk3's case: the session's model, not the tier's."""
    layout = lay_out(tmp_path, edit_sub=_ran_on("claude-opus-5-5"))
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "anthropic/claude-opus-5-5"


def test_the_last_real_message_names_it(tmp_path: Path) -> None:
    """As on Claude Code: the last real assistant message; a placeholder is no model."""

    def edit(records: list[dict[str, Any]]) -> None:
        messages = list(_assistants(records))
        messages[0]["model"] = "claude-sonnet-4-6"
        messages[-1]["model"] = "<synthetic>"

    layout = lay_out(tmp_path, edit_sub=edit)
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "anthropic/claude-sonnet-4-6"


def test_a_message_with_no_provider_names_the_bare_model(tmp_path: Path) -> None:
    def edit(records: list[dict[str, Any]]) -> None:
        for message in _assistants(records):
            message.pop("provider", None)

    layout = lay_out(tmp_path, edit_sub=edit)
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "claude-haiku-4-5"


def test_an_agent_this_session_never_dispatched_is_unobservable(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    assert subagent_model(layout.env(), MAIN_ID, "SomeoneElse") is None


def test_a_child_with_no_real_message_is_unobservable(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, edit_sub=_ran_on("<synthetic>"))
    assert subagent_model(layout.env(), MAIN_ID, AGENT) is None


def test_another_harness_never_reads_omp_files(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    assert subagent_model({**layout.env(), "FR_HARNESS": "opencode"}, MAIN_ID, AGENT) is None


def test_resolve_records_the_observed_model_over_the_claim_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The ledger shows what ran; the claim and the binding that disagree are said aloud,
    never shown as fact (gh#637's rule, unchanged)."""
    from fr.commands.run_cmd import _say
    from fr.run.brief import observed_model
    from fr.run.model import Attempt

    layout = lay_out(tmp_path, edit_sub=_ran_on("claude-opus-5-5"))
    for key, value in layout.env().items():
        monkeypatch.setenv(key, value)
    claimed = Attempt(
        dispatched="t",
        agent=AGENT,
        agent_type="fr-phase-executor",
        harness="omp",
        session=MAIN_ID,
        tier="mechanical",
        bound="anthropic/claude-haiku-4-5",
        model="anthropic/claude-haiku-4-5",
    )

    observed = observed_model(claimed, "phase/1/code", _say)

    assert observed.model == "anthropic/claude-opus-5-5"
    assert (observed.tier, observed.bound) == ("mechanical", "anthropic/claude-haiku-4-5")
    err = " ".join(capsys.readouterr().err.split())
    assert f"agent {AGENT} ran on anthropic/claude-opus-5-5" in err
    assert "anthropic/claude-haiku-4-5" in err


# --- t8's review of #2062 ----------------------------------------------------------


def test_a_model_id_with_a_slash_keeps_its_provider(tmp_path: Path) -> None:
    """omp names a model `<provider>/<id>` always, as `model_change` does, and an id may hold
    a slash itself (OpenRouter): `openrouter` + `anthropic/claude-sonnet-4.5`."""

    def edit(records: list[dict[str, Any]]) -> None:
        for message in _assistants(records):
            message["provider"], message["model"] = "openrouter", "anthropic/claude-sonnet-4.5"

    layout = lay_out(tmp_path, edit_sub=edit)
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "openrouter/anthropic/claude-sonnet-4.5"


def _served_nothing(stop: str, total: int = 0) -> Any:
    """Append, after the child's last answer, an assistant record on another model that served
    nothing, in the shape walk3 captured (07-ask-cancel-records.jsonl: `stopReason: aborted`,
    every usage figure 0, no content)."""

    def edit(records: list[dict[str, Any]]) -> None:
        zero = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "totalTokens": total}
        records.append(
            {
                "type": "message",
                "message": {
                    "role": "assistant",
                    "content": [],
                    "provider": "anthropic",
                    "model": "claude-opus-5-5",
                    "stopReason": stop,
                    "usage": zero,
                },
            }
        )

    return edit


@pytest.mark.parametrize("stop", ["aborted", "error"])
def test_an_aborted_or_errored_answer_is_no_model_that_ran(tmp_path: Path, stop: str) -> None:
    layout = lay_out(tmp_path, edit_sub=_served_nothing(stop, total=12))
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "anthropic/claude-haiku-4-5"


def test_an_answer_with_no_tokens_served_is_no_model_that_ran(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, edit_sub=_served_nothing("stop"))
    assert subagent_model(layout.env(), MAIN_ID, AGENT) == "anthropic/claude-haiku-4-5"


def test_a_nul_in_the_childs_parent_never_raises_out_of_resolve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`Path.resolve` raises ValueError on a NUL (omp_store.child_file catches only OSError,
    #2061); `subagent_model` promises never to raise, and `fr run resolve` calls it."""
    from fr.commands.run_cmd import _say
    from fr.run.brief import observed_model
    from fr.run.model import Attempt

    def edit(records: list[dict[str, Any]]) -> None:
        for record in records:
            if record.get("type") == "session":
                record["parentSession"] = "/a\u0000b"

    layout = lay_out(tmp_path, edit_sub=edit)
    assert subagent_model(layout.env(), MAIN_ID, AGENT) is None
    for key, value in layout.env().items():
        monkeypatch.setenv(key, value)
    claimed = Attempt(
        dispatched="t",
        agent=AGENT,
        agent_type="fr-phase-executor",
        session=MAIN_ID,
        model="m-claimed",
    )
    assert observed_model(claimed, "k", _say).model == "m-claimed"
