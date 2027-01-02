"""The mock model and the ACP client of tests/scenarios/omp-command-visibility.sh (super-fr#2390).

    python3 _omp_acp_walk.py walk <project> <steps.json> <out.json>
    python3 _omp_acp_walk.py get <out.json> <step> <field>
    python3 _omp_acp_walk.py tui <project> <steps.json> <line>...

`walk` starts a mock OpenAI-compatible model on 127.0.0.1, writes omp's model and approval
config into $HOME (which must be a throwaway HOME, never the operator's), and runs the real
`omp acp` in <project>. It opens one session and sends one prompt; the model answers each turn
with the next step's tool call until none is left. A step is `{"command": ..., "deny": bool}`
(a `bash` call) or `{"tool": <name>, ...arguments}`. Every approval card is answered: allowed,
or rejected for a step with `deny`. The rule `git status*: allow` is the only approval setting.

It writes <out.json>: the session id, and per step the command omp received (`ran`), the card
(`title`, `command`) or null, the final status and the output text. Every wait has a deadline,
and omp runs in its own process group, which is ended with the walk: nothing is left running.

`get` prints one field of a step (`ran`, `status`, `output`, `card`, `card.title`,
`card.command`), or the session id with `get <out.json> session -`.

`tui` types each line into omp's terminal interface, with zsh as the login shell.

Python stdlib only: CI hosts without omp never run it (the scenario exits 3 first).
"""

from __future__ import annotations

import fcntl
import http.server
import json
import os
import pty
import pwd
import queue
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
from pathlib import Path

DEADLINE_S = 120
"""The whole walk: omp's start, every turn and the end."""

CHUNK = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "mock"}

ALLOW_RULE = """bash:
  patterns:
    - match: "git status*"
      approval: allow
"""


def _event(**fields: object) -> bytes:
    """One server-sent event of a streamed chat completion."""
    return b"data: " + json.dumps({**CHUNK, **fields}).encode() + b"\n\n"


def _model(steps: list[dict]) -> http.server.ThreadingHTTPServer:
    """A streaming chat-completions endpoint: the next step while any is left, then `done`."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_args: object) -> None:
            pass

        def do_GET(self) -> None:  # noqa: N802 - http.server's name
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802 - http.server's name
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
            tools = {(t.get("function") or {}).get("name") for t in body.get("tools") or []}
            done = sum(1 for m in body.get("messages", []) if m.get("role") == "tool")
            todo = _child_steps(body) or steps
            if "bash" in tools and done < len(todo):
                step = dict(todo[done])
                name = step.pop("tool", "bash")
                step.pop("deny", None)
                call = {"index": 0, "id": f"step_{done}", "type": "function"}
                call["function"] = {"name": name, "arguments": json.dumps({"i": "Walking", **step})}
                delta, finish = {"role": "assistant", "tool_calls": [call]}, "tool_calls"
            else:
                delta, finish = {"role": "assistant", "content": "done"}, "stop"
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            self.wfile.write(_event(choices=[{"index": 0, "delta": delta, "finish_reason": None}]))
            self.wfile.write(_event(choices=[{"index": 0, "delta": {}, "finish_reason": finish}]))
            usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            self.wfile.write(_event(choices=[], usage=usage))
            self.wfile.write(b"data: [DONE]\n\n")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _child_steps(body: dict) -> list[dict]:
    """The one step of a subagent, whose task is `walk-child: <command>`; none for the walk's own
    session, whose prompt is `walk`."""
    for message in body.get("messages", []):
        if message.get("role") == "user" and "walk" in (text := json.dumps(message)):
            found = re.search(r"walk-child: ([^\\\"]+)", text)
            return [{"command": found.group(1).strip()}] if found else []
    return []


def _configure(home: Path, port: int) -> None:
    agent = home / ".omp" / "agent"
    agent.mkdir(parents=True, exist_ok=True)
    (agent / "models.yml").write_text(
        "providers:\n  mockp:\n"
        f"    baseUrl: http://127.0.0.1:{port}/v1\n"
        "    apiKey: x\n    api: openai-completions\n    models:\n"
        "      - id: mock\n        name: Mock\n"
        "        contextWindow: 128000\n        maxTokens: 4096\n"
    )
    (agent / "config.yml").write_text("modelRoles:\n  default: mockp/mock\n" + ALLOW_RULE)


def _text(content: object) -> str:
    parts = []
    for item in content if isinstance(content, list) else []:
        inner = item.get("content") if isinstance(item, dict) else None
        if isinstance(inner, dict) and isinstance(inner.get("text"), str):
            parts.append(inner["text"])
    return "\n".join(parts)


def _end(proc: subprocess.Popen) -> None:
    """End omp and everything it started in its process group, with a deadline."""
    try:
        if proc.stdin:
            proc.stdin.close()
    except OSError:
        pass
    for sig, grace in ((None, 3.0), (signal.SIGTERM, 3.0), (signal.SIGKILL, 3.0)):
        if sig is not None:
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                return
        try:
            proc.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            continue
        # omp is gone; its group may still hold a kept shell or a job.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return


def walk(project: Path, steps: list[dict], out: Path) -> int:
    home = Path(os.environ["HOME"]).resolve()
    if home == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve():
        print("_omp_acp_walk: HOME is the operator's home; refusing to touch it", file=sys.stderr)
        return 2
    model = _model(steps)
    _configure(home, model.server_address[1])
    err = out.with_suffix(".omp-stderr")
    with err.open("w") as stderr:
        proc = subprocess.Popen(
            ["omp", "acp"],
            cwd=project,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            start_new_session=True,
        )
    lines: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.monotonic() + DEADLINE_S
    calls: dict[str, dict] = {}
    order: list[str] = []
    result: dict = {"session": None, "steps": []}

    def send(message: dict) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        proc.stdin.flush()

    def step_of(call_id: str) -> dict:
        if call_id not in calls:
            calls[call_id] = {"ran": None, "card": None, "status": None, "output": ""}
            order.append(call_id)
        return calls[call_id]

    def until(answer_id: int) -> dict:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no answer to request {answer_id} within {DEADLINE_S} s")
            line = lines.get(timeout=left)
            if line is None:
                raise EOFError("omp acp ended before it answered")
            try:
                message = json.loads(line)
            except ValueError:
                continue
            method = message.get("method")
            params = message.get("params") or {}
            if method == "session/request_permission":
                call = params.get("toolCall") or {}
                step = step_of(str(call.get("toolCallId")))
                raw = call.get("rawInput") or {}
                step["card"] = {"title": call.get("title"), "command": raw.get("command")}
                deny = steps[order.index(str(call.get("toolCallId")))].get("deny", False)
                kind = "reject_once" if deny else "allow_once"
                option = next(o for o in params["options"] if o.get("kind") == kind)
                outcome = {"outcome": "selected", "optionId": option["optionId"]}
                send({"id": message["id"], "result": {"outcome": outcome}})
            elif method == "session/update":
                update = params.get("update") or {}
                if update.get("sessionUpdate") in ("tool_call", "tool_call_update"):
                    step = step_of(str(update.get("toolCallId")))
                    raw = update.get("rawInput")
                    if isinstance(raw, dict) and isinstance(raw.get("command"), str):
                        step["ran"] = raw["command"]
                    if update.get("status") in ("completed", "failed"):
                        step["status"] = update["status"]
                        step["output"] = _text(update.get("content"))
            elif "id" in message and method:
                send({"id": message["id"], "error": {"code": -32601, "message": "not supported"}})
            elif message.get("id") == answer_id:
                return message

    try:
        init = {"protocolVersion": 1, "clientCapabilities": {}}
        send({"id": 1, "method": "initialize", "params": init})
        until(1)
        send({"id": 2, "method": "session/new", "params": {"cwd": str(project), "mcpServers": []}})
        result["session"] = until(2)["result"]["sessionId"]
        prompt = {"sessionId": result["session"], "prompt": [{"type": "text", "text": "walk"}]}
        send({"id": 3, "method": "session/prompt", "params": prompt})
        until(3)
        code = 0
    except (TimeoutError, EOFError, KeyError, StopIteration, queue.Empty) as error:
        print(f"_omp_acp_walk: {error!r}\n{err.read_text()[-3000:]}", file=sys.stderr)
        code = 1
    finally:
        _end(proc)
        model.shutdown()
    result["steps"] = [calls[i] for i in order]
    out.write_text(json.dumps(result, indent=1))
    if code == 0 and len(order) != len(steps):
        print(
            f"_omp_acp_walk: {len(steps)} steps, omp reported {len(order)} calls", file=sys.stderr
        )
        code = 1
    return code


def tui(project: Path, steps: list[dict], typed: list[str]) -> int:
    """Type `typed` into the terminal omp, one line at a time. The caller reads what they wrote.
    A line that is no `!` command prompts the model, which answers with `steps`."""
    home = Path(os.environ["HOME"]).resolve()
    if home == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve():
        print("_omp_acp_walk: HOME is the operator's home; refusing to touch it", file=sys.stderr)
        return 2
    model = _model(steps)
    _configure(home, model.server_address[1])
    main_fd, omp_fd = pty.openpty()
    fcntl.ioctl(omp_fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0))
    env = {
        **os.environ,
        "SHELL": shutil.which("zsh") or "zsh",
        "TERM": "xterm-256color",
        "OMP_SKIP_SETUP": "1",  # else the first-run wizard takes the typed lines
    }
    proc = subprocess.Popen(
        ["omp"],
        cwd=project,
        env=env,
        stdin=omp_fd,
        stdout=omp_fd,
        stderr=omp_fd,
        start_new_session=True,
    )
    os.close(omp_fd)
    screen = bytearray()

    def drain(quiet_s: float) -> None:
        """Read the screen until it is still for `quiet_s`."""
        end = time.monotonic() + DEADLINE_S / 4
        while time.monotonic() < end and select.select([main_fd], [], [], quiet_s)[0]:
            try:
                screen.extend(os.read(main_fd, 65536))
            except OSError:
                return

    try:
        drain(3)
        for line in typed:
            os.write(main_fd, line.encode())
            drain(1)
            os.write(main_fd, b"\r")
            drain(3)
        if proc.poll() is not None:
            print(f"_omp_acp_walk: omp ended early\n{screen[-3000:]!r}", file=sys.stderr)
            return 1
        return 0
    finally:
        _end(proc)
        os.close(main_fd)
        model.shutdown()


def get(out: Path, step: str, field: str) -> int:
    data = json.loads(out.read_text())
    if step == "session":
        print(data["session"])
        return 0
    value: object = data["steps"][int(step)]
    for part in field.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    if field == "card":
        value = "none" if value is None else "shown"
    print("" if value is None else value)
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "tui":
        return tui(Path(argv[1]), json.loads(Path(argv[2]).read_text()), argv[3:])
    if len(argv) == 4 and argv[0] == "walk":
        return walk(Path(argv[1]).resolve(), json.loads(Path(argv[2]).read_text()), Path(argv[3]))
    if len(argv) == 4 and argv[0] == "get":
        return get(Path(argv[1]), argv[2], argv[3])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
