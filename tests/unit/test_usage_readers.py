"""`fr.usage.readers` — one normalized `UsageRecord` per harness session.

Spec 2026-09-25-lean-cost-aware-process §5.A.1-3/7, Test Plan item 1. The
fixtures are redacted captures (tests/fixtures/usage/NOTE.md); expected figures
are derived here straight from the fixture bytes, never from the reader.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from fr.usage.readers import claude_code

from tests.unit.opencode_fixture import DB as OC_DB_V2
from tests.unit.opencode_v2 import to_v2

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "usage"
CC_SESSION = "145101c9-bdfc-4f5d-a8be-617eeced7485"
CC_MAIN = FIXTURES / "claude-code" / f"{CC_SESSION}.jsonl"
CC_FILES = [CC_MAIN, *sorted((FIXTURES / "claude-code" / CC_SESSION / "subagents").glob("*.jsonl"))]


def _records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _expected_per_model() -> tuple[dict[str, Counter], dict[str, Counter], int, int]:
    """(deduped per-model sums, naive per-record sums, distinct messages, tool_use blocks)."""
    deduped: dict[str, Counter] = defaultdict(Counter)
    naive: dict[str, Counter] = defaultdict(Counter)
    messages = 0
    tool_uses = 0
    for path in CC_FILES:
        seen: set[str] = set()
        for rec in _records(path):
            if rec.get("type") != "assistant":
                continue
            msg = rec["message"]
            model = msg["model"]
            if model.startswith("<"):
                continue
            tool_uses += sum(1 for c in msg["content"] if c.get("type") == "tool_use")
            usage = msg["usage"]
            figures = {
                "input": usage["input_tokens"],
                "cache_read": usage["cache_read_input_tokens"],
                "output": usage["output_tokens"],
            }
            naive[model].update(figures)
            if msg["id"] in seen:
                continue
            seen.add(msg["id"])
            messages += 1
            deduped[model].update(figures)
    return deduped, naive, messages, tool_uses


def _last_cost_state() -> dict:
    return [r for r in _records(CC_MAIN) if r.get("type") == "cost-state"][-1]


def test_claude_code_reader_counts_each_message_id_once() -> None:
    record = claude_code.read(CC_MAIN)
    deduped, naive, messages, tool_uses = _expected_per_model()

    assert record.unavailable is None
    assert record.harness == "claude-code"
    assert record.session == CC_SESSION
    assert len(record.messages) == messages

    got: dict[str, Counter] = defaultdict(Counter)
    for m in record.messages:
        got[m.model].update(
            {"input": m.tokens.input, "cache_read": m.tokens.cache_read, "output": m.tokens.output}
        )
    assert got == deduped
    # the fixture really carries duplicates: a per-record sum would be larger
    assert any(naive[m]["output"] > deduped[m]["output"] for m in deduped)
    # tool_use blocks written on later records of the same message still count
    assert sum(len(m.tool_calls) for m in record.messages) == tool_uses


def test_claude_code_cost_is_the_harness_figure() -> None:
    record = claude_code.read(CC_MAIN)
    state = _last_cost_state()

    assert record.cost.source == "exact"
    assert record.cost.usd == pytest.approx(state["totalCostUSD"])
    assert sum(record.cost.by_model.values()) == pytest.approx(state["totalCostUSD"])
    # the harness's "[1m]" context suffix is normalized away so it joins messages
    assert all("[" not in model for model in record.cost.by_model)


def test_claude_code_subagent_messages_carry_their_agent() -> None:
    record = claude_code.read(CC_MAIN)
    agents = {m.agent for m in record.messages}
    assert agents == {"main", "super-fr:fr-phase-executor"}


def test_claude_code_unreadable_source_is_unavailable_never_zero(tmp_path: Path) -> None:
    record = claude_code.read(tmp_path / "missing.jsonl")
    assert record.unavailable
    assert record.messages == ()
    assert record.cost.usd is None
    assert record.cost.source == "none"


# --- OpenCode and Hermes, behind one protocol (P1.T2) ---------------------

OC_V1_DB = FIXTURES / "opencode" / "opencode.db"
"""The 1.x-shaped fixture: what a 1.x store holds — refused by name (R14)."""
OC_DB = OC_DB_V2
"""`OC_V1_DB` carried into OpenCode 2's tables (`tests.unit.opencode_v2`)."""
OC2_DB = Path(__file__).resolve().parents[1] / "fixtures" / "opencode" / "two-sessions.db"
HERMES_DB = FIXTURES / "hermes" / "state.db"


def test_every_harness_has_a_reader_behind_one_protocol() -> None:
    from fr.usage.readers import READERS, UsageReader

    assert set(READERS) == {"claude-code", "opencode", "hermes", "omp"}
    assert all(isinstance(reader, UsageReader) for reader in READERS.values())


def test_opencode_paid_session_cost_is_exact() -> None:
    from fr.usage.readers import opencode

    record = opencode.read(OC_DB, "ses_paid")
    assert record.unavailable is None
    assert record.harness == "opencode"
    assert record.cost.source == "exact"
    assert record.cost.usd == pytest.approx(0.0123)
    assert record.cost.by_model == {"claude-sonnet-5": pytest.approx(0.0123)}
    [message] = record.messages
    assert message.model == "claude-sonnet-5"
    # reasoning is billed as output; cache.write has no TTL split -> 5-minute
    assert (message.tokens.input, message.tokens.output, message.tokens.cache_read) == (
        200,
        400,
        10000,
    )
    assert message.tokens.cache_write_5m + message.tokens.cache_write_1h == 2000
    assert [(c.name, c.target) for c in message.tool_calls] == [("shell", "uv run pytest -q")]


def test_opencode_free_model_has_no_dollar_figure_not_zero() -> None:
    from fr.usage.readers import opencode

    record = opencode.read(OC_DB, "ses_free")
    assert record.unavailable is None
    assert len(record.messages) == 1
    assert record.cost.source == "none"
    assert record.cost.usd is None


def test_opencode_missing_database_or_session_is_unavailable(tmp_path: Path) -> None:
    from fr.usage.readers import opencode

    assert opencode.read(tmp_path / "nope.db", "ses_paid").unavailable
    assert opencode.read(OC_DB, "ses_absent").unavailable
    assert not (tmp_path / "nope.db").exists()  # read-only: never creates the file


def test_hermes_actual_cost_is_exact_and_attribution_coarse() -> None:
    from fr.usage.readers import hermes

    record = hermes.read(HERMES_DB, "h_actual")
    assert record.unavailable is None
    assert record.harness == "hermes"
    assert record.attribution == "coarse"
    assert record.cost.source == "exact"
    # the session plus its delegate child, both harness-reported
    assert record.cost.usd == pytest.approx(0.048 + 0.002)
    names = [c.name for m in record.messages for c in m.tool_calls]
    assert names == ["terminal", "read_file", "write_file", "terminal"]
    recorded = [  # fr-captured-root: state.db records the middle path
        "uv run pytest -q",
        "docs/superpowers/specs/x.md",  # fr-captured-root
        "packages/fr/src/fr/x.py",
    ]
    assert [c.target for m in record.messages for c in m.tool_calls][:3] == recorded
    assert {m.agent for m in record.messages} == {"main", "delegate"}


def test_hermes_without_actual_cost_is_estimated() -> None:
    from fr.usage.readers import hermes

    record = hermes.read(HERMES_DB, "h_estimated")
    assert record.cost.source == "estimated"
    assert record.cost.usd == pytest.approx(0.0071)


def test_hermes_zero_token_acp_session_is_unavailable_never_zero() -> None:
    from fr.usage.readers import hermes

    record = hermes.read(HERMES_DB, "h_acp")
    assert record.unavailable is not None
    assert "hermes-agent#6775" in record.unavailable
    assert record.cost.usd is None


def test_hermes_missing_database_is_unavailable(tmp_path: Path) -> None:
    from fr.usage.readers import hermes

    assert hermes.read(tmp_path / "nope.db", "h_actual").unavailable
    assert not (tmp_path / "nope.db").exists()


# --- phase-1 review fixes (p1-r1, p1-r3, p1-r4, p1-r5) ----------------------


def test_opencode_copilot_routed_cost_is_estimated_not_exact() -> None:
    # p1-r1 / spec §5.A.2: Copilot bills by subscription, so OpenCode's non-zero
    # `cost` on a github-copilot message is its own estimate
    from fr.usage.readers import opencode

    record = opencode.read(OC_DB, "ses_copilot")
    assert record.cost.source == "estimated"
    assert record.cost.usd == pytest.approx(0.0184639)


_COMPACTION_ROW = (
    "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) "
    "VALUES ('msg_compact', 'ses_paid', 'compaction', 99, 1792313609000, 1792313609000, "
    """'{"status": "completed", "reason": "auto", "summary": "redacted", "cost": 0, """
    """"model": {"id": "claude-sonnet-5", "providerID": "example-provider"}, """
    """"tokens": {"input": 1000, "output": 200, "reasoning": 10, """
    """"cache": {"read": 5000, "write": 0}}}'"""
    ")"
)
"""A `compaction` row as OpenCode 2.1.3 records one (measured live 2026-10-23 in
the operator store): `data.tokens` and `data.model`, `cost: 0`."""


def test_opencode_compaction_turn_tokens_are_counted_not_zero(tmp_path: Path) -> None:
    # gh#1222: the summarisation call really spent tokens; assistant rows are
    # not the only place OpenCode records them. Missing them under-counts, and
    # a zero is indistinguishable from "no compaction turn".
    from fr.usage.readers import opencode

    record = opencode.read(_db_copy(OC_DB, tmp_path, _COMPACTION_ROW, refold=False), "ses_paid")
    assert record.unavailable is None
    assert len(record.messages) == 2
    compaction = [m for m in record.messages if m.tokens.input == 1000]
    assert len(compaction) == 1
    assert compaction[0].model == "claude-sonnet-5"
    assert (compaction[0].tokens.output, compaction[0].tokens.cache_read) == (210, 5000)
    assert sum(m.tokens.input for m in record.messages) == 1200
    # the harness dollar figure is untouched: $0 is OpenCode's own cost for it
    assert record.cost.usd == pytest.approx(0.0123)
    assert record.cost.source == "exact"


def test_opencode_compaction_row_without_tokens_adds_no_zero_turn(tmp_path: Path) -> None:
    # 15 of the 29 compaction rows in the operator's 2.1.3 store carry no
    # `tokens` (older sessions). Those are unknown, never zero: the row must
    # not become a message that counts a turn and spends nothing.
    from fr.usage.readers import opencode

    statement = (
        "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) "
        "VALUES ('msg_compact_bare', 'ses_paid', 'compaction', 99, 1792313609000, 1792313609000, "
        """'{"status": "completed", "reason": "auto", "summary": "redacted"}'"""
        ")"
    )
    record = opencode.read(_db_copy(OC_DB, tmp_path, statement, refold=False), "ses_paid")
    assert record.unavailable is None
    assert len(record.messages) == 1
    assert record.messages[0].tokens.input == 200


def test_opencode_session_is_exact_only_if_every_priced_message_is() -> None:
    from fr.usage.readers import opencode

    record = opencode.read(OC_DB, "ses_mixed")
    assert record.cost.source == "estimated"
    assert record.cost.usd == pytest.approx(0.0123 + 0.0184639)
    assert opencode.read(OC_DB, "ses_paid").cost.source == "exact"


def _db_copy(src: Path, tmp_path: Path, *statements: str, refold: bool = True) -> Path:
    import sqlite3

    db = tmp_path / src.name
    shutil.copy(src, db)
    con = sqlite3.connect(db)
    for statement in statements:
        con.execute(statement)
    con.commit()
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    return to_v2(db) if refold and "session_message" in tables else db


@pytest.mark.parametrize(
    "statement",
    [
        # a non-numeric cell where a count belongs
        "UPDATE messages SET token_count = 'many' WHERE session_id = 'h_actual'",
        # a timestamp no clock can hold
        "UPDATE messages SET timestamp = 'yesterday' WHERE session_id = 'h_actual'",
        # bytes that are not UTF-8 in a TEXT column
        "UPDATE messages SET tool_calls = CAST(x'fffe' AS TEXT) WHERE session_id = 'h_actual'",
    ],
)
def test_hermes_one_bad_row_is_unavailable_never_a_crash(tmp_path: Path, statement: str) -> None:
    # p1-r3 / spec §5.A.7: a reader reports, it never raises
    from fr.usage.readers import hermes

    record = hermes.read(_db_copy(HERMES_DB, tmp_path, statement), "h_actual")
    assert record.unavailable
    assert record.cost.usd is None


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE session_message SET time_created = 99999999999999999999 WHERE id = 'msg_a1'",
        "UPDATE session_message SET data = CAST(x'fffe' AS TEXT) WHERE id = 'msg_a1'",
        "UPDATE session_message SET time_created = 'noon' WHERE id = 'msg_a1'",
    ],
)
def test_opencode_one_bad_row_is_unavailable_or_tolerated_never_a_crash(
    tmp_path: Path, statement: str
) -> None:
    from fr.usage.readers import opencode

    record = opencode.read(_db_copy(OC_DB, tmp_path, statement, refold=False), "ses_paid")
    # a row the reader can read around (a non-numeric time) is tolerated and
    # keeps the whole figure; one it cannot is `unavailable` — never a partial
    # sum still labelled `exact` (p4-r2)
    (tmp_path / "ok").mkdir()
    healthy = opencode.read(_db_copy(OC_DB, tmp_path / "ok", "SELECT 1", refold=False), "ses_paid")
    if record.unavailable:
        assert record.cost.usd is None
    else:
        assert record.cost.usd == pytest.approx(healthy.cost.usd)
        assert record.cost.source == healthy.cost.source


def test_opencode_an_unparseable_message_row_is_unavailable_naming_it(tmp_path: Path) -> None:
    from fr.usage.readers import opencode

    db = _db_copy(
        OC_DB,
        tmp_path,
        "UPDATE session_message SET data = '{not json' WHERE id = 'msg_a1'",
        refold=False,
    )
    record = opencode.read(db, "ses_paid")
    assert record.unavailable and "msg_a1" in record.unavailable
    assert record.cost.usd is None


def test_hermes_unrecorded_per_model_cost_is_omitted_not_priced_at_zero(tmp_path: Path) -> None:
    # p1-r4: Hermes defaults session_model_usage costs to 0 — "not recorded", not
    # "$0". With every per-model figure absent, the session total is split over
    # the messages by tokens, not dumped into unattributed.
    from fr.usage.readers import hermes
    from fr.usage.rollup import rollup

    db = _db_copy(
        HERMES_DB,
        tmp_path,
        "UPDATE session_model_usage SET actual_cost_usd = 0, estimated_cost_usd = 0",
    )
    record = hermes.read(db, "h_actual")
    assert record.cost.source == "exact"
    assert record.cost.by_model == {}
    result = rollup([record])
    assert result.by_sub.get("unattributed", 0.0) == pytest.approx(0.0)
    assert sum(result.by_activity.values()) == pytest.approx(0.05)


def test_hermes_mixed_actual_and_estimated_rows_sum_per_row_as_estimated(tmp_path: Path) -> None:
    # p1-r5: the child has only an estimate; the session still has a figure
    from fr.usage.readers import hermes

    db = _db_copy(
        HERMES_DB,
        tmp_path,
        "UPDATE sessions SET actual_cost_usd = NULL WHERE id = 'h_actual_child'",
        "UPDATE session_model_usage SET actual_cost_usd = 0 WHERE session_id = 'h_actual_child'",
    )
    record = hermes.read(db, "h_actual")
    assert record.cost.source == "estimated"
    assert record.cost.usd == pytest.approx(0.048 + 0.002)
    assert record.cost.by_model == {"anthropic/claude-sonnet-5": pytest.approx(0.048 + 0.002)}


def test_hermes_a_row_with_no_figure_at_all_leaves_the_session_unpriced(tmp_path: Path) -> None:
    from fr.usage.readers import hermes

    db = _db_copy(
        HERMES_DB,
        tmp_path,
        "UPDATE sessions SET actual_cost_usd = NULL, estimated_cost_usd = NULL "
        "WHERE id = 'h_actual_child'",
    )
    record = hermes.read(db, "h_actual")
    assert record.cost.source == "none"
    assert record.cost.usd is None


# --- dispatch-brief sizes (p2-r24) -------------------------------------------


def test_claude_code_briefs_are_the_dispatch_prompt_sizes() -> None:
    """The parent transcript's Agent tool_use `input.prompt`, measured — keyed
    by the dispatched agent's id when its stream is attributable (the meta's
    `toolUseId`), else by the tool_use id. Only a size; never the text."""
    from fr.usage.readers import claude_code

    record = claude_code.read(CC_MAIN)
    assert record.briefs == {"af7cb1e9fc08366c6": 2480, "toolu_01UnnGBPuZbTDsutzsmhochi": 96}


def test_opencode_briefs_are_the_task_prompt_sizes_keyed_by_child_session() -> None:
    from fr.usage.readers import opencode

    assert opencode.read(OC_DB, "ses_mixed").briefs == {"ses_child": 1009}
    assert opencode.read(OC_DB, "ses_paid").briefs == {}


# --- agent_id on every message (cost-evidence spec §A, R1) --------------------


def test_claude_code_messages_carry_the_subagent_stream_id() -> None:
    record = claude_code.read(CC_MAIN)
    by_agent = {
        m.agent: {x.agent_id for x in record.messages if x.agent == m.agent}
        for m in record.messages
    }
    assert by_agent["main"] == {None}
    assert by_agent["super-fr:fr-phase-executor"] == {"af7cb1e9fc08366c6"}


def test_hermes_child_messages_carry_the_child_session_id() -> None:
    from fr.usage.readers import hermes

    record = hermes.read(HERMES_DB, "h_actual")
    assert {m.agent_id for m in record.messages if m.agent == "main"} == {None}
    assert {m.agent_id for m in record.messages if m.agent == "delegate"} == {"h_actual_child"}


def test_opencode_child_messages_carry_the_child_session_id(tmp_path: Path) -> None:
    from fr.usage.readers import opencode

    db = _db_copy(
        OC_DB,
        tmp_path,
        "INSERT INTO session (id, parent_id, directory, title, time_created) "
        "VALUES ('ses_child', 'ses_mixed', '/work/example', 'child', 0)",
        "UPDATE message SET session_id = 'ses_child' WHERE id = 'msg_a5'",
    )
    record = opencode.read(db, "ses_mixed")
    assert sorted(str(m.agent_id) for m in record.messages) == ["None", "ses_child"]


# --- OpenCode 2 (spec 2026-10-20-opencode-2-support R13, R14) ---------------


def test_opencode_2_session_figures_are_the_stores_own() -> None:
    from fr.usage.readers import opencode

    record = opencode.read(OC2_DB, "ses_v2demo")
    assert record.unavailable is None
    assert record.cost.source == "exact"
    assert record.cost.usd == pytest.approx(0.0123 + 0.002)
    assert record.cost.by_model == {"example-model": pytest.approx(0.0143)}
    main = [m for m in record.messages if m.agent == "main"]
    child = [m for m in record.messages if m.agent_id == "ses_v2child"]
    assert len(main) == 2 and len(child) == 1
    assert child[0].agent == "general"
    first = main[0]
    assert first.model == "example-model"
    assert (first.tokens.input, first.tokens.output, first.tokens.cache_read) == (1200, 350, 4000)
    assert first.tokens.cache_write_5m == 600
    assert [c.name for c in first.tool_calls] == ["skill", "question", "shell", "subagent"]
    # a migrated 1.x `bash` item reads as `shell` (the one alias table)
    assert [c.name for c in main[1].tool_calls] == ["shell"]
    assert record.briefs == {"ses_v2child": len("do the demo")}


def test_opencode_2_session_with_no_priced_message_renders_a_dash_not_zero() -> None:
    from fr.usage.readers import opencode
    from fr.usage.render import _usd

    free = opencode.read(OC_DB, "ses_free")
    assert free.unavailable is None
    assert free.cost.usd is None and free.cost.source == "none"
    assert _usd(free.cost.usd) == "—"


def test_opencode_1x_only_session_is_unavailable_naming_1x_and_the_upgrade() -> None:
    from fr.usage.readers import opencode

    for db, session in ((OC2_DB, "ses_v1only"), (OC_V1_DB, "ses_paid")):
        record = opencode.read(db, session)
        assert record.unavailable is not None
        assert "OpenCode 1.x" in record.unavailable
        assert "upgrade opencode; super-fr supports 2.0 only" in record.unavailable
        assert record.cost.usd is None
        assert record.messages == ()


# --- why a Claude Code session has no price (super-fr#2288, R1, R2) ---------


def _staged(tmp_path: Path, edit) -> Path:
    """The fixture session copied to `tmp_path`, its main transcript edited in place."""
    root = tmp_path / "claude-code"
    shutil.copytree(FIXTURES / "claude-code", root)
    main = root / CC_MAIN.name
    records = _records(main)
    edit(records)
    main.write_text("".join(json.dumps(r) + "\n" for r in records))
    return main


def _last_state_index(records: list[dict]) -> int:
    return max(i for i, r in enumerate(records) if r.get("type") == "cost-state")


def _assistant(message_id: str, model: str = "claude-fable-5-1") -> dict:
    usage = {"input_tokens": 3, "output_tokens": 7, "cache_read_input_tokens": 11}
    return {
        "type": "assistant",
        "isSidechain": False,
        "message": {"id": message_id, "model": model, "usage": usage, "content": []},
    }


def _drop_states(records: list[dict]) -> None:
    records[:] = [r for r in records if r.get("type") != "cost-state"]


def _set_total(value: object):
    def edit(records: list[dict]) -> None:
        state = records[_last_state_index(records)]
        if value is _ABSENT:
            del state["totalCostUSD"]
        else:
            state["totalCostUSD"] = value

    return edit


_ABSENT = object()


def _flag_unknown_model(records: list[dict]) -> None:
    records[_last_state_index(records)]["hasUnknownModelCost"] = True


def _work_after(records: list[dict]) -> None:
    records.append(_assistant("msg_new_after_the_price"))


def _flag_and_work(records: list[dict]) -> None:
    _flag_unknown_model(records)
    _work_after(records)


def _tokens(record) -> list[tuple]:
    return sorted(
        (m.model, m.agent, tuple(m.tokens.model_dump().values())) for m in record.messages
    )


@pytest.mark.parametrize(
    ("edit", "reason", "adds_message"),
    [
        (_drop_states, "no-price-record", False),
        (_set_total(_ABSENT), "price-unusable", False),
        (_set_total("5.55"), "price-unusable", False),
        (_set_total(True), "price-unusable", False),
        (_work_after, "price-incomplete", True),
        (_flag_unknown_model, "model-unpriced", False),
        (_flag_and_work, "price-incomplete", True),
    ],
)
def test_an_unpriced_claude_code_session_names_its_one_reason(
    tmp_path: Path, edit, reason: str, adds_message: bool
) -> None:
    record = claude_code.read(_staged(tmp_path, edit))
    plain = claude_code.read(CC_MAIN)

    assert record.unavailable is None
    assert record.cost.missing == reason
    assert record.cost.usd is None and record.cost.source == "none"
    assert record.cost.by_model == {}
    if adds_message:
        assert len(record.messages) == len(plain.messages) + 1
    else:  # the tokens stay whole whatever happened to the price
        assert _tokens(record) == _tokens(plain)


def _repeat_earlier_message(records: list[dict]) -> None:
    earlier = next(r for r in records[: _last_state_index(records)] if r.get("type") == "assistant")
    records.append(json.loads(json.dumps(earlier)))


def _synthetic_after(records: list[dict]) -> None:
    records.append(_assistant("msg_synthetic_filler", model="<synthetic>"))


def _work_then_new_price(records: list[dict]) -> None:
    state = json.loads(json.dumps(records[_last_state_index(records)]))
    state["totalCostUSD"] = 6.25
    records.append(_assistant("msg_work_before_the_new_price"))
    records.append(state)


@pytest.mark.parametrize("edit", [_repeat_earlier_message, _synthetic_after])
def test_a_copy_or_a_filler_after_the_price_is_not_work(tmp_path: Path, edit) -> None:
    record = claude_code.read(_staged(tmp_path, edit))
    plain = claude_code.read(CC_MAIN)

    assert record.cost.missing is None
    assert record.cost.source == "exact"
    assert record.cost.usd == pytest.approx(_last_cost_state()["totalCostUSD"])
    assert _tokens(record) == _tokens(plain)


def test_a_new_price_after_the_work_prices_the_session(tmp_path: Path) -> None:
    record = claude_code.read(_staged(tmp_path, _work_then_new_price))

    assert record.cost.missing is None
    assert record.cost.source == "exact" and record.cost.usd == pytest.approx(6.25)


def test_the_fixture_as_it_is_is_priced_with_no_reason() -> None:
    record = claude_code.read(CC_MAIN)
    assert record.cost.source == "exact" and record.cost.missing is None


def test_other_harnesses_unpriced_sessions_carry_no_reason(tmp_path: Path) -> None:
    from fr.usage.readers import hermes, omp, opencode

    from tests.unit.omp_fixture import MAIN_ID, lay_out

    def strip(records: list[dict]) -> None:
        for r in records:
            usage = (r.get("message") or {}).get("usage") or r.get("usage")
            if isinstance(usage, dict):
                usage.pop("cost", None)

    db = _db_copy(
        HERMES_DB,
        tmp_path,
        "UPDATE sessions SET actual_cost_usd = NULL, estimated_cost_usd = NULL "
        "WHERE id = 'h_actual_child'",
    )
    layout = lay_out(tmp_path / "omp", edit_main=strip, edit_sub=strip)
    for record in (
        opencode.read(OC_DB, "ses_free"),
        hermes.read(db, "h_actual"),
        omp.read(layout.main, MAIN_ID),
    ):
        assert record.cost.usd is None
        assert record.cost.missing is None
