"""In-place replacement under hc (spec 2026-12-herdr-core-runner R7, R9; Test Plan 5).

hc is the same fake as `test_hc_restart.py`'s: each terminal a small state machine over the
captures under `tests/fixtures/hc/`, every typed line run through a REAL shell with stub
harness programs that record their argv. Here a launch also takes the harness's place in the
terminal, and a brief on the launch line starts its turn.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.protocols import ReplacementRequest, SessionReplacer
from fr_herdr import hc_replacement, hc_restart, hc_session, managed, recovery
from fr_herdr.hc_runner import HerdrCoreRunner
from fr_herdr.runner import agent_name

from tests.unit.test_hc_restart import OMP_SESSION, SESSION, Term, World, _omp_file, _transcript

BRIEF = 'Replace o/r/run/t50: "quoted" $HOME `tick` a_b\nsecond line; (x) <y> & *\n'


class ReplaceWorld(World):
    """A launch puts its own harness in front; a brief on the line starts the turn.

    omp is omp 19.7.0 (#2077): `--restore` with a prompt prints `--restore takes no prompt` and
    exits, leaving the shell in front; a restore comes up idle, or, with `omp_turn_reads`,
    working on its interrupted turn for that many reads of the terminal. `hc send` to a harness
    in front is a message (`send-started-omp.json`), refused under `--if` by another status.

    `omp_up_as` is the status a restore comes up in (`done` after a turn); a terminal in
    `busy_on_send` starts working just before a guarded send (hc refuses it, nothing typed);
    one in `exits` sees omp exit on that read of it while hc goes on reporting `done` (t8 R2)."""

    omp_turn_reads = 0
    omp_up_as = "idle"

    def __init__(self, tmp: Path) -> None:
        super().__init__(tmp)
        self.messages: list[tuple[str, str, str | None]] = []  # (address, text, --if)
        self.resuming: dict[str, int] = {}
        self.busy_on_send: set[str] = set()
        self.exits: dict[str, int] = {}
        self.stale_done: set[str] = set()

    def info(self, term: Term) -> dict[str, Any]:
        left = self.resuming.get(term.address, 0)
        if left:
            self.resuming[term.address] = left - 1
            if left == 1:
                term.state = "idle"  # the resumed turn ended
        reads = self.exits.get(term.address, 0)
        if reads:
            self.exits[term.address] = reads - 1
            if reads == 1:
                term.fg = None  # omp exited: its shell is in front again
                self.stale_done.add(term.address)
        out = super().info(term)
        if term.address in self.stale_done and term.fg is None:
            out["status"] = {"app": "omp", "state": "done"}  # hc still reports omp's turn
        return out

    def _message(self, term: Term, args: list[str]) -> dict[str, Any]:
        from fr_herdr import _hc

        guard = args[args.index("--if") + 1] if "--if" in args else None
        if guard is not None and term.address in self.busy_on_send:
            self.busy_on_send.discard(term.address)
            term.state = "working"
        if guard is not None and term.state != guard:
            raise _hc.HcError(f"terminal is {term.state}, not {guard}", "status_mismatch")
        self.messages.append((term.address, args[2], guard))
        term.state, term.turn = "working", term.turn + 1
        return {"started": True, "status": "idle", "turn": 0}

    def __call__(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[0] == "send" and self._term(args[1]).fg is not None:
            self.calls.append(list(args))
            return self._message(self._term(args[1]), args)
        return super().__call__(args, timeout=timeout)

    def _enter(self, term: Term) -> None:
        launched = len(term.launches)
        super()._enter(term)
        if len(term.launches) == launched or not term.launches[-1].get("ran"):
            return
        argv = term.launches[-1]["argv"]
        term.harness = Path(argv[0]).name
        if term.harness == "omp" and "--restore" in argv:
            if "--" in argv:
                term.launches[-1]["refused"] = "--restore takes no prompt"
                term.fg = None  # omp exited 1: the shell is back in front
                return
            term.state = self.omp_up_as
            if self.omp_turn_reads:
                term.state = "working"
                self.resuming[term.address] = self.omp_turn_reads
            return
        if term.harness != "opencode" and "--" in argv:
            term.state = "working"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_herdr_cache: Path) -> World:
    from fr_herdr import _hc

    w = ReplaceWorld(tmp_path)
    monkeypatch.setattr(_hc, "_run_hc", w)
    ticks = iter(range(10**6))
    for module in (hc_session, hc_restart):
        monkeypatch.setattr(module, "_sleep", lambda _s: None)
        monkeypatch.setattr(module, "_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: 3600.0)
    monkeypatch.setattr(hc_replacement, "stable_checkout", lambda p: p)
    monkeypatch.setattr(managed, "reconstruct", lambda d: BRIEF)
    monkeypatch.setattr(hc_replacement.opencode, "create_session", lambda m, c: "ses_new_1")
    monkeypatch.setenv("HC_TERMINAL_ID", "t-own")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return w


def _ready(world: World, harness: str) -> Term:
    term = world.add(harness)
    term.d = term.d.model_copy(update={"name": agent_name(term.d.item)})
    managed.save(term.d)
    if harness == "claude":
        _transcript(term, world.tmp)
    if harness == "omp":
        _omp_file(term, world.tmp)
    return term


def _request(term: Term, **kw: Any) -> ReplacementRequest:
    d = term.d
    base: dict[str, Any] = {
        "item": d.item,
        "pane": term.address,
        "name": d.name,
        "branch": d.branch,
        "checkout": d.checkout,
        "old_harness": d.harness,
        "old_model": d.model,
        "harness": d.harness,
        "model": "sonnet" if d.harness == "claude" else "p/new",
        "attempt": "a1",
        "discard_draft": True,
    }
    base.update(kw)
    return ReplacementRequest(**base)


def _run(op: Any) -> Any:
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        if result.ok:
            op.activate(success=True)
    return result


def _saves(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    real = managed.save
    monkeypatch.setattr(managed, "save", lambda d: (seen.append(d.checkpoint), real(d))[1])
    return seen


def test_the_runner_is_a_session_replacer_and_hands_out_the_hc_operation(world: World) -> None:
    term = _ready(world, "claude")
    runner = HerdrCoreRunner()
    assert isinstance(runner, SessionReplacer)
    op = runner.replacement_session(_request(term))
    assert isinstance(op, hc_replacement.Operation)


@pytest.mark.parametrize("harness", ["claude", "opencode", "omp"])
def test_without_the_acknowledgement_each_harness_is_refused_naming_the_flag(
    world: World, harness: str
) -> None:
    term = _ready(world, harness)
    op = hc_replacement.Operation(_request(term, discard_draft=False))
    calls = len(world.calls)
    with op.ownership(), pytest.raises(managed.ManagedError, match="--discard-drafts"):
        op.inspect()
    assert world.key_calls == [] and len(world.calls) == calls  # refused before any hc call


def test_claude_is_replaced_in_its_own_terminal_on_a_new_model(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")
    seen = _saves(monkeypatch)
    result = _run(hc_replacement.Operation(_request(term)))
    assert result.ok, result
    assert seen == [
        "prepared",
        "source-exited",
        "launch-started",
        "submission-started",
        "uptake-confirmed",
        "batch-committed",
        "active",
    ]
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[term.address, "ctrl+c", "ctrl+c"]]
    assert [c for c in world.calls if c[0] in ("send", "run")] == []  # typed, never sent
    argv = term.launches[-1]["argv"]
    assert argv[:3] == ["claude", "--model", "sonnet"] and argv[3] == "--session-id"
    assert argv[4] != SESSION  # a fresh session, as classic replacement starts one
    assert argv[-2:] == ["--", BRIEF.rstrip("\n")]  # the brief, read from a file
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.model, d.checkpoint) == ("claude", "sonnet", "active")
    assert d.session == argv[4] and d.pane == term.address
    assert not hc_restart.brief_file(term.address).exists()


def test_opencode_is_replaced_by_claude_in_the_same_terminal(world: World) -> None:
    term = _ready(world, "opencode")
    result = _run(hc_replacement.Operation(_request(term, harness="claude", model="sonnet")))
    assert result.ok, result
    assert [c[1:] for c in world.key_calls if "ctrl+c" in c] == [["ctrl+c"]]
    assert term.launches[-1]["argv"][:3] == ["claude", "--model", "sonnet"]
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.old_harness) == ("claude", "opencode")


def test_claude_is_replaced_by_opencode_with_the_brief_in_its_box(world: World) -> None:
    term = _ready(world, "claude")
    result = _run(hc_replacement.Operation(_request(term, harness="opencode", model="p/m2")))
    assert result.ok, result
    argv = [ln for ln in term.launches if "argv" in ln][-1]["argv"]
    assert argv == ["opencode", "--session", "ses_new_1", "--auto", "--prompt", BRIEF.rstrip("\n")]
    assert world.key_calls[-1] == [term.address, "enter"]


def test_claude_is_replaced_by_an_opencode_that_submits_its_prompt_at_launch(
    world: World,
) -> None:
    """gh#2072: OpenCode v2.4.4 runs `--prompt` at launch; the replacement takes the turn that
    started, presses no enter, and needs no filled box."""
    term = _ready(world, "claude")
    world.opencode_submits = True
    result = _run(hc_replacement.Operation(_request(term, harness="opencode", model="p/m2")))
    assert result.ok, result
    assert not [ln for ln in term.launches if ln.get("enter_into_harness")]
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.harness == "opencode"


def test_omp_is_restored_on_its_new_model_with_no_brief(world: World) -> None:
    term = _ready(world, "omp")
    result = _run(hc_replacement.Operation(_request(term)))
    assert result.ok, result
    assert term.launches[-1]["argv"] == ["omp", "--restore", OMP_SESSION, "--model", "p/new"]
    d = managed.load(term.address, "hc")
    assert d is not None and d.session == OMP_SESSION and d.model == "p/new"


@pytest.mark.parametrize(("old", "new"), [("omp", "claude"), ("claude", "omp")])
def test_omp_is_replaced_by_omp_only(world: World, old: str, new: str) -> None:
    term = _ready(world, old)
    model = "p/x" if new == "omp" else "sonnet"
    with pytest.raises(managed.ManagedError, match="omp is replaced on omp only"):
        hc_replacement.Operation(_request(term, harness=new, model=model))


def test_the_callers_own_terminal_is_refused(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    term = _ready(world, "claude")
    monkeypatch.setenv("HC_TERMINAL_ID", term.address)
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="caller-self"):
        op.inspect()


def test_a_working_source_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    term.state = "working"
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="status working"):
        op.inspect()
    assert world.key_calls == []


def test_a_prepared_operation_is_pending_and_refuses_a_new_one(world: World) -> None:
    term = _ready(world, "claude")
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
    pending = HerdrCoreRunner().replacement_pending(term.d.item, term.address)
    assert pending is not None
    assert (pending.attempt, pending.harness, pending.model) == ("a1", "claude", "sonnet")
    again = hc_replacement.Operation(_request(term, attempt="a2"))
    with again.ownership(), pytest.raises(managed.ManagedError, match="pending checkpoint"):
        again.inspect()


def test_repair_confirms_an_uptake_that_was_never_activated(world: World) -> None:
    term = _ready(world, "claude")
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
        assert op.execute().ok
    repair = HerdrCoreRunner().replacement_session(
        HerdrCoreRunner().replacement_pending(term.d.item, term.address)  # type: ignore[arg-type]
    )
    with repair.ownership():
        result = repair.reconcile()
        assert result.ok and result.phase == "uptake-confirmed"
        repair.activate(success=True)
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active"


def test_a_harness_that_will_not_exit_leaves_the_source_as_survivor(world: World) -> None:
    term = _ready(world, "claude")
    term.ignores_ctrl_c = True
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        assert not result.ok and result.survivor == "source" and result.phase == "prepared"
        assert "repair owed" in result.detail
        op.activate(success=False)
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.model, d.checkpoint) == ("claude", "haiku", "active")
    assert not [c for c in world.key_calls if c[1:2] == ["--"]]  # nothing typed


def test_a_shell_other_than_bash_or_zsh_types_nothing(world: World) -> None:
    term = _ready(world, "claude")
    term.shell = "fish"
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="bash or zsh"):
        op.inspect()
    assert world.key_calls == []


# --- recovery into a new terminal (R10; Test Plan 6) ---------------------------------------

CURSOR = {"run": "r1", "cursor": "implement", "steps": {}}


class RecoverWorld(ReplaceWorld):
    """Terminals can also be opened (`hc run`), sent a launch line (`hc send`), listed by label,
    killed and removed; a killed one answers `finished`, a removed one `not_found`."""

    def __init__(self, tmp: Path) -> None:
        super().__init__(tmp)
        self.finished: set[str] = set()
        self.removed: set[str] = set()
        self.labels: dict[str, dict[str, str]] = {}
        self.opened = 0
        self.new_shell: str | None = None  # a new terminal's own shell, else the default
        self.finished_info = False  # `hc get <address>` of a finished one answers its JSON

    def info(self, term: Term) -> dict[str, Any]:
        out = super().info(term)
        out["labels"] = self.labels.get(term.address, out["labels"])
        return out

    def __call__(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        from fr_herdr import _hc

        verb = args[0]
        gone = self.finished | self.removed
        if verb == "get" and self.finished_info and args[1] in self.finished - self.removed:
            # as hc answers for a finished terminal (the capture, finished.json)
            self.calls.append(list(args))
            term = self.terminals[args[1]]
            return {**self.info(term), "state": "finished", "status": None, "reason": "exited"}
        if verb == "get" and any(args[1] in (t.address, t.d.name) for t in self._gone(gone)):
            self.calls.append(list(args))
            live = [t for t in self.terminals.values() if t.address not in gone]
            if not any(args[1] in (t.address, t.d.name) for t in live):
                kind = "finished" if args[1] not in self.removed else "not_found"
                if any(args[1] == t.d.name for t in self._gone(self.finished)):
                    kind = "finished"
                raise _hc.HcError(f"terminal {args[1]} {kind}", kind)
            return self.info(next(t for t in live if args[1] in (t.address, t.d.name)))
        if verb == "ls" and "--label" in args:
            self.calls.append(list(args))
            key, _, value = args[args.index("--label") + 1].partition("=")
            return {
                "terminals": [
                    {"address": t.address, "name": t.d.name, "state": "live"}
                    for t in self.terminals.values()
                    if t.address not in gone
                    and self.labels.get(t.address, {"fr_item": t.d.item}).get(key) == value
                ]
            }
        if verb == "run":
            self.calls.append(list(args))
            return self._open(args)
        if verb == "send" and self._term(args[1]).fg is not None:
            self.calls.append(list(args))
            return self._message(self._term(args[1]), args)
        if verb == "send":
            self.calls.append(list(args))
            term = self._term(args[1])
            term.line = args[2]
            self._enter(term)
            return {"started": None}
        if verb in ("kill", "rm"):
            self.calls.append(list(args))
            if verb == "kill":
                self.finished.add(args[1])
            else:
                self.finished.discard(args[1])
                self.removed.add(args[1])
            return {}
        return super().__call__(args, timeout=timeout)

    def _gone(self, gone: set[str]) -> list[Term]:
        return [t for t in self.terminals.values() if t.address in gone]

    def _open(self, args: list[str]) -> dict[str, Any]:
        self.opened += 1
        address = f"t{90 + self.opened}"  # never an address `add` gives
        name = args[args.index("--name") + 1]
        cwd = args[args.index("--cwd") + 1]
        labels = dict(a.split("=", 1) for i, a in enumerate(args) if i and args[i - 1] == "--label")
        d = managed.Descriptor.model_validate(
            {
                "server": "hc:x",
                "host": "hc",
                "pane": address,
                "name": name,
                "item": labels["fr_item"],
                "role": "batch",
                "branch": "b",
                "checkout": cwd,
                "model": "m/m",
            }
        )
        term = Term(address, "claude", d)
        term.fg = None  # a login shell, nothing launched yet
        if self.new_shell is not None:
            term.shell = self.new_shell
        self.terminals[address] = term
        self.labels[address] = labels
        return {"address": address}


@pytest.fixture
def rworld(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_herdr_cache: Path
) -> RecoverWorld:
    import subprocess

    from fr_herdr import _hc

    w = RecoverWorld(tmp_path)
    w.checkout.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(w.checkout)], check=True)
    monkeypatch.setattr(_hc, "_run_hc", w)
    ticks = iter(range(10**6))
    for module in (hc_session, hc_restart):
        monkeypatch.setattr(module, "_sleep", lambda _s: None)
        monkeypatch.setattr(module, "_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(hc_replacement, "stable_checkout", lambda p: p)
    monkeypatch.setattr(managed, "reconstruct", lambda d: BRIEF)
    monkeypatch.setattr(managed, "recovery_cursor", lambda d: (Path(d.checkout), CURSOR))
    monkeypatch.setattr(hc_replacement.opencode, "create_session", lambda m, c: "ses_new_1")
    monkeypatch.setenv("HC_TERMINAL_ID", "t-own")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return w


def _gone(world: RecoverWorld, harness: str, how: str = "removed", files: bool = True) -> Term:
    """A batch terminal that is gone; with *files*, its recorded session left the harness's
    own file (Claude's transcript, omp's session file), as a session that ran a turn does."""
    term = world.add(harness)
    term.d = term.d.model_copy(update={"name": agent_name(term.d.item)})
    managed.save(term.d)
    if files and harness == "claude":
        _transcript(term, world.tmp)
    if files and harness == "omp":
        _omp_file(term, world.tmp)
    (world.removed if how == "removed" else world.finished).add(term.address)
    return term


def _recover(term: Term, harness: str, **kw: Any) -> ReplacementRequest:
    model = "sonnet" if harness == "claude" else "p/new"
    kw.setdefault("old_harness", harness)
    return _request(term, harness=harness, model=model, recover=True, discard_draft=False, **kw)


def _launched(world: RecoverWorld) -> tuple[Term, list[str]]:
    term = world.terminals[f"t{90 + world.opened}"]
    return term, [ln for ln in term.launches if "argv" in ln][-1]["argv"]


@pytest.mark.parametrize("harness", ["claude", "opencode", "omp"])
def test_each_harness_is_recovered_into_a_new_labelled_terminal(
    rworld: RecoverWorld, harness: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _gone(rworld, harness)
    order: list[str] = []
    real_save = recovery.save_intent
    monkeypatch.setattr(
        recovery,
        "save_intent",
        lambda i, h="herdr": (order.append(f"intent:{i.checkpoint}"), real_save(i, h))[1],
    )
    op = HerdrCoreRunner().replacement_session(_recover(source, harness))
    assert isinstance(op, hc_replacement.Recovery)
    result = _run(op)
    assert result.ok, result
    target, argv = _launched(rworld)
    assert result.pane == target.address != source.address and result.session
    run = next(c for c in rworld.calls if c[0] == "run")
    assert order[0] == "intent:allocation-pending"  # saved before the terminal is opened
    assert f"fr_item={source.d.item}" in run and "--outlive-parent" in run
    assert [c for c in rworld.calls if c[0] == "send"] and not [
        c for c in rworld.key_calls if c[1:2] == ["--"]
    ]  # one `hc send` into a fresh shell, nothing typed key by key
    if harness == "claude":
        assert argv[:5] == ["claude", "--model", "sonnet", "--resume", SESSION]
        assert argv[-2:] == ["--", BRIEF.rstrip("\n")]
    elif harness == "omp":
        # #2077: omp 19.7.0 takes no prompt with --restore; the HOLD is a message once it is up
        assert argv == ["omp", "--restore", OMP_SESSION, "--model", "p/new"]
        assert rworld.messages == [(target.address, BRIEF, "idle")]
    else:
        assert argv == [
            "opencode",
            "--session",
            "ses_new_1",
            "--auto",
            "--prompt",
            BRIEF.rstrip("\n"),
        ]
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.recovery_hold
    assert d.source_pane == source.address
    intent = recovery.load_intent(source.d.item, source.address, "hc")
    assert intent is not None and intent.checkpoint == "active"


@pytest.mark.parametrize("harness", ["claude", "omp"])
def test_a_terminal_hc_recovered_is_then_restarted_in_place(
    rworld: RecoverWorld, harness: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2074: a recovery leaves its target `recovery_hold`, so a restart's admission reads the
    recovery intent. That intent is keyed by the hc core, never by herdr's socket, which an hc
    terminal does not have."""
    monkeypatch.delenv("HERDR_SOCKET_PATH", raising=False)
    source = _gone(rworld, harness)
    result = _run(HerdrCoreRunner().replacement_session(_recover(source, harness)))
    assert result.ok, result
    target, _ = _launched(rworld)
    target.state = "idle"  # the HOLD brief's turn ended
    report = hc_restart.restart_idle(yes=True, discard_drafts=True, grace=0)
    assert [(ln.verdict, ln.detail) for ln in report.lines if ln.pane_id == target.address] == [
        ("ok", "")
    ]
    relaunch = target.launches[-1]["argv"]
    assert relaunch[0] == harness and result.session in relaunch
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.recovery_hold


def test_opencode_is_recovered_when_its_prompt_is_submitted_at_launch(
    rworld: RecoverWorld,
) -> None:
    """gh#2072: a recovered OpenCode v2.4.4 runs the HOLD brief at launch; the recovery confirms
    the turn and presses no enter."""
    source = _gone(rworld, "opencode")
    rworld.opencode_submits = True
    result = _run(HerdrCoreRunner().replacement_session(_recover(source, "opencode")))
    assert result.ok, result
    target, _argv = _launched(rworld)
    assert not rworld.key_calls  # sent plain, and no enter into the harness
    assert not [ln for ln in target.launches if ln.get("enter_into_harness")]
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "active"


def test_claude_with_no_recorded_session_starts_fresh_from_the_brief(rworld: RecoverWorld) -> None:
    source = _gone(rworld, "claude")
    managed.save(source.d.model_copy(update={"session": None}))
    result = _run(hc_replacement.operation(_recover(source, "claude")))
    assert result.ok, result
    _, argv = _launched(rworld)
    assert argv[3] == "--session-id" and argv[4] != SESSION and argv[-1] == BRIEF.rstrip("\n")


def test_omp_without_a_recorded_session_is_refused(rworld: RecoverWorld) -> None:
    source = _gone(rworld, "omp")
    managed.save(source.d.model_copy(update={"session": None}))
    op = hc_replacement.operation(_recover(source, "omp"))
    with op.ownership(), pytest.raises(managed.ManagedError, match="session"):
        op.inspect()
    assert not [c for c in rworld.calls if c[0] == "run"]


def test_a_finished_source_labelled_another_item_is_never_removed(rworld: RecoverWorld) -> None:
    """Review t8-r4: a finished source is removed only when its `fr_item` label is the item's;
    one labelled another item is not this batch's terminal, and the recovery refuses."""
    rworld.finished_info = True
    source = _gone(rworld, "claude", how="finished")
    rworld.labels[source.address] = {"fr_item": "another/item"}
    op = hc_replacement.operation(_recover(source, "claude"))
    with op.ownership(), pytest.raises(managed.ManagedError, match="another/item"):
        op.inspect()
    assert not [c for c in rworld.calls if c[0] in ("rm", "run")]


def test_a_finished_source_with_the_items_label_is_removed(rworld: RecoverWorld) -> None:
    """Review t8-r4: hc's own JSON for a finished terminal, labelled with the item, is removed
    before the new terminal opens."""
    rworld.finished_info = True
    source = _gone(rworld, "claude", how="finished")
    assert _run(hc_replacement.operation(_recover(source, "claude"))).ok
    verbs = [c[:2] for c in rworld.calls if c[0] in ("rm", "run")]
    assert verbs[0] == ["rm", source.address] and verbs[1][0] == "run"


def test_a_source_hc_calls_finished_without_its_labels_is_left_in_place(
    rworld: RecoverWorld,
) -> None:
    """Review t8-r4: when hc answers `finished` and fr cannot read the terminal's label, the
    recovery goes on but never removes that terminal."""
    source = _gone(rworld, "claude", how="finished")
    assert _run(hc_replacement.operation(_recover(source, "claude"))).ok
    assert ["rm", source.address] not in rworld.calls


@pytest.mark.parametrize("survivor", ["source", "label", "name"])
def test_a_live_terminal_holding_the_item_refuses_recovery(
    rworld: RecoverWorld, survivor: str
) -> None:
    source = _gone(rworld, "claude")
    if survivor == "source":
        rworld.removed.discard(source.address)
    else:
        other = rworld.add("claude")
        if survivor == "label":
            rworld.labels[other.address] = {"fr_item": source.d.item}
        else:
            other.d = other.d.model_copy(update={"name": source.d.name})
    op = hc_replacement.operation(_recover(source, "claude"))
    with op.ownership(), pytest.raises(managed.ManagedError, match="positively absent"):
        op.inspect()
    assert not [c for c in rworld.calls if c[0] in ("run", "rm")]


def test_a_pending_recovery_is_found_and_refuses_a_second(rworld: RecoverWorld) -> None:
    source = _gone(rworld, "claude")
    op = hc_replacement.operation(_recover(source, "claude"))
    with op.ownership():
        op.inspect()
        op.prepare()
    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None and pending.recover and pending.target_pane == "t91"
    again = hc_replacement.operation(_recover(source, "claude", attempt="a2"))
    with again.ownership(), pytest.raises(managed.ManagedError, match="pending recovery"):
        again.inspect()
    repair = hc_replacement.operation(pending)
    with repair.ownership():
        result = repair.reconcile()
    assert not result.ok and result.survivor == "shell"  # opened, nothing launched yet


def test_a_recovery_into_a_shell_other_than_bash_or_zsh_sends_nothing_and_can_be_aborted(
    rworld: RecoverWorld,
) -> None:
    """Review t8-r3: the new terminal's shell is checked before anything is sent; the refusal
    leaves the target `prepared`, so repair confirms the shell and aborts it."""
    rworld.new_shell = "fish"
    source = _gone(rworld, "claude")
    op = hc_replacement.operation(_recover(source, "claude"))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
    assert not result.ok and "fish, not bash or zsh" in result.detail
    assert result.phase == "prepared" and result.survivor == "shell"
    assert not [c for c in rworld.calls if c[0] == "send"]
    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None
    repair = hc_replacement.operation(pending)
    with repair.ownership():
        assert repair.reconcile().survivor == "shell"
        repair.activate(success=False)
    intent = recovery.load_intent(source.d.item, source.address, "hc")
    assert intent is not None and intent.checkpoint == "aborted"


# --- omp takes no prompt with --restore (#2077) -------------------------------------------

RESTORE = ["omp", "--restore", OMP_SESSION, "--model", "p/new"]


def test_an_omp_recovery_restores_with_no_prompt_then_sends_the_hold(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """omp 19.7.0 refuses a prompt with `--restore`: the restore line carries none, the
    restored session is confirmed in front on its session (it may be idle), and the HOLD is
    sent to it once it takes input, each step checkpointed."""
    seen = _saves(monkeypatch)
    source = _gone(rworld, "omp")
    result = _run(hc_replacement.operation(_recover(source, "omp")))
    assert result.ok, result
    target, argv = _launched(rworld)
    assert argv == RESTORE and not target.launches[-1].get("refused")
    assert rworld.messages == [(target.address, BRIEF, "idle")]
    steps = seen[seen.index("launch-started") :]
    assert steps == [
        "launch-started",
        "target-ready",
        "submission-started",
        "uptake-confirmed",
        "batch-committed",
        "active",
    ]


def test_an_omp_recovery_that_resumes_its_turn_sends_the_hold_only_when_it_ends(
    rworld: RecoverWorld,
) -> None:
    """A restored session goes on with its interrupted turn: the HOLD waits for input, and
    is sent `--if idle`, never into the running turn."""
    rworld.omp_turn_reads = 6
    source = _gone(rworld, "omp")
    result = _run(hc_replacement.operation(_recover(source, "omp")))
    assert result.ok, result
    target, _ = _launched(rworld)
    assert rworld.resuming[target.address] == 0  # the turn ran out before the HOLD went
    assert rworld.messages == [(target.address, BRIEF, "idle")]


def _held_at_target_ready(rworld: RecoverWorld) -> tuple[Term, Any]:
    """An omp recovery whose HOLD was never sent: execute failed at `target-ready`."""
    source = _gone(rworld, "omp")
    op = hc_replacement.operation(_recover(source, "omp"))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
    assert not result.ok and result.phase == "target-ready", result
    assert rworld.messages == []
    target, _ = _launched(rworld)
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "target-ready"
    return source, target


def _repair(source: Term, *, owned: bool = True) -> Any:
    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None and pending.recover
    op = hc_replacement.operation(pending)
    if not owned:
        return op, op.reconcile()
    with op.ownership():
        result = op.reconcile()
        if result.ok:
            op.activate(success=True)
    return op, result


def test_an_omp_restore_that_never_takes_input_sends_nothing_and_stays_repairable(
    rworld: RecoverWorld,
) -> None:
    """t8 R1: a resumed turn that outlasts the wait leaves `target-ready`, nothing sent. A
    --repair while omp still works refuses and says what to do; one once it is idle sends the
    HOLD and the recovery completes; one without --yes (not the owner) sends nothing."""
    rworld.omp_turn_reads = 10**6
    source, target = _held_at_target_ready(rworld)
    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None
    with pytest.raises(managed.ManagedError, match="--repair again once it is idle"):
        hc_replacement.operation(pending).reconcile()
    rworld.resuming[target.address] = 0
    target.state = "idle"  # the resumed turn ended
    _, dry = _repair(source, owned=False)
    assert not dry.ok and "--yes" in dry.detail and rworld.messages == []
    _, result = _repair(source)
    assert result.ok, result
    assert rworld.messages == [(target.address, BRIEF, "idle")]
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "active"
    intent = recovery.load_intent(source.d.item, source.address, "hc")
    assert intent is not None and intent.checkpoint == "active"


def test_a_hold_hc_refuses_before_typing_leaves_target_ready(rworld: RecoverWorld) -> None:
    """t8 R1: omp started working between fr's read and hc's `--if idle`: hc typed nothing, so
    the checkpoint goes back to `target-ready` and --repair sends the HOLD once omp is idle."""
    real = rworld._open

    def busy(args: list[str]) -> dict[str, Any]:
        out = real(args)
        rworld.busy_on_send.add(out["address"])
        return out

    rworld._open = busy  # type: ignore[method-assign]
    source, target = _held_at_target_ready(rworld)
    target.state = "idle"
    _, result = _repair(source)
    assert result.ok, result
    assert rworld.messages == [(target.address, BRIEF, "idle")]


def test_a_hold_is_never_sent_into_a_shell_that_took_back_a_done_terminal(
    rworld: RecoverWorld,
) -> None:
    """t8 R2: omp came up `done`; it exited before the HOLD went, and hc still reports `done`.
    The re-read finds the shell in front, so nothing is sent (hc has no `--if done`)."""
    rworld.omp_up_as = "done"
    real = rworld._open

    def exits(args: list[str]) -> dict[str, Any]:
        out = real(args)
        rworld.exits[out["address"]] = (
            5  # the read after wrong_shell, turn count, wait_running, wait_ready
        )
        return out

    rworld._open = exits  # type: ignore[method-assign]
    source = _gone(rworld, "omp")
    op = hc_replacement.operation(_recover(source, "omp"))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
    target, _ = _launched(rworld)
    assert not result.ok and result.phase == "target-ready", result
    assert "in front" in result.detail
    assert rworld.messages == [] and [c for c in rworld.calls if c[0] == "send"][1:] == []


def test_a_recovered_omp_replaced_in_place_restores_with_no_prompt_then_sends_the_hold(
    world: World,
) -> None:
    """A recovered omp keeps `recovery_hold`, so its in-place replacement owes the HOLD too:
    it goes as a message once the restored session takes input, never on `--restore`."""
    term = _ready(world, "omp")
    term.d = term.d.model_copy(update={"recovery_hold": True, "source_pane": "t49"})
    managed.save(term.d)
    result = _run(hc_replacement.Operation(_request(term)))
    assert result.ok, result
    assert term.launches[-1]["argv"] == RESTORE
    assert world.messages == [(term.address, BRIEF, "idle")]  # type: ignore[attr-defined]
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.recovery_hold


def test_omp_is_never_given_a_prompt_on_restore() -> None:
    with pytest.raises(hc_session.SessionError, match="--restore takes no prompt"):
        hc_session.launch_argv("omp", OMP_SESSION, "p/new", resume=True, brief="HOLD")
    with pytest.raises(hc_session.SessionError, match="--restore takes no prompt"):
        hc_session.launch_line("t1", "omp", OMP_SESSION, "p/new", "HOLD", resume=True)


def _old_execute(op: hc_replacement.Recovery) -> Any:
    """fr 9.5.0rc4's `Recovery.execute` for omp, as the herdr-core-live walk ran it: the HOLD
    brief on `omp --restore <id> -- "$p"`, then a wait for a new turn."""
    from fr_dispatch.protocols import ReplacementResult
    from fr_herdr import _hc

    op._discover()
    t = op._pending()
    after = hc_session.turn_count(hc_session.get(t.pane))
    op._checkpoint("launch-started")
    op._checkpoint("submission-started")
    argv = hc_session.launch_argv("omp", str(t.session), t.model, resume=True)
    line = hc_session.brief_line("", argv, "--", hc_session.write_brief(t.pane, op.brief), False)
    _hc._run_hc(["send", t.pane, line])
    try:
        hc_session.wait_turn_started(t.pane, "omp", t.session, after=after)
    except Exception as exc:  # noqa: BLE001 - as the old `_take` did
        op._checkpoint("submission-uncertain")
        return ReplacementResult(
            False, "submission-uncertain", "unknown", f"{exc}; --repair owed; NEVER replay"
        )
    finally:
        hc_session.drop_brief(t.pane)
    raise AssertionError("omp 19.7.0 takes no prompt with --restore")


def test_the_state_the_old_omp_recovery_left_is_repaired_then_recovered(
    rworld: RecoverWorld,
) -> None:
    """#2077: the walk's held state (omp refused the HOLD on `--restore`; the new terminal at a
    shell; target `submission-uncertain`, intent `allocated`, --repair owed) is repaired by the
    repair the failure printed, which sends nothing to it, and a new --recover then brings the
    batch back on a restore with no prompt."""
    source = _gone(rworld, "omp")
    op = hc_replacement.operation(_recover(source, "omp"))
    assert isinstance(op, hc_replacement.Recovery)
    with op.ownership():
        op.inspect()
        op.prepare()
        failed = _old_execute(op)
    assert not failed.ok and failed.phase == "submission-uncertain"
    held, argv = _launched(rworld)
    assert argv[:5] == RESTORE and held.launches[-1]["refused"]
    assert hc_session.shell_in_front(rworld.info(held))
    d = managed.load(held.address, "hc")
    assert d is not None and d.checkpoint == "submission-uncertain"
    sends = len([c for c in rworld.calls if c[0] in ("send", "keys") and c[1] == held.address])

    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None and pending.recover and pending.target_pane == held.address
    repair = hc_replacement.operation(pending)
    with repair.ownership():
        assert repair.reconcile().survivor == "shell"
        repair.activate(success=False)
    assert len([c for c in rworld.calls if c[0] in ("send", "keys") and c[1] == held.address]) == (
        sends
    )  # never replayed
    intent = recovery.load_intent(source.d.item, source.address, "hc")
    assert intent is not None and intent.checkpoint == "aborted"
    assert HerdrCoreRunner().replacement_pending(source.d.item, source.address) is None
    assert held.address in rworld.removed  # the shell fr opened no longer holds the item

    result = _run(hc_replacement.operation(_recover(source, "omp", attempt="a2")))
    assert result.ok, result
    target, argv = _launched(rworld)
    assert target.address != held.address and argv == RESTORE
    assert rworld.messages == [(target.address, BRIEF, "idle")]
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == "active" and d.session == OMP_SESSION


def test_an_abort_whose_removal_hc_refuses_names_it_and_a_new_recovery_still_runs(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r1: `hc kill` took the aborted target but `hc rm` failed. The abort is recorded
    and the error names the command; the killed terminal reads `finished`, which no longer
    holds the item, so a new --recover runs."""
    from fr_herdr import _hc

    rworld.new_shell = "fish"  # the recovery stops at `prepared`; repair aborts it
    source = _gone(rworld, "claude")
    op = hc_replacement.operation(_recover(source, "claude"))
    with op.ownership():
        op.inspect()
        op.prepare()
        op.execute()
    rworld.new_shell = None
    held = rworld.terminals["t91"]
    real = rworld.__call__

    def refuse_rm(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[:2] == ["rm", held.address]:
            raise _hc.HcError("busy", "internal")
        return real(args, timeout=timeout)

    monkeypatch.setattr(_hc, "_run_hc", refuse_rm)
    pending = HerdrCoreRunner().replacement_pending(source.d.item, source.address)
    assert pending is not None
    repair = hc_replacement.operation(pending)
    with repair.ownership(), pytest.raises(managed.ManagedError, match=f"hc rm {held.address}"):
        repair.activate(success=False)
    intent = recovery.load_intent(source.d.item, source.address, "hc")
    assert intent is not None and intent.checkpoint == "aborted"
    assert held.address in rworld.finished
    monkeypatch.setattr(_hc, "_run_hc", rworld)
    result = _run(hc_replacement.operation(_recover(source, "claude", attempt="a2")))
    assert result.ok, result


# --- cross-host recovery from classic herdr (R11; Test Plan 7) -----------------------------

NOT_RUNNING = (
    Path(__file__).resolve().parent.parent / "fixtures" / "herdr" / "server-not-running.json"
)


def _stub_herdr(tmp: Path, monkeypatch: pytest.MonkeyPatch, *, running: bool) -> Path:
    """A `herdr` on PATH answering as the captured one does with no server (or as a live one),
    and logging the socket each call was asked about."""
    bin_dir = tmp / "herdr-bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp / "herdr-calls"
    body = (
        'printf \'{"result":{"panes":[]}}\\n\'; exit 0'
        if running
        else f"cat {NOT_RUNNING} >&2; exit 1"
    )
    script = bin_dir / "herdr"
    script.write_text(
        f'#!/bin/sh\nprintf "%s|%s\\n" "${{HERDR_SOCKET_PATH:-default}}" "$*" >> {log}\n{body}\n'
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    return log


def _classic(
    world: RecoverWorld, monkeypatch: pytest.MonkeyPatch, *, socket: Path, session: str | None
) -> managed.Descriptor:
    """The descriptor a classic herdr dispatch or replacement left for item o/r/run/x, pane p1."""
    item = "o/r/run/x"
    monkeypatch.setenv("HERDR_SOCKET_PATH", str(socket))
    d = managed.Descriptor.model_validate(
        {
            "server": managed.server_identity("herdr"),
            "pane": "p1",
            "name": agent_name(item),
            "item": item,
            "role": "batch",
            "branch": "feat/x",
            "checkout": str(world.checkout),
            "model": "haiku",
            "harness": "claude",
            "session": session,
        }
    )
    managed.save(d)
    monkeypatch.delenv("HERDR_SOCKET_PATH")
    if session:  # the classic session ran a turn: its transcript is there to resume
        folder = world.tmp / "claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", d.checkout)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{session}.jsonl").write_text("{}\n")
    return d


def _cross(d: managed.Descriptor, **kw: Any) -> ReplacementRequest:
    base: dict[str, Any] = {
        "item": d.item,
        "pane": d.pane,
        "name": d.name,
        "branch": d.branch,
        "checkout": d.checkout,
        "old_harness": d.harness,
        "old_model": d.model,
        "harness": "claude",
        "model": "sonnet",
        "attempt": "x1",
        "recover": True,
        "from_runner": "herdr",
        # The batch's current dispatch, and the session its replacement since then recorded.
        "dispatched_at": "2026-01-01T00:00:00+00:00",
        "replaced_sessions": (SESSION,),
    }
    base.update(kw)
    return ReplacementRequest(**base)


@pytest.fixture
def no_classic_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cross-host recovery reads none of herdr's rosters, its workspace or its omp check."""
    from fr_herdr import _herdr

    def refuse(*a: Any, **k: Any) -> Any:
        raise AssertionError("a classic herdr roster was read")

    monkeypatch.setattr(_herdr, "_run_herdr", refuse)
    monkeypatch.setattr(recovery, "_run_herdr", refuse)
    monkeypatch.delenv("HERDR_WORKSPACE_ID", raising=False)
    monkeypatch.delenv("HERDR_SOCKET_PATH", raising=False)


def test_a_classic_batch_whose_socket_is_gone_moves_onto_hc_on_its_session(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    log = _stub_herdr(rworld.tmp, monkeypatch, running=True)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "gone.sock", session=SESSION)
    op = HerdrCoreRunner().replacement_session(_cross(d))
    assert isinstance(op, hc_replacement.CrossHostRecovery)
    result = _run(op)
    assert result.ok, result
    _, argv = _launched(rworld)
    assert argv[:5] == ["claude", "--model", "sonnet", "--resume", SESSION]
    assert not log.exists()  # a socket that is gone needs no question to herdr
    files = sorted(p.name for p in managed.cache_dir().glob("*.recovery.json"))
    assert files == [recovery.intent_path(d.item, "p1", "hc").name]  # the hc store only


def test_a_classic_socket_that_answers_server_not_running_is_absent(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    socket = rworld.tmp / "stale.sock"
    socket.write_text("")
    log = _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = _classic(rworld, monkeypatch, socket=socket, session=SESSION)
    assert _run(hc_replacement.operation(_cross(d))).ok
    assert log.read_text().splitlines()[0].startswith(f"{socket.resolve()}|")


def test_a_classic_server_that_still_answers_refuses(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    socket = rworld.tmp / "live.sock"
    socket.write_text("")
    _stub_herdr(rworld.tmp, monkeypatch, running=True)
    d = _classic(rworld, monkeypatch, socket=socket, session=SESSION)
    op = hc_replacement.operation(_cross(d))
    with op.ownership(), pytest.raises(managed.ManagedError, match="still answers"):
        op.inspect()
    assert not [c for c in rworld.calls if c[0] == "run"]


def test_with_no_classic_descriptor_source_gone_is_required(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = managed.Descriptor.model_validate(
        {
            "server": "/nowhere",
            "pane": "p9",
            "name": agent_name("o/r/run/y"),
            "item": "o/r/run/y",
            "role": "batch",
            "branch": "feat/y",
            "checkout": str(rworld.checkout),
            "model": "haiku",
            "harness": "claude",
        }
    )
    op = hc_replacement.operation(_cross(d))
    with op.ownership(), pytest.raises(managed.ManagedError, match="--source-gone"):
        op.inspect()
    result = _run(hc_replacement.operation(_cross(d, source_gone=True)))
    assert result.ok, result
    _, argv = _launched(rworld)
    assert argv[3] == "--session-id" and argv[-1] == BRIEF.rstrip("\n")  # fresh from the HOLD brief


def test_source_gone_still_needs_the_default_server_not_running(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    log = _stub_herdr(rworld.tmp, monkeypatch, running=True)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "s.sock", session=None)
    request = _cross(d, pane="p7", source_gone=True)  # no descriptor for p7
    op = hc_replacement.operation(request)
    with op.ownership(), pytest.raises(managed.ManagedError, match="default herdr server"):
        op.inspect()
    assert log.read_text().splitlines()[0].startswith("default|")


def _where(world: RecoverWorld) -> str | None:
    run = next(c for c in world.calls if c[0] == "run")
    return next((a.split("=", 1)[1] for a in run if a.startswith("where=")), None)


def test_a_recovery_keeps_the_source_terminals_group_in_where(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r3: the batch's group lives in the source terminal's `where` label (R3), which
    hc still answers for a finished terminal; the new terminal is placed in that space."""
    source = _gone(rworld, "claude", how="finished")
    real = rworld.__call__

    def call(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args == ["get", source.address] and source.address not in rworld.removed:
            rworld.calls.append(list(args))
            labels = {"fr_item": source.d.item, "where": "driver-space / old-tab"}
            return {"address": source.address, "state": "finished", "labels": labels}
        return real(args, timeout=timeout)

    from fr_herdr import _hc

    monkeypatch.setattr(_hc, "_run_hc", call)
    assert _run(hc_replacement.operation(_recover(source, "claude"))).ok
    tab = source.d.item.rsplit("/", 1)[-1]
    assert _where(rworld) == f"driver-space / {tab}"


def test_a_removed_source_falls_back_to_the_callers_own_space(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the source removed, hc has no label to read and no group reaches the verb: the
    terminal goes to the caller's own space, as a dispatch with no group does."""
    from fr_herdr import hc_runner

    seen: list[tuple[str, str | None]] = []
    real = hc_runner.where_for
    monkeypatch.setattr(hc_runner, "where_for", lambda i, g: (seen.append((i, g)), real(i, g))[1])
    source = _gone(rworld, "claude")
    assert _run(hc_replacement.operation(_recover(source, "claude"))).ok
    assert seen == [(source.d.item, None)]


def _classic_path(d: managed.Descriptor) -> Path:
    import hashlib

    return (
        managed.cache_dir() / f"{hashlib.sha256(f'{d.server}\0{d.pane}'.encode()).hexdigest()}.json"
    )


@pytest.mark.parametrize("harness", ["opencode", "omp"])
def test_a_classic_descriptor_older_than_the_current_dispatch_is_no_source(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None, harness: str
) -> None:
    """Review p3-r5: a descriptor written before the batch's current dispatch belongs to an
    earlier one; it names no server of this dispatch, so `--source-gone` is required."""
    _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "gone.sock", session="ses_old")
    d = d.model_copy(update={"harness": harness})
    path = _classic_path(d)
    path.write_text(d.model_dump_json())
    os.utime(path, (1_000_000_000, 1_000_000_000))  # 2001: before the dispatch below
    target = {"harness": "omp", "model": "p/new"} if harness == "omp" else {}
    op = hc_replacement.operation(_cross(d, old_harness=harness, **target))
    # omp stops first: with the stale descriptor ignored, it has no session to --restore
    why = "no recorded session id" if harness == "omp" else "--source-gone"
    with op.ownership(), pytest.raises(managed.ManagedError, match=why):
        op.inspect()
    assert hc_replacement.classic_source(d.item, d.pane, _cross(d)) is None
    fresh = _cross(d, dispatched_at="2000-01-01T00:00:00+00:00")
    assert hc_replacement.classic_source(d.item, d.pane, fresh) == d


def test_a_classic_claude_descriptor_no_replacement_since_the_dispatch_named_is_no_source(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    """Review p3-r5: a classic Claude dispatch writes no descriptor; one is the batch's only
    when a successful replacement since its current dispatch recorded that session."""
    _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "gone.sock", session=SESSION)
    op = hc_replacement.operation(_cross(d, replaced_sessions=("another",)))
    with op.ownership(), pytest.raises(managed.ManagedError, match="--source-gone"):
        op.inspect()
    assert hc_replacement.classic_source(d.item, d.pane, _cross(d, replaced_sessions=())) is None
    assert hc_replacement.classic_source(d.item, d.pane, _cross(d)) == d


# --- R4's session file and the private brief file (review l-tests-r3, l-security-r1) -----------


@pytest.mark.parametrize(
    ("harness", "why"), [("claude", "no-transcript"), ("omp", "no-session-file")]
)
def test_in_place_replacement_refuses_a_session_with_no_file_before_any_key(
    world: World, harness: str, why: str
) -> None:
    term = world.add(harness)
    term.d = term.d.model_copy(update={"name": agent_name(term.d.item)})
    managed.save(term.d)  # no transcript, no omp session file
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match=why):
        op.inspect()
    assert world.key_calls == []
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active"


def test_a_claude_recovery_whose_session_has_no_transcript_starts_fresh(
    rworld: RecoverWorld,
) -> None:
    source = _gone(rworld, "claude", files=False)
    result = _run(hc_replacement.operation(_recover(source, "claude")))
    assert result.ok, result
    _, argv = _launched(rworld)
    assert argv[3] == "--session-id" and argv[4] != SESSION
    assert argv[-1] == BRIEF.rstrip("\n")


def test_an_omp_recovery_whose_session_has_no_file_is_refused(rworld: RecoverWorld) -> None:
    source = _gone(rworld, "omp", files=False)
    op = hc_replacement.operation(_recover(source, "omp"))
    with op.ownership(), pytest.raises(managed.ManagedError, match="no-session-file"):
        op.inspect()
    assert not [c for c in rworld.calls if c[0] == "run"]


@pytest.mark.parametrize("harness", ["claude", "opencode", "omp"])
def test_a_recovery_sends_no_brief_and_leaves_no_brief_file(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    import stat

    modes: list[tuple[Path, int]] = []
    real = hc_session.write_brief

    def spy(address: str, text: str) -> Path:
        path = real(address, text)
        modes.append((path, stat.S_IMODE(path.stat().st_mode)))
        return path

    monkeypatch.setattr(hc_session, "write_brief", spy)
    source = _gone(rworld, harness)
    assert _run(hc_replacement.operation(_recover(source, harness))).ok
    send, *to_harness = [c for c in rworld.calls if c[0] == "send"]
    assert "Replace" not in send[2] and "second line" not in send[2]
    if harness == "omp":
        # the HOLD goes to the restored omp itself, never through its shell or a file
        assert modes == [] and [m[1] for m in rworld.messages] == [BRIEF]
        assert [c[2] for c in to_harness] == [BRIEF]
        return
    assert not to_harness
    ((path, mode),) = modes
    assert mode == 0o600 and not path.exists()


@pytest.mark.parametrize(("harness", "session"), [("claude", SESSION), ("omp", OMP_SESSION)])
def test_a_recovery_that_shows_another_session_is_no_target(
    rworld: RecoverWorld, harness: str, session: str
) -> None:
    """Review l-tests-r1: the new terminal's harness runs a session fr did not reopen: the
    recovery fails, and repair never takes that terminal as the batch's target."""
    real_enter = rworld._enter

    def enter(term: Term) -> None:
        real_enter(term)
        if term.fg:
            term.fg = {**term.fg, "argv": ["0ther" if a == session else a for a in term.fg["argv"]]}

    rworld._enter = enter  # type: ignore[method-assign]
    source = _gone(rworld, harness)
    op = hc_replacement.operation(_recover(source, harness))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        # omp's HOLD goes only once the restore is confirmed, so nothing was submitted (#2077)
        phase = "launch-started" if harness == "omp" else "submission-uncertain"
        assert not result.ok and result.phase == phase, result
        with pytest.raises(managed.ManagedError, match="unknown observation"):
            op.reconcile()
    target, _ = _launched(rworld)
    d = managed.load(target.address, "hc")
    assert d is not None and d.checkpoint == phase
    assert rworld.messages == []


# --- a classic descriptor fr cannot read is no absent one (review l-errors-r7) ----------------


def test_an_unreadable_classic_descriptor_refuses_instead_of_offering_source_gone(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "gone.sock", session=SESSION)
    broken = managed.cache_dir() / ("a" * 64 + ".json")
    broken.write_text("{not json")
    (managed.cache_dir() / "notes.json").write_text("{not json")  # no descriptor name: ignored
    for request in (_cross(d), _cross(d, pane="p7", source_gone=True)):
        op = hc_replacement.operation(request)
        with op.ownership(), pytest.raises(managed.ManagedError) as caught:
            op.inspect()
        assert str(broken) in str(caught.value) and "--source-gone" not in str(caught.value)
        assert "notes.json" not in str(caught.value)
    assert not [c for c in rworld.calls if c[0] == "run"]
    broken.unlink()
    assert hc_replacement.classic_source(d.item, d.pane, _cross(d)) == d


def test_a_classic_descriptor_whose_tie_cannot_be_told_refuses(
    rworld: RecoverWorld, monkeypatch: pytest.MonkeyPatch, no_classic_reads: None
) -> None:
    _stub_herdr(rworld.tmp, monkeypatch, running=False)
    d = _classic(rworld, monkeypatch, socket=rworld.tmp / "gone.sock", session="ses_x")
    d = d.model_copy(update={"harness": "opencode"})
    _classic_path(d).write_text(d.model_dump_json())
    with pytest.raises(managed.ManagedError, match="dispatch time 'yesterday' is unreadable"):
        hc_replacement.classic_source(d.item, d.pane, _cross(d, dispatched_at="yesterday"))
    with pytest.raises(managed.ManagedError, match="dispatch time None is unreadable"):
        hc_replacement.classic_source(d.item, d.pane, _cross(d, dispatched_at=None))
