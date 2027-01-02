"""SYNTHETIC herdr-core state; every terminal answer replays tests/fixtures/hc.

The stub `hc` on PATH runs this file with hc's arguments. It keeps terminals in a state
file and answers `server status`, `run`, `get`, `ls`, `send`, `read`, `label`, `kill` and
`rm` from the live captures of the harness each terminal runs (`shell.json`,
`<harness>-ready.json`, `<harness>-working.json`, the done captures, the OpenCode screens,
`send-*.json`, the error envelopes), with only the address, name, labels, argv, `keep`,
`parent`, `created_ms` and the core id put in.

The stub `herdr-app` runs this file as `app <args>`: the window lives in the same state file
and the same terminal model (`window`: open or not, its spaces and tabs of addresses), and keeps
the behaviour measured on herdr-app 0.1.21 (tests/fixtures/herdr-app/README.md): with no open
window `ls` exits 2; a live terminal labelled `herdr.space=<id>` gets a new tab, named by its
position, in that space (a new space for an unknown id) and `keep` on; `do tab.rename` names a
tab; a park drops the pane, the label and the name and turns `keep` off; a finished terminal
loses its pane. A kept terminal whose shell dies (`crash`) comes back as a shell, an unkept one
is `finished`.

A line sent to a fresh shell, and one typed with `hc keys`, runs through a real zsh (bash
where zsh is not installed) with stub `claude`, `opencode` and `omp` programs that record their
argv. The scenarios then drive the INSTALLED fr: the `herdr-core` runner dispatches a Claude
and an OpenCode batch, reads status and notes, hands a message, adopts and closes. No real
hc, harness or forge runs.
"""

from __future__ import annotations

import json
import os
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


DONE = {
    "claude": "claude-done-or-idle.json",
    "omp": "omp-done.json",
    "opencode": "opencode-done.json",
}
STUB = '#!/bin/sh\nprintf \'%s\\0\' "$(basename "$0")" "$@" > "$STUB_OUT"\n'


def _stub_bin() -> str:
    """The directory of stub harnesses (`HC_STUB_BIN`, else one beside the state file); a stub
    missing there is written: it records its argv in `$STUB_OUT`."""
    path = Path(os.environ.get("HC_STUB_BIN") or Path(os.environ["HC_STUB_STATE"]).parent / "stubs")
    path.mkdir(parents=True, exist_ok=True)
    for program in ("claude", "opencode", "omp"):
        stub = path / program
        if not stub.exists():
            stub.write_text(STUB)
            stub.chmod(0o755)
    return str(path)


def _run_line(term: dict, line: str) -> list[str] | None:
    """Run *line* in the terminal's shell (a real zsh, else bash; the stub harnesses first on
    PATH); the argv of the harness it started, else None."""
    import subprocess

    out = Path(os.environ["HC_STUB_LOG"] + ".launch")
    out.unlink(missing_ok=True)
    env = {**os.environ, "STUB_OUT": str(out), "PATH": f"{_stub_bin()}:{os.environ['PATH']}"}
    import shutil

    # A real shell: zsh where it is installed, else bash (CI's runners have no zsh).
    shell = ["zsh", "-f"] if shutil.which("zsh") else ["bash"]
    subprocess.run([*shell, "-c", line], cwd=term["cwd"], env=env, check=False)
    return out.read_bytes().decode().split("\0")[:-1] if out.exists() else None


def _launched(term: dict, argv: list[str]) -> None:
    """The harness *argv* started takes the terminal: Claude and omp with a brief after `--`
    start their turn; OpenCode with `--prompt` shows the brief in its box (`prefilled`), or,
    with `HC_STUB_OPENCODE=submits`, runs it at launch as OpenCode v2.4.4 does (gh#2072): hc
    reads it idle a turn later, its box empty (`prompt-done`, the capture)."""
    harness = argv[0]
    if harness in ("claude", "omp") and "--" in argv:
        phase = "working"
    elif harness == "opencode" and "--prompt" in argv:
        submits = os.environ.get("HC_STUB_OPENCODE") == "submits"
        phase = "prompt-done" if submits else "prefilled"
    else:
        phase = "idle"
    term.update(phase=phase, argv=argv, harness=harness)


def _herdr(data: dict) -> None:
    """What the window does to the terminals it shows (the measured behaviour above)."""
    live = {t["address"]: t for t in data["terminals"] if t["phase"] != "finished"}
    spaces = data["window"]["spaces"]
    for space in spaces:
        space["tabs"] = [
            {**tab, "terminals": [a for a in tab["terminals"] if a in live]}
            for tab in space["tabs"]
        ]
        space["tabs"] = [tab for tab in space["tabs"] if tab["terminals"]]
    listed = {a for s in spaces for tab in s["tabs"] for a in tab["terminals"]}
    for address, term in live.items():
        label = term["labels"].get("herdr.space")
        if not label or address in listed:
            continue
        space = next((s for s in spaces if s["id"] == label), None)
        if space is None:
            space = {"id": label, "name": "tmp", "tabs": []}
            spaces.append(space)
        n = data["window"]["next_tab"] = data["window"].get("next_tab", 0) + 1
        space["tabs"].append({"id": f"tb{n}", "name": "", "terminals": [address]})
        term["keep"] = True  # Herdr turns keep on for a terminal it shows


def app(args: list[str]) -> str:
    """The stub `herdr-app`: `ls`, `do tab.rename` and `do terminal.park`."""
    data = _state()
    with Path(os.environ["HC_STUB_LOG"]).open("a") as log:
        log.write(json.dumps(["app", *args]) + "\n")
    window = data.get("window")
    if not window or not window.get("open"):
        print(
            "herdr-app: no Herdr window at /tmp/herdr-app.sock: Connection refused (os error 61)",
            file=sys.stderr,
        )
        sys.exit(2)
    _herdr(data)
    terms = {t["address"]: t for t in data["terminals"]}
    tabs = [tab for s in window["spaces"] for tab in s["tabs"]]
    if args[:2] == ["do", "tab.rename"]:
        tab_id, name = args[args.index("--id") + 1], args[args.index("--name") + 1]
        tab = next((t for t in tabs if t["id"] == tab_id), None)
        if tab is None:
            print(json.dumps({"error": f'no tab "{tab_id}"'}))
            sys.exit(1)
        tab["name"] = name
        _save(data)
        return json.dumps({"ok": True})
    if args[:2] == ["do", "terminal.park"]:
        address = args[args.index("--terminal") + 1]
        for space in window["spaces"]:
            space["tabs"] = [t for t in space["tabs"] if address not in t["terminals"]]
        terms[address]["labels"].pop("herdr.space", None)
        terms[address]["keep"] = False
        _save(data)
        return json.dumps({"pending": True, "terminal": address})
    if args != ["ls"]:
        raise SystemExit(f"stub herdr-app: fr ran an app command it must not: {args}")
    _save(data)
    return json.dumps(
        {
            "spaces": [
                {
                    "id": s["id"],
                    "name": s["name"],
                    "tabs": [
                        {
                            "id": tab["id"],
                            "name": tab["name"] or str(position),
                            "terminals": [
                                {"terminal": a, "pane": f"p-{a}", "name": terms[a]["name"]}
                                for a in tab["terminals"]
                            ],
                        }
                        for position, tab in enumerate(s["tabs"], start=1)
                    ],
                }
                for s in window["spaces"]
            ]
        }
    )


def crash(address: str) -> None:
    """The terminal's shell dies: a kept terminal comes back as a live shell with its labels,
    as hc's `keep` does; an unkept one is `finished`."""
    data = _state()
    term = next(t for t in data["terminals"] if t["address"] == address)
    term.update(phase="shell" if term.get("keep") else "finished", argv=[])
    _save(data)


def _info(term: dict) -> dict:
    """The captured `hc get` answer for a terminal in its current phase, from the captures of
    the harness it runs."""
    phase = term["phase"]
    harness = term.get("harness") or "claude"
    base = {
        "shell": "shell.json",
        "idle": f"{harness}-ready.json",
        "prefilled": "opencode-ready.json",
        "prompt-done": "opencode-prompt-done.json",
        "working": f"{harness}-working.json",
        "done": DONE[harness],
        "blocked": "claude-blocked-trust.json",
        "finished": "finished.json",
    }[phase]
    out = _load(base)
    out.update(address=term["address"], name=term["name"], labels=term["labels"], state="live")
    out.update(keep=bool(term.get("keep")), parent=term.get("parent"))
    out["created_ms"] = term.get("created_ms", out.get("created_ms"))
    if term.get("cwd"):
        out["cwd"] = term["cwd"]
        if "foreground" in out:  # a finished terminal (`finished.json`) has none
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
    what was typed (through a real shell, with stub harnesses that record their argv)."""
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
    if "enter" in keys and term["phase"] == "prefilled":
        term["phase"] = "working"  # OpenCode runs the brief its box holds
    elif "enter" in keys and term["phase"] == "shell":
        argv = _run_line(term, term.pop("line", ""))
        if argv:
            _launched(term, argv)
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
        import time

        term = {
            "address": f"t{data['next'] + 40}",
            "name": args[args.index("--name") + 1],
            "labels": labels,
            "phase": "shell",
            "argv": [],
            "cwd": args[args.index("--cwd") + 1],
            "parent": os.environ.get("HC_TERMINAL_ID"),
            "created_ms": int(time.time() * 1000),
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
        if term["phase"] == "shell":
            # A fresh shell takes the send plain: the launch line runs there, and reads the
            # brief from fr's private file.
            data.setdefault("lines", []).append(text)
            argv = _run_line(term, text)
            if argv:
                _launched(term, argv)
            _save(data)
            return json.dumps(_load("send-plain-shell.json"))
        data.setdefault("sent", []).append(text)
        term["phase"] = "working"
        _save(data)
        harness = term.get("harness") or "claude"
        return json.dumps(
            _load({"claude": "send-started.json"}.get(harness) or f"send-started-{harness}.json")
        )
    if verb == "keys":
        return json.dumps(_keys(data, find(args[1]), args[2:]))
    if verb == "read":
        term = find(args[1]) or {}
        screen = {"prefilled": "opencode-draft.txt"}.get(term.get("phase", ""))
        if term.get("harness") == "opencode" and term.get("phase") in ("idle", "prompt-done"):
            screen = "opencode-ready.txt"
        text = (HC / screen).read_text() if screen else ""
        return json.dumps({"complete": True, "how": "screen", "text": text})
    if verb == "label":
        term = find(args[1])
        for pair in [a for a in args[2:] if a != "--json"]:
            key, _, value = pair.partition("=")
            if value:
                term["labels"][key] = value
            else:
                term["labels"].pop(key, None)  # `key=` removes it (measured, hc 0.1.23)
        _save(data)
        return json.dumps(_info(term))
    if verb == "keep":
        term = find(args[1])
        term["keep"] = "--off" not in args
        _save(data)
        return json.dumps(_info(term))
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
    assert launch[-1] == "/fr-goal core scenario", launch  # the brief is the first prompt
    assert "sent" not in _state(), "no separate send carried the brief"
    (line,) = _state()["lines"]
    assert "fr-goal" not in line and line.startswith("p=$(<"), line  # read from a file
    assert not list(Path(os.environ["FR_HERDR_CACHE_DIR"]).glob("*.brief")), "brief file left"
    d = managed.load(address, "hc")
    assert d is not None and d.host == "hc" and d.checkpoint == "active", d
    assert d.session == launch[launch.index("--session-id") + 1]
    assert d.server == f"hc:{CORE}", d.server
    assert runner.existing_dispatches([item]) == {item.id}
    opencode_dispatch(runner)


def opencode_dispatch(runner) -> None:  # type: ignore[no-untyped-def]
    """An OpenCode batch: `--prompt` fills the box from the brief file; fr presses enter only
    once the box (the captured screen) holds it, and the turn starts."""
    from fr_herdr import managed, opencode

    # SYNTHETIC: the session OpenCode's server would create; the server is not under test.
    opencode.create_session = lambda model, checkout: "ses_scenario"
    from fr_dispatch.testing import run_item

    item = run_item(
        REPO,
        "batch-opencode",
        harness="opencode",
        model="anthropic/claude-haiku-4-5",
        brief="/fr-goal core scenario",
        branch="feat/opencode",
        checkout=_checkout_path(),
    )
    address = runner.dispatch(item)
    term = next(t for t in _state()["terminals"] if t["address"] == address)
    argv = term["argv"]
    assert argv == ["opencode", "--session", "ses_scenario", "--auto", "--prompt",
                    "/fr-goal core scenario"], argv  # fmt: skip
    assert term["phase"] == "working", term  # enter ran the brief the box held
    calls = [[x for x in a if x != "--json"] for a in _log()]
    sent = next(i for i, a in enumerate(calls) if a[:2] == ["send", address])
    enter = calls.index(["keys", address, "enter"])
    reads = [i for i, a in enumerate(calls) if a[:2] == ["read", address]]
    assert reads and sent < reads[0] < enter, (sent, reads, enter)  # the box was read first
    d = managed.load(address, "hc")
    assert d is not None and d.harness == "opencode" and d.session == "ses_scenario", d
    assert d.checkpoint == "active", d
    opencode_submits_dispatch(runner)


def opencode_submits_dispatch(runner) -> None:  # type: ignore[no-untyped-def]
    """gh#2072: an OpenCode that runs `--prompt` at launch (v2.4.4, measured) is dispatched once
    hc reads its turn, with no key pressed and the terminal kept."""
    from fr_dispatch.testing import run_item
    from fr_herdr import managed

    os.environ["HC_STUB_OPENCODE"] = "submits"
    try:
        item = run_item(
            REPO,
            "batch-opencode-submits",
            harness="opencode",
            model="anthropic/claude-haiku-4-5",
            brief="/fr-goal core scenario",
            branch="feat/opencode-submits",
            checkout=_checkout_path(),
        )
        address = runner.dispatch(item)
    finally:
        del os.environ["HC_STUB_OPENCODE"]
    calls = [[x for x in a if x != "--json"] for a in _log()]
    assert not [a for a in calls if a[:2] in (["keys", address], ["kill", address])], calls
    d = managed.load(address, "hc")
    assert d is not None and d.checkpoint == "active", d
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
    # the kind alone, never the prompt's text; no window: fr cannot tell (visible R11)
    note = runner.session_notes([item])[item.id]
    assert note.startswith("permission; fr cannot tell"), note
    assert f"`hc attach {data['terminals'][0]['address']}`" in note, note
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


def recover() -> None:
    """The installed `fr triage batch replace` under hc (R7, R9-R11): a Claude terminal is
    replaced on a new model in place only with --discard-drafts; a killed one is recovered into
    a new terminal; a classic herdr batch whose server is gone is recovered onto herdr-core."""
    from datetime import UTC, datetime

    from fr.cli import app
    from fr.commands import triage_batch_cmd as cmd
    from fr.triage.batch import batch_item_id, effective_handle, last_dispatch, save_batches
    from fr.triage.model import (
        Batch,
        DispatchEvent,
        Facts,
        Issue,
        ReplacementEvent,
        Scope,
        load_judgements,
    )
    from fr.triage.scope_config import scope_id
    from fr.triage.state_writer import confirm
    from fr_dispatch.registry import load_runner
    from fr_herdr import managed
    from fr_herdr.runner import agent_name
    from typer.testing import CliRunner

    cwd = _checkout()
    _save({"terminals": [], "next": 0})
    work = Path(os.environ["HC_STUB_STATE"]).parent
    # SYNTHETIC: the brief and the recovery cursor are fr's run-artifact reads, not under test.
    managed.reconstruct = lambda d: ("HOLD " if d.recovery_hold else "") + "/fr-goal carry on\n"
    managed.recovery_cursor = lambda d: (
        Path(cwd),
        {"run": "scenario", "cursor": "implement", "steps": {"implement": "running"}},
    )
    state = work / "state"
    state.mkdir()
    confirm(state, scope_id(Scope(kind="repo", target=REPO)))  # gh#2417
    path = state / "judgements.yaml"
    path.write_text(
        "schema: 2\ntiers: [{n: 1, title: Now}]\nissues:\n  alpha#1: {tier: 1}\n"
        "  alpha#2: {tier: 1}\n"
    )
    facts = Facts(
        scope="example--alpha",
        kind="repo",
        collected_at="2026-12-16T00:00:00Z",
        repos=[REPO],
        issues=[
            Issue(
                repo=REPO,
                number=n,
                title="fixture",
                state="open",
                url=f"https://github.com/example/alpha/issues/{n}",
            )
            for n in (1, 2)
        ],
    )
    (state / "facts.json").write_text(json.dumps(facts.to_json()))

    def batch(bid: str, issue: str, runner: str, handle: str) -> None:
        event = DispatchEvent(
            kind="dispatch",
            at=datetime(2026, 12, 16, tzinfo=UTC),
            runner=runner,
            handle=handle,
            branch="feat/scenario",
            reserved_version="6.0.0",
        )
        b = Batch(
            id=bid,
            title=bid,
            ids=[issue],
            launch={"runner": runner, "harness": "claude", "model": "claude-opus-5-5"},
            events=[event],
        )
        others = [x for x in load_judgements(path).batches if x.id != bid]
        save_batches(path, [*others, b], read=load_judgements(path).batches)

    class Forge:
        def list_prs_by_head(self, repo, branch):  # type: ignore[no-untyped-def]
            return []

    class Checkout:
        path = Path(cwd)

        def origin_repo(self) -> str:
            return REPO

        def main_worktree(self) -> Path:
            return self.path

    cmd.make_client = lambda url: Forge()
    cmd.make_checkout = lambda path: Checkout()
    # SYNTHETIC: the batch engine serves only a repo off its product branch (gates-and-queue
    # R30); the scenario's bare checkout stands for a quiet one, whose placement is not under
    # test here.
    from fr.triage import placement_gate

    placement_gate.read_placement = lambda root: "quiet"

    def invoke(bid: str, *args: str, code: int = 0) -> str:
        base = ["triage", "batch", "replace", bid, "--repo", REPO, "--dir", str(state),
                "--checkout", cwd, "--reason", "hc scenario"]  # fmt: skip
        result = CliRunner().invoke(app, [*base, *args])
        assert result.exit_code == code, (result.exit_code, result.output)
        return result.output

    def transcript(session: str) -> None:
        """The transcript Claude writes for *session* in the checkout (R4's session file)."""
        import re

        slug = re.sub(r"[^A-Za-z0-9]", "-", cwd)
        folder = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{session}.jsonl").write_text("{}\n")

    def term(address: str) -> dict:
        return next(t for t in _state()["terminals"] if t["address"] == address)

    def phase(address: str, value: str) -> None:
        data = _state()
        next(t for t in data["terminals"] if t["address"] == address)["phase"] = value
        _save(data)

    # 1. A Claude batch in an hc terminal; replacing it needs --discard-drafts.
    item = _item(run_id="batch-scenario")
    assert item.id == batch_item_id(REPO, "scenario")
    address = load_runner("herdr-core").dispatch(item)
    batch("scenario", "alpha#1", "herdr-core", address)
    phase(address, "idle")
    dispatched = managed.load(address, "hc")
    assert dispatched is not None and dispatched.session
    transcript(dispatched.session)  # the session ran its turn: Claude wrote its transcript
    refused = invoke("scenario", "--model", "claude-sonnet-4-5", "--yes", code=2)
    assert "--discard-drafts" in refused, refused
    assert not [a for a in _log() if a[0] == "keys"], "nothing was pressed"
    invoke("scenario", "--model", "claude-sonnet-4-5", "--discard-drafts", "--yes")
    argv = term(address)["argv"]
    assert argv[:3] == ["claude", "--model", "claude-sonnet-4-5"], argv
    assert argv[-2:] == ["--", "/fr-goal carry on"], argv
    keys = [[x for x in a if x != "--json"] for a in _log() if a[0] == "keys"]
    assert keys[0][1:] == [address, "ctrl+c", "ctrl+c"], keys[0]
    d = managed.load(address, "hc")
    assert d is not None and d.model == "claude-sonnet-4-5" and d.checkpoint == "active", d
    replaced = argv[argv.index("--session-id") + 1]
    transcript(replaced)  # the replacement's session ran its turn

    # 2. The terminal is killed: --recover opens a new one and resumes the session, in HOLD.
    hc(["kill", address])
    invoke("scenario", "--recover", "--harness", "claude", "--model", "claude-opus-5-5", "--yes")
    b = next(x for x in load_judgements(path).batches if x.id == "scenario")
    new = effective_handle(b)
    assert new and new != address, new
    argv = term(new)["argv"]
    assert argv[:5] == ["claude", "--model", "claude-opus-5-5", "--resume", replaced], argv
    assert argv[-1].startswith("HOLD "), argv
    assert ["rm", address] in [a[:2] for a in _log()], "the finished source was removed"

    # 3. A classic herdr batch whose server is gone moves onto herdr-core.
    classic = batch_item_id(REPO, "classic")
    socket = work / "classic.sock"
    socket.write_text("")  # still on disk: herdr is asked, and answers server_not_running
    os.environ["HERDR_SOCKET_PATH"] = str(socket)
    managed.save(
        managed.Descriptor.model_validate(
            {
                "server": managed.server_identity("herdr"),
                "pane": "w1:p3",
                "name": agent_name(classic),
                "item": classic,
                "role": "batch",
                "branch": "feat/scenario",
                "checkout": cwd,
                "model": "claude-opus-5-5",
                "harness": "claude",
                "session": "0c1a551c-0000-4000-8000-000000000003",
            }
        )
    )
    del os.environ["HERDR_SOCKET_PATH"]
    transcript("0c1a551c-0000-4000-8000-000000000003")  # the classic session's transcript
    batch("classic", "alpha#2", "herdr", "w1:p3")
    # A classic Claude dispatch writes no descriptor: the one above is the batch's only because
    # an in-place replacement since the dispatch recorded its session (review p3-r5).
    replaced = load_judgements(path).batches
    claude = {"runner": "herdr", "harness": "claude", "model": "claude-opus-5-5"}
    on_classic = ReplacementEvent.model_validate(
        {
            "kind": "replacement",
            "at": datetime(2026, 12, 16, 1, tzinfo=UTC),
            "attempt": "c0",
            "result": "success",
            "reason": "model",
            "old": claude,
            "new": claude,
            "handle": "w1:p3",
            "pane": "w1:p3",
            "name": agent_name(classic),
            "branch": "feat/scenario",
            "session": "0c1a551c-0000-4000-8000-000000000003",
        }
    )
    save_batches(
        path,
        [x.model_copy(update={"events": [*x.events, on_classic]}) if x.id == "classic" else x
         for x in replaced],
        read=replaced,
    )  # fmt: skip
    invoke("classic", "--recover", "--to", "herdr-core", "--harness", "claude",
           "--model", "claude-opus-5-5", "--yes")  # fmt: skip
    b = next(x for x in load_judgements(path).batches if x.id == "classic")
    *_, moved, redispatch = b.events
    assert isinstance(moved, ReplacementEvent) and moved.result == "success", moved
    assert (moved.old.runner, moved.new.runner) == ("herdr", "herdr-core")
    assert isinstance(redispatch, DispatchEvent) and redispatch.runner == "herdr-core"
    assert last_dispatch(b) == redispatch and effective_handle(b) == redispatch.handle
    argv = term(redispatch.handle)["argv"]
    assert argv[3:5] == ["--resume", "0c1a551c-0000-4000-8000-000000000003"], argv
    asked = Path(os.environ["HERDR_STUB_LOG"]).read_text().splitlines()
    # asked once at inspection and again under ownership, always with the batch's socket
    assert asked and set(asked) == {f"{socket.resolve()}|pane list"}, asked


# --- visible workers (spec 2026-12-batch-herdr-visible-workers) -------------------------

VISIBLE_REPO = "derio-net/super-fr"  # the merge-train-label-gate fake forge's one repo


def _visible_item(run_id: str, **extra: object):  # type: ignore[no-untyped-def]
    from fr_dispatch.testing import run_item

    return run_item(
        VISIBLE_REPO, run_id, harness="claude", model="claude-opus-5-5",
        brief="/fr-goal visible scenario", branch=f"feat/{run_id}", checkout=_checkout_path(),
        **extra,
    )  # fmt: skip


def _term(address: str) -> dict:
    return next(t for t in _state()["terminals"] if t["address"] == address)


def _tab_of(address: str) -> dict | None:
    """The tab the window lists *address* in, as `herdr-app ls` answers it; None for none."""
    listed = json.loads(app(["ls"]))
    return next(
        (tab for s in listed["spaces"] for tab in s["tabs"]
         if any(t["terminal"] == address for t in tab["terminals"])),
        None,
    )  # fmt: skip


def _dispatch_checked(runner, item, *, labelled: bool) -> str:  # type: ignore[no-untyped-def]
    """Dispatch *item*; its `hc run` carries the driver's space only when *labelled*, and no
    window call follows `hc run` (the dispatch returns as early as before)."""
    before = len(_log())
    address = runner.dispatch(item)
    calls = _log()[before:]
    ran = next(i for i, a in enumerate(calls) if a[0] == "run")
    labels = [calls[ran][i + 1] for i, a in enumerate(calls[ran]) if a == "--label"]
    assert ("herdr.space=sp1" in labels) == labelled, labels
    assert not [a for a in calls[ran:] if a[0] == "app"], calls[ran:]
    return address


def visible_start(out: str) -> None:
    """The driver's own pane (t0), the hidden helper fr runs in (t1, its child), two batches
    dispatched and shown (R1, R3-R5, R6a, R14), a conflict session started, and the addresses
    written to *out* for the shell."""
    from fr_dispatch.registry import load_runner

    _checkout()
    assert os.environ["HC_TERMINAL_ID"] == "t1"
    window = {"open": True, "spaces": [
        {"id": "sp1", "name": "main", "tabs": [{"id": "tb0", "name": "", "terminals": ["t0"]}]}
    ]}  # fmt: skip
    driver = {"address": "t0", "name": "driver", "labels": {"herdr.space": "sp1"},
              "phase": "shell", "argv": [], "cwd": _checkout_path(), "keep": True}  # fmt: skip
    helper = {**driver, "address": "t1", "name": "drive", "labels": {}, "parent": "t0"}
    _save({"terminals": [driver, helper], "next": 0, "window": window})
    runner = load_runner("herdr-core")
    b1 = _visible_item("batch-b1", tab="b1 #1074")
    b2 = _visible_item("batch-b2", tab="b2 #1075")
    first = _dispatch_checked(runner, b1, labelled=True)
    second = _dispatch_checked(runner, b2, labelled=True)
    before = len(_log())
    views = runner.show_sessions([b1, b2])
    assert views[b1.id].visible and views[b2.id].visible, views
    assert (views[b1.id].tab, views[b2.id].tab) == ("b1 #1074", "b2 #1075"), views
    assert not [a for a in _log()[before:] if a[0] in ("send", "keys", "kill", "rm", "run")]
    for address in (first, second):
        term = _term(address)
        assert term["keep"] is False, term  # Herdr turned it on, fr turned it off (R6a)
        assert term["phase"] == "working", term  # the brief's turn runs on, untouched (R5)
    assert _tab_of(first)["name"] == "b1 #1074" and _tab_of(second)["name"] == "b2 #1075"
    helper_tab = _tab_of("t1")
    assert helper_tab is None, "fr shows no terminal but a batch item's (R14)"
    # A person names b1's tab; a conflict session starts beside it.
    data = _state()
    for tab in data["window"]["spaces"][0]["tabs"]:
        if first in tab["terminals"]:
            tab["name"] = "mine"
    _save(data)
    conflict = _dispatch_checked(
        runner, _visible_item("conflict-b1-1", kind="conflict"), labelled=True
    )
    Path(out).write_text(json.dumps({"b1": first, "b2": second, "conflict": conflict}))


def visible_after_pass(out: str, step: str) -> None:
    """What a real driver pass left (R4, R8, R13), by *step*."""
    seen = json.loads(Path(out).read_text())
    runs = [a for a in _log() if a[0] == "run"]
    if step == "first":
        assert _tab_of(seen["b1"])["name"] == "mine", "a person's tab name stays (R4)"
        assert _tab_of(seen["conflict"])["name"] == "b1 #1074 conflict 1"
        assert _term(seen["conflict"])["keep"] is False
        assert len(runs) == 3, runs  # no new terminal
    elif step == "parked":
        tab = _tab_of(seen["b1"])
        assert tab is not None and tab["name"] == "b1 #1074", tab  # back, in a tab fr named
        assert _term(seen["b1"])["labels"]["herdr.space"] == "sp1"
        assert len(runs) == 3, runs
    elif step == "crashed":
        assert _term(seen["b1"])["phase"] == "finished", "an unkept worker ends (R6a)"
        assert _tab_of(seen["b1"]) is None
    elif step == "reopened":
        tab = _tab_of(seen["late"])
        assert tab is not None and tab["name"] == "b1 #1074 conflict 2", tab


def visible_park(address: str) -> None:
    """The operator parks a worker (`herdr-app do terminal.park`)."""
    app(["do", "terminal.park", "--terminal", address])


def visible_window(state: str) -> None:
    data = _state()
    data["window"]["open"] = state == "open"
    _save(data)


def visible_closed(out: str) -> None:
    """With no window a dispatch writes no `herdr.space` and succeeds; showing says why and
    how to reach the worker (R2, R6, R7, R12). The board note of a blocked worker in no tab
    says it is hidden (R11)."""
    from fr_dispatch.registry import load_runner

    runner = load_runner("herdr-core")
    visible_window("closed")
    late = _visible_item("conflict-b1-2", kind="conflict")
    address = _dispatch_checked(runner, late, labelled=False)
    view = runner.show_sessions([late])[late.id]
    assert not view.visible and "no Herdr window" in view.reason, view
    assert f"`hc attach {address}`" in view.reason, view
    assert "herdr.space" not in _term(address)["labels"]
    seen = json.loads(Path(out).read_text())
    Path(out).write_text(json.dumps({**seen, "late": address}))
    visible_window("open")
    b2 = _visible_item("batch-b2")
    visible_park(seen["b2"])
    data = _state()
    next(t for t in data["terminals"] if t["address"] == seen["b2"])["phase"] = "blocked"
    _save(data)
    before = len(_log())
    note = runner.session_notes([b2])[b2.id]
    assert note.startswith("permission; hidden, in no Herdr tab"), note
    assert f"`hc attach {seen['b2']}`" in note, note
    assert not [a for a in _log()[before:] if a[0] in ("label", "keep", "send", "keys")]
    visible_window("closed")


if __name__ == "__main__":
    if sys.argv[1] == "app":
        print(app(sys.argv[2:]))
    elif sys.argv[1] == "crash":
        crash(sys.argv[2])
    elif sys.argv[1] == "visible-start":
        visible_start(sys.argv[2])
    elif sys.argv[1] == "visible-after-pass":
        visible_after_pass(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "visible-park":
        visible_park(sys.argv[2])
    elif sys.argv[1] == "visible-window":
        visible_window(sys.argv[2])
    elif sys.argv[1] == "visible-closed":
        visible_closed(sys.argv[2])
    elif sys.argv[1] == "recover-run":
        recover()
    elif sys.argv[1] == "restart-run":
        restart()
    elif sys.argv[1] == "dispatch-run":
        dispatch()
    elif sys.argv[1] == "sessions-run":
        sessions()
    else:
        print(hc(sys.argv[1:]))
