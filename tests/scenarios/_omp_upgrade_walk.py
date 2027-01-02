"""The mock model of tests/scenarios/omp-upgrade-live.sh: a scripted model for the real omp.

    python3 _omp_upgrade_walk.py model <out-dir>

Writes omp's model config into $HOME (which must be a throwaway HOME, never the operator's),
starts an OpenAI-compatible chat endpoint on 127.0.0.1, writes its port to <out-dir>/port and
serves until it is ended. The scenario types into omp's terminal; each prompt it types is a
directive for this model:

    walk <tag>: <step> ;; <step> ...

Only requests that offer the `bash` tool are read: a title or summary request is answered `done`.

A step is `bash <command>`, `read <path>` or `task <agent> <child-tag>`; `say` (or no step)
just ends the turn. The model answers the turn's first request with the first step's tool call,
each tool result with the next one, and then with `done`. It records, in <out-dir>:

    turn-<tag>.txt      every message of the turn's first request (its system prompt included)
    result-<tag>-<n>    the text of the turn's n-th tool result (1-based)
    done-<tag>          written once the turn's last answer is sent
    child-<child-tag>.txt  every message of the first request of the subagent whose task is
                        `walk-child <child-tag>` (it answers `done`)

Python stdlib only: CI hosts without omp never run it (the scenario exits 3 first).
"""

from __future__ import annotations

import http.server
import json
import os
import pwd
import re
import signal
import sys
import threading
from pathlib import Path

CHUNK = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "mock"}
DIRECTIVE = re.compile(r"walk ([\w.-]+): ?(.*)", re.S)
CHILD = re.compile(r"walk-child ([\w.-]+)")


def _event(**fields: object) -> bytes:
    """One server-sent event of a streamed chat completion."""
    return b"data: " + json.dumps({**CHUNK, **fields}).encode() + b"\n\n"


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for item in content if isinstance(content, list) else []:
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            parts.append(item["text"])
    return "\n".join(parts)


def _dump(messages: list[dict]) -> str:
    return "\n\n".join(f"[{m.get('role')}]\n{_text(m.get('content'))}" for m in messages)


def _steps(directive: str) -> list[str]:
    steps = [s.strip() for s in directive.strip().split(";;")]
    return [s for s in steps if s and s != "say"]


def _call(step: str, tag: str, index: int) -> dict:
    verb, _, rest = step.partition(" ")
    if verb == "bash":
        name, args = "bash", {"command": rest}
    elif verb == "read":
        name, args = "read", {"path": rest}
    elif verb == "task":
        agent, _, child = rest.partition(" ")
        item = {"agent": agent, "name": f"Walk{index}", "task": f"walk-child {child}"}
        name, args = "task", {"context": "walk", "tasks": [{**item, "solutionSpace": "none"}]}
    else:
        raise ValueError(f"unknown step {step!r}")
    call = {"index": 0, "id": f"{tag}_{index}", "type": "function"}
    call["function"] = {"name": name, "arguments": json.dumps({"i": "Walking", **args})}
    return call


def serve(out: Path) -> int:
    home = Path(os.environ["HOME"]).resolve()
    if home == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve():
        print("_omp_upgrade_walk: HOME is the operator's home; refusing it", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_args: object) -> None:
            pass

        def do_GET(self) -> None:  # noqa: N802 - http.server's name
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802 - http.server's name
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
            messages = body.get("messages") or []
            tools = {(t.get("function") or {}).get("name") for t in body.get("tools") or []}
            call = self._answer(messages, tools)
            if call:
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

        def _answer(self, messages: list[dict], tools: set) -> dict | None:
            users = [i for i, m in enumerate(messages) if m.get("role") == "user"]
            with lock:
                for i in users:
                    child = CHILD.search(_text(messages[i].get("content")))
                    if child:
                        path = out / f"child-{child.group(1)}.txt"
                        if not path.exists():
                            path.write_text(_dump(messages))
                        return None
                # A request without tools (a session title, a summary) is none of the turns.
                if not users or "bash" not in tools:
                    return None
                last = users[-1]
                found = DIRECTIVE.search(_text(messages[last].get("content")))
                if not found:
                    return None
                tag, steps = found.group(1), _steps(found.group(2))
                results = [m for m in messages[last + 1 :] if m.get("role") == "tool"]
                if not results:
                    (out / f"turn-{tag}.txt").write_text(_dump(messages))
                else:
                    (out / f"result-{tag}-{len(results)}").write_text(
                        _text(results[-1].get("content"))
                    )
                if len(results) < len(steps):
                    return _call(steps[len(results)], tag, len(results))
                (out / f"done-{tag}").write_text("")
                return None

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    agent = home / ".omp" / "agent"
    agent.mkdir(parents=True, exist_ok=True)
    (agent / "models.yml").write_text(
        "providers:\n  mockp:\n"
        f"    baseUrl: http://127.0.0.1:{port}/v1\n"
        "    apiKey: x\n    api: openai-completions\n    models:\n"
        "      - id: mock\n        name: Mock\n"
        "        contextWindow: 128000\n        maxTokens: 4096\n"
    )
    (agent / "config.yml").write_text("modelRoles:\n  default: mockp/mock\n")
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    (out / "port").write_text(str(port))
    server.serve_forever()
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "model":
        return serve(Path(argv[1]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
