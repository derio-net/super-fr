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
    if term.get("cwd"):
        out["cwd"] = term["cwd"]
        out["foreground"] = {**out["foreground"], "cwd": term["cwd"]}
    if phase == "finished":
        out["state"] = "finished"
    if term["argv"] and phase not in ("shell", "finished"):
        out["foreground"] = {**out["foreground"], "argv": term["argv"]}
    return out


TYPABLE = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',-./;=[\\]`")


def _keys(data: dict, term: dict, keys: list[str]) -> dict:
    """`hc keys` as measured on hc 0.1.23: one literal character a key, and only the
    characters hc types; `ctrl+c ctrl+c` in one call leaves a harness; `enter` in a shell runs
    what was typed (through a real shell, with a `claude` stub that records its argv)."""
    import subprocess

    keys = (
        [k for k in keys if k != "--json"]
        if "--" not in keys
        else [k for k in keys[: keys.index("--")] if k != "--json"] + keys[keys.index("--") :]
    )
    if keys and keys[0] == "--":
        for key in keys[1:]:
            if key != "space" and key not in TYPABLE:
                print(
                    json.dumps(
                        {"error": {"kind": "invalid_params", "message": f'unknown key "{key}"'}}
                    ),
                    file=sys.stderr,
                )
                sys.exit(2)
            term["line"] = term.get("line", "") + (" " if key == "space" else key)
        _save(data)
        return {}
    if "ctrl+c" in keys and term["phase"] != "shell" and keys.count("ctrl+c") >= 2:
        term.update(phase="shell", argv=[])
    if "enter" in keys and term["phase"] == "shell":
        out = Path(os.environ["HC_STUB_LOG"] + ".launch")
        out.unlink(missing_ok=True)
        env = {
            **os.environ,
            "STUB_OUT": str(out),
            "PATH": f"{os.environ['HC_STUB_BIN']}:{os.environ['PATH']}",
        }
        subprocess.run(
            ["zsh", "-f", "-c", term.pop("line", "")], cwd=term["cwd"], env=env, check=False
        )
        if out.exists():
            term.update(phase="idle", argv=out.read_bytes().decode().split("\0")[:-1])
    _save(data)
    return {}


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
            "cwd": args[args.index("--cwd") + 1],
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
    if verb == "keys":
        return json.dumps(_keys(data, find(args[1]), args[2:]))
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
    """A fresh repository of the fixture's own, made the working directory.

    It commits only there: the scenario's directory may sit inside a real checkout, and a
    commit in the current directory would land on that checkout's branch. A toplevel that is
    not the directory it created is refused before any commit."""
    import subprocess
    import tempfile

    base = os.environ.get("HC_STUB_STATE")
    root = Path(
        tempfile.mkdtemp(prefix="fr-hc-checkout-", dir=Path(base).parent if base else None)
    ).resolve()

    def git(*args: str) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        done = subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True, text=True, env=env
        )
        return done.stdout.strip()

    git("init", "-q")
    top = Path(git("rev-parse", "--show-toplevel")).resolve()
    if top != root:
        raise SystemExit(f"fixture checkout: toplevel {top} is not {root}; refusing to commit")
    git("config", "user.name", "fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("commit", "--allow-empty", "-q", "-m", "fixture")
    os.chdir(root)
    return str(root)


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


def restart() -> None:
    """The installed `fr-herdr restart-idle` under hc: no flag restarts nothing and says why;
    `--discard-drafts` resumes the Claude session in the SAME terminal, typed with `hc keys`."""
    import contextlib
    import io
    import re

    from fr_dispatch.registry import load_runner
    from fr_herdr import cli, managed

    _checkout()
    _save({"terminals": [], "next": 0})
    runner = load_runner("herdr-core")
    item = _item()
    address = runner.dispatch(item)
    d = managed.load(address, "hc")
    assert d is not None
    slug = re.sub(r"[^A-Za-z0-9]", "-", d.checkout)
    transcript = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / slug / f"{d.session}.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text("{}\n")
    data = _state()
    data["terminals"][0]["phase"] = "idle"
    _save(data)

    def run(*flags: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["restart-idle", "--yes", "--grace", "0", *flags])
        return code, out.getvalue()

    code, text = run()
    assert code == 0, text
    assert "draft not observable" in text and "0 restarted, 1 skipped" in text, text
    assert not [a for a in _log() if a[0] == "keys"], "nothing was pressed or typed"
    code, text = run("--discard-drafts")
    assert code == 0, text
    assert "1 restarted, 0 skipped" in text, text
    keys = [[x for x in a if x != "--json"] for a in _log() if a[0] == "keys"]
    assert keys[0][1:] == [address, "ctrl+c", "ctrl+c"], keys[0]
    assert not [a for a in _log() if a[0] == "send" and a[1] == address][1:], "no send after launch"
    term = _state()["terminals"][0]
    assert term["address"] == address and term["phase"] == "idle", term
    argv = term["argv"]
    assert argv[:2] == ["claude", "--model"] and argv[-2:] == ["--resume", d.session], argv
    after = managed.load(address, "hc")
    assert after is not None and after.checkpoint == "active" and after.session == d.session


if __name__ == "__main__":
    if sys.argv[1] == "restart-run":
        restart()
    elif sys.argv[1] == "dispatch-run":
        dispatch()
    elif sys.argv[1] == "sessions-run":
        sessions()
    else:
        print(hc(sys.argv[1:]))
