"""The `Session` of `tests/scenarios/_sessions.py` over omp's session files, for the held
reviews of `tests/unit/review_flows.py` (spec 2026-12-batch-review-convergence R12). Every
record is a copy of one captured in `tests/fixtures/omp/`: only ids, texts, the agent type, a
tool call and the times are edited."""

from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path
from typing import Any

from tests.unit.review_flows import SESSION, sessions

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "omp"


def _rows(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (FIXTURE / name).read_text().splitlines()]


_HEAD, _TASK, _START, _SPAWNED, _RETURNED = _rows("resume/main.jsonl")[:5]
_CHILD = _rows("resume/SpecReview1.jsonl")
_CHILD_HEAD, _PROMPT, _CALL = _CHILD[0], _CHILD[2], _CHILD[3]
_ANSWER = next(r for r in _CHILD if r.get("message", {}).get("stopReason") == "stop")
_WOKEN = next(r for r in _CHILD if r["type"] == "custom_message")

PREFIX = "export FR_HARNESS_FR='11.9.0 /x/packages/fr/src/fr' FR_HARNESS=omp; "
"""What fr's omp extension puts before every bash command of a session."""
_NAMES = {"Bash": "bash", "Edit": "edit", "Write": "write"}


def session_id(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, name))


class OmpSession:
    """One orchestrator session under `home`, written as it goes."""

    def __init__(self, home: Path, session: str) -> None:
        self.session = session_id(session)
        root = home / ".omp" / "agent" / "sessions" / "--w--"
        self.stream = root / f"2026-12-26T00-00-00-000Z_{self.session}.jsonl"
        if not self.stream.exists():
            self._append(self.stream, {**_HEAD, "id": self.session})
        self._n = sum(1 for _ in self.stream.open())

    def _id(self) -> str:
        self._n += 1
        return f"toolu_{self.session[:8]}_{self._n:04d}"

    def _append(self, path: Path, *records: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as out:
            out.writelines(json.dumps(record) + "\n" for record in records)

    def _job(self, agent: str) -> tuple[str, str]:
        """The tool call that dispatched `agent`, and its type, as the stream holds them."""
        for row in map(json.loads, self.stream.read_text().splitlines()):
            message = row.get("message", {})
            for entry in (message.get("details") or {}).get("progress", ()):
                if entry["id"] == agent:
                    return message["toolCallId"], entry["agent"]
        raise KeyError(agent)

    def _child(self, agent: str) -> Path:
        return self.stream.with_suffix("") / f"{agent}.jsonl"

    def dispatch(self, agent: str, agent_type: str, *, at: str | None = None) -> None:
        when, call = at or sessions.stamp(), self._id()
        task, start, spawned = (copy.deepcopy(r) for r in (_TASK, _START, _SPAWNED))
        block = next(b for b in task["message"]["content"] if b["type"] == "toolCall")
        block["id"] = call
        block["arguments"]["tasks"] = [
            {"agent": agent_type, "name": agent, "task": f"Work as {agent}."}
        ]
        task["message"]["content"] = [block]
        start["data"].update(toolCallId=call, startedAt=when)
        said = f"Spawned agent `{agent}` (job `{agent}`)."
        spawned["message"].update(toolCallId=call, content=[{"type": "text", "text": said}])
        spawned["message"]["details"]["progress"][0].update(index=0, id=agent, agent=agent_type)
        for record in (task, start, spawned):
            record["timestamp"] = when
        self._append(self.stream, task, start, spawned)
        head = {
            **_CHILD_HEAD,
            "id": session_id(self.session + agent),
            "parentSession": str(self.stream),
        }
        self._append(self._child(agent), head, {**_PROMPT, "timestamp": when})

    def answer(self, agent: str, text: str, *, at: str | None = None) -> None:
        when = at or sessions.stamp()
        answer, returned = copy.deepcopy(_ANSWER), copy.deepcopy(_RETURNED)
        answer["timestamp"] = when
        answer["message"]["content"] = [{"type": "text", "text": text}]
        self._append(self._child(agent), answer)
        call, agent_type = self._job(agent)
        returned["timestamp"] = when
        returned["data"]["toolCallId"] = call
        returned["data"]["result"]["details"]["progress"][0].update(
            index=0, id=agent, agent=agent_type, status="completed"
        )
        self._append(self.stream, returned)

    def call(self, agent: str, tool: str, given: dict, *, at: str | None = None) -> None:
        """A tool call of `agent` itself, in the turn it is in; a shell command carries the
        prefix omp's extension gives it."""
        if tool == "Bash":
            given = {**given, "command": PREFIX + given["command"], "i": "Checking"}
        call = {"type": "toolCall", "id": self._id(), "name": _NAMES[tool], "arguments": given}
        record = copy.deepcopy(_CALL)
        record["timestamp"] = at or sessions.stamp()
        record["message"]["content"] = [call]
        self._append(self._child(agent), record)

    def lose(self, agent: str) -> None:
        self._child(agent).unlink()

    def resume(self, agent: str, message: str, *, at: str | None = None) -> None:
        when = at or sessions.stamp()
        self._append(self._child(agent), {**_WOKEN, "timestamp": when, "content": message})


def on_omp(monkeypatch: Any) -> None:
    """`review_flows.held` lays its session out as omp keeps it, and fr runs under omp."""

    def env(patch: Any) -> None:
        for name in (
            "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "FR_TRANSCRIPT_ROOT", "OPENCODE_SESSION_ID",
            "FR_OMP_SESSIONS_DIR", "PI_SESSION_FILE",
        ):  # fmt: skip
            patch.delenv(name, raising=False)
        patch.setenv("FR_HARNESS", "omp")
        patch.setenv("PI_SESSION_ID", session_id(SESSION))

    monkeypatch.setattr(sessions, "Session", OmpSession)
    monkeypatch.setattr("tests.unit.review_flows._claude", env)
