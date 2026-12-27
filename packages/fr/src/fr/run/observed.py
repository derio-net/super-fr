"""One harness-neutral view of a harness session — what every transcript gate
reads (spec 2026-10-02-opencode-observe-2 §A, R4).

A gate asks an `ObservedSession` what happened in a session: the operator
question rounds answered, the subagents it dispatched and what each returned,
the files it read, the shells it ran, the logs it wrote. Two backends answer:
`ClaudeCodeSession` (the session's JSONL transcript, today's readers in
`fr.run.telemetry` moved behind the protocol) and `OpenCodeSession`
(`opencode.db`, read-only, scoped to one session id).

Every method keeps the three-valued contract the transcript gates were built
on: `None` = could not read, `False` / `[]` = read and found nothing.
"""

from __future__ import annotations

import datetime as _dt
import functools
import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from fr.run import omp_store as omp
from fr.run.opencode_store import (
    ACTIVE_SINCE,
    DISPATCH_TOOL,
    MESSAGES_OF,
    MESSAGES_OF_SINCE,
    QUESTION_TOOL,
    READ_TOOL,
    SESSION_CHILDREN,
    SESSION_PARENT,
    SHELL_TOOL,
    TOP_LEVEL_MESSAGES_SINCE,
    V1_ONLY_REASON,
    StoredMessage,
    ToolItem,
    dispatch_agent,
    dispatch_child,
    dispatch_parent,
    final_text,
    rows_state,
    store_version,
    tool_items,
)
from fr.run.opencode_store import messages as store_messages
from fr.run.opencode_store import query as store_query

if TYPE_CHECKING:
    from fr.run.telemetry import Dispatch, Round


@dataclass(frozen=True)
class ChildDispatch:
    """One subagent this session dispatched."""

    agent_id: str
    """Claude Code: the subagent's agentId; OpenCode: the child session id."""
    agent_type: str | None
    started: _dt.datetime | None
    returned: str | None
    """The child's final message as the dispatcher received it; `None` while it
    runs, or when it cannot be read."""
    first_started: _dt.datetime | None = None
    """When this session FIRST dispatched the child, whatever `since` was asked: OpenCode
    records a resume as another dispatch of the same child session, so `started` (the
    latest) would pass a resumed child as fresh (spec 2026-12-batch-review-convergence
    R11). `None` where it cannot be read; a reader then takes `started`."""


@dataclass(frozen=True)
class AgentAnswer:
    """One answer an agent gave: when it gave it (`at`), when the turn that ended in it
    began (`began`: its first activity after the answer before, the message that set it to
    work or a tool call of its own), and its text."""

    at: _dt.datetime
    began: _dt.datetime | None
    text: str


@dataclass(frozen=True)
class AgentCall:
    """One tool call of a subagent; `at` is None when its record carries no readable time."""

    at: _dt.datetime | None
    tool: str
    input: Mapping[str, Any]


@dataclass(frozen=True)
class ChildRecord:
    """One subagent this session dispatched and everything its own transcript shows, read
    once. A child whose transcript is gone is listed too, with `answers` and `calls` None:
    unreadable, never "gave none"."""

    dispatch: ChildDispatch
    answers: list[AgentAnswer] | None
    """Every answer, oldest first."""
    calls: list[AgentCall] | None

    @property
    def agent_id(self) -> str:
        return self.dispatch.agent_id

    @property
    def first_started(self) -> _dt.datetime | None:
        return self.dispatch.first_started or self.dispatch.started


_ALWAYS = _dt.datetime(1970, 1, 1, tzinfo=_dt.UTC)

TurnEvent = tuple[Literal["prompt", "work", "answer"], _dt.datetime | None, str]
"""One event of an agent's own transcript: a message that set it to work, work of its own (a
tool call), or an answer."""

RESUME_READABLE: Mapping[str, str] = {
    "claude-code": "tests/fixtures/transcripts/claude-code-resume",
    "omp": "tests/fixtures/omp/resume",
}
"""The harnesses on which fr reads what a RESUMED agent answered, each with the captured
resume that shows how (spec 2026-12-batch-review-convergence R12; a test ties every entry
to its fixture). Every other harness offers fresh agents only: OpenCode has no captured
resume, and fr reads no Hermes session at all."""


def answers_after(events: Iterable[TurnEvent], since: _dt.datetime) -> list[AgentAnswer]:
    """The answers at or after `since`, each with the start of its turn: the agent's first
    activity after its previous answer. The reading of "text after a moment" every backend
    shares; a turn with no answer yet (an agent still at work) gives none."""
    found: list[AgentAnswer] = []
    began: _dt.datetime | None = None
    for kind, at, text in events:
        if kind != "answer":
            began = at if began is None else began
            continue
        if at is not None and at >= since:
            found.append(AgentAnswer(at, began, text))
        began = None
    return found


class ObservedSession(Protocol):
    @property
    def harness(self) -> str:
        """The `detect_harness` key of the backend."""
        ...

    @property
    def session(self) -> str:
        """The session id this view reads."""
        ...

    def answered_rounds(self, since: _dt.datetime) -> list[Round] | None: ...

    def dispatches(self, since: _dt.datetime) -> list[ChildDispatch] | None: ...

    def answers(self, agent_id: str, since: _dt.datetime) -> list[AgentAnswer] | None:
        """Every answer the child `agent_id` gave at or after `since`, oldest first; `[]`
        for a child this session never dispatched, `None` when its transcript cannot be
        read."""
        ...

    def children(self) -> list[ChildRecord] | None:
        """Every subagent this session ever dispatched, each transcript read once."""
        ...

    def child(self, agent_id: str) -> ObservedSession | Literal[False] | None: ...

    def first_read(
        self, path: Path, since: _dt.datetime, *, not_before: _dt.datetime | None = None
    ) -> _dt.datetime | Literal[False] | None: ...

    def first_shell_executing(
        self, script: Path, since: _dt.datetime
    ) -> _dt.datetime | Literal[False] | None: ...

    def wrote_windows(
        self, log: Path, since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None: ...

    def ran_windows(
        self, matches: Callable[[str], bool], since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None: ...


_TIER_SUFFIXES = ("-mechanical", "-standard", "-hard")


def agent_name(agent_type: str) -> str:
    """`agent_type` without a plugin qualifier (`super-fr:`) or an OpenCode
    tier suffix (`-mechanical`, `-standard`, `-hard`): the one spelling every
    agent-type comparison uses."""
    bare = agent_type.split(":", 1)[-1]
    for suffix in _TIER_SUFFIXES:
        if bare.endswith(suffix):
            return bare[: -len(suffix)]
    return bare


def _iso(stamp: _dt.datetime) -> str:
    return stamp.isoformat()


def _since(answers: list[AgentAnswer] | None, since: _dt.datetime) -> list[AgentAnswer] | None:
    return None if answers is None else [a for a in answers if a.at >= since]


@dataclass(frozen=True)
class _Transcript:
    """What the readers take from one subagent's transcript: kept instead of its records."""

    returned: str | None
    answers: list[AgentAnswer]
    calls: list[AgentCall]


@dataclass(frozen=True)
class _ClaudeParent:
    """What the readers of subagents take from an orchestrator's stream."""

    dispatched: list[Dispatch]
    results: dict[str, str]
    launched: dict[str, tuple[str | None, _dt.datetime | None, str]]


@dataclass(frozen=True)
class ClaudeCodeSession:
    """One Claude Code transcript file: the orchestrator's own
    `<session>.jsonl` (`main_thread`, its sidechain records skipped), or one
    subagent's `agent-<id>.jsonl` (sidechain throughout, read whole). Every
    method delegates to the reader `fr.run.telemetry` always had. A view is one reading:
    the dispatch list and each subagent's transcript are read once and kept, so asking
    about every child costs one pass, not one per child."""

    transcript: Path
    session: str
    main_thread: bool = True
    harness: str = "claude-code"

    def answered_rounds(self, since: _dt.datetime) -> list[Round] | None:
        from fr.run.telemetry import answered_rounds_in

        return answered_rounds_in(self.transcript, since)

    def dispatches(self, since: _dt.datetime) -> list[ChildDispatch] | None:
        """`returned` is the child's own `SubagentHandback` report when it
        made one (a backgrounded dispatch — the parent then holds only a
        launch ack), else the parent-side `tool_result` text when that is not
        a launch ack, else `None` (review p1-r3)."""
        parent = self._parent
        if parent is None:
            return None
        return [
            self._dispatch(d, parent)
            for d in parent.dispatched
            if d.started is not None and d.started >= since
        ]

    @functools.cached_property
    def _parent(self) -> _ClaudeParent | None:
        from fr.run.telemetry import (
            _read_records,
            attribute_dispatches,
            dispatch_results,
            launched_agents,
        )

        records = _read_records(self.transcript)
        if records is None:
            return None
        return _ClaudeParent(
            attribute_dispatches(self.transcript, records),
            dispatch_results(records),
            launched_agents(records),
        )

    @functools.cached_property
    def _read(self) -> dict[str, _Transcript | None]:
        return {}

    def _transcript(self, d: Dispatch) -> _Transcript | None:
        from fr.run.telemetry import _read_records, _tool_uses, answer_events, handback_message

        if d.agent_id not in self._read:
            records = _read_records(d.transcript)
            self._read[d.agent_id] = (
                None
                if records is None
                else _Transcript(
                    handback_message(records),
                    answers_after(answer_events(records), _ALWAYS),
                    [
                        AgentCall(
                            at,
                            str(block.get("name")),
                            given if isinstance(given := block.get("input"), Mapping) else {},
                        )
                        for at, block in _tool_uses(records)
                    ],
                )
            )
        return self._read[d.agent_id]

    def _dispatch(self, d: Dispatch, parent: _ClaudeParent) -> ChildDispatch:
        own = self._transcript(d)
        handback = own.returned if own is not None else None
        return ChildDispatch(
            agent_id=d.agent_id,
            agent_type=d.agent_type,
            started=d.started,
            returned=handback if handback is not None else parent.results.get(d.tool_use_id),
            # One `Agent` call per child: a resume is `SendMessage`, never a dispatch.
            first_started=d.started,
        )

    def answers(self, agent_id: str, since: _dt.datetime) -> list[AgentAnswer] | None:
        parent = self._parent
        if parent is None:
            return None
        found = next((d for d in parent.dispatched if d.agent_id == agent_id), None)
        if found is None:
            return []
        own = self._transcript(found)
        return _since(own.answers if own is not None else None, since)

    def children(self) -> list[ChildRecord] | None:
        parent = self._parent
        if parent is None:
            return None
        found = [
            ChildRecord(
                self._dispatch(d, parent),
                own.answers if (own := self._transcript(d)) is not None else None,
                own.calls if own is not None else None,
            )
            for d in parent.dispatched
        ]
        listed = {d.agent_id for d in parent.dispatched}
        for agent, (kind, at, call) in parent.launched.items():
            if agent not in listed:
                lost = ChildDispatch(agent, kind, at, parent.results.get(call), at)
                found.append(ChildRecord(lost, None, None))
        return found

    def child(self, agent_id: str) -> ClaudeCodeSession | Literal[False] | None:
        from fr.run.telemetry import witness_transcript

        found = witness_transcript(self.transcript, agent_id)
        if not isinstance(found, Path):
            return found
        return ClaudeCodeSession(found, agent_id, main_thread=False)

    def first_read(
        self, path: Path, since: _dt.datetime, *, not_before: _dt.datetime | None = None
    ) -> _dt.datetime | Literal[False] | None:
        from fr.run.telemetry import read_file_since

        return read_file_since(
            self.transcript,
            path,
            _iso(since),
            not_before=not_before,
            main_thread=self.main_thread,
        )

    def first_shell_executing(
        self, script: Path, since: _dt.datetime
    ) -> _dt.datetime | Literal[False] | None:
        from fr.run.telemetry import shell_named_since

        return shell_named_since(self.transcript, script, _iso(since), main_thread=self.main_thread)

    def wrote_windows(
        self, log: Path, since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        from fr.run.telemetry import wrote_since

        return wrote_since(self.transcript, log, _iso(since), main_thread=self.main_thread)

    def ran_windows(
        self, matches: Callable[[str], bool], since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        from fr.run.telemetry import ran_since

        return ran_since(self.transcript, matches, _iso(since), main_thread=self.main_thread)


# --- OpenCode -------------------------------------------------------------

OPENCODE_QUESTION_TOOL = QUESTION_TOOL
"""OpenCode's operator-question tool: `state.input.questions[]`, answered
`status: completed` with `state.metadata.answers: [[str]]`, declined
`status: error`, pending `status: running`."""

OPENCODE_ROUND_NEUTRAL_TOOLS = frozenset({"todowrite", "todoread"})
"""OpenCode's counterpart of `telemetry.ROUND_NEUTRAL_TOOLS`: its own
progress-tracking tools, which do not close a question round."""

_TASK_RESULT = re.compile(r"<task_result>(.*)</task_result>", re.DOTALL)

ToolPart = ToolItem
"""The name the readers used before OpenCode 2 (one `part` row); now one
`tool` item of a message, from its `session_part` rows or inline `data.content[]`
(`fr.run.opencode_store.read_messages`)."""


def _answered(part: ToolItem) -> bool:
    answers = part.metadata.get("answers")
    return (
        part.status == "completed"
        and isinstance(answers, list)
        and any(isinstance(a, list) and a for a in answers)
    )


def _answer_pairs(part: ToolItem) -> list[tuple[str, str]]:
    """(question, answer) for one answered call: `metadata.answers[i]` answers
    `input.questions[i]`. One selected option is its label; anything else (several,
    none) is its JSON text, which never equals a label. A count mismatch pairs
    nothing: fr does not guess which answer belongs to which question."""
    questions = part.input.get("questions") if isinstance(part.input, Mapping) else None
    answers = part.metadata.get("answers")
    if not isinstance(questions, list) or not isinstance(answers, list):
        return []
    if len(questions) != len(answers):
        return []
    pairs: list[tuple[str, str]] = []
    for question, answer in zip(questions, answers, strict=True):
        text = question.get("question") if isinstance(question, Mapping) else None
        if not isinstance(text, str):
            continue
        chosen = (
            answer[0]
            if isinstance(answer, list) and len(answer) == 1 and isinstance(answer[0], str)
            else json.dumps(answer)
        )
        pairs.append((text, chosen))
    return pairs


def _query(db: Path, sql: str, params: tuple[object, ...]) -> list[tuple[Any, ...]] | None:
    """Rows of one read-only query on OpenCode's database; `None` when it
    cannot be read (missing, locked, another schema)."""
    return store_query(db, sql, params)


def _messages(db: Path, sql: str, params: tuple[object, ...]) -> list[StoredMessage] | None:
    stored = store_messages(db, sql, params)
    if stored is None:
        return None
    # p4-r2: a row whose data does not parse could hold the very call being
    # looked for — the observation is unreadable, never "nothing found".
    return None if any(m.unreadable for m in stored) else stored


def _wrote_windows(
    db: Path, log: Path, start: _dt.datetime, session: str | None
) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
    from fr.run.telemetry import _writes

    return _ran_windows(db, lambda command: _writes(command, log), start, session, log=log)


def _ran_windows(
    db: Path,
    matches: Callable[[str], bool],
    start: _dt.datetime,
    session: str | None,
    *,
    log: Path | None = None,
) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
    """The `(start, end)` of every `shell` call whose command `matches` (for the
    write-target witness: WROTE `log`), started at or
    after `start`, completed with exit 0 — in `session`, or (`None`) in any
    TOP-LEVEL session (a subagent is a child session, `parent_id` set).
    `None` when the database cannot be read.

    A READABLE database is not necessarily the right one (gh#740: OpenCode ran
    under `XDG_DATA_HOME`, fr read `~/.local/share`). The orchestrator calling
    this is itself mid-`shell`, a message of its session, so a database that
    recorded no message at all since the unit opened cannot hold it: that is
    `None` (unobserved), never `[]`, which refuses as "nobody wrote it".
    Activity is read from `session_message.time_updated`. Exit 0
    (`state.metadata.exit`) stands in for Claude Code's `is_error`. A detached
    writer's window is extended only when there is a `log` to read its `exit=`
    line from.
    """
    from fr.run.telemetry import _BashCall

    since_ms = int(start.timestamp() * 1000)
    active = _query(db, ACTIVE_SINCE, (since_ms,))
    if session is None:
        messages = _messages(db, TOP_LEVEL_MESSAGES_SINCE, (since_ms,))
    else:
        messages = _messages(db, MESSAGES_OF_SINCE, (session, since_ms))
    if active is None or messages is None or not active:
        return None
    calls: list[_BashCall] = []
    for part in tool_items(messages):
        if part.tool != SHELL_TOOL or part.status != "completed":
            continue
        command = part.input.get("command")
        exit_code = part.metadata.get("exit")
        if (
            isinstance(command, str)
            and part.began is not None
            and part.ended is not None
            and part.began >= start
        ):
            calls.append(
                _BashCall(
                    part.began,
                    part.ended,
                    command,
                    exit_code if type(exit_code) is int else None,
                    part.output or "",
                )
            )
    return _call_windows(calls, matches, log)


def _call_windows(
    calls: list[Any], matches: Callable[[str], bool], log: Path | None
) -> list[tuple[_dt.datetime, _dt.datetime]]:
    """The `(began, ended)` of every call in `calls` (`fr.run.telemetry._BashCall`) that
    exited 0 and whose command `matches`; a detached writer's window is extended to the
    first later command of the orchestrator that showed its `exit=0` line in `log`. Shared
    by every store that reads shell calls (OpenCode's database, omp's JSONL)."""
    from fr.run.telemetry import _detaches, _seen_exit

    calls.sort(key=lambda c: (c.began, c.ended))
    windows: list[tuple[_dt.datetime, _dt.datetime]] = []
    for call in calls:
        if call.exit_code != 0 or not matches(call.command):
            continue
        windows.append((call.began, call.ended))
        if log is not None and _detaches(call.command):
            seen = _seen_exit(call, calls, log)
            if seen is not None:
                windows.append((call.began, seen))
    return windows


@dataclass(frozen=True)
class OpenCodeSession:
    """One OpenCode 2 session of `opencode.db`, read-only: its OWN
    `session_message` rows' tool items for rounds, reads, shells and writes;
    its `subagent` items for dispatches (spec 2026-10-20 §D). A child session
    is a view of the same kind, reached through `child`."""

    db: Path
    session: str
    harness: str = "opencode"

    def _known(self) -> bool:
        """Is this session a `session_v2` row — readable AND the right
        database? A readable database that does not hold it is the wrong one
        (gh#740), which reads as unobserved, never as "nothing happened"; a 1.x
        session (`v1-only`) is not known either (R14)."""
        return store_version(self.db, self.session) == "v2"

    def _parts(self) -> list[ToolItem] | None:
        messages = _messages(self.db, MESSAGES_OF, (self.session,))
        # Only an EMPTY answer needs the second question (review p1-r2): a
        # session with messages is plainly a row of this database.
        if messages is None or (not messages and not self._known()):
            return None
        return tool_items(messages)

    def answered_rounds(self, since: _dt.datetime) -> list[Round] | None:
        from fr.run.telemetry import _question_options, _question_texts, question_rounds

        parts = self._parts()
        if parts is None:
            return None
        return question_rounds(
            (
                (
                    p.tool,
                    p.call_id,
                    _question_texts(p.input) if p.tool == OPENCODE_QUESTION_TOOL else [],
                    p.began,
                    _question_options(p.input) if p.tool == OPENCODE_QUESTION_TOOL else None,
                )
                for p in parts
            ),
            since,
            question_tool=OPENCODE_QUESTION_TOOL,
            neutral=OPENCODE_ROUND_NEUTRAL_TOOLS,
            answered=lambda: {
                p.call_id
                for p in parts
                if p.tool == OPENCODE_QUESTION_TOOL and p.call_id and _answered(p)
            },
            pairs=lambda: {
                p.call_id: _answer_pairs(p)
                for p in parts
                if p.tool == OPENCODE_QUESTION_TOOL and p.call_id and _answered(p)
            },
        )

    @functools.cached_property
    def _children(self) -> set[str] | None:
        rows = _query(self.db, SESSION_CHILDREN, (self.session,))
        if rows is None or (not rows and not self._known()):
            return None
        return {row[0] for row in rows}

    def _final_text(self, session: str) -> str | None:
        messages = _messages(self.db, MESSAGES_OF, (session,))
        return final_text(messages or ())

    def dispatches(self, since: _dt.datetime) -> list[ChildDispatch] | None:
        parts = self._parts()
        children = self._children
        if parts is None or children is None:
            return None
        # One child per SESSION (review p2-r1): OpenCode resumes a subagent by
        # reusing its session, so sending a reviewer back is a second dispatch
        # item for the same child. Keyed by child, the latest dispatch wins, and
        # the first one, before `since` too, is its `first_started`.
        found: dict[str, ChildDispatch] = {}
        first: dict[str, _dt.datetime] = {}
        for part in parts:
            child = dispatch_child(part)
            if (
                part.tool != DISPATCH_TOOL
                or part.began is None
                or child is None
                # Both keys must agree: the item's parent AND the child
                # session's row.
                or dispatch_parent(part) != self.session
                or child not in children
            ):
                continue
            first[child] = min(first.get(child, part.began), part.began)
            if part.began < since:
                continue
            returned: str | None = None
            if part.status != "running":
                returned = self._final_text(child)
                if returned is None and part.output is not None:
                    match = _TASK_RESULT.search(part.output)
                    returned = match.group(1) if match else None
            found.pop(child, None)
            found[child] = ChildDispatch(
                agent_id=child,
                agent_type=dispatch_agent(part),
                started=part.began,
                returned=returned,
            )
        return [replace(d, first_started=first[d.agent_id]) for d in found.values()]

    def answers(self, agent_id: str, since: _dt.datetime) -> list[AgentAnswer] | None:
        """The child session's answers: an assistant message whose last item is a text.
        Read, not offered for a resume: no OpenCode resume is captured (`RESUME_READABLE`)."""
        if self._children is None:
            return None
        if agent_id not in self._children:
            return []
        messages = _messages(self.db, MESSAGES_OF, (agent_id,))
        return None if messages is None else self._answers(messages, since)

    def children(self) -> list[ChildRecord] | None:
        dispatched = self.dispatches(_ALWAYS)
        if dispatched is None:
            return None
        found: list[ChildRecord] = []
        for d in dispatched:
            messages = _messages(self.db, MESSAGES_OF, (d.agent_id,))
            if messages is None:
                found.append(ChildRecord(d, None, None))
                continue
            calls = [AgentCall(i.began, i.tool, i.input) for i in tool_items(messages)]
            found.append(ChildRecord(d, self._answers(messages, _ALWAYS), calls))
        return found

    @staticmethod
    def _answers(messages: list[StoredMessage], since: _dt.datetime) -> list[AgentAnswer]:
        events: list[TurnEvent] = []
        for message in messages:
            at = (
                _dt.datetime.fromtimestamp(message.created_ms / 1000, tz=_dt.UTC)
                if message.created_ms is not None
                else None
            )
            items = message.content
            last = items[-1] if items else {}
            text = last.get("text")
            if message.type == "user":
                events.append(("prompt", at, ""))
            elif message.type == "assistant" and last.get("type") == "text" and text:
                events.append(("answer", at, str(text)))
            elif message.type == "assistant":
                events.append(("work", at, ""))
        return answers_after(events, since)

    def child(self, agent_id: str) -> OpenCodeSession | Literal[False] | None:
        if self._children is None:
            return None
        return OpenCodeSession(self.db, agent_id) if agent_id in self._children else False

    def _first(
        self, tool: str, since: _dt.datetime, matches: Callable[[Mapping[str, Any]], bool]
    ) -> _dt.datetime | Literal[False] | None:
        parts = self._parts()
        if parts is None:
            return None
        for part in parts:
            if (
                part.tool == tool
                and part.began is not None
                and part.began >= since
                and matches(part.input)
            ):
                return part.began
        return False

    def first_read(
        self, path: Path, since: _dt.datetime, *, not_before: _dt.datetime | None = None
    ) -> _dt.datetime | Literal[False] | None:
        real = os.path.realpath(path)
        start = max(since, not_before) if not_before is not None else since

        def names(tool_input: Mapping[str, Any]) -> bool:
            target = tool_input.get("filePath")
            return (
                isinstance(target, str)
                and os.path.isabs(target)
                and os.path.isabs(path)
                and os.path.realpath(target) == real
            )

        return self._first(READ_TOOL, start, names)

    def first_shell_executing(
        self, script: Path, since: _dt.datetime
    ) -> _dt.datetime | Literal[False] | None:
        from fr.run.telemetry import _executes

        def runs(tool_input: Mapping[str, Any]) -> bool:
            command = tool_input.get("command")
            return isinstance(command, str) and _executes(command, script)

        return self._first(SHELL_TOOL, since, runs)

    def wrote_windows(
        self, log: Path, since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        if not self._known():
            return None
        return _wrote_windows(self.db, log, since, self.session)

    def ran_windows(
        self, matches: Callable[[str], bool], since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        if not self._known():
            return None
        return _ran_windows(self.db, matches, since, self.session)


@dataclass(frozen=True)
class OpenCodeUnscoped:
    """OpenCode with no session id (the plugin not delivered, or older than
    `shell.env`): serves `wrote_windows` and `ran_windows` only, reading every TOP-LEVEL session
    active since — today's reading, which keeps `deliver-tests-provenance`
    enforced without the plugin (spec §A). Weaker than one session; still proof
    that an orchestrator's own shell command produced the bytes."""

    db: Path

    def wrote_windows(
        self, log: Path, since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        return _wrote_windows(self.db, log, since, None)

    def ran_windows(
        self, matches: Callable[[str], bool], since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        return _ran_windows(self.db, matches, since, None)


def opencode_unscoped(env: Mapping[str, str]) -> OpenCodeUnscoped:
    from fr.run.telemetry import OpenCodeReader

    return OpenCodeUnscoped(OpenCodeReader().database(env))


# --- omp -------------------------------------------------------------------

OMP_OPERATOR_ROUND_NOTE = (
    "an operator answer on omp is an `ask` call issued after the gate opened whose result "
    "carries a non-blank answer (`details.answers[]`, captured on omp 19.7.0), or a message "
    "omp attributes to the user (`attribution: user`) after the gate opened when no `ask` "
    "was answered since then. No answer: a failed (a cancel or an interrupt), pending or "
    "blank `ask`, one that timed out (`details.timedOut` anything but `false`: omp submits "
    "the model's pre-checked values) and one whose `details` holds a key fr does not know. "
    "The question text is each answered `question` as omp reports it (the form's "
    "`<legend>`, else other text of the form); the labels a form offered are not read, so "
    "an answer-reopened-scope second round is always taken as claimed"
)

OMP_ROUND_NEUTRAL_TOOLS = frozenset({"todo"})
"""omp's counterpart of `telemetry.ROUND_NEUTRAL_TOOLS`: its own todo-list tool, which
does not close a question round."""


@dataclass(frozen=True)
class OmpSession:
    """One omp session file (`fr.run.omp_store`): the top-level session of the calling
    process, or (through `child`) one subagent's own file. Every method keeps the
    three-valued contract: `None` when the file cannot be read. A view is one reading: the
    session's file, its dispatches and each child's transcript are read once and kept."""

    path: Path
    session: str
    harness: str = "omp"

    @functools.cached_property
    def _loaded(self) -> omp.OmpFile | None:
        return omp.load(self.path)

    def _file(self) -> omp.OmpFile | None:
        return self._loaded

    @functools.cached_property
    def _dispatched(self) -> list[omp.Dispatch]:
        file = self._file()
        return file.dispatches() if file is not None else []

    @functools.cached_property
    def _read(self) -> dict[str, _Transcript | None]:
        return {}

    def _transcript(self, agent_id: str) -> _Transcript | None:
        if agent_id not in self._read:
            file = self._file()
            path = file.child_file(agent_id) if file is not None else None
            own = omp.load(path) if path is not None else None
            self._read[agent_id] = (
                None
                if own is None
                else _Transcript(
                    own.final_text(),
                    answers_after(own.answer_events(), _ALWAYS),
                    [
                        AgentCall(
                            i.began,
                            i.tool,
                            i.input
                            if (command := omp.bash_command(i)) is None
                            else {**i.input, "command": command},
                        )
                        for i in own.tool_items()
                    ],
                )
            )
        return self._read[agent_id]

    def _items(self, since: _dt.datetime) -> list[omp.ToolItem] | None:
        file = self._file()
        if file is None:
            return None
        return [i for i in file.tool_items() if i.began is not None and i.began >= since]

    def answered_rounds(self, since: _dt.datetime) -> list[Round] | None:
        """The answered rounds at or after `since` (`OMP_OPERATOR_ROUND_NOTE`): the
        `ask` calls by the shared round rule (`telemetry.question_rounds_at`, answered
        only per `omp_store.ask_answers`). Only when no `ask` was answered since `since`
        is each run of typed operator messages with no tool call between them a round
        instead: the fallback of a session where `ask` cannot run. A session that asked
        through the tool asked there, so the operator's chat beside it is no round of its
        own, as on Claude Code and OpenCode (review d-r4)."""
        from fr.run.telemetry import Round, question_rounds_at

        file = self._file()
        if file is None:
            return None
        items = file.tool_items()
        asked = question_rounds_at(
            ((i.tool, i.call_id, omp.ask_question_texts(i), i.began, None) for i in items),
            since,
            question_tool=omp.ASK_TOOL,
            neutral=OMP_ROUND_NEUTRAL_TOOLS,
            answered=lambda: {i.call_id for i in items if omp.ask_answers(i)},
            answers=lambda: {i.call_id: [a for _q, a in omp.ask_answers(i)] for i in items},
            pairs=lambda: {i.call_id: list(omp.ask_answers(i)) for i in items},
        )
        if asked:
            return [found for _began, found in asked]
        typed: list[tuple[_dt.datetime, Round]] = []
        last_calls: int | None = None
        for message in file.user_messages():
            if message.at is None or message.at < since:
                continue
            if last_calls == message.after_calls and typed:
                began, prior = typed[-1]
                typed[-1] = (
                    began,
                    Round(
                        question_texts=prior.question_texts,
                        answer_texts=(*prior.answer_texts, message.text),
                    ),
                )
            else:
                typed.append((message.at, Round(question_texts=(), answer_texts=(message.text,))))
            last_calls = message.after_calls
        return [found for _began, found in typed]

    def dispatches(self, since: _dt.datetime) -> list[ChildDispatch] | None:
        if self._file() is None:
            return None
        found: list[ChildDispatch] = []
        dispatched = self._dispatched
        first: dict[str, _dt.datetime] = {}
        for dispatch in dispatched:
            if dispatch.started is not None:
                first[dispatch.child] = min(
                    first.get(dispatch.child, dispatch.started), dispatch.started
                )
        for dispatch in dispatched:
            if dispatch.started is None or dispatch.started < since:
                continue
            returned: str | None = None
            if dispatch.finished:
                own = self._transcript(dispatch.child)
                returned = (own.returned or "") if own is not None else None
            found.append(
                ChildDispatch(
                    agent_id=dispatch.child,
                    agent_type=dispatch.agent,
                    started=dispatch.started,
                    returned=returned,
                    first_started=first.get(dispatch.child),
                )
            )
        return found

    def answers(self, agent_id: str, since: _dt.datetime) -> list[AgentAnswer] | None:
        """The child's own file, turn by turn (`omp_store.OmpFile.answer_events`): a resume
        is a `custom_message` in it (captured on omp 19.8.14), never a second `task`."""
        if self._file() is None:
            return None
        if all(d.child != agent_id for d in self._dispatched):
            return []
        own = self._transcript(agent_id)
        return _since(own.answers if own is not None else None, since)

    def children(self) -> list[ChildRecord] | None:
        dispatched = self.dispatches(_ALWAYS)
        if dispatched is None:
            return None
        found: list[ChildRecord] = []
        for d in dispatched:
            own = self._transcript(d.agent_id)
            found.append(
                ChildRecord(d, None, None)
                if own is None
                else ChildRecord(d, own.answers, own.calls)
            )
        return found

    def child(self, agent_id: str) -> OmpSession | Literal[False] | None:
        file = self._file()
        if file is None:
            return None
        if all(d.child != agent_id for d in self._dispatched):
            return False
        path = file.child_file(agent_id)
        return OmpSession(path, agent_id) if path is not None else None

    def first_read(
        self, path: Path, since: _dt.datetime, *, not_before: _dt.datetime | None = None
    ) -> _dt.datetime | Literal[False] | None:
        file = self._file()
        if file is None:
            return None
        real = os.path.realpath(path)
        start = max(since, not_before) if not_before is not None else since
        for item in file.tool_items():
            target = omp.read_target(item, file.cwd)
            if (
                target is not None
                and item.began is not None
                and item.began >= start
                and os.path.isabs(path)
                and os.path.realpath(target) == real
            ):
                return item.began
        return False

    def first_shell_executing(
        self, script: Path, since: _dt.datetime
    ) -> _dt.datetime | Literal[False] | None:
        from fr.run.telemetry import _executes

        items = self._items(since)
        if items is None:
            return None
        for item in items:
            command = omp.bash_command(item)
            if command is not None and _executes(command, script):
                return item.began
        return False

    def _calls(self, since: _dt.datetime) -> list[Any] | None:
        from fr.run.telemetry import _BashCall

        items = self._items(since)
        if items is None:
            return None
        calls: list[Any] = []
        for item in items:
            command = omp.bash_command(item)
            if command is not None and item.began is not None and item.ended is not None:
                calls.append(
                    _BashCall(item.began, item.ended, command, item.exit_code, item.output or "")
                )
        return calls

    def wrote_windows(
        self, log: Path, since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        from fr.run.telemetry import _writes

        calls = self._calls(since)
        return None if calls is None else _call_windows(calls, lambda c: _writes(c, log), log)

    def ran_windows(
        self, matches: Callable[[str], bool], since: _dt.datetime
    ) -> list[tuple[_dt.datetime, _dt.datetime]] | None:
        calls = self._calls(since)
        return None if calls is None else _call_windows(calls, matches, None)


# --- what a command line runs ------------------------------------------------

_NEVER_IN_A_WALK = ("$(", "`", "<<", "\n", "#")
"""Text a walk command never carries: command substitution, a here-doc, a
second line, a comment. Present anywhere — quoted or not — and it is not one."""
_OPERATOR_CHARS = frozenset("();<>|&")


def walks_run(command: str, run: str) -> bool:
    """Is `command` EXACTLY a run of `fr verification walk --run <run>`? The
    command-match witness beside the write-target one
    (`fr.run.telemetry._writes`): the walk writes its own log, so the command
    names no `>` target to match.

    An allowlist, not a denylist of writers (no list of the ways a shell can
    write a file is complete — security review of p3-r1). After shlex-splitting,
    the command is one of:

    (a) `<fr> verification walk <args…>`
    (b) `cd <path> && <fr> verification walk <args…>`

    where `<fr>` is ONLY `fr` or `uv run fr`, and the args hold exactly one
    `--run`, equal to `run`. A command that ran a different program cannot
    vouch for the walk, so there is no env-assignment prefix (`PATH=…`,
    `FR_SHIPPED_DEFAULTS_DIR=…`), no `env`, no path to some `fr`, no uv
    flag (`--project`, `--with`, `--python`). Anything else is not a walk:
    another segment, any other operator (redirect, pipe, `;`, `||`, background
    `&`, subshell, braces), command substitution, a here-doc, a comment,
    unbalanced quotes.

    The residual this cannot close: a process the agent started EARLIER (in
    the background) can still write the log during this command's window. That
    is the trust boundary the `tests` witness already has — the gate proves the
    orchestrator ran the walk then, not that nothing else wrote meanwhile.
    """
    import shlex

    if any(text in command for text in _NEVER_IN_A_WALK):
        return False
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return False
    segments: list[list[str]] = [[]]
    for token in tokens:
        if token == "&&":
            segments.append([])
        elif token and set(token) <= _OPERATOR_CHARS:
            return False
        else:
            segments[-1].append(token)
    if len(segments) == 2 and len(segments[0]) == 2 and segments[0][0] == "cd":
        segments = segments[1:]
    return len(segments) == 1 and _is_walk(segments[0], run)


def _is_walk(words: list[str], run: str) -> bool:
    """`words` is `fr verification walk <args…>` or `uv run fr verification
    walk <args…>` — nothing before it, no other `fr` — with exactly one
    `--run`, equal to `run`."""
    if words[:3] == ["uv", "run", "fr"]:
        words = words[2:]
    if words[:3] != ["fr", "verification", "walk"]:
        return False
    runs: list[str | None] = []
    args = words[3:]
    for i, arg in enumerate(args):
        if arg == "--run":
            runs.append(args[i + 1] if i + 1 < len(args) else None)
        elif arg.startswith("--run="):
            runs.append(arg.removeprefix("--run="))
    return runs == [run]


_ROOT_HOPS = 32


def opencode_root(db: Path, session: str) -> str:
    """The top-level session above `session` (a command run from a child — an
    executor's `fr journal add` — carries the CHILD's id), walking `parent_id`;
    `session` itself when the database cannot say."""
    current = session
    for _ in range(_ROOT_HOPS):
        rows = _query(db, SESSION_PARENT, (current,))
        if not rows or not isinstance(rows[0][0], str) or not rows[0][0]:
            return current
        current = rows[0][0]
    return current


def _harness(env: Mapping[str, str]) -> str | None:
    from fr.harness.detect import detect_harness
    from fr.harness.model import HarnessError

    try:
        return detect_harness(env)
    except HarnessError:
        return None


def observed_session(
    env: Mapping[str, str], session: str | None = None, store: Path | None = None
) -> ObservedSession | None:
    """The view of `session` (default: this process's own, `current_session`)
    for the harness `env` runs under — or `None` where fr cannot observe one:
    no harness detected, a harness with no backend (Hermes), no session id, or
    (Claude Code) no transcript for it. `store` is the harness's store to read
    (transcript root, database, sessions directory) instead of the one `env` names."""
    from fr.run.telemetry import (
        ClaudeCodeReader,
        OpenCodeReader,
        claude_code_session,
        current_session,
    )

    harness = _harness(env)
    sid = session or current_session(env)
    if harness is None or not sid:
        return None
    if harness == ClaudeCodeReader.harness:
        try:
            transcript = claude_code_session(env, sid, store)
        except OSError:
            return None
        return None if transcript is None else ClaudeCodeSession(transcript, sid)
    if harness == OpenCodeReader.harness:
        db = OpenCodeReader().database(env, store)
        root = opencode_root(db, sid)
        # A readable database that does not hold the session (`absent`) is the
        # WRONG one (gh#740), and a 1.x session (`v1-only`) is refused by name
        # (R14): both unobserved. An unreadable one keeps its view, every
        # method of which is `None` anyway.
        if store_version(db, root) in ("absent", "v1-only"):
            return None
        return OpenCodeSession(db, root)
    if harness == "omp":
        found = omp.find_session_file(env, sid, store)
        if found is None:
            return None
        top = omp.root_file(found, omp.sessions_dir(env, store))
        top_id = omp.load(top)
        return OmpSession(top, top_id.session_id if top_id and top_id.session_id else sid)
    return None


def why_unobservable(harness: str | None, env: Mapping[str, str], what: str) -> str:
    """Why fr could not observe `what` (`questions`, `subagent dispatches`,
    `commands`) on `harness` — the one wording every gate and guard prints, so
    a gate never borrows another gate's noun (#815) and an unobserved OpenCode
    session is never described by a scope note that claims verification.

    For `questions` it looks where an operator's answer is read, the harness's own
    store, and names that place, never a variable that moves the store: setting one
    makes the answer check refuse (`fr.run.telemetry.MovedStoreError`, R3a)."""
    if harness is None:
        return "no harness detected"
    answer = what == "questions"
    if answer:
        from fr.run.telemetry import MOVED_STORE_ENVS

        env = {k: v for k, v in env.items() if k not in MOVED_STORE_ENVS}
    opencode_hint = (
        " — fr reads an operator's answer only from OpenCode's own database "
        "($XDG_DATA_HOME/opencode/opencode.db, else ~/.local/share/opencode/opencode.db)"
        if answer
        else " — check FR_OPENCODE_DB / XDG_DATA_HOME"
    )
    if harness == "opencode":
        # OpenCode HAS a reader (above); what is missing is the session to
        # read, or the database that holds it (#837 review p1-r5). The wording
        # names the variable fr actually read (`OPENCODE_SESSION_ID`, which
        # OpenCode 2 sets itself) — never a plugin export that no longer exists
        # (2026-10-20 review p1-r2).
        from fr.run.telemetry import session_id_from

        found = session_id_from(env, harness)
        if found is None:
            return (
                f"your harness (opencode) exported no session id to fr, so its {what} "
                "cannot be read (OPENCODE_SESSION_ID is unset: fr is not running inside an "
                "OpenCode 2.x shell — super-fr supports 2.0 only)"
            )
        from fr.run.telemetry import OpenCodeReader

        db = OpenCodeReader().database(env)
        sid, key = found
        version = store_version(db, opencode_root(db, sid))
        if version == "v1-only":
            return (
                f"the session your harness (opencode) exported in {key} ({sid}) cannot have its "
                f"{what} read: {V1_ONLY_REASON}"
            )
        if version == "unreadable":
            return (
                f"the session your harness (opencode) exported ({key}) is in no OpenCode "
                f"database fr could read ({db} could not be read), so its {what} cannot be read"
                + opencode_hint
            )
        if version == "v2":
            # The store is healthy and the session is in it (p4-r1): what the
            # call site looked for is simply not there yet. Never point at the
            # database here — nothing is wrong with it.
            #
            # Unless its rows could not be decoded (p4-v1): then the absence
            # proves nothing, and saying "was read, holds nothing" would be the
            # same false reassurance p4-r2 exists to prevent one layer down.
            state = rows_state(db, opencode_root(db, sid))
            if state == "unreadable":
                return (
                    f"the session your harness (opencode) exported in {key} ({sid}) is in the "
                    "OpenCode database, but its message rows could not be read, so fr cannot "
                    f"say whether it holds {what}"
                )
            if state == "partial":
                return (
                    f"the session your harness (opencode) exported in {key} ({sid}) was read, "
                    "but at least one of its message rows could not be decoded, so fr cannot "
                    f"say whether it holds {what}"
                )
            return (
                f"the session your harness (opencode) exported in {key} ({sid}) was read, "
                f"and it holds no {what} yet"
            )
        return (
            f"the session your harness (opencode) exported ({key}) is not in the "
            f"OpenCode database fr read, so its {what} cannot be read" + opencode_hint
        )
    if harness == "omp":
        from fr.run.telemetry import session_id_from

        found = session_id_from(env, harness)
        if found is None:
            return (
                f"your harness (omp) exported no session id to fr, so its {what} cannot be "
                "read (PI_SESSION_ID is unset: fr is not running inside an omp bash command)"
            )
        sid, key = found
        file = omp.find_session_file(env, sid)
        if file is None:
            return (
                f"the session your harness (omp) exported in {key} ({sid}) is in no omp session "
                f"file fr could find (PI_SESSION_FILE, then {omp.sessions_dir(env)}), so its "
                f"{what} cannot be read"
                + (
                    " — fr reads an operator's answer only from omp's own sessions directory"
                    if answer
                    else " — check FR_OMP_SESSIONS_DIR"
                )
            )
        if omp.load(omp.root_file(file, omp.sessions_dir(env))) is None:
            return (
                f"the session file of your harness's session (omp, {key} {sid}) could not be "
                f"read, so its {what} cannot be read"
            )
        return (
            f"the session your harness (omp) exported in {key} ({sid}) was read, and it holds "
            f"no {what} yet"
        )
    if harness != "claude-code":
        return f"fr has no transcript reader for {harness}'s {what}"
    if answer:
        from fr.run.telemetry import CLAUDE_CODE_PROJECTS, session_id_from

        found = session_id_from(env, harness)
        if found is None:
            return (
                "no readable transcript for this session: CLAUDE_CODE_SESSION_ID is unset, so fr "
                "is not running inside a Claude Code shell"
            )
        sid, key = found
        return (
            f"no readable transcript for this session: fr looks for {key} ({sid}) in "
            f"~/{CLAUDE_CODE_PROJECTS}, Claude Code's own place, and found no single "
            f"{sid}.jsonl it could read there"
        )
    return "no readable transcript for this session"
