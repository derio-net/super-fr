"""Restart under hc (spec 2026-12-herdr-core-runner R7, R8; Test Plan 4).

hc is faked at `fr_herdr._hc._run_hc`. The fake keeps each terminal as a small state
machine whose answers are the captures under `tests/fixtures/hc/`, and it runs every line
typed with `hc keys` through a REAL bash or zsh, with stub `claude`, `omp` and `opencode`
programs that record their argv: so the typable form round-trips through a shell, and `hc
keys` refuses what the real one refuses.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.protocols import RestartSummary
from fr_herdr import _hc, hc_restart, hc_session, managed
from fr_herdr.hc_runner import HerdrCoreRunner

from tests.unit.hc_shells import DEFAULT_SHELL, SHELLS, shell_argv

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "hc"
CORE = "540fb6ee4af4e72d3f3e19c2c3977705"
SESSION = "93b3cfff-ea14-410a-b541-59c12d8edc8d"
OMP_SESSION = "7eff6e19-1404-4165-8cce-b73bec2e307e"
TYPABLE = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',-./;=[\\]`")


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


STUB = """#!/bin/sh
printf '%s\\0' "$(basename "$0")" "$@" > "$STUB_OUT"
pwd > "$STUB_OUT.cwd"
"""


class Term:
    def __init__(self, address: str, harness: str, d: managed.Descriptor) -> None:
        self.address = address
        self.harness = harness
        self.d = d
        self.line = ""
        self.draft = False
        self.records: dict[str, Any] = {}
        self.state = "idle"
        self.ignores_ctrl_c = False
        self.shell = DEFAULT_SHELL
        self.shell_cwd = d.checkout
        self.pid = 4242
        self.fg: dict[str, Any] | None = None
        self.launches: list[dict[str, Any]] = []
        # hc's turn count is the terminal's, not the harness's: it carries over a relaunch
        # (measured, hc 0.1.23: turn 1, relaunch, working at turn 1, idle at turn 2).
        self.turn = 1
        # hc's status_ms: when the reported status last changed (it moves with each launch)
        self.status_ms = 1797416006744


class World:
    """The hc side: terminals, the keys pressed, and the programs the shell started."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        # Below the home directory the `world` fixture sets, as an operator's checkout is: omp
        # files its sessions for it under `-work-checkout` (plan journal hc-d8).
        self.checkout = tmp / "home" / "work" / "checkout"
        self.terminals: dict[str, Term] = {}
        self.calls: list[list[str]] = []
        self.key_calls: list[list[str]] = []
        self.stubs = tmp / "stubs"
        self.stubs.mkdir()
        for name in ("claude", "omp", "opencode"):
            path = self.stubs / name
            path.write_text(STUB)
            path.chmod(path.stat().st_mode | stat.S_IEXEC)
        self.screen = (FIXTURES / "opencode-ready.txt").read_text()
        self.draft_screen = (FIXTURES / "opencode-draft.txt").read_text()
        self.on_get: dict[int, Any] = {}
        self._gets = 0
        self.blocked_after_launch = False
        # OpenCode as measured on v2.4.4: `--prompt` submits the brief at launch (working, then
        # idle one turn later, the box empty). False: an OpenCode that only fills its box.
        self.opencode_submits = False

    # -- terminals ---------------------------------------------------------------------
    def add(self, harness: str, *, session: str | None = None, **over: Any) -> Term:
        address = f"t{len(self.terminals) + 50}"
        checkout = str(self.checkout)
        Path(checkout).mkdir(parents=True, exist_ok=True)
        session = session or (
            "ses_abc" if harness == "opencode" else SESSION if harness == "claude" else OMP_SESSION
        )
        d = managed.Descriptor.model_validate(
            {
                "server": managed.server_identity("hc"),
                "host": "hc",
                "pane": address,
                "name": f"fr-{address}",
                "item": f"o/r/run/{address}",
                "role": "batch",
                "branch": "feat/x",
                "checkout": checkout,
                "model": "haiku" if harness == "claude" else "p/m",
                "brief": "the brief",
                "harness": harness,
                "session": session,
                "checkpoint": "active",
                **over,
            }
        )
        managed.save(d)
        term = Term(address, harness, d)
        term.fg = self._harness_fg(term, d, self._start_argv(d))
        self.terminals[address] = term
        return term

    @staticmethod
    def _start_argv(d: managed.Descriptor) -> list[str]:
        if d.harness == "claude":
            return ["claude", "--model", d.model, "--session-id", str(d.session)]
        if d.harness == "omp":
            return ["omp", "--session-id", str(d.session), "--model", d.model]
        return ["opencode", "--session", str(d.session), "--auto"]

    def _harness_fg(self, term: Term, d: managed.Descriptor, argv: list[str]) -> dict[str, Any]:
        return {"argv": argv, "cwd": d.checkout, "name": argv[0], "pid": term.pid + 1}

    def info(self, term: Term) -> dict[str, Any]:
        base = _fixture("shell.json")
        app = {"claude": "claude-code", "omp": "omp", "opencode": "opencode"}[term.harness]
        shell_fg = {
            "argv": [f"/bin/{term.shell}", "-l"],
            "cwd": term.shell_cwd,
            "name": term.shell,
            "pid": term.pid,
        }
        info = {
            **base,
            "address": term.address,
            "name": term.d.name,
            "argv": [f"/bin/{term.shell}", "-l"],
            "pid": term.pid,
            "labels": {"fr_item": term.d.item},
            "foreground": term.fg or shell_fg,
            "turn": term.turn,
        }
        if term.fg:
            info["status"] = {"app": app, "state": term.state}
            info["status_ms"] = term.status_ms
            info["reported"] = True
        if term.records:
            info["records"] = term.records
        return info

    # -- the hc seam ---------------------------------------------------------------------
    def __call__(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        self.calls.append(list(args))
        verb = args[0]
        if verb == "server":
            return {"core": {"id": CORE, "name": "machine"}}
        if verb == "ls":
            return {
                "terminals": [
                    {"address": t.address, "name": t.d.name, "state": "live"}
                    for t in self.terminals.values()
                ]
            }
        if verb == "get":
            self._gets += 1
            if self._gets in self.on_get:
                self.on_get[self._gets]()
            return self.info(self._term(args[1]))
        if verb == "read":
            term = self._term(args[1])
            if term.harness == "opencode" and term.fg:
                text = self.draft_screen if term.draft else self.screen
            else:
                text = "zsh prompt %"
            return {"complete": True, "how": "screen", "text": text}
        if verb == "keys":
            return self._keys(self._term(args[1]), args[2:])
        raise AssertionError(f"unexpected hc call {args}")

    def _term(self, ref: str) -> Term:
        for term in self.terminals.values():
            if ref in (term.address, term.d.name):
                return term
        raise _hc.HcError(f"no terminal {ref}", "not_found")

    # -- keys ----------------------------------------------------------------------------
    def _keys(self, term: Term, keys: list[str]) -> dict[str, Any]:
        self.key_calls.append([term.address, *keys])
        if keys and keys[0] == "--":
            for key in keys[1:]:
                if key != "space" and key not in TYPABLE:
                    raise _hc.HcError(f'unknown key "{key}"', "invalid_params")
                term.line += " " if key == "space" else key
            return {}
        for key in keys:
            if key == "enter":
                self._enter(term)
            elif key == "ctrl+c":
                continue
        presses = keys.count("ctrl+c")
        if presses and term.fg and not term.ignores_ctrl_c:
            self._ctrl_c(term, presses)
        return {}

    def _ctrl_c(self, term: Term, presses: int) -> None:
        if term.harness == "opencode":
            for _ in range(presses):
                if term.fg is None:
                    return
                if term.draft:
                    term.draft = False
                else:
                    term.fg = None
        elif presses >= 2:
            term.fg = None
        else:
            term.draft = False

    def _enter(self, term: Term) -> None:
        if term.fg is not None:
            term.launches.append({"enter_into_harness": True})
            term.draft = False
            term.state = "working"
            return
        line, term.line = term.line, ""
        out = self.tmp / f"out-{len(term.launches)}"
        env = {**os.environ, "PATH": f"{self.stubs}:{os.environ['PATH']}", "STUB_OUT": str(out)}
        subprocess.run(
            shell_argv(term.shell, line),
            cwd=term.shell_cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if not out.exists():
            term.launches.append({"typed": line, "ran": False})
            return
        argv = out.read_bytes().decode().split("\0")[:-1]
        cwd = Path(str(out) + ".cwd").read_text().strip()
        term.launches.append({"typed": line, "ran": True, "argv": argv, "cwd": cwd})
        submits = self.opencode_submits and "--prompt" in argv
        term.draft = "--prompt" in argv and not submits  # a fill-only OpenCode's box
        term.fg = {"argv": argv, "cwd": cwd, "name": argv[0], "pid": term.pid + 10}
        term.state = "blocked" if self.blocked_after_launch else "idle"
        term.status_ms += 1000
        if submits and not self.blocked_after_launch:
            term.turn += 1  # the turn ran before fr's first read, as in gh#2072's walk
        if self.blocked_after_launch:
            term.fg = {**term.fg}


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_herdr_cache: Path) -> World:
    w = World(tmp_path)
    monkeypatch.setattr(_hc, "_run_hc", w)
    ticks = iter(range(10**6))
    for module in (hc_session, hc_restart):
        monkeypatch.setattr(module, "_sleep", lambda _s: None)
        monkeypatch.setattr(module, "_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: 3600.0)
    monkeypatch.setenv("HC_TERMINAL_ID", "t-own")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return w


def _transcript(term: Term, tmp: Path) -> None:
    path = tmp / "claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", term.d.checkout)
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{term.d.session}.jsonl").write_text("{}\n")


def omp_session(folder: Path, session: str, cwd: str) -> Path:
    """An omp session file as omp 19.7.0 writes it (measured in ~/.omp/agent/sessions, #2073):
    `<folder>/<time>_<id>.jsonl`, a title line, then the session header naming the id and the
    directory omp was started in, as it was given (`/tmp/...`, not `/private/tmp/...`)."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"2026-12-16T10-00-00-000Z_{session}.jsonl"
    title = {"type": "title", "v": 1, "title": "t", "updatedAt": "x", "pad": " " * 64}
    header = {"type": "session", "version": 3, "id": session, "timestamp": "x", "cwd": cwd}
    path.write_text(json.dumps(title) + "\n" + json.dumps(header) + "\n")
    return path


def _omp_file(term: Term, tmp: Path) -> None:
    """omp's session file, at the literal place hc-d8 measured for a checkout below home."""
    assert term.d.checkout == str(tmp / "home" / "work" / "checkout")
    folder = tmp / "home" / ".omp" / "agent" / "sessions" / "-work-checkout"
    omp_session(folder, str(term.d.session), term.d.checkout)


def _ready(world: World, harness: str) -> Term:
    term = world.add(harness)
    if harness == "claude":
        _transcript(term, world.tmp)
    if harness == "omp":
        _omp_file(term, world.tmp)
    return term


def _lines(report: Any) -> list[tuple[str, str, str]]:
    return [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines]


def _typed_keys(world: World) -> list[str]:
    return [k for call in world.key_calls if call[1:2] == ["--"] for k in call[2:]]


def _sends(world: World) -> list[list[str]]:
    return [c for c in world.calls if c[0] == "send"]


# --- no acknowledgement: the driver's restart (R7) ----------------------------------------


def test_restart_idle_restarts_nothing_and_counts_each_eligible_session(world: World) -> None:
    a, b, c = _ready(world, "claude"), _ready(world, "omp"), _ready(world, "opencode")
    busy = _ready(world, "claude")
    busy.state = "working"
    summary = HerdrCoreRunner().restart_idle(exclude=())
    assert isinstance(summary, RestartSummary)
    assert (summary.ok, summary.drafts_unknown) == (0, 3)
    assert summary.skipped == 4
    assert world.key_calls == []  # nothing was pressed or typed
    report = hc_restart.restart_idle(yes=True)
    lines = {ln.pane_id: ln.detail for ln in report.lines}
    for term in (a, b, c):
        assert lines[term.address].startswith(hc_restart.DRAFTS_UNKNOWN)
    assert lines[busy.address] == "status working"


def test_an_excluded_session_is_not_counted(world: World) -> None:
    a, b = _ready(world, "claude"), _ready(world, "claude")
    summary = HerdrCoreRunner().restart_idle(exclude=(a.address,))
    assert summary.drafts_unknown == 1
    assert world.key_calls == []
    report = hc_restart.restart_idle(yes=True, exclude=(a.address,))
    lines = {ln.pane_id: ln.detail for ln in report.lines}
    assert lines[a.address] == "self or excluded"
    assert lines[b.address].startswith(hc_restart.DRAFTS_UNKNOWN)


def test_an_ineligible_session_gives_its_reason_and_is_not_counted(world: World) -> None:
    gone = _ready(world, "claude")
    managed.save(gone.d.model_copy(update={"session": None}))
    fresh = _ready(world, "omp")
    working = _ready(world, "claude")
    working.records = {"s1": {"app": "claude-code", "state": "working", "title": "x"}}
    report = hc_restart.restart_idle(yes=True, grace=0)
    reasons = {ln.pane_id: ln.detail for ln in report.lines}
    assert reasons[gone.address] == "no recorded session id"
    assert reasons[working.address] == "background-work"
    assert reasons[fresh.address].startswith(hc_restart.DRAFTS_UNKNOWN)


# --- the acknowledged restart (R8) ---------------------------------------------------------


def _restart(world: World, **kw: Any) -> Any:
    return hc_restart.restart_idle(yes=True, discard_drafts=True, **kw)


def test_claude_is_resumed_in_the_same_terminal_with_one_exit_call(world: World) -> None:
    term = _ready(world, "claude")
    report = _restart(world)
    assert _lines(report) == [(term.address, "ok", "")]
    assert [c for c in world.key_calls if c[1:] == ["ctrl+c", "ctrl+c"]] == [
        [term.address, "ctrl+c", "ctrl+c"]
    ]
    launch = term.launches[-1]
    assert launch["argv"] == ["claude", "--model", "haiku", "--resume", SESSION]
    assert _sends(world) == []  # never `hc send`
    assert managed.load(term.address, "hc").checkpoint == "active"  # type: ignore[union-attr]
    assert term.fg is not None and term.fg["pid"] != term.pid  # the harness is in front again


def test_the_captured_resumed_claude_is_what_a_restart_waits_for(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-tests-r5: after the relaunch, hc answers with the LIVE capture of a resumed
    Claude (`claude-resumed.json`, the same session id): the line fr typed started exactly that
    argv, and the restart reads that foreground as its session, ready."""
    resumed = _fixture("claude-resumed.json")
    term = _ready(world, "claude")
    assert term.d.session == resumed["foreground"]["argv"][-1] == SESSION
    real_enter = world._enter

    def enter(t: Term) -> None:
        real_enter(t)
        if t.fg is not None and t.launches and t.launches[-1].get("ran"):
            t.fg = {**resumed["foreground"], "cwd": t.d.checkout}
            t.state = resumed["status"]["state"]

    monkeypatch.setattr(world, "_enter", enter)
    assert _lines(_restart(world)) == [(term.address, "ok", "")]
    assert term.launches[-1]["argv"] == resumed["foreground"]["argv"]
    assert managed.load(term.address, "hc").checkpoint == "active"  # type: ignore[union-attr]


def test_omp_is_restored_with_no_brief(world: World) -> None:
    term = _ready(world, "omp")
    report = _restart(world)
    assert _lines(report) == [(term.address, "ok", "")]
    assert term.launches[-1]["argv"] == ["omp", "--restore", OMP_SESSION, "--model", "p/m"]
    assert [c[1:] for c in world.key_calls if "ctrl+c" in c] == [["ctrl+c", "ctrl+c"]]


def test_a_launched_brief_does_not_stop_an_omp_or_claude_restart(world: World) -> None:
    term = _ready(world, "omp")
    assert term.fg is not None
    term.fg["argv"] = [*term.fg["argv"], "--", "the brief"]
    assert _lines(_restart(world))[0][1] == "ok"
    claude = _ready(world, "claude")
    assert claude.fg is not None
    claude.fg["argv"] = [*claude.fg["argv"], "--", "the brief"]
    assert _lines(_restart(world, exclude=(term.address,)))[-1][1] == "ok"


BRIEF = 'Fresh recovery of o/r/run/t50: "quoted" $HOME `tick` a_b\nsecond line; (x) <y> & *\n'


def test_opencode_starts_fresh_on_a_new_session_with_the_brief_read_from_a_file(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "opencode")
    monkeypatch.setattr(managed, "reconstruct", lambda d: BRIEF)
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new_1")
    report = _restart(world)
    assert _lines(report) == [(term.address, "ok", "")]
    exits = [c for c in world.key_calls if "ctrl+c" in c]
    assert exits == [[term.address, "ctrl+c"]]  # one, and it exited
    launch = term.launches[0]
    assert launch["argv"] == [
        "opencode",
        "--session",
        "ses_new_1",
        "--auto",
        "--prompt",
        BRIEF.rstrip("\n"),
    ]
    d = managed.load(term.address, "hc")
    assert d is not None and d.session == "ses_new_1" and d.checkpoint == "active"
    assert not hc_restart.brief_file(term.address).exists()
    # the box was filled by --prompt, so fr pressed enter once, and not before the launch
    assert world.key_calls[-1] == [term.address, "enter"]


def test_opencode_gets_a_second_ctrl_c_only_while_still_the_foreground(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(managed, "reconstruct", lambda d: "brief")
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new")
    drafty = _ready(world, "opencode")
    drafty.draft = True  # the first ctrl+c clears the draft and OpenCode stays up
    assert _lines(_restart(world))[0][1] == "ok"
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[drafty.address, "ctrl+c"]] * 2
    world.key_calls.clear()
    clean = _ready(world, "opencode")
    assert _lines(_restart(world, exclude=(drafty.address,)))[-1][1] == "ok"
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[clean.address, "ctrl+c"]]


@pytest.mark.parametrize("shell", SHELLS)
def test_every_typed_key_is_one_hc_types_and_the_relaunch_survives_a_shell(
    world: World, monkeypatch: pytest.MonkeyPatch, shell: str
) -> None:
    """hc keys refuses `"` and `_` (hc-d9) and `$ ( ) <` too (hc-d10): the fake refuses the same,
    so this passes only with the printf form; the shell then runs it, quoting included."""
    monkeypatch.setattr(managed, "reconstruct", lambda d: BRIEF)
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_x_y")
    term = world.add("opencode", model='prov/mod "x" y_z#hi')
    term.shell = shell
    now = managed.load(term.address, "hc")
    assert now is not None
    term.fg = world._harness_fg(term, now, World._start_argv(now))
    term.state, term.draft = "idle", False
    assert _lines(_restart(world))[0][1] == "ok", shell
    assert set(_typed_keys(world)) - {"space"} <= TYPABLE
    ran = [ln for ln in term.launches if ln.get("ran")][-1]["argv"]
    assert ran[1:5] == ["--session", "ses_x_y", "--auto", "--prompt"]
    assert ran[5] == BRIEF.rstrip("\n")


def test_a_claude_model_with_quotes_and_underscores_is_one_argument(world: World) -> None:
    term = world.add("claude", model='odd "m" a_b $x')
    _transcript(term, world.tmp)
    assert _lines(_restart(world))[0][1] == "ok"
    ran = [ln for ln in term.launches if ln.get("ran")][-1]["argv"]
    assert ran == ["claude", "--model", 'odd "m" a_b $x', "--resume", SESSION]


def test_the_relaunch_goes_to_the_checkout_when_the_shell_is_elsewhere(
    world: World, tmp_path: Path
) -> None:
    term = _ready(world, "claude")
    term.shell_cwd = str(tmp_path)
    assert _lines(_restart(world))[0][1] == "ok"
    assert term.launches[-1]["cwd"] == str(Path(term.d.checkout).resolve())


def test_each_step_writes_its_checkpoint_in_order(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(world, "claude")
    seen: list[str] = []
    real = managed.save
    monkeypatch.setattr(managed, "save", lambda d: (seen.append(d.checkpoint), real(d))[1])
    assert _lines(_restart(world))[0][1] == "ok"
    assert seen == ["prepared", "source-exited", "launch-started", "target-ready", "active"]


def test_opencode_checkpoints_include_the_submission(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(world, "opencode")
    monkeypatch.setattr(managed, "reconstruct", lambda d: "b")
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new")
    seen: list[str] = []
    real = managed.save
    monkeypatch.setattr(managed, "save", lambda d: (seen.append(d.checkpoint), real(d))[1])
    assert _lines(_restart(world))[0][1] == "ok"
    assert [s for i, s in enumerate(seen) if i == 0 or s != seen[i - 1]] == [
        "prepared",
        "source-exited",
        "launch-started",
        "submission-started",  # the brief rides the relaunch line (--prompt)
        "uptake-confirmed",
        "active",
    ]


def test_an_opencode_that_submits_its_prompt_at_launch_restarts_with_no_enter(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2072: OpenCode v2.4.4 runs `--prompt` at launch, so the relaunch line is the
    submission; its box is never filled, no enter is pressed, and the checkpoints say the brief
    rode the line."""
    term = _ready(world, "opencode")
    world.opencode_submits = True
    monkeypatch.setattr(managed, "reconstruct", lambda d: "b")
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new")
    seen: list[str] = []
    real = managed.save
    monkeypatch.setattr(managed, "save", lambda d: (seen.append(d.checkpoint), real(d))[1])
    assert _lines(_restart(world)) == [(term.address, "ok", "")]
    assert not [ln for ln in term.launches if ln.get("enter_into_harness")]
    assert [s for i, s in enumerate(seen) if i == 0 or s != seen[i - 1]] == [
        "prepared",
        "source-exited",
        "launch-started",
        "submission-started",
        "uptake-confirmed",
        "active",
    ]


def test_a_reused_terminals_turn_count_is_no_sign_the_new_opencode_started(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """hc's turn count carries over a relaunch: a terminal whose last session ran turns reads
    turn > 0 before the new OpenCode did anything. A fill-only OpenCode still gets its enter."""
    term = _ready(world, "opencode")
    term.turn = 3
    monkeypatch.setattr(managed, "reconstruct", lambda d: "b")
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new")
    assert _lines(_restart(world)) == [(term.address, "ok", "")]
    assert [ln for ln in term.launches if ln.get("enter_into_harness")] == [
        {"enter_into_harness": True}
    ]


@pytest.mark.parametrize("harness", ["claude", "omp", "opencode"])
def test_a_dry_run_presses_nothing(world: World, harness: str) -> None:
    _ready(world, harness)
    report = hc_restart.restart_idle(yes=False, discard_drafts=True)
    assert _lines(report)[0][1:] == ("ok", "would restart")
    assert world.key_calls == []


# --- refusals: nothing is pressed ------------------------------------------------------------


def _refused(world: World, term: Term, reason: str) -> None:
    report = _restart(world)
    assert [(ln.verdict, ln.detail) for ln in report.lines if ln.pane_id == term.address] == [
        ("skip", reason)
    ]
    assert world.key_calls == []


def test_no_recorded_session_id_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    managed.save(term.d.model_copy(update={"session": None}))
    _refused(world, term, "no recorded session id")


def test_a_foreground_that_is_not_the_launched_harness_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    assert term.fg is not None
    term.fg["argv"] = ["claude", "--model", "haiku", "--session-id", "another-id"]
    _refused(world, term, "foreground is not the harness fr launched")


def test_a_fresh_process_is_refused(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    term = _ready(world, "claude")
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: 30.0)
    _refused(world, term, "fresh")


def test_an_unreadable_age_is_refused(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    term = _ready(world, "claude")
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: None)
    _refused(world, term, "age unreadable")


def test_a_working_record_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    term.records = {"s1": {"app": "claude-code", "state": "working", "title": "x"}}
    _refused(world, term, "background-work")


def test_a_working_session_is_refused(world: World) -> None:
    term = _ready(world, "omp")
    term.state = "working"
    _refused(world, term, "status working")


def test_a_pending_operation_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    managed.save(term.d.model_copy(update={"checkpoint": "launch-started"}))
    _refused(world, term, "pending managed operation; repair owed")


def test_a_missing_transcript_or_session_file_is_refused(world: World, tmp_path: Path) -> None:
    claude = world.add("claude")
    _refused(world, claude, "no-transcript")
    omp_term = world.add("omp")
    report = _restart(world, exclude=(claude.address,))
    assert [ln.detail for ln in report.lines if ln.pane_id == omp_term.address] == [
        "no-session-file"
    ]


def test_the_callers_own_terminal_is_never_restarted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")
    monkeypatch.setenv("HC_TERMINAL_ID", term.address)
    _refused(world, term, "self or excluded")


def test_a_session_that_turns_busy_before_the_lock_is_not_touched(world: World) -> None:
    term = _ready(world, "claude")

    def busy() -> None:
        term.state = "working"

    world.on_get = {2: busy}  # the listing's own read is the 1st, the one under the lock the 2nd
    report = _restart(world)
    assert [(ln.verdict, ln.detail) for ln in report.lines] == [("skip", "status working")]
    assert world.key_calls == []


def test_the_foreground_is_read_again_before_the_exit_keys(world: World) -> None:
    """A foreground that changes after the lock was taken is refused and nothing is pressed;
    the descriptor is active again, so nothing is left to repair (review l-errors-r3)."""
    term = _ready(world, "claude")

    def swapped() -> None:
        assert term.fg is not None
        term.fg = {**term.fg, "argv": ["claude", "--resume", "other"]}

    world.on_get = {3: swapped}
    report = _restart(world)
    assert report.lines[0].verdict == "fail"
    assert "foreground-mismatch" in report.lines[0].detail
    assert "nothing was pressed" in report.lines[0].detail
    assert [c for c in world.key_calls if "ctrl+c" in c] == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active"


@pytest.mark.parametrize("shell", ["fish", "sh"])
def test_a_shell_other_than_bash_or_zsh_is_refused_and_left_active(
    world: World, shell: str
) -> None:
    term = _ready(world, "claude")
    term.shell = shell
    report = _restart(world)
    assert report.lines[0].verdict == "fail"
    assert "not bash or zsh" in report.lines[0].detail
    assert world.key_calls == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active"
    term.state = "idle"  # a later restart is not blocked by a checkpoint nothing pressed
    assert "pending" not in _lines(_restart(world))[0][2]


def test_a_harness_that_does_not_exit_leaves_a_repair_checkpoint_and_types_nothing(
    world: World,
) -> None:
    term = _ready(world, "claude")
    term.ignores_ctrl_c = True
    report = _restart(world)
    line = report.lines[0]
    assert line.verdict == "fail" and "exit-timeout" in line.detail
    assert line.resume is not None and "--resume" in line.resume
    assert _typed_keys(world) == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "prepared"


def test_a_relaunch_that_stops_at_a_dialog_is_a_failure_with_the_hand_command(
    world: World,
) -> None:
    term = _ready(world, "claude")
    world.blocked_after_launch = True
    report = _restart(world)
    line = report.lines[0]
    assert line.verdict == "fail" and "launch-started" in line.detail
    assert line.resume and line.resume.endswith(
        f" && command claude --model haiku --resume {SESSION}"
    )
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "launch-started"
    # a later restart skips it until repaired
    world.blocked_after_launch = False
    assert _lines(_restart(world))[0][2] == "pending managed operation; repair owed"


def test_one_failure_does_not_stop_the_next_terminal(world: World) -> None:
    first, second = _ready(world, "claude"), _ready(world, "omp")
    first.ignores_ctrl_c = True
    report = _restart(world)
    assert [(ln.pane_id, ln.verdict) for ln in report.lines] == [
        (first.address, "fail"),
        (second.address, "ok"),
    ]


# --- review p2 fixes ------------------------------------------------------------------------


def _opencode_world(world: World, monkeypatch: pytest.MonkeyPatch) -> Term:
    monkeypatch.setattr(managed, "reconstruct", lambda d: "brief")
    monkeypatch.setattr(hc_restart.opencode, "create_session", lambda m, c: "ses_new")
    return _ready(world, "opencode")


def _run_line(line: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        shell_argv("zsh", line), cwd=cwd, capture_output=True, text=True, check=False
    )


def test_an_opencode_line_launches_nothing_when_cd_or_the_brief_read_fails(
    world: World, tmp_path: Path
) -> None:
    d = _ready(world, "opencode").d
    marker = tmp_path / "ran"
    stub = world.stubs / "opencode"
    stub.write_text(f'#!/bin/sh\ntouch "{marker}"\n')
    env_path = f"{world.stubs}:{os.environ['PATH']}"
    os.environ["PATH"], old = env_path, os.environ["PATH"]
    try:
        brief = tmp_path / "b"
        brief.write_text("x")
        gone = d.model_copy(update={"checkout": str(tmp_path / "nowhere")})
        _run_line(hc_restart.opencode_line(gone, "s", brief, True), tmp_path)
        assert not marker.exists()  # cd failed
        _run_line(hc_restart.opencode_line(d, "s", tmp_path / "missing", False), tmp_path)
        assert not marker.exists()  # brief unreadable
        _run_line(hc_restart.opencode_line(d, "s", brief, False), tmp_path)
        assert marker.exists()
    finally:
        os.environ["PATH"] = old


def test_the_opencode_relaunch_goes_to_the_checkout_when_the_shell_is_elsewhere(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    term = _opencode_world(world, monkeypatch)
    term.shell_cwd = str(tmp_path)
    assert _lines(_restart(world))[0][1] == "ok"
    assert term.launches[0]["cwd"] == str(Path(term.d.checkout).resolve())


def test_opencode_second_ctrl_c_branches(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    term = _opencode_world(world, monkeypatch)
    d = managed.load(term.address, "hc")
    assert d is not None
    # the foreground became something else: no second key, a repair error
    real = hc_session.get

    def other(address: str) -> dict[str, Any]:
        info = real(address)
        if world.key_calls:
            info["foreground"] = {"argv": ["vim"], "cwd": "/", "name": "vim", "pid": 77}
        return info

    monkeypatch.setattr(hc_session, "get", other)
    term.ignores_ctrl_c = True
    with pytest.raises(hc_session.SessionError, match="foreground-mismatch"):
        hc_restart.exit_to_shell(term.address, d)
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[term.address, "ctrl+c"]]


def test_opencode_second_ctrl_c_reads_once_and_presses_when_it_is_still_in_front(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _opencode_world(world, monkeypatch)
    term.draft = True
    d = managed.load(term.address, "hc")
    assert d is not None
    hc_restart.exit_to_shell(term.address, d)
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[term.address, "ctrl+c"]] * 2


def test_a_failed_relaunch_leaves_no_brief_file(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _opencode_world(world, monkeypatch)

    def boom(address: str, line: str) -> None:
        assert hc_restart.brief_file(address).exists()
        raise hc_session.SessionError("typing failed")

    monkeypatch.setattr(hc_session, "type_line", boom)
    assert _lines(_restart(world))[0][1] == "fail"
    assert not hc_restart.brief_file(term.address).exists()


def test_the_brief_file_is_private_even_when_one_was_left_behind(world: World) -> None:
    path = hc_restart.brief_file("t99")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("old")
    path.chmod(0o644)
    hc_restart._write_brief("t99", "new")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text() == "new"


def test_a_session_that_cannot_be_created_presses_no_key(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _opencode_world(world, monkeypatch)

    def refuse(m: str, c: str) -> str:
        raise RuntimeError("no server")

    monkeypatch.setattr(hc_restart.opencode, "create_session", refuse)
    line = _lines(_restart(world))[0]
    assert line[1] == "fail" and "no server" in line[2]
    assert world.key_calls == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.session == "ses_abc"


def test_nothing_is_typed_when_the_shell_is_no_longer_in_front(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")
    real_get = hc_session.get
    armed = {"on": False}
    real_exit = hc_restart.exit_to_shell

    def exit_then_arm(address: str, d: managed.Descriptor) -> dict[str, Any]:
        out = real_exit(address, d)
        armed["on"] = True
        return out

    def get(address: str) -> dict[str, Any]:
        info = real_get(address)
        if armed["on"]:
            info["foreground"] = {"argv": ["vim"], "cwd": "/", "name": "vim", "pid": 77}
        return info

    monkeypatch.setattr(hc_restart, "exit_to_shell", exit_then_arm)
    monkeypatch.setattr(hc_session, "get", get)
    line = _lines(_restart(world))[0]
    assert line[1] == "fail" and "shell" in line[2]
    assert _typed_keys(world) == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint != "active"


# --- a failure after a key has a repair path (review l-errors-r3) -----------------------------


def test_a_failure_after_a_key_names_the_repair_and_repair_makes_it_active(world: World) -> None:
    term = _ready(world, "claude")
    world.blocked_after_launch = True
    line = _restart(world).lines[0]
    assert line.verdict == "fail"
    assert f"`fr-herdr repair {term.address} --yes`" in line.detail
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "launch-started"
    # still at the dialog: repair refuses and changes nothing
    with pytest.raises(managed.ManagedError, match="blocked"):
        hc_restart.repair(term.address, yes=True)
    term.state = "idle"  # the operator answered the dialog
    assert "would make launch-started active" in hc_restart.repair(term.address, yes=False)
    assert managed.load(term.address, "hc").checkpoint == "launch-started"  # type: ignore[union-attr]
    assert hc_restart.repair(term.address, yes=True).endswith("launch-started -> active")
    assert managed.load(term.address, "hc").checkpoint == "active"  # type: ignore[union-attr]
    assert "pending" not in _lines(_restart(world))[0][2]


def test_repair_refuses_while_the_shell_or_another_session_is_in_front(world: World) -> None:
    term = _ready(world, "claude")
    term.ignores_ctrl_c = False
    managed.save(term.d.model_copy(update={"checkpoint": "source-exited"}))
    term.fg = None  # the shell is in front: the harness never came back
    with pytest.raises(managed.ManagedError, match="not in front") as caught:
        hc_restart.repair(term.address, yes=True)
    assert "claude --model haiku --resume" in str(caught.value)
    term.fg = {"argv": ["claude", "--resume", "other"], "cwd": term.d.checkout, "pid": 9}
    with pytest.raises(managed.ManagedError, match="not in front"):
        hc_restart.repair(term.address, yes=True)
    assert managed.load(term.address, "hc").checkpoint == "source-exited"  # type: ignore[union-attr]


def test_repair_leaves_a_replacement_checkpoint_to_batch_replace(world: World) -> None:
    term = _ready(world, "claude")
    managed.save(term.d.model_copy(update={"checkpoint": "prepared", "attempt": "a1"}))
    with pytest.raises(managed.ManagedError, match="batch replace"):
        hc_restart.repair(term.address, yes=True)


def test_the_repair_command_runs_from_an_hc_terminal(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr_herdr import cli

    term = _ready(world, "claude")
    managed.save(term.d.model_copy(update={"checkpoint": "launch-started"}))
    monkeypatch.setattr("fr_herdr.hc_runner.shutil.which", lambda name: "/bin/hc")
    assert cli.main(["repair", term.address]) == 0
    assert "would make" in capsys.readouterr().out
    assert cli.main(["repair", term.address, "--yes"]) == 0
    assert managed.load(term.address, "hc").checkpoint == "active"  # type: ignore[union-attr]
    assert cli.main(["repair", "t-nothing", "--yes"]) == 2


# --- the driver names what needs the operator (review l-errors-r4) ----------------------------


def test_the_driver_reports_unreadable_and_pending_terminals_by_address(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.fresh_sessions import restart_lines

    fine, pending, unreadable = (
        _ready(world, "claude"),
        _ready(world, "omp"),
        _ready(world, "claude"),
    )
    managed.save(pending.d.model_copy(update={"checkpoint": "launch-started"}))
    real_get = hc_session.get

    def get(address: str) -> dict[str, Any]:
        if address == unreadable.address:
            raise _hc.HcError("hc get failed: boom", "internal")
        return real_get(address)

    monkeypatch.setattr(hc_session, "get", get)
    summary = HerdrCoreRunner().restart_idle()
    failed = dict(summary.failed)
    assert set(failed) == {pending.address, unreadable.address}
    assert failed[unreadable.address].startswith("unreadable: hc get failed: boom")
    assert f"fr-herdr repair {pending.address} --yes" in failed[pending.address]
    assert (summary.skipped, summary.drafts_unknown) == (1, 1)  # only `fine` is counted
    lines = restart_lines(summary.ok, summary.skipped, summary.failed, summary.unnamed)
    assert lines[0] == "restart: 0 ok, 1 skipped, 2 failed"
    assert f"restart failed {unreadable.address}: unreadable: hc get failed: boom" in lines
    assert any(ln.startswith(f"restart failed {pending.address}: pending") for ln in lines)
    assert fine.address not in failed


def test_a_listing_hc_refuses_is_one_failed_entry(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        raise _hc.HcError("hc ls failed: core down", "internal")

    monkeypatch.setattr(_hc, "_run_hc", refuse)
    summary = HerdrCoreRunner().restart_idle()
    assert summary.failed == (("hc ls", "unreadable: hc ls failed: core down"),)
    assert summary.skipped == 0


# --- a typed line hc stops part-way (review l-errors-r5) --------------------------------------


@pytest.mark.parametrize("shell_in_front", [True, False])
def test_a_chunk_refused_after_the_first_clears_the_partial_line_and_says_so(
    world: World, monkeypatch: pytest.MonkeyPatch, shell_in_front: bool
) -> None:
    term = _ready(world, "claude")
    term.fg = None if shell_in_front else term.fg
    real = world.__call__
    chunks = {"n": 0}

    def call(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[0] == "keys" and "--" in args:
            chunks["n"] += 1
            if chunks["n"] == 2:
                raise _hc.HcError("hc keys failed: core went away", "internal")
        return real(args, timeout=timeout)

    monkeypatch.setattr(_hc, "_run_hc", call)
    line = "x" * (hc_session.KEY_CHUNK * 2)
    with pytest.raises(_hc.HcError, match="a partial line may remain") as caught:
        hc_session.type_line(term.address, line)
    assert caught.value.kind == "internal"
    plain = [c for c in world.key_calls if c[1:2] != ["--"]]
    assert ["enter"] not in [c[1:] for c in plain]  # never run a partial line
    if shell_in_front:
        assert plain == [[term.address, "ctrl+u"]]
        assert "ctrl+u was pressed" in str(caught.value)
    else:
        assert plain == []
        assert "nothing was cleared" in str(caught.value)


def test_a_first_chunk_refused_is_raised_as_hc_said_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")

    def call(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        raise _hc.HcError('unknown key "_"', "invalid_params")

    monkeypatch.setattr(_hc, "_run_hc", call)
    with pytest.raises(_hc.HcError) as caught:
        hc_session.type_line(term.address, "ls")
    assert str(caught.value) == 'unknown key "_"'


# --- omp's session file (hc-d8; #2073) -------------------------------------------------------
#
# omp names a session's folder by a private rule fr does not copy. Measured on this host
# (omp 19.7.0, ~/.omp/agent/sessions, each folder against the cwd its session header records):
#
#   <home>/Docs/projects/super-fr           -> -Docs-projects-super-fr
#   <home>/.cache/fr/walk/<fixture>         -> -.cache-fr-walk-<fixture>      (the dot kept)
#   /tmp/<...>/scratchpad/m                 -> --private-tmp-<...>-scratchpad-m--  (resolved)
#   $TMPDIR/omp-walks/fixture               -> -tmp-omp-walks-fixture          (temp-dir form)
#
# How it spells `_` or a space was not observable. So fr finds `*_<id>.jsonl` in any folder
# and takes the one whose header names the id and a cwd that resolves to the checkout.


@pytest.mark.parametrize(
    ("below_home", "folder"),
    [
        ("Docs/projects/super-fr", "-Docs-projects-super-fr"),
        (".cache/fr/walk/fr-walk-herdr-core", "-.cache-fr-walk-fr-walk-herdr-core"),
    ],
)
def test_omp_session_file_is_found_in_the_measured_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, below_home: str, folder: str
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    cwd = str(home / below_home)
    path = omp_session(home / ".omp/agent/sessions" / folder, OMP_SESSION, cwd)
    omp_session(home / ".omp/agent/sessions" / folder, "another", cwd)
    assert hc_session.omp_session_file(cwd, OMP_SESSION) == path
    assert hc_session.omp_session_file(cwd, "nope") is None


def test_omp_session_file_takes_a_header_cwd_through_a_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """omp records the cwd as given (`/tmp/...`) and files it under the resolved path
    (`--private-tmp-...--`): the two must name the same directory."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    real = tmp_path / "private" / "tmp" / "m"
    real.mkdir(parents=True)
    link = tmp_path / "tmp"
    link.symlink_to(tmp_path / "private" / "tmp")
    folder = home / ".omp/agent/sessions" / "--private-tmp-m--"
    path = omp_session(folder, OMP_SESSION, str(link / "m"))
    assert hc_session.omp_session_file(str(real), OMP_SESSION) == path
    assert hc_session.omp_session_file(str(link / "m"), OMP_SESSION) == path


def test_omp_session_file_is_none_for_a_file_that_names_another_session_or_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    sessions = home / ".omp/agent/sessions"
    here, there = home / "here", home / "there"
    omp_session(sessions / "-there", OMP_SESSION, str(there))  # the id, another directory
    wrong = omp_session(sessions / "-here", OMP_SESSION, str(here))
    wrong.write_text(wrong.read_text().replace(OMP_SESSION, "someone-else"))  # header disagrees
    (sessions / "-here" / f"x_{OMP_SESSION}.jsonl").write_text("not json\n")
    nul = {"type": "session", "id": OMP_SESSION, "cwd": str(here) + "\x00"}
    (sessions / "-here" / f"y_{OMP_SESSION}.jsonl").write_text(json.dumps(nul) + "\n")
    assert hc_session.omp_session_file(str(here), OMP_SESSION) is None
    assert hc_session.omp_session_file(str(there), OMP_SESSION) is not None


def test_an_omp_batch_below_a_dotted_directory_is_restarted(world: World, tmp_path: Path) -> None:
    """#2073: fr's own worktrees and the walk's fixture live below `~/.cache`; omp keeps the dot
    in its folder name, and restart-idle must find the session there."""
    world.checkout = tmp_path / "home" / ".cache" / "fr" / "worktrees" / "x"
    term = world.add("omp")
    folder = tmp_path / "home" / ".omp/agent/sessions" / "-.cache-fr-worktrees-x"
    omp_session(folder, OMP_SESSION, term.d.checkout)
    assert _lines(_restart(world)) == [(term.address, "ok", "")]
    assert term.launches[-1]["argv"] == ["omp", "--restore", OMP_SESSION, "--model", "p/m"]


def test_omp_session_file_is_looked_for_only_once_the_cheap_checks_pass(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8-r1: a busy or fresh omp terminal is judged without reading omp's session folders."""
    busy, fresh = _ready(world, "omp"), _ready(world, "omp")
    busy.state = "working"
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: 1.0)
    asked: list[str] = []
    real = hc_session.omp_session_file
    monkeypatch.setattr(
        hc_session, "omp_session_file", lambda cwd, s: (asked.append(s), real(cwd, s))[1]
    )
    lines = {ln.pane_id: ln.detail for ln in hc_restart.restart_idle(yes=True).lines}
    assert (lines[busy.address], lines[fresh.address]) == ("status working", "fresh")
    assert asked == []


def test_omp_session_file_reads_the_derived_folder_before_any_other(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8-r1: the folder omp's rule gives below home is read first; other folders are scanned
    only when it misses, and the header still decides."""
    term = _ready(world, "omp")  # its file sits in -work-checkout
    sessions = tmp_path / "home" / ".omp/agent/sessions"
    decoy = omp_session(sessions / "-a-elsewhere", OMP_SESSION, str(tmp_path / "elsewhere"))
    read: list[Path] = []
    real = hc_session._omp_header
    monkeypatch.setattr(hc_session, "_omp_header", lambda p: (read.append(p), real(p))[1])
    found = hc_session.omp_session_file(term.d.checkout, OMP_SESSION)
    assert found is not None and found.parent.name == "-work-checkout"
    assert decoy not in read
    found.unlink()  # a miss in the derived folder falls back to the scan, which the header judges
    assert hc_session.omp_session_file(term.d.checkout, OMP_SESSION) is None
    assert decoy in read


def test_a_relative_header_cwd_is_no_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """t8-r2: a relative cwd would resolve against fr's own working directory."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    checkout = home / "ck"
    checkout.mkdir(parents=True)
    omp_session(home / ".omp/agent/sessions" / "-x", OMP_SESSION, ".")
    monkeypatch.chdir(checkout)
    assert hc_session.omp_session_file(str(checkout), OMP_SESSION) is None


def test_a_torn_title_line_does_not_hide_the_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8-r3: omp rewrites its title line in place; one that does not parse is skipped."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    checkout = home / "ck"
    path = omp_session(home / ".omp/agent/sessions" / "-ck", OMP_SESSION, str(checkout))
    first, rest = path.read_text().split("\n", 1)
    path.write_text(first[:20] + "\n" + rest)
    assert hc_session.omp_session_file(str(checkout), OMP_SESSION) == path
