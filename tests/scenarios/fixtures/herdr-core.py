"""SYNTHETIC herdr-core state; every terminal answer replays tests/fixtures/hc.

The stub `hc` on PATH runs this file with hc's arguments. It keeps terminals in a state
file and answers `server status`, `run`, `get`, `ls`, `send`, `read`, `label`, `kill` and
`rm` from the live captures (`shell.json`, `<harness>-ready.json`, `claude-working.json`,
`claude-done-or-idle.json`, `send-*.json`, the error envelopes), with only the address,
name, labels, argv and the core id put in. The scenarios then drive the INSTALLED fr: the
`herdr-core` runner dispatches a Claude batch, reads its status and notes, hands it a
message, adopts it, and closes it. No real hc, Claude or forge runs.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path

HC = Path(__file__).resolve().parents[2] / "fixtures/hc"
REPO = "example/alpha"
CORE = "5c0ffee5c0ffee5c0ffee5c0ffee5c0f"  # SYNTHETIC core id


def _load(name: str) -> dict:
    return json.loads((HC / name).read_text())


def _state() -> dict:
    return json.loads(Path(os.environ["HC_STUB_STATE"]).read_text())


def _save(data: dict) -> None:
    Path(os.environ["HC_STUB_STATE"]).write_text(json.dumps(data))


def _error(kind: str, fixture: str, message: str) -> None:
    envelope = _load(fixture)
    envelope["error"]["message"] = message
    print(json.dumps(envelope), file=sys.stderr)
    sys.exit({"not_found": 3, "finished": 11}[kind])


def _info(term: dict) -> dict:
    """The captured `hc get` answer for a terminal in its current phase."""
    phase = term["phase"]
    base = {
        "shell": "shell.json",
        "idle": "claude-ready.json",
        "working": "claude-working.json",
        "done": "claude-done-or-idle.json",
        "blocked": "claude-blocked-trust.json",
        "finished": "finished.json",
    }[phase]
    out = _load(base)
    out.update(address=term["address"], name=term["name"], labels=term["labels"], state="live")
    if phase == "finished":
        out["state"] = "finished"
    if term["argv"] and phase not in ("shell", "finished"):
        out["foreground"] = {**out["foreground"], "argv": term["argv"]}
    return out


def hc(args: list[str]) -> str:
    data = _state()
    with Path(os.environ["HC_STUB_LOG"]).open("a") as log:
        log.write(json.dumps(args) + "\n")
    terms = data["terminals"]
    verb = args[0]

    def find(ref: str) -> dict | None:
        return next((t for t in terms if ref in (t["address"], t["name"])), None)

    if verb == "server":
        return json.dumps({"core": {"id": CORE, "name": "synthetic"}})
    if verb == "run":
        data["next"] += 1
        labels = {
            a.split("=", 1)[0]: a.split("=", 1)[1]
            for i, a in enumerate(args)
            if i and args[i - 1] == "--label"
        }
        term = {
            "address": f"t{data['next'] + 40}",
            "name": args[args.index("--name") + 1],
            "labels": labels,
            "phase": "shell",
            "argv": [],
        }
        terms.append(term)
        _save(data)
        return json.dumps({"address": term["address"], "name": term["name"], "state": "live"})
    if verb == "get":
        term = find(args[1])
        if term is None:
            _error("not_found", "error-not-found.json", f'no terminal "{args[1]}"')
        return json.dumps(_info(term))
    if verb == "ls":
        want = {
            a.split("=", 1)[0]: a.split("=", 1)[1]
            for i, a in enumerate(args)
            if i and args[i - 1] == "--label"
        }
        live = [
            {"address": t["address"], "name": t["name"], "state": "live"}
            for t in terms
            if t["phase"] != "finished" and all(t["labels"].get(k) == v for k, v in want.items())
        ]
        return json.dumps({"terminals": live})
    if verb == "send":
        term = find(args[1])
        text = args[2]
        if term is None:
            _error("not_found", "error-not-found.json", f'no terminal "{args[1]}"')
        if term["phase"] == "shell" and text.startswith("claude "):
            # The launch command carries the brief as Claude's positional prompt, so the
            # turn starts by itself: the terminal reads working at the next get.
            term.update(phase="working", argv=shlex.split(text))
            _save(data)
            return json.dumps(_load("send-plain-shell.json"))
        data.setdefault("sent", []).append(text)
        term["phase"] = "working"
        _save(data)
        return json.dumps(_load("send-started.json"))
    if verb == "read":
        return json.dumps({"complete": True, "how": "screen", "text": ""})
    if verb == "label":
        term = find(args[1])
        key, _, value = args[2].partition("=")
        term["labels"][key] = value
        _save(data)
        return json.dumps({})
    if verb in ("kill", "rm"):
        term = find(args[1])
        if verb == "kill":
            term["phase"] = "finished"
        else:
            terms.remove(term)
        _save(data)
        return json.dumps({})
    raise SystemExit(f"stub hc: unexpected {args}")


def _checkout() -> str:
    import subprocess

    def git(*args: str) -> None:
        subprocess.run(["git", *args], check=True, capture_output=True)

    git("commit", "--allow-empty", "-m", "fixture")
    return str(Path.cwd().resolve())


def _item(run_id: str = "batch-scenario", **extra: object):  # type: ignore[no-untyped-def]
    from fr_dispatch.testing import run_item

    return run_item(
        REPO,
        run_id,
        harness="claude",
        model="claude-opus-5-5",
        brief="/fr-goal core scenario",
        branch="feat/scenario",
        checkout=_checkout_path(),
        **extra,
    )


def _checkout_path() -> str:
    return str(Path.cwd().resolve())


def _log() -> list[list[str]]:
    return [json.loads(line) for line in Path(os.environ["HC_STUB_LOG"]).read_text().splitlines()]


def dispatch() -> None:
    """The installed `herdr-core` runner: preflight, dispatch, the hc argv, the descriptor."""
    from fr_dispatch.registry import load_runner
    from fr_herdr import managed

    _checkout()
    _save({"terminals": [], "next": 0})
    runner = load_runner("herdr-core")
    assert runner.preflight([]) is None, runner.preflight([])
    item = _item(group="Wave 7")
    address = runner.dispatch(item)
    assert address.startswith("t"), address
    (run,) = [a for a in _log() if a[0] == "run"]
    assert "--outlive-parent" in run and "--no-notify" in run and "--bg" in run, run
    labels = [run[i + 1] for i, a in enumerate(run) if a == "--label"]
    assert f"fr_item={item.id}" in labels and "where=Wave 7 / batch-scenario" in labels, labels
    launch = _state()["terminals"][0]["argv"]
    assert launch[:3] == ["claude", "--model", "claude-opus-5-5"], launch
    assert "--session-id" in launch
    assert launch[-1] == "/fr-goal core scenario", launch  # the brief rides the launch command
    assert "sent" not in _state(), "no separate send carried the brief"
    d = managed.load(address, "hc")
    assert d is not None and d.host == "hc" and d.checkpoint == "active", d
    assert d.session == launch[launch.index("--session-id") + 1]
    assert d.server == f"hc:{CORE}", d.server
    assert runner.existing_dispatches([item]) == {item.id}


def sessions() -> None:
    """Status, notes, message, adopt and close against the installed runner and CLI."""
    from fr.cli import app
    from fr_dispatch.registry import load_runner
    from typer.testing import CliRunner

    _checkout()
    _save({"terminals": [], "next": 0})
    runner = load_runner("herdr-core")
    item = _item()
    runner.dispatch(item)
    assert runner.session_statuses([item]) == {item.id: "working"}
    assert runner.close(item) == "busy"
    data = _state()
    data["terminals"][0]["phase"] = "blocked"
    _save(data)
    assert runner.session_statuses([item]) == {item.id: "blocked"}
    assert runner.session_notes([item]) == {item.id: "permission: trust this folder"}
    assert runner.close(item) == "busy"
    data["terminals"][0]["phase"] = "idle"
    _save(data)
    runner.message(item, "hello again")
    assert _state()["sent"][-1] == "hello again"
    data = _state()
    data["terminals"][0]["phase"] = "idle"
    _save(data)
    listed = CliRunner().invoke(app, ["triage", "batch", "adopt", "--list"])
    assert listed.exit_code == 0, listed.output
    assert item.id in listed.output, listed.output
    assert runner.close(item) == "closed"
    assert runner.close(item) == "absent"
    assert runner.session_statuses([item]) == {item.id: "absent"}
    calls = [a[0] for a in _log()]
    assert "kill" in calls and "rm" in calls, calls


if __name__ == "__main__":
    if sys.argv[1] == "dispatch-run":
        dispatch()
    elif sys.argv[1] == "sessions-run":
        sessions()
    else:
        print(hc(sys.argv[1:]))
