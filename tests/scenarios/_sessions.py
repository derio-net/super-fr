"""Lay out a Claude Code session under a HOME: subagents dispatched, answering and resumed,
and the operator's answers.

Shared by the review scenarios (`_sessions.sh` runs it with the candidate's python) and the
unit tests (`tests/unit/review_flows.py` imports it). Every record is a copy of one CAPTURED
in `tests/fixtures/transcripts/claude-code-resume/` (Claude Code 2.1.336, its note in
`claude-code-session.NOTE.md`): only ids, texts, the agent type and the times are edited, as
`_ask_approve.sh` does with the captured question. The session lies where Claude Code keeps
it, `<HOME>/.claude/projects/scenario/<session>.jsonl`, each subagent under
`<session>/subagents/`. No fr import: the script runs under any python.

    python _sessions.py <home> <session> dispatch <agent> <agent-type>
    python _sessions.py <home> <session> answer <agent> <text>
    python _sessions.py <home> <session> resume <agent> <message>
    python _sessions.py <home> <session> operator <question> <answer>

Each command appends its records stamped now (or at `--at <iso>`).
"""

from __future__ import annotations

import copy
import datetime as _dt
import json
import sys
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "transcripts" / "claude-code-resume"
ASKED = FIXTURE.parent / "claude-code-askuserquestion.jsonl"
"""The captured `AskUserQuestion` exchange: how an operator's answer is recorded."""
_CAPTURED_SESSION = "77261dce-ad64-43c5-9e1c-4a7a286f3342"
_CAPTURED_AGENT = "a466e2c9a48423537"


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


_PARENT = _rows(FIXTURE / f"{_CAPTURED_SESSION}.jsonl")
_CHILD = _rows(FIXTURE / _CAPTURED_SESSION / "subagents" / f"agent-{_CAPTURED_AGENT}.jsonl")
_META = json.loads(
    (FIXTURE / _CAPTURED_SESSION / "subagents" / f"agent-{_CAPTURED_AGENT}.meta.json").read_text()
)
# The captured records each command copies (see the fixture's note for what each is).
_AGENT_CALL, _LAUNCH_ACK, _SEND, _SENT = _PARENT[0], _PARENT[1], _PARENT[4], _PARENT[5]
_PROMPT, _HANDBACK, _HANDED, _RESUMED = _CHILD[0], _CHILD[4], _CHILD[5], _CHILD[6]


_last = _dt.datetime.min.replace(tzinfo=_dt.UTC)


def stamp(at: _dt.datetime | None = None) -> str:
    """`at`, or now: later than the last one given, to the millisecond a transcript keeps."""
    global _last
    when = at or _dt.datetime.now(_dt.UTC)
    if at is None:
        while when < _last + _dt.timedelta(milliseconds=1):
            when = _dt.datetime.now(_dt.UTC)
        _last = when.replace(microsecond=when.microsecond // 1000 * 1000)
    return when.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Session:
    """One orchestrator session under `home`, written as it goes."""

    def __init__(self, home: Path, session: str) -> None:
        self.root = home / ".claude" / "projects" / "scenario"
        self.session = session
        self.stream = self.root / f"{session}.jsonl"
        self.subagents = self.root / session / "subagents"
        self.subagents.mkdir(parents=True, exist_ok=True)
        self.stream.touch()
        self._n = sum(1 for _ in self.stream.open()) if self.stream.exists() else 0

    def _id(self, kind: str) -> str:
        self._n += 1
        return f"{kind}_{self.session[:8]}_{self._n:04d}"

    def _append(self, path: Path, *records: dict) -> None:
        with path.open("a") as out:
            for record in records:
                out.write(json.dumps(record) + "\n")

    def _child(self, agent: str) -> Path:
        return self.subagents / f"agent-{agent}.jsonl"

    def dispatch(self, agent: str, agent_type: str, *, at: str | None = None) -> None:
        when = at or stamp()
        call = copy.deepcopy(_AGENT_CALL)
        tool_id = self._id("toolu")
        block = call["message"]["content"][0]
        block["id"] = tool_id
        block["input"].update(description=f"dispatch {agent}", subagent_type=agent_type)
        block["input"]["prompt"] = f"Work as {agent}."
        call.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        ack = copy.deepcopy(_LAUNCH_ACK)
        ack["message"]["content"][0]["tool_use_id"] = tool_id
        ack["toolUseResult"].update(agentId=agent, description=f"dispatch {agent}")
        ack.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self.stream, call, ack)
        prompt = copy.deepcopy(_PROMPT)
        prompt["message"]["content"] = f"Work as {agent}."
        prompt.update(agentId=agent, timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self._child(agent), prompt)
        meta = {**_META, "agentType": agent_type, "toolUseId": tool_id}
        meta["description"] = f"dispatch {agent}"
        (self.subagents / f"agent-{agent}.meta.json").write_text(json.dumps(meta) + "\n")

    def answer(self, agent: str, text: str, *, at: str | None = None) -> None:
        when = at or stamp()
        handback = copy.deepcopy(_HANDBACK)
        tool_id = self._id("toolu")
        handback["message"]["content"][0].update(id=tool_id, input={"message": text})
        handback.update(
            agentId=agent, timestamp=when, sessionId=self.session, uuid=self._id("uuid")
        )
        handed = copy.deepcopy(_HANDED)
        handed["message"]["content"][0]["tool_use_id"] = tool_id
        handed.update(agentId=agent, timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self._child(agent), handback, handed)

    def say(self, agent: str, text: str, *, at: str | None = None) -> None:
        """An answer in plain text that ends the turn, without the handback tool."""
        said = copy.deepcopy(_HANDBACK)
        said["message"].update(content=[{"type": "text", "text": text}], stop_reason="end_turn")
        said.update(
            agentId=agent,
            timestamp=at or stamp(),
            sessionId=self.session,
            uuid=self._id("uuid"),
        )
        self._append(self._child(agent), said)

    def call(self, agent: str, tool: str, given: dict, *, at: str | None = None) -> None:
        """A tool call of `agent` itself, in the turn it is in."""
        when = at or stamp()
        call = copy.deepcopy(_HANDBACK)
        call["message"]["content"][0].update(id=self._id("toolu"), name=tool, input=given)
        call["message"]["stop_reason"] = "tool_use"
        call.update(agentId=agent, timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self._child(agent), call)

    def lose(self, agent: str) -> None:
        """`agent`'s own transcript is gone; what the orchestrator's stream says of it stays."""
        self._child(agent).unlink()

    def resume(self, agent: str, message: str, *, at: str | None = None) -> None:
        when = at or stamp()
        send = copy.deepcopy(_SEND)
        tool_id = self._id("toolu")
        block = send["message"]["content"][0]
        block["id"] = tool_id
        block["input"] = {"to": agent, "summary": "resume", "message": message}
        send.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        sent = copy.deepcopy(_SENT)
        sent["message"]["content"][0]["tool_use_id"] = tool_id
        sent["toolUseResult"].update(resumedAgentId=agent, revivedAgentId=agent)
        sent.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self.stream, send, sent)
        woken = copy.deepcopy(_RESUMED)
        woken["message"]["content"] = (
            f"The coordinator sent a message while you were working:\n{message}"
        )
        woken.update(agentId=agent, timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        self._append(self._child(agent), woken)

    def operator(self, question: str, answer: str, *, at: str | None = None) -> None:
        """The operator asked `question` in the main thread, and his `answer`."""
        when = at or stamp()
        call, said = (copy.deepcopy(row) for row in _rows(ASKED)[:2])
        tool_id = self._id("toolu")
        asked = {
            "question": question,
            "header": "Review",
            "multiSelect": False,
            "options": [
                {"label": answer, "description": ""},
                {"label": "Other", "description": ""},
            ],
        }
        call["message"]["content"][0].update(id=tool_id, input={"questions": [asked]})
        call.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        said["message"]["content"][0].update(
            tool_use_id=tool_id,
            content=f'Your questions have been answered: "{question}"="{answer}"',
        )
        said["toolUseResult"] = {"questions": [asked], "answers": {question: answer}}
        said.update(timestamp=when, sessionId=self.session, uuid=self._id("uuid"))
        said["sourceToolAssistantUUID"] = call["uuid"]
        self._append(self.stream, call, said)


def main(argv: list[str]) -> int:
    at = None
    if "--at" in argv:
        i = argv.index("--at")
        at = argv[i + 1]
        argv = argv[:i] + argv[i + 2 :]
    home, session, verb, agent, value = argv[:5]
    view = Session(Path(home), session)
    if verb == "dispatch":
        view.dispatch(agent, value, at=at)
    elif verb == "answer":
        view.answer(agent, value, at=at)
    elif verb == "resume":
        view.resume(agent, value, at=at)
    elif verb == "operator":
        view.operator(agent, value, at=at)
    else:
        print(f"unknown verb {verb}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
