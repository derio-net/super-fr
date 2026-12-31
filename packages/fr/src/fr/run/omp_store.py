"""omp's session store — the ONE module that parses omp's session JSONL (spec
2026-12-15-omp-harness R14, R15, §F).

`fr.run.observed.OmpSession` (the transcript gates) and `fr.usage.readers.omp` (cost)
both take their records, their tool calls and their dispatches from here, so a gate and
a usage report can never disagree about what a session did. Measured on omp 19.6.1
(plan journal omp-h4, fixtures `tests/fixtures/omp/sessions/`):

- a session is one JSONL file, `<sessions>/[<cwd slug>/]<timestamp>_<uuid>.jsonl`; its
  records carry `type`: `session` (the header: `id`, `cwd`, and for a subagent
  `parentSession` and `forkTrigger: "task"`), `message`, `model_usage` and `custom`;
- a `task` subagent's transcript is `<parent file stem>/<AgentId>.jsonl`, its header
  names the parent, and its `PI_SESSION_ID` is its own;
- an assistant `message` holds `toolCall` blocks (`id`, `name`, `arguments`) and the
  `usage` of its model call; a `toolResult` message answers one by `toolCallId`
  (`isError`, and for `bash` `details.trace.status`, the exit status); the call's start
  is a `custom` record `tool_execution_start` (`data.startedAt`);
- the file stores the command AFTER the extension's `{input}` rewrite. A `bash` command
  is as the model wrote it when the pin reached the shell through omp's environment
  (super-fr#2390), and carries the fixed pin prefix where the extension fell back to it,
  and in every session before that: `strip_pin` takes off exactly that and nothing else;
- `task` returns at once (`Spawned agent `<AgentId>``); the child's completion is the
  parent's `custom` record `job_result` (omp-h5), not the task's tool result; a child that
  outlived an omp restart (omp 19.8.14, `tests/fixtures/omp/restart/`) is `aborted` there,
  reopened by a `custom` `subagent_reactivation`, and ended by a later `custom_message`
  `async-result` whose `details.jobs[]` names it `completed`;
- a non-PTY `bash` call still running after 60 s is backgrounded (omp 19.8.6, super-fr#2155,
  `tests/fixtures/omp/sessions/async-bash.jsonl`): its `toolResult` is only the launch
  acknowledgement (`details.async: {state: running, jobId, type: bash}`, no
  `trace.status`), and the command's end is a later `custom` `job_result` naming the same
  `toolCallId`, `toolName` and `async.jobId`, with `async.state: completed`, the exit in
  `result.details.trace.status` and the end in its top-level `timestamp`. A foreground PTY
  result records no `trace.status` at all, so it never has an exit code;
- an operator round asked with the `ask` tool (omp 19.7.0, `tests/fixtures/omp/ask/`) is a
  `toolCall` whose `arguments` are `{i, html}` (the questions are an HTML form) and a
  `toolResult` whose `details.answers[]` holds `{name, question, answer}`: `question` is
  the form's `<legend>` text, `answer` the chosen `<label>` text. It is no user message.

Nothing here raises: a file that cannot be read is `None`, never an empty session.
"""

from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

SESSION_FILE_ENV: Final = "PI_SESSION_FILE"
"""omp exports the path of the session file to every command its `bash` tool runs
(a subagent's own file inside the subagent)."""

SESSIONS_DIR_ENV: Final = "FR_OMP_SESSIONS_DIR"
"""Where omp keeps its sessions, when not `~/.omp/agent/sessions`. Usage, dispatches
and test logs follow it; an operator's answer is never read through it
(`fr.run.telemetry.MovedStoreError`)."""

SESSIONS_DIR: Final = Path(".omp") / "agent" / "sessions"

BASH_TOOL: Final = "bash"
READ_TOOL: Final = "read"
DISPATCH_TOOL: Final = "task"
ASK_TOOL: Final = "ask"
"""omp's operator-question tool (interactive sessions only)."""
ASK_DETAILS_KEYS: Final = frozenset({"answers", "notes", "timedOut"})
"""The `details` keys of an `ask` result fr knows. Any other key may change what the
answers mean, so a result carrying one is no answer (fail closed)."""

_ROOT_HOPS: Final = 32
_SCAN_LIMIT: Final = 5000
"""The most subagent files a lookup by session id opens to read a header."""

_PIN_PREFIX: Final = re.compile(
    r"^export (?:FR_HARNESS_FR='(?:[^']|'\\'')*' )?FR_HARNESS=[a-z][a-z0-9-]*; "
)
"""What the omp extension's `pinPrefix` writes (`fr-harness-core/src/pin.ts`), anchored."""

_SPAWNED: Final = re.compile(r"Spawned agent `([^`]+)`")
_COMPLETED: Final = "completed"
"""The one `job_result` status that counts as a child finished and returned (an
allowlist: failed, cancelled, aborted, running and every unknown word do not)."""
_REACTIVATED: Final = "reactivated"
"""What a child is once a `subagent_reactivation` names it: not finished, until an
`async-result` after it says `completed`."""
_RUNNING: Final = "running"
"""The `details.async.state` of a backgrounded call's launch acknowledgement."""

_HEADER_LINES: Final = 8
_HEADER_BYTES: Final = 65536
"""A header lookup reads at most this many lines of at most this many bytes each."""


def strip_pin(command: str) -> str:
    """`command` without a leading pin prefix; any other command unchanged."""
    return _PIN_PREFIX.sub("", command, count=1)


def sessions_dir(env: Mapping[str, str], store: Path | None = None) -> Path:
    """`store` when given, else `FR_OMP_SESSIONS_DIR`, else `~/.omp/agent/sessions`."""
    if store is not None:
        return store
    override = env.get(SESSIONS_DIR_ENV)
    return Path(override) if override else Path.home() / SESSIONS_DIR


def parse_stamp(value: object) -> _dt.datetime | None:
    """An ISO stamp (`...Z` or an offset) as an aware datetime, else `None`."""
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def read_records(path: Path) -> list[dict[str, Any]] | None:
    """Every complete JSON record of a session file, or `None` when it is unreadable."""
    from fr.run.telemetry import _read_records

    try:
        return _read_records(path)
    except OSError:
        return None


def _header(records: list[dict[str, Any]]) -> Mapping[str, Any]:
    for record in records[:8]:
        if record.get("type") == "session":
            return record
    return {}


def header_of(path: Path) -> Mapping[str, Any] | None:
    """The `session` header record of `path`, `None` when the file cannot be read or holds none."""
    head: list[dict[str, Any]] = []
    try:
        with path.open("rb") as handle:
            for _ in range(_HEADER_LINES):
                line = handle.readline(_HEADER_BYTES)
                if not line:
                    break
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    head.append(record)
    except OSError:
        return None
    return _header(head) or None


# --- finding a session -----------------------------------------------------------


def _id_of(path: Path) -> str | None:
    header = header_of(path)
    value = header.get("id") if header else None
    return value if isinstance(value, str) and value else None


_SESSION_ID: Final = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]*")
"""omp's session id as captured (`01a2787a-7b4f-7057-9ca5-e87b17fd9fe3`): never a glob."""


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def find_session_file(
    env: Mapping[str, str], session: str, store: Path | None = None
) -> Path | None:
    """The file of session `session`, or `None`. `PI_SESSION_FILE` counts only when its
    header `id` is `session` (a file naming another session is never this one's); else
    the file is found by id under the sessions directory (a main file by its name, a
    subagent's by its header) and its header `id` must equal `session` too. `store` is
    the sessions directory to search instead of `sessions_dir(env)`."""
    if not _SESSION_ID.fullmatch(session or ""):
        return None
    root = sessions_dir(env, store)
    named = env.get(SESSION_FILE_ENV)
    # Confined to the sessions directory, as a `parentSession` is (sec-13, l-security-r2):
    # a file elsewhere with a matching header id is a planted one, never omp's.
    if (
        named
        and Path(named).is_file()
        and _inside(Path(named), root)
        and _id_of(Path(named)) == session
    ):
        return Path(named)
    if not root.is_dir():
        return None
    escaped = glob.escape(session)
    for pattern in (f"*_{escaped}.jsonl", f"*/*_{escaped}.jsonl"):
        for candidate in sorted(root.glob(pattern)):
            if _id_of(candidate) == session:
                return candidate
    scanned = 0
    for candidate in sorted(root.glob("**/*.jsonl")):
        scanned += 1
        if scanned > _SCAN_LIMIT:
            break
        if _id_of(candidate) == session:
            return candidate
    return None


def _expected_id(path: Path) -> str:
    """The session id a main file's name `<timestamp>_<uuid>.jsonl` promises."""
    return path.stem.rsplit("_", 1)[-1]


def _parent_of(current: Path, header: Mapping[str, Any], root: Path) -> Path | None:
    """The parent file of a subagent, only when it lies inside `root` and its header `id`
    is the one its name promises."""
    candidates: list[Path] = []
    named = header.get("parentSession")
    if isinstance(named, str) and named:
        candidates.append(Path(named))
    if header.get("forkTrigger"):
        candidates.append(current.parent.with_suffix(".jsonl"))
    for candidate in candidates:
        if (
            candidate.is_file()
            and candidate != current
            and _inside(candidate, root)
            and _id_of(candidate) == _expected_id(candidate)
        ):
            return candidate
    return None


def root_file(path: Path, root: Path) -> Path:
    """The top-level session file above `path`, followed only through parents inside the
    sessions directory `root` whose header names them; `path` itself when none does."""
    current = path
    for _ in range(_ROOT_HOPS):
        header = header_of(current)
        parent = _parent_of(current, header, root) if header else None
        if parent is None:
            return current
        current = parent
    return current


def root_session_id(env: Mapping[str, str], session: str) -> str:
    """`session` walked up to its top-level session; `session` itself when the store
    cannot say."""
    found = find_session_file(env, session)
    if found is None:
        return session
    return _id_of(root_file(found, sessions_dir(env))) or session


def _bare_agent(name: str) -> str:
    """An agent name without a `<plugin>:` namespace (the extension's `bareAgent`)."""
    return name.rsplit(":", 1)[-1]


# --- one session file ------------------------------------------------------------


@dataclass(frozen=True)
class ToolItem:
    """One tool call of a session and what answered it."""

    tool: str
    call_id: str
    input: Mapping[str, Any]
    began: _dt.datetime | None
    ended: _dt.datetime | None
    status: str
    """`completed`, `error` or `running` (no result recorded, or a backgrounded `bash` call
    whose end is not proven by its own `job_result`)."""
    exit_code: int | None
    output: str | None
    details: Mapping[str, Any] | None = None
    """The result's `details` object, when it has one."""


@dataclass(frozen=True)
class Dispatch:
    """One `task` item: the child it spawned and whether it finished."""

    call_id: str
    child: str
    agent: str | None
    prompt: str
    started: _dt.datetime | None
    finished: bool


@dataclass(frozen=True)
class UserMessage:
    """One message of the operator (`attribution: user`) and where it sits among the calls."""

    at: _dt.datetime | None
    text: str
    after_calls: int
    """How many tool calls the session had made before it."""


@dataclass(frozen=True)
class OmpFile:
    path: Path
    records: list[dict[str, Any]]

    @property
    def header(self) -> Mapping[str, Any]:
        return _header(self.records)

    @property
    def session_id(self) -> str | None:
        value = self.header.get("id")
        return value if isinstance(value, str) and value else None

    @property
    def cwd(self) -> str | None:
        value = self.header.get("cwd")
        return value if isinstance(value, str) and value else None

    def _results(self) -> dict[str, dict[str, Any]]:
        return {call_id: record for call_id, (_at, record) in self._placed_results().items()}

    def _placed_results(self) -> dict[str, tuple[int, dict[str, Any]]]:
        """Each call's (last) `toolResult` record and its position in the file."""
        out: dict[str, tuple[int, dict[str, Any]]] = {}
        for at, record in enumerate(self.records):
            message = record.get("message")
            if (
                record.get("type") == "message"
                and isinstance(message, Mapping)
                and message.get("role") == "toolResult"
                and isinstance(message.get("toolCallId"), str)
            ):
                out[message["toolCallId"]] = (at, record)
        return out

    def _job_results(self) -> dict[str, list[tuple[int, dict[str, Any]]]]:
        """Every `custom` `job_result` record by the `toolCallId` it names, with its
        position in the file (all of them: two for one call make neither its end)."""
        out: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        for at, record in enumerate(self.records):
            data = record.get("data")
            if (
                record.get("type") == "custom"
                and record.get("customType") == "job_result"
                and isinstance(data, Mapping)
                and isinstance(data.get("toolCallId"), str)
            ):
                out.setdefault(data["toolCallId"], []).append((at, record))
        return out

    def _starts(self) -> dict[str, _dt.datetime]:
        out: dict[str, _dt.datetime] = {}
        for record in self.records:
            data = record.get("data")
            if record.get("customType") == "tool_execution_start" and isinstance(data, Mapping):
                stamp = parse_stamp(data.get("startedAt"))
                if stamp is not None and isinstance(data.get("toolCallId"), str):
                    out[data["toolCallId"]] = stamp
        return out

    def tool_items(self) -> list[ToolItem]:
        results, starts, jobs = self._placed_results(), self._starts(), self._job_results()
        items: list[ToolItem] = []
        for record in self.records:
            message = record.get("message")
            if record.get("type") != "message" or not isinstance(message, Mapping):
                continue
            if message.get("role") != "assistant" or not isinstance(message.get("content"), list):
                continue
            for block in message["content"]:
                if not isinstance(block, Mapping) or block.get("type") != "toolCall":
                    continue
                call_id, name = block.get("id"), block.get("name")
                if not isinstance(call_id, str) or not isinstance(name, str):
                    continue
                raw = block.get("arguments")
                arguments: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
                placed = results.get(call_id)
                began = starts.get(call_id) or parse_stamp(record.get("timestamp"))
                if placed is not None and name == BASH_TOOL and _acknowledged(placed[1]):
                    items.append(
                        _joined(name, call_id, arguments, began, placed, jobs.get(call_id, []))
                    )
                    continue
                items.append(_item(name, call_id, arguments, began, placed[1] if placed else None))
        return items

    def user_messages(self) -> list[UserMessage]:
        calls = 0
        found: list[UserMessage] = []
        for record in self.records:
            message = record.get("message")
            if record.get("type") != "message" or not isinstance(message, Mapping):
                continue
            if message.get("role") == "assistant" and isinstance(message.get("content"), list):
                calls += sum(
                    1
                    for b in message["content"]
                    if isinstance(b, Mapping) and b.get("type") == "toolCall"
                )
            elif message.get("role") == "user" and message.get("attribution") == "user":
                found.append(
                    UserMessage(parse_stamp(record.get("timestamp")), _text(message), calls)
                )
        return found

    def final_text(self) -> str | None:
        """The text of the last assistant message that has any — what a subagent returns."""
        for record in reversed(self.records):
            message = record.get("message")
            if (
                record.get("type") == "message"
                and isinstance(message, Mapping)
                and message.get("role") == "assistant"
            ):
                text = _text(message)
                if text:
                    return text
        return None

    def answer_events(self) -> list[tuple[Any, _dt.datetime | None, str]]:
        """This (child) file as turns, for `fr.run.observed.answers_after`: a `user`
        message or a `custom_message` (omp 19.8.14 writes the message that resumes a
        child as `custom_message`, `customType: irc:incoming`) sets it to work; an
        assistant message that stopped (`stopReason: stop`) with text is an answer, and one
        that went on to a tool call is work."""
        events: list[tuple[Any, _dt.datetime | None, str]] = []
        for record in self.records:
            at = parse_stamp(record.get("timestamp"))
            message = record.get("message")
            if record.get("type") == "custom_message":
                events.append(("prompt", at, ""))
            elif record.get("type") != "message" or not isinstance(message, Mapping):
                continue
            elif message.get("role") == "user":
                events.append(("prompt", at, ""))
            elif message.get("role") == "assistant":
                text = _text(message)
                if message.get("stopReason") != "stop":
                    events.append(("work", at, ""))
                elif text:
                    events.append(("answer", at, text))
        return events

    def dispatches(self) -> list[Dispatch]:
        """Every child this session spawned with `task`, in order. A child is finished
        once the parent records its `job_result` as no longer running (omp-h5).

        The children are those the task result's own `progress` lists, whatever its text says:
        omp words one child and several differently (gh#2207). The wording for one is still
        read, for a result with no `progress`.

        A child's agent and prompt come from ITS OWN `progress` entry (the `job_result`'s,
        else the task result's: `index`, `id`, `agent`), never from its position among the
        spawned children (l-security-r4): a task that failed to spawn, or children reported
        out of order, would shift every label after it. A child whose entry is missing,
        names no task input, or names an agent other than that input's is unlabelled
        (`agent` None), so no gate counts it as fr's agent."""
        statuses = self._job_statuses()
        entries = self._progress_entries()
        results = self._results()
        found: list[Dispatch] = []
        for item in self.tool_items():
            if item.tool != DISPATCH_TOOL:
                continue
            result = results.get(item.call_id)
            children = _children(item) if result is not None else []
            tasks = item.input.get("tasks")
            planned = tasks if isinstance(tasks, list) else []
            for child in children:
                agent: str | None = None
                prompt = ""
                entry = entries.get((item.call_id, child))
                index = entry.get("index") if entry is not None else None
                if (
                    isinstance(index, int)
                    and not isinstance(index, bool)
                    and 0 <= index < len(planned)
                    and isinstance(planned[index], Mapping)
                ):
                    task = planned[index]
                    asked, reported = task.get("agent"), entry.get("agent") if entry else None
                    if (
                        isinstance(asked, str)
                        and isinstance(reported, str)
                        and _bare_agent(asked) == _bare_agent(reported)
                    ):
                        agent = asked
                        text = task.get("task")
                        prompt = text if isinstance(text, str) else ""
                status = statuses.get(child)
                found.append(
                    Dispatch(
                        call_id=item.call_id,
                        child=child,
                        agent=agent,
                        prompt=prompt,
                        started=item.began,
                        finished=status == _COMPLETED,
                    )
                )
        return found

    def _progress_entries(self) -> dict[tuple[str, str], Mapping[str, Any]]:
        """Each child's `progress` entry by (task call id, child id): a `job_result`'s when
        there is one, else the task result's own. Two entries of one source for one child
        that disagree on `index` or `agent` leave it with none (unlabelled)."""

        def collect(details_of: list[tuple[object, object]]) -> dict[tuple[str, str], Any]:
            found: dict[tuple[str, str], Mapping[str, Any]] = {}
            conflicted: set[tuple[str, str]] = set()
            for call_id, details in details_of:
                if not isinstance(call_id, str) or not isinstance(details, Mapping):
                    continue
                progress = details.get("progress")
                for entry in progress if isinstance(progress, list) else ():
                    if not isinstance(entry, Mapping) or not isinstance(entry.get("id"), str):
                        continue
                    key = (call_id, entry["id"])
                    had = found.get(key)
                    if had is not None and (
                        had.get("index"),
                        had.get("agent"),
                    ) != (entry.get("index"), entry.get("agent")):
                        conflicted.add(key)
                    found[key] = entry
            return {key: entry for key, entry in found.items() if key not in conflicted}

        spawned: list[tuple[object, object]] = []
        reported: list[tuple[object, object]] = []
        for record in self.records:
            message, data = record.get("message"), record.get("data")
            if (
                record.get("type") == "message"
                and isinstance(message, Mapping)
                and message.get("role") == "toolResult"
            ):
                spawned.append((message.get("toolCallId"), message.get("details")))
            elif record.get("customType") == "job_result" and isinstance(data, Mapping):
                result = data.get("result")
                details = result.get("details") if isinstance(result, Mapping) else None
                reported.append((data.get("toolCallId"), details))
        return {**collect(spawned), **collect(reported)}

    def _job_statuses(self) -> dict[str, str]:
        """Each child's status, in file order. A child that outlived an omp restart
        (omp 19.8.14, `tests/fixtures/omp/restart/`) reads `aborted` in its `job_result`,
        then a `custom` `subagent_reactivation` names it (`data` is its id), and its real
        end is a `custom_message` `async-result` whose `details.jobs[]` names it
        (`agentId`, `type: task`, `status`). A reactivation reopens the child; only such
        an end recorded after its last reactivation finishes it again."""
        out: dict[str, str] = {}
        reactivated: set[str] = set()
        for record in self.records:
            kind, data = record.get("customType"), record.get("data")
            if kind == "subagent_reactivation" and record.get("type") == "custom":
                if isinstance(data, str) and data:
                    out[data] = _REACTIVATED
                    reactivated.add(data)
            elif kind == "async-result" and record.get("type") == "custom_message":
                details = record.get("details")
                jobs = details.get("jobs") if isinstance(details, Mapping) else None
                for job in jobs if isinstance(jobs, list) else ():
                    if not isinstance(job, Mapping) or job.get("type") != DISPATCH_TOOL:
                        continue
                    child = job.get("agentId")
                    if isinstance(child, str) and child in reactivated:
                        out[child] = str(job.get("status") or "")
            elif kind == "job_result":
                result = data.get("result") if isinstance(data, Mapping) else None
                details = result.get("details") if isinstance(result, Mapping) else None
                progress = details.get("progress") if isinstance(details, Mapping) else None
                for entry in progress if isinstance(progress, list) else ():
                    if isinstance(entry, Mapping) and isinstance(entry.get("id"), str):
                        out[entry["id"]] = str(entry.get("status") or "")
        return out

    def child_file(self, agent_id: str) -> Path | None:
        """`<this file's stem>/<agent_id>.jsonl`, when it exists and is this session's own
        child: its header names an `id` other than this session's and a `parentSession`
        that is this file. (omp's header `id` is the child's own uuid, never the AgentId
        its file is named by, so the name is not compared with it.)"""
        if not agent_id or "/" in agent_id or agent_id.startswith("."):
            return None
        candidate = self.path.with_suffix("") / f"{agent_id}.jsonl"
        if not candidate.is_file():
            return None
        header = header_of(candidate)
        if not header:
            return None
        ident, parent = header.get("id"), header.get("parentSession")
        if not isinstance(ident, str) or not ident or ident == self.session_id:
            return None
        if not isinstance(parent, str) or not parent:
            return None
        try:
            same = Path(parent).resolve() == self.path.resolve()
        except OSError, ValueError:
            return None
        return candidate if same else None

    def subagent_files(self) -> list[Path]:
        folder = self.path.with_suffix("")
        return sorted(folder.glob("*.jsonl")) if folder.is_dir() else []


def _children(item: ToolItem) -> list[str]:
    """The ids of the children the `task` call *item* started, in omp's order. An entry that
    the call's own result already says `failed` is a task omp could not start."""
    progress = (item.details or {}).get("progress")
    if not isinstance(progress, list) or not progress:
        return _SPAWNED.findall(item.output or "")
    started = [e for e in progress if isinstance(e, Mapping) and e.get("status") != "failed"]
    ids = (e.get("id") for e in started)
    return list(dict.fromkeys(i for i in ids if isinstance(i, str) and i))


def _text(message: Mapping[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    parts = (
        [
            b["text"]
            for b in content
            if isinstance(b, Mapping) and b.get("type") == "text" and isinstance(b.get("text"), str)
        ]
        if isinstance(content, list)
        else []
    )
    return "".join(parts)


def _item(
    name: str,
    call_id: str,
    arguments: Mapping[str, Any],
    began: _dt.datetime | None,
    result: dict[str, Any] | None,
) -> ToolItem:
    if result is None:
        return ToolItem(name, call_id, arguments, began, None, "running", None, None)
    message = result.get("message")
    body: Mapping[str, Any] = message if isinstance(message, Mapping) else {}
    errored = body.get("isError") is True
    details = body.get("details")
    trace = details.get("trace") if isinstance(details, Mapping) else None
    status = trace.get("status") if isinstance(trace, Mapping) else None
    # Evidence is never inferred: only an explicit integer status is an exit code.
    exit_code = status if isinstance(status, int) and not isinstance(status, bool) else None
    return ToolItem(
        name,
        call_id,
        arguments,
        began,
        parse_stamp(result.get("timestamp")),
        "error" if errored or (exit_code is not None and exit_code != 0) else "completed",
        exit_code,
        _text(body) or None,
        details if isinstance(details, Mapping) else None,
    )


def _async_of(details: object) -> Mapping[str, Any] | None:
    found = details.get("async") if isinstance(details, Mapping) else None
    return found if isinstance(found, Mapping) else None


def _acknowledged(result: Mapping[str, Any]) -> bool:
    """Is this `toolResult` a backgrounded call's launch acknowledgement — one whose
    `details` carry an `async` block? Its own fields never end the call (super-fr#2155)."""
    message = result.get("message")
    details = message.get("details") if isinstance(message, Mapping) else None
    return isinstance(details, Mapping) and "async" in details


def _joined(
    name: str,
    call_id: str,
    arguments: Mapping[str, Any],
    began: _dt.datetime | None,
    placed: tuple[int, Mapping[str, Any]],
    jobs: list[tuple[int, dict[str, Any]]],
) -> ToolItem:
    """A backgrounded `bash` call ended by its own `job_result` (super-fr#2155), or, when
    that end is not proven, a call still `running` (no end, no exit code), which no gate
    credits. Proven means every one of:

    - the acknowledgement is not an error and says `async.state: running`, with a
      non-empty `jobId` and `type` equal to the tool's name;
    - exactly one `job_result` names this `toolCallId`, later in the file than the
      acknowledgement, with the same `toolName`, `async.jobId` and `async.type`;
    - that result says `async.state: completed`, is not an error, and holds an integer
      (never a boolean) `trace.status`;
    - the call's start, the acknowledgement and the result's top-level `timestamp` are
      readable and in that order.
    """
    pending = ToolItem(name, call_id, arguments, began, None, _RUNNING, None, None)
    ack_at, ack = placed
    message = ack.get("message")
    body: Mapping[str, Any] = message if isinstance(message, Mapping) else {}
    ack_async = _async_of(body.get("details"))
    job_id = ack_async.get("jobId") if ack_async else None
    if (
        ack_async is None
        or body.get("isError") is True
        or ack_async.get("state") != _RUNNING
        or ack_async.get("type") != name
        or not isinstance(job_id, str)
        or not job_id
        or len(jobs) != 1
    ):
        return pending
    job_at, job = jobs[0]
    data = job.get("data")
    result = data.get("result") if isinstance(data, Mapping) else None
    if not isinstance(data, Mapping) or not isinstance(result, Mapping):
        return pending
    details = result.get("details")
    job_async = _async_of(details)
    trace = details.get("trace") if isinstance(details, Mapping) else None
    status = trace.get("status") if isinstance(trace, Mapping) else None
    acked, ended = parse_stamp(ack.get("timestamp")), parse_stamp(job.get("timestamp"))
    if (
        job_at <= ack_at
        or data.get("toolName") != name
        or job_async is None
        or job_async.get("state") != _COMPLETED
        or job_async.get("jobId") != job_id
        or job_async.get("type") != name
        or result.get("isError") is True
        or not isinstance(status, int)
        or isinstance(status, bool)
        or began is None
        or acked is None
        or ended is None
        or not began <= acked <= ended
    ):
        return pending
    return ToolItem(
        name,
        call_id,
        arguments,
        began,
        ended,
        "completed" if status == 0 else "error",
        status,
        _text(result) or None,
        details if isinstance(details, Mapping) else None,
    )


def load(path: Path) -> OmpFile | None:
    """The session file at `path`, `None` when it is unreadable or holds no session header."""
    records = read_records(path)
    if records is None or not _header(records):
        return None
    return OmpFile(path, records)


def bash_command(item: ToolItem) -> str | None:
    """A `bash` call's command as the agent wrote it (the pin prefix taken off)."""
    command = item.input.get("command")
    return strip_pin(command) if item.tool == BASH_TOOL and isinstance(command, str) else None


def ask_answers(item: ToolItem) -> tuple[tuple[str, str], ...]:
    """(question, answer) for each question the operator ANSWERED in one `ask` call: an
    allowlist. Only an `ask` result that is not an error, whose `details` holds no key
    outside `ASK_DETAILS_KEYS`, whose `timedOut` (when present) is exactly `false`, and
    which holds `details.answers` as a list counts; of it only the entries whose `question`
    is a string and whose `answer` is a non-blank string.

    A timed-out form (omp's `ask.timeout`) is submitted with the values the MODEL
    pre-checked, with no error: those are not the operator's (t8's review of #2058). Every
    other shape (a pending call, an error such as a cancel, no `details`, every answer
    blank) is no answer either. A cancel was captured on omp 19.7.0 (Esc; the form has no
    separate decline): an error with an empty `details`. No other shape is guessed to be an
    answer."""
    if item.tool != ASK_TOOL or item.status != "completed" or item.details is None:
        return ()
    if not set(item.details) <= ASK_DETAILS_KEYS:
        return ()
    if "timedOut" in item.details and item.details["timedOut"] is not False:
        return ()
    answers = item.details.get("answers")
    if not isinstance(answers, list):
        return ()
    return tuple(
        (entry["question"], entry["answer"])
        for entry in answers
        if isinstance(entry, Mapping)
        and isinstance(entry.get("question"), str)
        and isinstance(entry.get("answer"), str)
        and entry["answer"].strip()
    )


def ask_question_texts(item: ToolItem) -> list[str]:
    """The question text of one `ask` call: the `question` of each answer it holds, as omp
    reports it. fr parses no HTML itself. omp takes that text from the question's
    `<legend>`; lacking one, from its label, the text block before it, the section title,
    a lone option label or the field's `name` (t8's review of #2058). So a question with a
    legend reads as the operator saw it; one without may read text from elsewhere in the
    form. What a request id or an announcement is looked for in; never what decides whether
    it was answered."""
    return [question for question, _answer in ask_answers(item)]


def read_target(item: ToolItem, cwd: str | None) -> str | None:
    """The absolute path a `read` call names (a relative one against the session's `cwd`)."""
    if item.tool != READ_TOOL:
        return None
    target = item.input.get("path") or item.input.get("file_path")
    if not isinstance(target, str) or not target:
        return None
    if os.path.isabs(target):
        return target
    return os.path.join(cwd, target) if cwd else None


# --- usage -----------------------------------------------------------------------


@dataclass(frozen=True)
class UsageEntry:
    """One model call: an assistant message, or a `model_usage` side call."""

    at: str | None
    model: str
    usage: Mapping[str, Any]
    tools: tuple[ToolItem, ...]


_SERVED_NOTHING_STOPS: Final = frozenset({"aborted", "error"})
"""The `stopReason`s of an assistant record no model answered: walk3 of super-fr#2041 captured
`aborted` with every usage figure 0 (07-ask-cancel-records.jsonl)."""


def _served_nothing(message: Mapping[str, Any]) -> bool:
    """An assistant record that served no answer: aborted or errored, or one whose `usage`
    says no token was served (`totalTokens`, else `output`, is 0)."""
    if message.get("stopReason") in _SERVED_NOTHING_STOPS:
        return True
    usage = message.get("usage")
    if not isinstance(usage, Mapping):
        return False
    served = usage.get("totalTokens", usage.get("output"))
    return isinstance(served, int) and not isinstance(served, bool) and served == 0


def ran_model(file: OmpFile) -> str | None:
    """The model the session's last assistant answer was served by, named as omp names a
    model: `<provider>/<model>` whenever the message names a provider, even when the model id
    holds a slash itself (`openrouter` + `anthropic/claude-sonnet-4.5`), the form of
    `model_change` (walk3: `anthropic/claude-opus-5-5` beside messages of provider
    `anthropic`, model `claude-opus-5-5`) and of a tier binding; the bare `model` when it
    names none. Skipped: a placeholder (`<...>`, `fr.run.telemetry._is_real_model`'s rule)
    and a record that served nothing (`_served_nothing`). `None` when no answer is left. The
    counterpart, for an omp child, of what `fr.run.telemetry.subagent_model` reads from a
    Claude Code subagent (gh#637, super-fr#2041 walk3)."""
    found: str | None = None
    for record in file.records:
        message = record.get("message")
        if record.get("type") != "message" or not isinstance(message, Mapping):
            continue
        model = message.get("model")
        if message.get("role") != "assistant" or not isinstance(model, str):
            continue
        if not model or model.startswith("<") or _served_nothing(message):
            continue
        provider = message.get("provider")
        found = f"{provider}/{model}" if isinstance(provider, str) and provider else model
    return found


def usage_entries(file: OmpFile) -> list[UsageEntry]:
    """Every model call of the file that recorded a `usage` block, in order."""
    items = {i.call_id: i for i in file.tool_items()}
    entries: list[UsageEntry] = []
    for record in file.records:
        message = record.get("message")
        calls: tuple[ToolItem, ...] = ()
        if record.get("type") == "message" and isinstance(message, Mapping):
            if message.get("role") != "assistant" or not isinstance(message.get("usage"), Mapping):
                continue
            usage, model = message["usage"], message.get("model")
            content = message.get("content")
            blocks = content if isinstance(content, list) else []
            calls = tuple(
                items[b["id"]]
                for b in blocks
                if isinstance(b, Mapping) and b.get("type") == "toolCall" and b.get("id") in items
            )
        elif record.get("type") == "model_usage" and isinstance(record.get("usage"), Mapping):
            usage, model = record["usage"], record.get("model")
        else:
            continue
        stamp = record.get("timestamp")
        entries.append(
            UsageEntry(
                stamp if isinstance(stamp, str) else None,
                model if isinstance(model, str) and model else "unknown",
                usage,
                calls,
            )
        )
    return entries
