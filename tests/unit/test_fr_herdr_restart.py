"""fr_herdr.restart — live-fixture smoke test first, then the engine (spec 2026-10-06 §A)."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr_herdr import restart
from fr_herdr._herdr import HerdrError

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "herdr" / "restart"


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text())
    return data


def test_live_fixtures_load() -> None:
    agents = _load("agent-list.json")["result"]["agents"]
    claude = [a for a in agents if a["agent"] == "claude"]
    assert claude
    for a in claude:
        assert a["agent_status"] in {"idle", "working", "done", "blocked"}
        assert a["agent_session"]["value"]
        assert a["pane_id"]
    assert any("name" in a for a in claude) and any("name" not in a for a in claude)

    for name in ("process-info.json", "process-info-model-flag.json"):
        procs = _load(name)["result"]["process_info"]["foreground_processes"]
        assert any(p.get("argv", [""])[0] == "claude" for p in procs)
        assert any("argv" not in p for p in procs) or name.endswith("flag.json")
        assert all("cwd" in p for p in procs)

    for name in (
        "screen-suggestion.json",
        "screen-placeholder.json",
        "screen-empty.json",
        "screen-draft.json",
        "screen-background.json",
        "screen-manage.json",
        "screen-idle-agent.json",
        "screen-finished.json",
    ):
        raw = _load(name)["raw"]
        assert any(line.startswith("❯") for line in raw.splitlines()), name
    for name in ("screen-exit-background.json", "screen-backgrounded.json"):
        assert isinstance(_load(name)["raw"], str) and _load(name)["raw"], name
    exited = _load("process-info-exited.json")["result"]["process_info"]
    assert len(exited["foreground_processes"]) == 1
    assert exited["foreground_processes"][0]["pid"] == exited["shell_pid"]

    taken = _load("agent-start-name-taken.json")
    assert taken["error"]["code"] == "agent_name_taken"
    reuse = _load("agent-start-reuse.json")["result"]["agent"]
    assert reuse["name"] and reuse["agent_session"]["value"]


# --- T2: pure classify / kept_args ------------------------------------------------


def _agent(**over: Any) -> dict[str, Any]:
    agent: dict[str, Any] = {
        "agent": "claude",
        "agent_status": "idle",
        "agent_session": {"value": "sess-1"},
        "pane_id": "w2:p9",
        "name": None,
    }
    agent.update(over)
    return agent


def _screen(name: str) -> str:
    return str(_load(name)["raw"])


def _classify(**over: Any) -> restart.Skip | restart.Plan:
    args: dict[str, Any] = {
        "agent": _agent(),
        "screen": _screen("screen-empty.json"),
        "argv": ["claude", "--resume", "sess-1"],
        "cwd": "/home/user/proj",
        "transcript_exists": True,
        "self_pane": "w9:p9",
        "excluded": frozenset(),
        "age": 3600.0,
        "grace": 600.0,
    }
    args.update(over)
    return restart.classify(**args)


def _reason(result: restart.Skip | restart.Plan) -> str:
    assert isinstance(result, restart.Skip), result
    return result.reason


def test_an_idle_pane_with_an_empty_prompt_is_planned() -> None:
    plan = _classify()
    assert isinstance(plan, restart.Plan)
    assert plan.session_id == "sess-1"
    assert plan.pane_id == "w2:p9"
    assert plan.kept == ()


@pytest.mark.parametrize("status", ["working", "blocked", "unknown"])
def test_a_busy_status_is_skipped_first(status: str) -> None:
    assert _reason(_classify(agent=_agent(agent_status=status), argv=None)) == f"status {status}"


def test_done_counts_as_idle() -> None:
    assert isinstance(_classify(agent=_agent(agent_status="done")), restart.Plan)


def test_no_session_no_transcript_and_the_order_of_checks() -> None:
    assert _reason(_classify(agent=_agent(agent_session=None))) == "no-session"
    assert _reason(_classify(transcript_exists=False)) == "no-transcript"
    # no-transcript outranks a draft and an unknown flag
    both = _classify(
        transcript_exists=False, argv=["claude", "--bogus"], screen=_screen("screen-draft.json")
    )
    assert _reason(both) == "no-transcript"
    # an unknown flag outranks a draft; a draft outranks background work
    assert _reason(_classify(argv=["claude", "--bogus"], screen=_screen("screen-draft.json"))) == (
        "unknown-flag --bogus"
    )
    assert _reason(_classify(screen=_screen("screen-draft.json"))) == "draft"


def test_a_process_with_no_claude_argv_is_skipped() -> None:
    assert _reason(_classify(argv=None)) == "no-process"


def test_a_faint_suggestion_is_not_a_draft_but_typed_text_is() -> None:
    assert not restart.has_draft(_screen("screen-suggestion.json"))
    assert not restart.has_draft(_screen("screen-placeholder.json"))
    assert not restart.has_draft(_screen("screen-empty.json"))
    assert restart.has_draft(_screen("screen-draft.json"))
    # the same pane, suggestion on screen, restarts
    assert isinstance(_classify(screen=_screen("screen-suggestion.json")), restart.Plan)


def test_background_work_comes_from_shells_monitors_and_the_agent_panel() -> None:
    assert restart.has_background_work(_screen("screen-background.json"))
    for clean in ("screen-suggestion.json", "screen-empty.json", "screen-draft.json"):
        # `← 1 agent` is on every idle claude; it is not evidence of work
        assert not restart.has_background_work(_screen(clean)), clean
    assert _reason(_classify(screen=_screen("screen-background.json"))) == "background-work"


def _no_shell(raw: str) -> str:
    return raw.replace("1 shell · ", "")


def _status_only(raw: str) -> str:
    """The screen cut after the status line: no agent panel under it."""
    lines = raw.split("\n")
    last = max(i for i, line in enumerate(lines) if "↓ to manage" in line)
    return "\n".join(lines[: last + 1])


def test_r1_the_manage_hint_below_the_prompt_is_background_work() -> None:
    live = _screen("screen-manage.json")
    assert "1 shell · ← 1 agent · ↓ to manage" in restart._ANSI.sub("", live)
    assert restart.has_background_work(live)
    # the derived variant: no shell segment, no panel, only the hint
    bare = _status_only(_no_shell(restart._ANSI.sub("", live)))
    assert "shell" not in bare.split("❯\xa0")[-1] and "◯" not in bare
    assert restart.has_background_work(bare)
    assert _reason(_classify(screen=bare)) == "background-work"


@pytest.mark.parametrize("glyph", ["●", "⠋", "◐"])
def test_r1_a_panel_row_with_any_glyph_is_background_work(glyph: str) -> None:
    # screen-subagent.json has no `N shells` below the prompt, so only the panel rule can
    # find this row (l-tests-r2); its `◯` was the old rule's only glyph
    live = _screen("screen-subagent.json")
    below = restart._ANSI.sub("", live).split("❯")[-1]
    assert "◯" in live and not restart._SHELLS.search(below)
    assert restart.has_background_work(live.replace("◯", glyph))


def test_r1_the_manage_hint_above_the_prompt_is_not_evidence() -> None:
    idle = _screen("screen-idle-agent.json")
    assert "Backgrounded agent" in idle and "↓ to manage" in idle and "← 1 agent" in idle
    assert not restart.has_background_work(idle)


def test_r1_one_agent_alone_and_a_finished_panel_are_not_work() -> None:
    assert not restart.has_background_work(_screen("screen-idle-agent.json"))
    finished = _screen("screen-finished.json")
    assert "/tasks to see subagents · ← 1 agent" in finished
    assert not restart.has_background_work(finished)
    assert restart.has_background_work(
        _boxed("❯\xa0").replace("  status", "  ⏵⏵ auto mode on · ← 2 agents")
    )


def test_self_and_excluded_panes_are_skipped_last() -> None:
    assert _reason(_classify(self_pane="w2:p9")) == "self"
    assert _reason(_classify(excluded=frozenset({"w2:p9"}))) == "excluded"
    assert _reason(_classify(self_pane="w2:p9", screen=_screen("screen-background.json"))) == (
        "background-work"
    )


def test_kept_args_keeps_the_launch_flags_and_drops_the_session_ones() -> None:
    argv = [
        "claude",
        "--model",
        "m",
        "--permission-mode=plan",
        "--dangerously-skip-permissions",
        "--add-dir",
        "/a",
        "/b",
        "--settings",
        "s.json",
        "--mcp-config",
        "m.json",
        "--plugin-dir",
        "/p",
        "--agent",
        "x",
        "--resume",
        "old",
        "-c",
        "--session-id",
        "sid",
    ]
    assert restart.kept_args(argv) == [
        "--model",
        "m",
        "--permission-mode=plan",
        "--dangerously-skip-permissions",
        "--add-dir",
        "/a",
        "/b",
        "--settings",
        "s.json",
        "--mcp-config",
        "m.json",
        "--plugin-dir",
        "/p",
        "--agent",
        "x",
    ]
    assert restart.kept_args(["claude", "-r", "old"]) == []
    assert restart.kept_args(
        _load("process-info-model-flag.json")["result"]["process_info"]["foreground_processes"][-1][
            "argv"
        ]
    ) == ["--model", "claude-opus-5-5"]


def test_kept_args_refuses_an_unknown_flag_or_a_positional() -> None:
    assert restart.kept_args(["claude", "--chrome"]) == restart.UnknownFlag("--chrome")
    assert restart.kept_args(["claude", "do the thing"]) == restart.UnknownFlag("do the thing")
    assert restart.kept_args(["claude", "--bogus=1"]) == restart.UnknownFlag("--bogus")


def test_transcript_path_slugs_the_cwd(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    path = restart.transcript_path("/home/user/.cache/a b/c", "sid")
    assert path == tmp_path / "projects" / "-home-user--cache-a-b-c" / "sid.jsonl"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert (
        restart.transcript_path("/x", "s") == tmp_path / ".claude" / "projects" / "-x" / "s.jsonl"
    )


def test_a_truecolour_operand_of_two_is_not_faint() -> None:
    rule = "─────\r\n"
    typed = rule + "❯\xa0\x1b[0m\x1b[38;2;177;185;249mhello\x1b[0m\r"  # operator text, coloured
    faint = rule + "❯\xa0\x1b[0m\x1b[2m\x1b[38;2;1;2;3mhint\x1b[0m\r"  # faint, then a colour
    assert restart.has_draft(typed)
    assert not restart.has_draft(faint)


# --- T3: the restart sequence and restart_idle -----------------------------------

DIALOG = "You have 1 unsent feedback draft · Enter to review & send · Esc to discard and exit"


class FakeHerdr:
    """`_run_herdr` replaced by a script: per `<noun> <verb>`, a list of answers consumed
    in order (the last repeats). An answer is a dict, a HerdrError to raise, or a callable
    taking the argv. Time is a fake clock advanced by the injected sleep."""

    def __init__(self, script: dict[str, list[Any]]) -> None:
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[list[str]] = []
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self, args: list[str]) -> dict[str, Any]:
        self.calls.append(list(args))
        answers = self.script.get(" ".join(args[:2]))
        assert answers is not None, f"unscripted herdr call {args}"
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if callable(answer):
            answer = answer(args)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, dict)
        return answer

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now

    def verbs(self) -> list[str]:
        return [" ".join(c[:2]) for c in self.calls]

    def keys_sent(self) -> list[list[str]]:
        return [c for c in self.calls if c[:2] in (["pane", "send-text"], ["pane", "send-keys"])]


def _procs(*argvs: list[str]) -> dict[str, Any]:
    """A process-info capture's shape; a login shell (`-zsh`) is the pane's `shell_pid`."""
    procs = [
        {"argv": a, "argv0": a[0], "cwd": "/home/user/proj", "pid": 100 + n}
        for n, a in enumerate(argvs)
    ]
    shell = next((p["pid"] for p in procs if str(p["argv"][0]).startswith("-")), 1)
    return {"result": {"process_info": {"foreground_processes": procs, "shell_pid": shell}}}


CLAUDE_UP = _procs(["node", "mcp"], ["claude", "--resume", "sess-1"])
SHELL_ONLY = _procs(["-zsh"])
CD = "cd /home/user/proj && "  # the by-hand line before the shell's cwd is known
EMPTY_SCREEN = {"raw": _screen("screen-empty.json")}


def _agents(*agents: dict[str, Any]) -> dict[str, Any]:
    return {"result": {"agents": list(agents)}}


def _back(
    pane: str = "w2:p9", session: str = "sess-1", name: str | None = "b-demo-1234"
) -> dict[str, Any]:
    return _agents(_agent(pane_id=pane, agent_session={"value": session}, name=name))


def _install(monkeypatch: pytest.MonkeyPatch, script: dict[str, list[Any]]) -> FakeHerdr:
    fake = FakeHerdr(script)
    monkeypatch.setattr(restart, "_run_herdr", fake)
    monkeypatch.setattr(restart, "_sleep", fake.sleep)
    monkeypatch.setattr(restart, "_clock", fake.clock)
    return fake


PLAN = restart.Plan("w2:p9", "b-demo-1234", "sess-1", "/home/user/proj", ("--model", "m"))
OK_SCRIPT: dict[str, list[Any]] = {
    "pane send-text": [{}],
    "pane send-keys": [{}],
    # claude up, gone after /exit, then the relaunched one
    "pane process-info": [CLAUDE_UP, SHELL_ONLY, CLAUDE_UP],
    "pane read": [EMPTY_SCREEN],
    "agent start": [{}],
    "agent list": [_back()],
}


def test_restart_sends_exit_then_enter_and_relaunches_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(monkeypatch, OK_SCRIPT)
    outcome = restart.restart(PLAN)
    assert outcome == restart.Outcome("w2:p9", True, "restarted", None)
    assert fake.calls[0] == ["pane", "send-text", "w2:p9", "/exit"]
    assert fake.calls[1] == ["pane", "send-keys", "w2:p9", "enter"]
    assert [
        "agent",
        "start",
        "b-demo-1234",
        "--kind",
        "claude",
        "--pane",
        "w2:p9",
        "--",
        "--model",
        "m",
        "--resume",
        "sess-1",
    ] in fake.calls
    assert fake.verbs()[-1] == "agent list"


def test_an_exit_dialog_fails_at_once_and_sends_nothing_further(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [{"raw": DIALOG}]},
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "exit-dialog")
    assert outcome.resume == CD + "command claude --model m --resume sess-1"
    assert len(fake.keys_sent()) == 2 and fake.now == 0.0
    assert "agent start" not in fake.verbs()


def test_the_exit_wait_gives_up_after_thirty_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP]})
    outcome = restart.restart(PLAN)
    # claude still owns the pane: typing a command there would reach it as a message
    assert (outcome.ok, outcome.reason) == (False, "exit-timeout (claude still in front)")
    assert 30 <= fake.now < 32
    assert len(fake.keys_sent()) == 2 and "agent start" not in fake.verbs()
    assert outcome.resume is None and "w2:p9" in outcome.hint


def test_a_taken_name_falls_back_to_send_text(monkeypatch: pytest.MonkeyPatch) -> None:
    taken = HerdrError("agent name b-demo-1234 is already used", code="agent_name_taken")
    fake = _install(monkeypatch, {**OK_SCRIPT, "agent start": [taken]})
    assert restart.restart(PLAN).ok
    assert fake.keys_sent()[2:] == [
        ["pane", "send-text", "w2:p9", "command claude --model m --resume sess-1"],
        ["pane", "send-keys", "w2:p9", "enter"],
    ]


def test_a_resumed_agent_without_its_name_is_renamed(monkeypatch: pytest.MonkeyPatch) -> None:
    """R7: the fallback types the command, so the resumed agent comes back nameless."""
    taken = HerdrError("agent name b-demo-1234 is already used", code="agent_name_taken")
    renamed: list[bool] = []

    def listing(args: list[str]) -> dict[str, Any]:
        return _back(name="b-demo-1234" if renamed else None)

    def rename(args: list[str]) -> dict[str, Any]:
        renamed.append(True)
        return {}

    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "agent start": [taken], "agent list": [listing], "agent rename": [rename]},
    )
    outcome = restart.restart(PLAN)
    assert outcome == restart.Outcome("w2:p9", True, "restarted", None)
    assert ["agent", "rename", "w2:p9", "b-demo-1234"] in fake.calls
    assert fake.calls[-1] == ["agent", "list"]  # the name was read back (R6)


def test_a_rename_the_listing_does_not_show_is_a_lost_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """2026-12-01-restart-fresh-sessions R6: a rename counts only once it reads back."""
    taken = HerdrError("agent name b-demo-1234 is already used", code="agent_name_taken")
    _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "agent start": [taken],
            "agent list": [_back(name="other-name")],
            "agent rename": [{}],
        },
    )
    assert restart._restore_name(PLAN) == "name still other-name"
    outcome = restart.restart(PLAN)
    assert outcome.reason == "restarted; name not restored: name still other-name"


def test_a_rename_that_reads_back_is_no_lost_name(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "agent list": [_back(name=None), _back(name="b-demo-1234")],
            "agent rename": [{}],
        },
    )
    assert restart._restore_name(PLAN) is None
    assert fake.verbs() == ["agent list", "agent rename", "agent list"]


def test_a_failed_rename_keeps_the_restart_ok_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    taken = HerdrError("agent name b-demo-1234 is already used", code="agent_name_taken")
    refused = HerdrError("rename refused")
    _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "agent start": [taken],
            "agent list": [_back(name=None)],
            "agent rename": [refused],
        },
    )
    outcome = restart.restart(PLAN)
    assert outcome.ok is True
    assert outcome.reason == "restarted; name not restored: rename refused"


def test_an_agent_already_carrying_the_name_gets_no_rename(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(monkeypatch, OK_SCRIPT)
    assert restart.restart(PLAN).reason == "restarted"
    assert "agent rename" not in fake.verbs()


def test_an_unnamed_pane_is_relaunched_by_send_text(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, OK_SCRIPT)
    plan = restart.Plan("w2:p9", None, "sess-1", "/home/user/proj", ())
    assert restart.restart(plan).ok
    assert "agent start" not in fake.verbs()
    assert fake.keys_sent()[2] == ["pane", "send-text", "w2:p9", "command claude --resume sess-1"]


def test_the_resume_wait_gives_up_after_ninety_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, SHELL_ONLY]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "resume-timeout")
    assert 90 <= fake.now < 92
    assert outcome.resume == "command claude --model m --resume sess-1"


def test_a_herdr_error_becomes_a_step_failure_with_the_resume_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        {**OK_SCRIPT, "agent start": [HerdrError("agent_not_ready: blocked", code="x")]},
    )
    outcome = restart.restart(PLAN)
    assert not outcome.ok
    assert outcome.reason == "agent start: agent_not_ready: blocked"
    assert outcome.resume == "command claude --model m --resume sess-1"


def test_a_failure_before_exit_was_sent_has_no_resume_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(monkeypatch, {**OK_SCRIPT, "pane send-text": [HerdrError("gone")]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.resume) == (False, None)
    assert outcome.reason == "send /exit: gone"


def _json(name: str) -> dict[str, Any]:
    return _load(name)


BACKGROUND_DIALOG = {"raw": _screen("screen-exit-background.json")}
BACKGROUNDED = {"raw": _screen("screen-backgrounded.json")}
MOVED = {"raw": "Your session moved to the background · enter opens it · esc returns to it\r\n"}
BACKGROUND_ID = "3f9c2a71"


def _esc(fake: FakeHerdr) -> list[list[str]]:
    return [c for c in fake.keys_sent() if c[:2] == ["pane", "send-keys"] and c[3] == "esc"]


def test_r3_gone_needs_the_shell_in_front(monkeypatch: pytest.MonkeyPatch) -> None:
    # no claude, but nothing is the shell either: still waiting, until the exit timeout
    nobody = _procs(["node", "mcp"])
    fake = _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, nobody]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "exit-timeout (shell not in front)")
    assert outcome.resume == CD + "command claude --model m --resume sess-1"
    assert 30 <= fake.now < 32 and "agent start" not in fake.verbs()
    # the captured post-exit process-info (one process, pid == shell_pid) reads gone
    exited = _json("process-info-exited.json")
    _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, exited, CLAUDE_UP]})
    assert restart.restart(PLAN).ok


def test_r4_the_background_work_dialog_gets_one_esc_and_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [BACKGROUND_DIALOG]},
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "exit-background-work")
    assert [c[:2] for c in fake.keys_sent()] == [["pane", "send-text"], ["pane", "send-keys"]] + [
        ["pane", "send-keys"]
    ]
    assert fake.keys_sent()[1][3] == "enter" and len(_esc(fake)) == 1
    assert "agent start" not in fake.verbs()
    assert not any(c[:2] == ["pane", "send-text"] and c[3] != "/exit" for c in fake.calls)
    assert fake.now == 0.0


def test_r5_a_backgrounded_session_is_never_relaunched(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "pane process-info": [_json("process-info-exited.json")],
            "pane read": [BACKGROUNDED],
        },
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "moved-to-background")
    assert outcome.resume == f"command claude attach {BACKGROUND_ID}"
    assert "agent start" not in fake.verbs()
    assert len(fake.keys_sent()) == 2 and not _esc(fake)


def test_r5_the_moved_to_the_background_screen_gets_one_esc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [MOVED]}
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "moved-to-background")
    # the Esc brought the busy session back to the pane: nothing to type, wait and rerun
    assert outcome.resume is None and "fr-herdr restart-idle --yes" in outcome.hint
    assert len(_esc(fake)) == 1 and "agent start" not in fake.verbs()


def test_r5_the_feedback_draft_dialog_still_sends_nothing_further(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [{"raw": DIALOG}]},
    )
    assert restart.restart(PLAN).reason == "exit-dialog"
    assert len(fake.keys_sent()) == 2 and not _esc(fake)


def _listing_then(first: list[str], then: str) -> Any:
    """`agent list` answers: the ids in *first* one poll each, then *then* for ever."""
    answers = [_back(session=s) for s in first] + [_back(session=then)]
    return answers


def test_r6_a_match_must_hold_before_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "agent list": [_back(), _back(), _back(session="other-sess")]},
    )
    outcome = restart.restart(PLAN)
    assert not outcome.ok
    assert "resumed other-sess" in outcome.reason and "planned sess-1" in outcome.reason
    assert fake.now < restart.RESUME_HOLD + 3


def test_r6_a_held_match_with_the_input_box_is_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, OK_SCRIPT)
    assert restart.restart(PLAN).ok
    assert fake.now >= restart.RESUME_HOLD


def test_r6_no_input_box_is_not_a_match(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, {**OK_SCRIPT, "pane read": [{"raw": "loading..."}]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "resume-timeout")
    assert 90 <= fake.now < 92


def test_r6_the_send_text_fallback_reads_no_false_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The typed command registers late: the pane is unlisted until claude is in front."""
    plan = restart.Plan("w2:p9", None, "sess-1", "/home/user/proj", ())
    unlisted = _agents()
    fake = _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "pane process-info": [CLAUDE_UP, SHELL_ONLY, SHELL_ONLY, CLAUDE_UP],
            "agent list": [unlisted, unlisted, _back(name=None)],
        },
    )
    assert restart.restart(plan).ok
    assert "agent start" not in fake.verbs()


def test_r7_each_failure_names_its_own_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(
        monkeypatch,
        {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [BACKGROUND_DIALOG]},
    )
    outcome = restart.restart(PLAN)
    assert outcome.reason == "exit-background-work"
    assert outcome.resume is None
    assert "wait" in outcome.hint and "fr-herdr restart-idle --yes" in outcome.hint
    _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "pane process-info": [_json("process-info-exited.json")],
            "pane read": [BACKGROUNDED],
        },
    )
    assert restart.restart(PLAN).resume == f"command claude attach {BACKGROUND_ID}"
    _install(monkeypatch, {**OK_SCRIPT, "pane read": [{"raw": "loading..."}]})
    assert restart.restart(PLAN).resume == "command claude --model m --resume sess-1"
    _install(monkeypatch, {**OK_SCRIPT, "agent list": [_back(session="other")]})
    assert restart.restart(PLAN).resume == "command claude --model m --resume sess-1"


# --- restart_idle ----------------------------------------------------------------


@pytest.fixture(autouse=True)
def _native_pane_locks(native_herdr_cache):
    """Keep descriptor/lock fixtures off filesystems that silently ignore flock."""


def _world(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    panes: dict[str, str],
    pids: dict[str, Any] | None = None,
    **script: Any,
) -> FakeHerdr:
    """Claude panes `panes` (pane id -> screen fixture), each idle, session `s-<pane>`,
    transcripts present, cwd /home/user/proj; every restart succeeds unless scripted."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    # every claude process an hour old unless a test says otherwise (R3's age check)
    monkeypatch.setattr(restart, "_process_age", lambda pid, **kw: 3600.0)
    slug = tmp_path / "projects" / "-home-user-proj"
    slug.mkdir(parents=True)
    agents = []
    for pane in panes:
        (slug / f"s-{pane}.jsonl").write_text("{}\n")
        agents.append(
            _agent(
                pane_id=pane, agent_session={"value": f"s-{pane}"}, tab_id=f"t-{pane}", name=None
            )
        )
    # OpenCode now has its own managed restart path; codex remains unrelated.
    agents.append({"agent": "codex", "agent_status": "idle", "pane_id": "w9:p1"})
    monkeypatch.setenv("HERDR_SOCKET_PATH", str(tmp_path / "server.sock"))
    state: dict[str, set[str]] = {"left": set(), "back": set()}  # claude exited / relaunched

    def process_info(args: list[str]) -> dict[str, Any]:
        pane = args[3]
        if pane in state["left"] and pane not in state["back"]:
            return SHELL_ONLY
        info = _procs(["claude", "--resume", f"s-{pane}"])
        if pids and pane in pids:  # a per-pane claude pid (R3's age is read per process)
            info["result"]["process_info"]["foreground_processes"][0]["pid"] = pids[pane]
        return info

    def read(args: list[str]) -> dict[str, Any]:
        return {"raw": _screen(panes[args[2]])}

    def keys(args: list[str]) -> dict[str, Any]:
        if args[1] == "send-text" and args[3] == "/exit":
            state["left"].add(args[2])
        elif args[1] == "send-text" and args[3].startswith("command claude "):
            state["back"].add(args[2])
        return {}

    def start(args: list[str]) -> dict[str, Any]:
        state["back"].add(args[args.index("--pane") + 1])
        return {}

    def listing(args: list[str]) -> dict[str, Any]:
        return _agents(*agents)

    fake = _install(
        monkeypatch,
        {
            "agent list": [listing],
            "tab list": [
                {"result": {"tabs": [{"tab_id": f"t-{p}", "label": f"tab {p}"} for p in panes]}}
            ],
            "pane process-info": [process_info],
            "pane read": [read],
            "pane send-text": [keys],
            "pane send-keys": [{}],
            "agent start": [start],
            **script,
        },
    )
    return fake


def test_a_dry_run_sends_no_key_and_reports_every_pane(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(
        monkeypatch,
        tmp_path,
        {"a": "screen-empty.json", "b": "screen-suggestion.json", "c": "screen-draft.json"},
    )
    report = restart.restart_idle(yes=False, exclude=())
    assert [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines] == [
        ("a", "ok", "would restart"),
        ("b", "ok", "would restart"),
        ("c", "skip", "draft"),
    ]
    assert [ln.tab for ln in report.lines] == ["tab a", "tab b", "tab c"]
    assert fake.keys_sent() == [] and "agent start" not in fake.verbs()
    assert not report.failed
    assert report.summary() == "2 would restart, 1 skipped, 0 failed"


def test_one_failed_pane_does_not_stop_the_next_and_panes_go_serially(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json", "b": "screen-empty.json"})
    # pane a's exit shows the dialog (its read answers it), pane b restarts fine
    base_read = fake.script["pane read"][0]

    def read(args: list[str]) -> dict[str, Any]:
        return {"raw": DIALOG} if args[2] == "a" and fake.keys_sent() else base_read(args)

    fake.script["pane read"] = [read]

    def listing(args: list[str]) -> dict[str, Any]:
        return _agents(
            _agent(pane_id="a", agent_session={"value": "s-a"}, tab_id="t-a"),
            _agent(pane_id="b", agent_session={"value": "s-b"}, tab_id="t-b"),
        )

    fake.script["agent list"] = [listing]
    base_procs = fake.script["pane process-info"][0]
    fake.script["pane process-info"] = [
        lambda args: CLAUDE_UP if args[3] == "a" else base_procs(args)
    ]
    report = restart.restart_idle(yes=True, exclude=())
    assert [(ln.pane_id, ln.verdict) for ln in report.lines] == [("a", "fail"), ("b", "ok")]
    assert report.failed
    assert report.lines[0].detail == "exit-dialog"
    assert report.lines[0].resume == CD + "command claude --resume s-a"
    sent = [c[2] for c in fake.keys_sent()]
    assert sent == ["a", "a", "b", "b", "b", "b"]  # /exit+enter for a, then all of b


def test_the_callers_pane_non_claude_panes_and_excluded_panes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _world(
        monkeypatch,
        tmp_path,
        {"a": "screen-empty.json", "b": "screen-empty.json", "c": "screen-empty.json"},
    )
    monkeypatch.setenv("HERDR_PANE_ID", "a")
    report = restart.restart_idle(yes=False, exclude=("c",))
    assert [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines] == [
        ("a", "skip", "self"),
        ("b", "ok", "would restart"),
        ("c", "skip", "excluded"),
    ]


# --- review round (p1-r1 .. p1-r11) -------------------------------------------------


def test_r1_a_pane_that_turned_working_during_earlier_restarts_is_not_sent_exit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json", "b": "screen-empty.json"})
    base = fake.script["agent list"][0]

    def listing(args: list[str]) -> dict[str, Any]:
        agents = copy.deepcopy(base(args))  # each answer is its own snapshot
        if any(c[:3] == ["pane", "send-text", "a"] for c in fake.calls):  # a is restarting
            for agent in agents["result"]["agents"]:
                if agent["pane_id"] == "b":
                    agent["agent_status"] = "working"
        return agents

    fake.script["agent list"] = [listing]
    report = restart.restart_idle(yes=True, exclude=())
    assert [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines] == [
        ("a", "ok", ""),
        ("b", "skip", "status working"),
    ]
    assert all(c[2] != "b" for c in fake.keys_sent())


def test_r1_a_pane_gone_by_its_turn_is_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json"})
    base = fake.script["agent list"][0]
    calls = {"n": 0}

    def listing(args: list[str]) -> dict[str, Any]:
        calls["n"] += 1
        agents = base(args)
        return agents if calls["n"] == 1 else _agents()

    fake.script["agent list"] = [listing]
    report = restart.restart_idle(yes=True, exclude=())
    assert [(ln.verdict, ln.detail) for ln in report.lines] == [("skip", "gone")]
    assert fake.keys_sent() == []


def _boxed(*input_lines: str) -> str:
    rule = "\x1b[0m\x1b[38;2;136;136;136m" + "─" * 20 + "\x1b[0m\r\n"
    return "conversation\r\n" + rule + "\r\n".join(input_lines) + "\r\n" + rule + "  status\r\n"


def test_r2_an_sgr_prefixed_prompt_is_found_and_a_screen_with_no_prompt_is_skipped() -> None:
    styled = _boxed("\x1b[0m\x1b[1m❯\xa0\x1b[0mtyped words")
    assert restart.has_prompt(styled) and restart.has_draft(styled)
    assert _reason(_classify(screen=styled)) == "draft"
    # an overlay: no input box at all, only a history echo of an earlier message
    overlay = "\x1b[0m\x1b[1m❯\xa0\x1b[0mold message\r\n  ◯ pick one\r\n"
    assert not restart.has_prompt(overlay)
    assert _reason(_classify(screen=overlay)) == "no-prompt"
    assert _reason(_classify(screen="")) == "no-prompt"
    # the live fixtures all have a box, and the history echo in screen-background is no prompt
    for name in ("screen-empty.json", "screen-suggestion.json", "screen-background.json"):
        assert restart.has_prompt(_screen(name)), name


def test_r3_a_multiline_draft_is_found_wherever_the_text_sits() -> None:
    live = _screen("screen-draft-multiline.json")  # captured: empty first line, text below
    assert restart.has_draft(live)
    assert _reason(_classify(screen=live)) == "draft"
    assert restart.has_draft(_boxed("❯\xa0", "  second line"))
    # faint continuation (a wrapped suggestion) is still not a draft
    assert not restart.has_draft(_boxed("❯\xa0\x1b[0m\x1b[2mfirst half", "  second half\x1b[0m"))


def test_r7_a_lone_background_subagent_is_caught_by_its_panel_row() -> None:
    live = _screen("screen-subagent.json")  # captured while one subagent ran: `← 1 agent`
    assert "← 1 agent" in live and "◯" in live
    assert restart.has_background_work(live)
    assert _reason(_classify(screen=live)) == "background-work"
    # herdr reported `working` for that pane for the whole run, so the status guard holds too
    assert _reason(_classify(agent=_agent(agent_status="working"), screen=live)) == (
        "status working"
    )


def test_r5_a_failure_that_is_not_a_herdr_error_is_a_pane_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json", "b": "screen-empty.json"})
    real = Path.is_file

    def is_file(self: Path) -> bool:
        if self.name == "s-a.jsonl":
            raise PermissionError("denied")
        return real(self)

    monkeypatch.setattr(Path, "is_file", is_file)
    report = restart.restart_idle(yes=True, exclude=())
    assert [(ln.pane_id, ln.verdict) for ln in report.lines] == [("a", "skip"), ("b", "ok")]
    assert "unreadable" in report.lines[0].detail and "denied" in report.lines[0].detail
    assert fake.keys_sent()[0][2] == "b"


def test_r5_a_non_herdr_error_after_exit_keeps_the_resume_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(monkeypatch, {**OK_SCRIPT, "agent start": [OSError("boom")]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "agent start: boom")
    assert outcome.resume == "command claude --model m --resume sess-1"


def test_r5_run_herdr_always_returns_a_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    from fr_herdr import _herdr

    def answer(text: str) -> None:
        def run(*_a: Any, **_k: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess([], 0, stdout=text, stderr="")

        monkeypatch.setattr(_herdr.subprocess, "run", run)

    for text in ("123", "[1, 2]", '"x"', "null", "plain text"):
        answer(text)
        assert _herdr._run_herdr(["pane", "read", "p"]) == {"raw": text}
    answer('{"result": {}}')
    assert _herdr._run_herdr(["x"]) == {"result": {}}


def test_r4_the_named_start_is_retried_while_the_pane_shell_is_not_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    busy = HerdrError("pane busy", code="agent_pane_busy")
    fake = _install(monkeypatch, {**OK_SCRIPT, "agent start": [busy, busy, {}]})
    assert restart.restart(PLAN).ok
    assert fake.verbs().count("agent start") == 3
    assert fake.sleeps.count(2.0) == 2


def test_r4_a_pane_that_stays_busy_fails_after_the_tries_and_other_refusals_do_not_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr_herdr import _herdr

    busy = HerdrError("pane busy", code="agent_pane_busy")
    fake = _install(monkeypatch, {**OK_SCRIPT, "agent start": [busy]})
    outcome = restart.restart(PLAN)
    assert fake.verbs().count("agent start") == _herdr.PANE_BUSY_TRIES
    assert outcome.reason.startswith("agent start: ") and outcome.resume
    other = HerdrError("blocked", code="agent_not_ready")
    fake = _install(monkeypatch, {**OK_SCRIPT, "agent start": [other]})
    assert not restart.restart(PLAN).ok and fake.verbs().count("agent start") == 1


def test_r8_a_stale_agent_list_entry_is_not_a_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    # `agent list` still shows the pre-exit registration, but nothing runs claude
    _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, SHELL_ONLY]})
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "resume-timeout")


def _procs_at(cwd: str, *argvs: list[str]) -> dict[str, Any]:
    info = _procs(*argvs)
    for proc in info["result"]["process_info"]["foreground_processes"]:
        proc["cwd"] = cwd
    return info


def test_r9_a_shell_in_another_directory_is_sent_back_before_the_relaunch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    elsewhere = _procs_at("/home/user/elsewhere", ["-zsh"])
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, elsewhere, CLAUDE_UP]}
    )
    assert restart.restart(PLAN).ok
    assert fake.keys_sent()[2:] == [
        ["pane", "send-text", "w2:p9", "cd /home/user/proj"],
        ["pane", "send-keys", "w2:p9", "enter"],
    ]
    assert fake.verbs().index("agent start") > 3  # the named start follows the cd


def test_r9_the_resume_line_carries_the_cd_unless_the_shell_is_known_to_be_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = HerdrError("agent_not_ready", code="x")
    elsewhere = _procs_at("/home/user/elsewhere", ["-zsh"])
    _install(
        monkeypatch,
        {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, elsewhere], "agent start": [other]},
    )
    assert (
        restart.restart(PLAN).resume
        == "cd /home/user/proj && command claude --model m --resume sess-1"
    )
    _install(monkeypatch, {**OK_SCRIPT, "agent start": [other]})
    assert restart.restart(PLAN).resume == "command claude --model m --resume sess-1"
    plan = restart.Plan("w2:p9", None, "sess-1", "/home/user/my proj", ())
    # claude left but the shell is not in front: the by-hand line is still handed over
    _install(monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP, _procs(["node", "x"])]})
    assert (
        restart.restart(plan).resume == "cd '/home/user/my proj' && command claude --resume sess-1"
    )


def test_r10_tab_list_shape_is_a_live_capture() -> None:
    tabs = _load("tab-list.json")["result"]["tabs"]
    assert tabs and all({"tab_id", "label", "workspace_id"} <= set(t) for t in tabs)
    assert not any("/Users/" in str(t["label"]) for t in tabs)


def test_r10_restart_idle_labels_each_pane_from_the_captured_tab_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json"})
    tabs = _load("tab-list.json")["result"]["tabs"]
    chosen = next(t for t in tabs if t["label"].startswith("derio-net/"))
    fake.script["tab list"] = [_load("tab-list.json")]
    base = fake.script["agent list"][0]

    def listing(args: list[str]) -> dict[str, Any]:
        agents = base(args)
        agents["result"]["agents"][0]["tab_id"] = chosen["tab_id"]
        return agents

    fake.script["agent list"] = [listing]
    report = restart.restart_idle(yes=False, exclude=())
    assert report.lines[0].tab == chosen["label"]


def test_a_restart_that_lost_the_name_says_so_in_its_line_and_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """batch-driver-truth R7 (review p3-r2): the reason reaches the operator, not only the
    Outcome: the pane's line carries it and the summary counts it."""
    _world(monkeypatch, tmp_path, {"a": "screen-empty.json"})
    monkeypatch.setattr(
        restart,
        "restart",
        lambda plan: restart.Outcome(plan.pane_id, True, "restarted; name not restored: refused"),
    )
    report = restart.restart_idle(yes=True, exclude=())
    (line,) = [ln for ln in report.lines if ln.verdict == "ok"]
    assert "(name not restored: refused)" in line.render()
    assert report.summary().endswith("1 name(s) not restored")


def test_a_plain_restart_line_carries_no_note() -> None:
    line = restart.PaneLine("a", "t", "ok", "would restart")
    assert line.render() == "ok  a  t"
    assert restart.RestartReport(lines=[line], dry_run=True).summary() == (
        "1 would restart, 0 skipped, 0 failed"
    )


# --- batch-driver-truth l-errors-r3 / l-tests-r6: `_restore_name`'s edge paths --------


def test_a_plan_with_no_name_sends_no_rename(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, {**OK_SCRIPT, "agent list": [_back(name=None)]})
    plan = restart.Plan("w2:p9", None, "sess-1", "/home/user/proj", ())
    assert restart.restart(plan) == restart.Outcome("w2:p9", True, "restarted", None)
    assert "agent rename" not in fake.verbs()


TAKEN = HerdrError("agent name b-demo-1234 is already used", code="agent_name_taken")


@pytest.mark.parametrize(
    ("listing", "why"),
    [
        ({"result": None}, "herdr agent list returned no list of agents"),
        ({"result": {"agents": None}}, "herdr agent list returned no list of agents"),
        (_agents("junk"), "pane w2:p9 not listed"),  # type: ignore[arg-type]
        (_agents(), "pane w2:p9 not listed"),
        (RuntimeError("listing exploded"), "listing exploded"),
        (HerdrError("server gone"), "server gone"),
    ],
)
def test_a_listing_that_names_no_pane_is_a_note_and_never_a_raise(
    monkeypatch: pytest.MonkeyPatch, listing: Any, why: str
) -> None:
    """l-errors-r3: whatever `agent list` answers after the resume, `restart` returns an ok
    Outcome whose reason says the name was not restored, and sends no rename."""
    fake = _install(
        monkeypatch,
        {**OK_SCRIPT, "agent start": [TAKEN], "agent list": [*[_back(name=None)] * 6, listing]},
    )
    outcome = restart.restart(PLAN)
    assert outcome.ok is True
    assert outcome.reason == f"restarted; name not restored: {why}"
    assert "agent rename" not in fake.verbs()


def test_a_refused_rename_reaches_the_summary_through_restart_idle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """l-tests-r6: a named pane comes back nameless (its name was taken), herdr refuses the
    rename, and `restart_idle`'s line and summary say so, with the real `restart`."""
    fake = _world(
        monkeypatch, tmp_path, {"a": "screen-empty.json"},
        **{"agent rename": [HerdrError("rename refused")]},
    )  # fmt: skip
    start = fake.script["agent start"][0]

    def taken(args: list[str]) -> Any:
        start(args)  # the pane is back, under no name
        return TAKEN

    fake.script["agent start"] = [taken]
    # before the /exit the pane carries its name; after it, the resumed agent has none
    exited = lambda: ["pane", "send-text", "a", "/exit"] in fake.calls  # noqa: E731

    def listing(args: list[str]) -> dict[str, Any]:
        return _agents(
            _agent(pane_id="a", agent_session={"value": "s-a"}, tab_id="t-a",
                   name=None if exited() else "b-demo-a")
        )  # fmt: skip

    fake.script["agent list"] = [listing]
    report = restart.restart_idle(yes=True, exclude=())
    (line,) = [ln for ln in report.lines if ln.pane_id == "a"]
    assert line.verdict == "ok" and "(name not restored: rename refused)" in line.render()
    assert report.summary() == "1 restarted, 0 skipped, 0 failed, 1 name(s) not restored"
    assert ["agent", "rename", "a", "b-demo-a"] in fake.calls


# --- review p1-r1..r4: what /exit did is read from this exit's screen only ------------------

RESUME_REPORT = "Resume this session with:\r\nclaude --resume sess-1\r\n"


def test_p1_r1_an_old_backgrounded_report_in_shell_history_does_not_beat_a_clean_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pane where an earlier session was backgrounded still shows that report; the last
    exit report on the screen is this exit's, and it says the session left cleanly. The
    stale screen is served on the poll where the shell is in front (l-tests-r1)."""
    stale = {"raw": _screen("screen-backgrounded.json") + RESUME_REPORT + "❯ \r\n"}
    fake = _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "pane process-info": [CLAUDE_UP, SHELL_ONLY, CLAUDE_UP],
            "pane read": [EMPTY_SCREEN, stale, EMPTY_SCREEN],
        },
    )
    outcome = restart.restart(PLAN)
    assert outcome.ok, outcome
    assert "agent start" in fake.verbs()


def test_p1_r1_a_newer_backgrounded_report_beats_an_older_clean_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The reverse: an older clean exit's report, then this exit's `backgrounded · <id>`."""
    newer = {"raw": RESUME_REPORT + _screen("screen-backgrounded.json")}
    fake = _install(
        monkeypatch,
        {
            **OK_SCRIPT,
            "pane process-info": [CLAUDE_UP, SHELL_ONLY],
            "pane read": [EMPTY_SCREEN, newer],
        },
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "moved-to-background")
    assert outcome.resume == f"command claude attach {BACKGROUND_ID}"
    assert "agent start" not in fake.verbs() and not _esc(fake)


def test_p1_r1_a_conversation_quoting_the_dialog_is_not_the_dialog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """While claude is in front with its input box, quoted dialog text is conversation."""
    quoted = {
        "raw": "Background work is running\r\n2. Move to background and exit\r\n"
        + _screen("screen-empty.json")
    }
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [quoted]}
    )
    outcome = restart.restart(PLAN)
    assert outcome.reason == "exit-timeout (claude still in front)"
    assert not _esc(fake)


def test_p1_r2_the_dialog_needs_both_of_its_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    half = {"raw": "Background work is running\r\n  ❯ 1. Exit and stop tasks\r\n"}
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [half]}
    )
    assert restart.restart(PLAN).reason == "exit-timeout (claude still in front)"
    assert not _esc(fake)


def test_p1_r3_a_failed_esc_hands_over_no_command_only_the_esc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r1: the pane is still on Claude's dialog or background list, where Enter
    stops the work or opens another session: no command, only "press Esc, never Enter"."""

    def keys(args: list[str]) -> Any:
        return HerdrError("send failed") if args[3] == "esc" else {}

    for screen, kind in (
        (BACKGROUND_DIALOG, "exit-background-work"),
        (MOVED, "moved-to-background"),
    ):
        _install(
            monkeypatch,
            {
                **OK_SCRIPT,
                "pane send-keys": [keys],
                "pane process-info": [CLAUDE_UP],
                "pane read": [screen],
            },
        )
        outcome = restart.restart(PLAN)
        assert outcome.reason.startswith(f"{kind} (esc failed:"), outcome
        assert outcome.resume is None
        assert outcome.hint.startswith("press Esc in pane w2:p9 (never Enter)")


def test_p1_r4_a_styled_esc_key_name_still_offers_the_way_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    styled = {
        "raw": "Your session moved to the background · enter opens it · "
        "\x1b[1mesc\x1b[0m returns to it\r\n"
    }
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [styled]}
    )
    assert restart.restart(PLAN).reason == "moved-to-background"
    assert len(_esc(fake)) == 1


# --- lens review: the hold restarts, the hint reaches the report, the no-id recovery ------


def test_l_tests_r3_a_non_match_between_matches_restarts_the_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pane that drops its input box between two matches is not ok until a fresh run of
    matches spans RESUME_HOLD (deleting `held.clear()` makes this fail)."""
    reads: list[Any] = [EMPTY_SCREEN, EMPTY_SCREEN, EMPTY_SCREEN, {"raw": "loading..."}]
    reads += [EMPTY_SCREEN]
    fake = _install(monkeypatch, {**OK_SCRIPT, "pane read": reads})
    outcome = restart.restart(PLAN)
    assert outcome.ok
    # the exit poll is read 0; resume reads 1-2 match (t=0,1), read 3 breaks it (t=2),
    # the run starts again at read 4 (t=3), so ok only once t >= 3 + RESUME_HOLD
    assert fake.now >= 3 + restart.RESUME_HOLD


def test_l_tests_r4_restart_idle_folds_the_hint_into_the_line_and_the_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The real `restart_idle` carries a hint-only failure's recovery into its line, and
    the runner's summary passes it to the driver unchanged."""
    from fr_herdr.runner import HerdrRunner

    _world(monkeypatch, tmp_path, {"a": "screen-empty.json"})
    busy = restart.Outcome("a", False, "exit-background-work", None, restart._BUSY_HINT)
    monkeypatch.setattr(restart, "restart", lambda plan: busy)
    report = restart.restart_idle(yes=True, exclude=())
    line = next(ln for ln in report.lines if ln.pane_id == "a")
    assert line.detail == f"exit-background-work; {restart._BUSY_HINT}"
    assert line.resume is None
    summary = HerdrRunner.from_env().restart_idle()
    assert ("a", f"exit-background-work; {restart._BUSY_HINT}") in summary.failed


def test_l_tests_r5_a_moved_screen_without_the_way_back_sends_no_esc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No "esc returns to it", no id: no key, and the exact recovery names claude agents."""
    moved = {"raw": "Your session moved to the background · enter opens it\r\n"}
    fake = _install(
        monkeypatch, {**OK_SCRIPT, "pane process-info": [CLAUDE_UP], "pane read": [moved]}
    )
    outcome = restart.restart(PLAN)
    assert (outcome.ok, outcome.reason) == (False, "moved-to-background")
    assert outcome.resume is None and outcome.hint == restart._AGENTS_HINT
    assert not _esc(fake) and "agent start" not in fake.verbs()


# --- 2026-12-01-restart-fresh-sessions R3: a young process is never restarted -------


def _ps(stdout: str, code: int = 0) -> Any:
    def run(argv: list[str], **kw: Any) -> Any:
        assert argv[:3] == ["ps", "-o", "etime="] and argv[3:] == ["-p", "4242"]
        return subprocess.CompletedProcess(argv, code, stdout=stdout, stderr="")

    return run


@pytest.mark.parametrize(
    ("etime", "seconds"),
    [("05:07\n", 307.0), ("  01:02:03\n", 3723.0), ("2-01:02:03\n", 2 * 86400 + 3723.0)],
)
def test_process_age_parses_ps_etime(etime: str, seconds: float) -> None:
    assert restart._process_age(4242, run=_ps(etime)) == seconds


@pytest.mark.parametrize("bad", [_ps("", 0), _ps("05:07\n", 1), _ps("soon\n", 0)])
def test_process_age_is_none_when_ps_fails_or_says_nothing(bad: Any) -> None:
    assert restart._process_age(4242, run=bad) is None


def test_process_age_is_none_when_ps_cannot_run() -> None:
    def missing(argv: list[str], **kw: Any) -> Any:
        raise FileNotFoundError("ps")

    assert restart._process_age(4242, run=missing) is None


def test_a_young_process_is_fresh_and_an_unreadable_age_is_never_restarted() -> None:
    assert _reason(_classify(age=60.0, grace=600.0)) == "fresh"
    assert _reason(_classify(age=None, grace=600.0)) == "age unreadable"
    assert isinstance(_classify(age=None, grace=0.0), restart.Plan)
    assert isinstance(_classify(age=601.0, grace=600.0), restart.Plan)
    # checked right after no-process, before the transcript
    assert _reason(_classify(age=60.0, grace=600.0, transcript_exists=False)) == "fresh"
    assert _reason(_classify(argv=None, age=60.0, grace=600.0)) == "no-process"


def test_restart_idle_skips_a_young_pane_and_sends_it_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json", "b": "screen-empty.json"})
    ages = {100: 30.0}  # pane a's claude is the first process: pid 100

    monkeypatch.setattr(restart, "_process_age", lambda pid, **kw: ages.get(pid, 3600.0))
    report = restart.restart_idle(yes=True, exclude=(), grace=600.0)
    assert [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines] == [
        ("a", "skip", "fresh"),
        ("b", "skip", "fresh"),
    ]
    assert fake.keys_sent() == []


def test_restart_idle_spares_only_the_young_pane_when_pids_differ(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(
        monkeypatch, tmp_path, {"a": "screen-empty.json", "b": "screen-empty.json"},
        pids={"a": 201, "b": 202},
    )  # fmt: skip
    ages = {201: 30.0, 202: 3600.0}  # a: young, b: old
    monkeypatch.setattr(restart, "_process_age", lambda pid, **kw: ages[pid])
    report = restart.restart_idle(yes=False, exclude=(), grace=600.0)
    assert [(ln.pane_id, ln.verdict, ln.detail) for ln in report.lines] == [
        ("a", "skip", "fresh"),
        ("b", "ok", "would restart"),
    ]
    assert fake.keys_sent() == []


def test_a_claude_process_with_a_non_integer_pid_reads_age_unreadable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _world(monkeypatch, tmp_path, {"a": "screen-empty.json"}, pids={"a": "101"})
    asked: list[Any] = []
    monkeypatch.setattr(restart, "_process_age", lambda pid, **kw: asked.append(pid) or 3600.0)
    report = restart.restart_idle(yes=False, exclude=(), grace=600.0)
    assert [(ln.verdict, ln.detail) for ln in report.lines] == [("skip", "age unreadable")]
    assert asked == []  # ps is never asked about a pid that is not an integer


def test_a_process_exactly_as_old_as_the_grace_is_restarted_not_fresh() -> None:
    """The comparison is `age < grace`: the grace's own second is already old enough."""
    assert isinstance(_classify(age=600.0, grace=600.0), restart.Plan)
    assert _reason(_classify(age=599.0, grace=600.0)) == "fresh"


def test_restart_idle_reads_the_claude_process_pid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _world(monkeypatch, tmp_path, {"a": "screen-empty.json"})
    fake.script["pane process-info"] = [CLAUDE_UP]  # node mcp is pid 100, claude pid 101
    asked: list[int] = []

    def age(pid: int, **kw: Any) -> float:
        asked.append(pid)
        return 5.0

    monkeypatch.setattr(restart, "_process_age", age)
    report = restart.restart_idle(yes=True, exclude=())  # default grace: the constant
    assert [(ln.verdict, ln.detail) for ln in report.lines] == [("skip", "fresh")]
    assert set(asked) == {101}
    assert fake.keys_sent() == []
