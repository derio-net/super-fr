"""omp under herdr: dispatch, status, focus, message, close, adopt, restart, replacement and
recovery (spec 2026-12-15-omp-harness R17, R18, Design §G; plan journal omp-h7).

herdr is faked at each module's `_run_herdr` seam. Every answer about omp is built from the
captures under `tests/fixtures/herdr/omp/` (see its README): the agent list entry, the
`pane process-info` of a running and an exited omp, `agent send-keys ... C-c C-c`, and the
three `herdr integration status` outputs. Only the session uuid, pane and names are put in.
No herdr session is driven.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.protocols import ReplacementRequest
from fr_dispatch.testing import run_item
from fr_herdr import managed, omp, recovery, replacement, restart
from fr_herdr import runner as herdr_runner
from fr_herdr._herdr import HerdrError
from fr_herdr.runner import HerdrRunner, agent_name

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "herdr"
OMP = FIXTURES / "omp"
CWD = "/home/user/work/fixture-repo"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
ITEM = run_item("example-org/alpha", "batch-lifecycle").id
NAME = agent_name(ITEM)
SOURCE_PANE = "w1:p1"
TARGET_PANE = "w2:p1K"  # tab-create.json's root pane
RECORDED = "d4a90f1f-9e57-417c-afee-cdf9c1958761"  # the capture's own session uuid


def _json(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


class FakeHerdr:
    """One herdr server holding at most one omp pane; answers from the omp captures."""

    def __init__(self, *, integration: str = "current", pane: str = TARGET_PANE) -> None:
        self.calls: list[list[str]] = []
        self.integration = integration
        self.pane = pane
        self.tab = "w2:t1H"
        self.workspace = "w2"
        self.label = ITEM
        self.shell = True
        self.argv: list[str] = []
        self.name: str | None = None
        self.status = "idle"
        self.panes_exist = True

    def session(self) -> str | None:
        for flag in ("--session-id", "--restore"):
            if flag in self.argv:
                return self.argv[self.argv.index(flag) + 1]
        return None

    def agent(self) -> dict[str, Any]:
        entry: dict[str, Any] = copy.deepcopy(
            _json("omp/agent-list-idle.json")["result"]["agents"][0]
        )
        entry.update(
            pane_id=self.pane,
            tab_id=self.tab,
            workspace_id=self.workspace,
            name=self.name,
            agent_status=self.status,
        )
        path = entry["agent_session"]["value"]
        entry["agent_session"]["value"] = re.sub(r"_[0-9a-f-]{36}\.jsonl$", "", path) + (
            f"_{self.session()}.jsonl"
        )
        return entry

    def __call__(self, args: list[str], **_: Any) -> dict[str, Any]:
        self.calls.append(list(args))
        if args == ["integration", "status"]:
            text = (OMP / f"integration-status-{self.integration}.txt").read_text()
            return {"raw": text.strip()}
        if args[:2] == ["tab", "create"]:
            self.panes_exist = True
            return _json("tab-create.json")
        if args[:2] == ["tab", "list"]:
            tabs = (
                [
                    {
                        **_json("omp/tab-list-idle.json")["result"]["tabs"][0],
                        "label": self.label,
                        "tab_id": self.tab,
                        "workspace_id": self.workspace,
                        "agent_status": "idle" if self.shell else self.status,
                    }
                ]
                if self.panes_exist
                else []
            )
            return {"result": {"tabs": tabs, "type": "tab_list"}}
        if args[:2] == ["pane", "list"]:
            panes = (
                [{"pane_id": self.pane, "tab_id": self.tab, "workspace_id": self.workspace}]
                if self.panes_exist
                else []
            )
            return {"result": {"panes": panes}}
        if args[:2] == ["workspace", "list"]:
            return {"result": {"workspaces": [{"workspace_id": self.workspace, "label": None}]}}
        if args[:2] == ["agent", "list"]:
            agents = [] if self.shell or not self.panes_exist else [self.agent()]
            return {"result": {"agents": agents, "type": "agent_list"}}
        if args[:2] == ["agent", "start"]:
            assert args[args.index("--kind") + 1] == "omp"
            self.shell = False
            self.name = args[2]
            self.pane = args[args.index("--pane") + 1]
            self.argv = ["omp", *args[args.index("--") + 1 :]]
            return {}
        if args[:2] == ["agent", "send-keys"]:
            if args[3:] == ["C-c", "C-c"]:
                self.shell = True
            return _json("omp/send-keys-exit.json")
        if args[:2] == ["pane", "process-info"]:
            if self.shell:
                info = _json("omp/process-info-exited.json")
                info["result"]["process_info"]["foreground_processes"][0]["cwd"] = CWD
                return info
            info = _json("omp/process-info-restore.json")
            proc = info["result"]["process_info"]["foreground_processes"][0]
            proc.update(argv=list(self.argv), cwd=CWD, cmdline=" ".join(self.argv))
            return info
        if args[:2] == ["agent", "prompt"]:
            self.status = "working"
            return {}
        if args[:2] == ["agent", "rename"]:
            self.name = args[3]
            return {}
        return {}

    def heads(self) -> list[list[str]]:
        return [c[:2] for c in self.calls]


@pytest.fixture
def herdr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, native_herdr_cache: Path) -> FakeHerdr:
    fake = FakeHerdr()
    for module in (herdr_runner, omp, replacement, recovery, restart):
        monkeypatch.setattr(module, "_run_herdr", fake)
    monkeypatch.setattr(herdr_runner.shutil, "which", lambda name: "/usr/local/bin/herdr")
    monkeypatch.setattr(herdr_runner, "stable_checkout", lambda path: path)
    monkeypatch.setattr(replacement, "stable_checkout", lambda path: path)
    monkeypatch.setattr(recovery, "stable_checkout", lambda path: path)
    monkeypatch.setattr(omp, "_sleep", lambda s: None)
    monkeypatch.setattr(herdr_runner, "_sleep", lambda s: None)
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_WORKSPACE_ID", "w2")
    monkeypatch.setenv("HERDR_PANE_ID", "w0:caller")
    monkeypatch.setenv("HERDR_SOCKET_PATH", str(tmp_path / "server.sock"))
    return fake


def _item(**kw: Any) -> Any:
    kw.setdefault("harness", "omp")
    kw.setdefault("model", "anthropic/x")
    return run_item("example-org/alpha", "batch-lifecycle", checkout=CWD, **kw)


def _descriptor(pane: str, *, session: str | None = RECORDED, **kw: Any) -> managed.Descriptor:
    d = managed.Descriptor(
        server=managed.server_identity(),
        pane=pane,
        name=NAME,
        item=ITEM,
        role="batch",
        branch="feat/batch-lifecycle",
        checkout=CWD,
        model=kw.pop("model", "anthropic/old"),
        harness="omp",
        session=session,
        **kw,
    )
    managed.save(d)
    return d


def _running(fake: FakeHerdr, d: managed.Descriptor, *, restored: bool = False) -> None:
    """The fake as a captured omp running under *d* (launched with --session-id)."""
    fake.pane, fake.name, fake.shell = d.pane, d.name, False
    flag = "--restore" if restored else "--session-id"
    fake.argv = ["omp", flag, str(d.session), "--model", d.model]


# ---------------------------------------------------------------- the captures


def test_integration_status_captures_name_the_three_omp_states() -> None:
    lines = {
        state: next(
            line
            for line in (OMP / f"integration-status-{state}.txt").read_text().splitlines()
            if line.startswith("omp:")
        )
        for state in ("current", "not-installed", "outdated")
    }
    assert lines["current"].startswith("omp: current (v10)")
    assert lines["not-installed"].startswith("omp: not installed")
    assert lines["outdated"].startswith("omp: outdated (v9 < v10)")


@pytest.mark.parametrize(
    ("state", "refused"), [("current", False), ("not-installed", True), ("outdated", True)]
)
def test_the_integration_gate_reads_herdrs_status(state: str, refused: bool) -> None:
    fake = FakeHerdr(integration=state)
    reason = omp.integration_refusal(fake)
    assert fake.calls == [["integration", "status"]]
    assert (reason is not None) == refused
    if refused:
        assert reason is not None and "herdr integration install omp" in reason


def test_an_unreadable_integration_status_refuses() -> None:
    def broken(args: list[str], **_: Any) -> dict[str, Any]:
        raise HerdrError("herdr integration failed: boom")

    reason = omp.integration_refusal(broken)
    assert reason is not None and "herdr integration install omp" in reason
    assert omp.integration_refusal(lambda args, **_: {"raw": "pi: current (v3) (/x)"})


def test_the_session_id_is_read_from_herdrs_captured_session_path() -> None:
    agent = _json("omp/agent-list-idle.json")["result"]["agents"][0]
    assert omp.session_of(agent) == RECORDED
    no_integration = _json("omp/agent-start-no-integration.json")["result"]["agent"]
    assert omp.session_of(no_integration) is None


def test_the_relaunch_argv_is_one_function() -> None:
    assert omp.start_args("u", "p/m") == ["--session-id", "u", "--model", "p/m"]
    assert omp.restore_args("u", "p/m") == ["--restore", "u", "--model", "p/m"]


# -------------------------------------------------------------------- dispatch


def test_an_omp_item_is_dispatchable(herdr: FakeHerdr) -> None:
    assert herdr_runner.HARNESSES["omp"].kind == "omp"
    assert HerdrRunner.from_env().can_dispatch(_item())


def test_dispatch_starts_omp_on_a_uuid_fr_chose_and_records_it(herdr: FakeHerdr) -> None:
    item = _item(brief="/fr-goal omp batch")

    handle = HerdrRunner.from_env().dispatch(item)

    assert herdr.calls[0] == ["integration", "status"]
    start = next(c for c in herdr.calls if c[:2] == ["agent", "start"])
    session = start[start.index("--session-id") + 1]
    assert UUID.match(session)
    assert start == [
        "agent", "start", NAME, "--kind", "omp", "--pane", TARGET_PANE,
        "--", "--session-id", session, "--model", "anthropic/x",
    ]  # fmt: skip
    prompt = herdr.calls[-1]
    assert prompt[:4] == ["agent", "prompt", NAME, "/fr-goal omp batch"]
    d = managed.load(handle)
    assert d is not None
    assert (d.harness, d.session, d.model, d.checkpoint) == (
        "omp",
        session,
        "anthropic/x",
        "active",
    )


@pytest.mark.parametrize("state", ["not-installed", "outdated"])
def test_dispatch_refuses_before_any_tab_without_herdrs_omp_integration(
    herdr: FakeHerdr, state: str
) -> None:
    herdr.integration = state
    with pytest.raises(HerdrError, match="herdr integration install omp"):
        HerdrRunner.from_env().dispatch(_item())
    assert herdr.calls == [["integration", "status"]]


def test_dispatch_refuses_an_unqualified_omp_model_before_any_herdr_call(
    herdr: FakeHerdr,
) -> None:
    with pytest.raises(HerdrError, match="provider/model"):
        HerdrRunner.from_env().dispatch(_item(model="claude-haiku-4-5"))
    assert herdr.calls == []


def test_an_omp_stalled_prompt_is_never_retried_with_enter(
    herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stalled(args: list[str], **_: Any) -> dict[str, Any]:
        herdr.calls.append(list(args))
        raise HerdrError("stalled", code="agent_prompt_stalled")

    monkeypatch.setattr(herdr_runner, "_run_herdr", stalled)
    with pytest.raises(HerdrError, match="omp prompt uptake stalled"):
        herdr_runner._submit(NAME, "brief", harness="omp")
    assert [c[:2] for c in herdr.calls] == [["agent", "prompt"]]


# ------------------------------------------- status, focus, message, close, adopt


def test_status_focus_message_and_close_work_for_an_omp_session(herdr: FakeHerdr) -> None:
    runner = HerdrRunner.from_env()
    item = _item()
    runner.dispatch(item)
    herdr.status = "working"
    assert runner.session_statuses([item]) == {item.id: "working"}
    herdr.status = "idle"
    assert runner.session_statuses([item]) == {item.id: "idle"}
    assert runner.focus(item)
    herdr.calls.clear()
    runner.message(item, "Merge conflict on batch lifecycle: head abc1234, conflicts with x")
    assert herdr.calls[-1] == [
        "agent",
        "prompt",
        TARGET_PANE,
        "Merge conflict on batch lifecycle: head abc1234, conflicts with x",
    ]
    herdr.status = "idle"
    assert runner.close(item) == "closed"


def test_list_sessions_describe_and_adopt_map_herdrs_omp_kind(herdr: FakeHerdr) -> None:
    herdr.shell, herdr.name, herdr.label = False, "fr-omp-probe", "1 · omp"
    herdr.argv = ["omp", "--session-id", RECORDED, "--model", "anthropic/x"]
    runner = HerdrRunner.from_env()
    target = runner.describe(herdr.tab)
    assert target is not None
    assert (target.harness, target.agent, target.cwd) == ("omp", "fr-omp-probe", CWD)
    assert target.session is not None and RECORDED in target.session
    assert runner.adopt(_item(), herdr.tab) == herdr.tab
    assert ["tab", "rename", herdr.tab, ITEM] in herdr.calls
    assert ["agent", "rename", "fr-omp-probe", NAME] in herdr.calls


# --------------------------------------------------------------------- restart


def test_restart_idle_exits_omp_and_restores_the_recorded_session(herdr: FakeHerdr) -> None:
    d = _descriptor(TARGET_PANE, model="anthropic/current")
    _running(herdr, d)

    report = restart.restart_idle(yes=True, omp_discard_drafts=True)

    assert [line.verdict for line in report.lines] == ["ok"], report.lines
    assert ["integration", "status"] in herdr.calls
    assert ["agent", "send-keys", NAME, "C-c", "C-c"] in herdr.calls
    start = next(c for c in herdr.calls if c[:2] == ["agent", "start"])
    assert start == [
        "agent", "start", NAME, "--kind", "omp", "--pane", TARGET_PANE,
        "--", "--restore", RECORDED, "--model", "anthropic/current",
    ]  # fmt: skip
    assert not any(c[:2] == ["agent", "prompt"] for c in herdr.calls)
    after = managed.load(TARGET_PANE)
    assert after is not None and (after.checkpoint, after.session) == ("active", RECORDED)


def test_restart_idle_dry_run_sends_nothing(herdr: FakeHerdr) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    report = restart.restart_idle(yes=False, omp_discard_drafts=True)
    assert [line.verdict for line in report.lines] == ["ok"]
    assert not any(c[:2] in (["agent", "send-keys"], ["agent", "start"]) for c in herdr.calls)


@pytest.mark.parametrize("recorded", [False, True])
def test_restart_refuses_an_omp_session_with_no_recorded_uuid_before_any_pane_call(
    herdr: FakeHerdr, recorded: bool
) -> None:
    if recorded:
        _descriptor(TARGET_PANE, session=None)
    herdr.shell, herdr.name = False, NAME
    herdr.argv = ["omp", "--session-id", RECORDED, "--model", "anthropic/old"]

    report = restart.restart_idle(yes=True, omp_discard_drafts=True)

    (line,) = report.lines
    assert line.verdict == "skip"
    assert "omp" in line.detail and TARGET_PANE in line.detail
    assert "no recorded session id" in line.detail
    assert herdr.heads() == [["agent", "list"], ["tab", "list"]]


def test_restart_refuses_without_herdrs_omp_integration(herdr: FakeHerdr) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    herdr.integration = "not-installed"
    (line,) = restart.restart_idle(yes=True, omp_discard_drafts=True).lines
    assert line.verdict == "skip" and "herdr integration install omp" in line.detail
    assert not any(c[:2] in (["agent", "send-keys"], ["agent", "start"]) for c in herdr.calls)


def test_restart_skips_a_working_omp_session(herdr: FakeHerdr) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    herdr.status = "working"
    (line,) = restart.restart_idle(yes=True, omp_discard_drafts=True).lines
    assert line.verdict == "skip"
    assert not any(c[:2] == ["agent", "send-keys"] for c in herdr.calls)


@pytest.mark.parametrize("yes", [True, False])
def test_restart_idle_skips_every_omp_pane_without_the_opt_in(herdr: FakeHerdr, yes: bool) -> None:
    """R18: fr cannot see a draft in omp's input box, and C-c C-c clears it."""
    _running(herdr, _descriptor(TARGET_PANE))
    (line,) = restart.restart_idle(yes=yes).lines
    assert (line.verdict, line.pane_id) == ("skip", TARGET_PANE)
    assert line.detail.startswith("omp draft not observable")
    assert herdr.heads() == [["agent", "list"], ["tab", "list"]]


def test_the_drivers_restart_leaves_omp_panes_untouched(
    herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wave driver's post_merge restart (`HerdrRunner.restart_idle`) never opts in."""
    _running(herdr, _descriptor(TARGET_PANE))

    def never(*a: Any, **k: Any) -> Any:
        raise AssertionError("the driver path restarted an omp pane")

    monkeypatch.setattr(omp, "restart_pane", never)
    summary = HerdrRunner.from_env().restart_idle()
    assert (summary.ok, summary.skipped, summary.failed) == (0, 1, ())
    assert herdr.heads() == [["agent", "list"], ["tab", "list"]]
    d = managed.load(TARGET_PANE)
    assert d is not None and d.checkpoint == "active"


def test_a_restored_session_that_resumes_its_turn_is_not_a_failed_restart(
    herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _descriptor(TARGET_PANE, model="anthropic/current")
    _running(herdr, d)
    real = FakeHerdr.__call__

    def resumes(self: FakeHerdr, args: list[str], **kw: Any) -> dict[str, Any]:
        out = real(self, args, **kw)
        if args[:2] == ["agent", "start"]:
            self.status = "working"
        return out

    monkeypatch.setattr(FakeHerdr, "__call__", resumes)
    (line,) = restart.restart_idle(yes=True, omp_discard_drafts=True).lines
    assert line.verdict == "ok", line
    assert not any(c[:2] == ["agent", "prompt"] for c in herdr.calls)
    after = managed.load(TARGET_PANE)
    assert after is not None and after.checkpoint == "active"


# ----------------------------------------------------------------- replacement


def _request(**kw: Any) -> ReplacementRequest:
    base = ReplacementRequest(
        ITEM, TARGET_PANE, NAME, "feat/batch-lifecycle", CWD,
        "omp", "anthropic/old", "omp", "anthropic/new", "a1",
    )  # fmt: skip
    kw.setdefault("discard_omp_draft", True)
    return replace(base, **kw)


def test_replacement_restores_the_session_on_the_new_model(herdr: FakeHerdr) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    op = replacement.Operation(_request())

    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        assert result.ok, result
        op.activate(success=True)

    assert herdr.calls[0] == ["integration", "status"]
    assert ["agent", "send-keys", NAME, "C-c", "C-c"] in herdr.calls
    start = next(c for c in herdr.calls if c[:2] == ["agent", "start"])
    assert start[-4:] == ["--restore", RECORDED, "--model", "anthropic/new"]
    assert not any(c[:2] == ["agent", "prompt"] for c in herdr.calls)
    d = managed.load(TARGET_PANE)
    assert d is not None
    assert (d.harness, d.model, d.old_harness, d.old_model, d.session, d.checkpoint) == (
        "omp",
        "anthropic/new",
        "omp",
        "anthropic/old",
        RECORDED,
        "active",
    )


def test_replacement_refuses_an_omp_source_without_the_draft_acknowledgement(
    herdr: FakeHerdr,
) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    op = replacement.Operation(_request(discard_omp_draft=False))
    with pytest.raises(managed.ManagedError, match="--discard-omp-draft"):
        op.inspect()
    assert herdr.calls == []


def test_a_replacement_of_a_hold_session_sends_the_hold_brief_through_the_checkpoints(
    herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    _running(herdr, _descriptor(TARGET_PANE, recovery_hold=True))
    monkeypatch.setattr(managed, "recovery_cursor", lambda d: (Path(CWD), _CURSOR))
    seen = _checkpoint_at_prompt(herdr, monkeypatch, TARGET_PANE)
    op = replacement.Operation(_request())
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        assert result.ok, result
    (prompt,) = [c for c in herdr.calls if c[:2] == ["agent", "prompt"]]
    assert prompt[3].startswith("HOLD")
    assert seen == ["submission-started"]


def test_replacement_refuses_an_omp_session_with_no_uuid_before_any_herdr_call(
    herdr: FakeHerdr,
) -> None:
    _descriptor(TARGET_PANE, session=None)
    op = replacement.Operation(_request())
    with pytest.raises(managed.ManagedError, match=rf"omp session .*{TARGET_PANE}.*no recorded"):
        op.inspect()
    assert herdr.calls == []


def test_replacement_refuses_an_unmanaged_omp_session_before_any_herdr_call(
    herdr: FakeHerdr,
) -> None:
    op = replacement.Operation(_request())
    with pytest.raises(managed.ManagedError, match="no recorded session id"):
        op.inspect()
    assert herdr.calls == []


def test_replacement_refuses_without_herdrs_omp_integration(herdr: FakeHerdr) -> None:
    _running(herdr, _descriptor(TARGET_PANE))
    herdr.integration = "not-installed"
    with pytest.raises(managed.ManagedError, match="herdr integration install omp"):
        replacement.Operation(_request()).inspect()
    assert herdr.calls == [["integration", "status"]]


@pytest.mark.parametrize(
    ("old", "new", "model"), [("claude", "omp", "anthropic/new"), ("omp", "opencode", "o/n")]
)
def test_replacement_into_or_out_of_omp_is_refused(
    herdr: FakeHerdr, old: str, new: str, model: str
) -> None:
    with pytest.raises(managed.ManagedError, match="omp"):
        replacement.Operation(_request(old_harness=old, harness=new, model=model))
    assert herdr.calls == []


# -------------------------------------------------------------------- recovery


_CURSOR = {"run": "r", "cursor": "implement", "steps": {"implement": "running"}}


def _checkpoint_at_prompt(fake: FakeHerdr, monkeypatch: pytest.MonkeyPatch, pane: str) -> list[str]:
    """The descriptor's checkpoint at the moment each `agent prompt` reaches herdr."""
    seen: list[str] = []
    real = FakeHerdr.__call__

    def spy(self: FakeHerdr, args: list[str], **kw: Any) -> dict[str, Any]:
        if args[:2] == ["agent", "prompt"]:
            d = managed.load(pane)
            seen.append(d.checkpoint if d else "none")
        return real(self, args, **kw)

    monkeypatch.setattr(FakeHerdr, "__call__", spy)
    return seen


@pytest.fixture
def lost(herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch) -> FakeHerdr:
    """The source pane is gone; its descriptor (with the uuid) is still on disk."""
    _descriptor(SOURCE_PANE)
    herdr.panes_exist = False
    monkeypatch.setattr(managed, "recovery_cursor", lambda d: (Path(CWD), _CURSOR))

    class Done:
        returncode = 0
        stdout = ""

    monkeypatch.setattr(recovery, "git_answer", lambda *a, **k: Done())
    return herdr


def _recover(**kw: Any) -> ReplacementRequest:
    kw.setdefault("discard_omp_draft", False)  # the source pane is gone: no draft to lose
    return _request(pane=SOURCE_PANE, recover=True, model="anthropic/new", **kw)


def test_recovery_restores_the_session_in_a_new_pane_and_sends_the_hold(
    lost: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _checkpoint_at_prompt(lost, monkeypatch, TARGET_PANE)
    op = recovery.Operation(_recover())

    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        assert result.ok, result
        op.activate(success=True)

    assert lost.calls[0] == ["integration", "status"]
    assert any(c[:2] == ["tab", "create"] for c in lost.calls)
    start = next(c for c in lost.calls if c[:2] == ["agent", "start"])
    assert start == [
        "agent", "start", NAME, "--kind", "omp", "--pane", TARGET_PANE,
        "--", "--restore", RECORDED, "--model", "anthropic/new",
    ]  # fmt: skip
    (prompt,) = [c for c in lost.calls if c[:2] == ["agent", "prompt"]]
    assert prompt[2] == NAME and prompt[3].startswith("HOLD")
    assert "Make NO mutations" in prompt[3]
    assert seen == ["submission-started"]
    assert result.pane == TARGET_PANE and result.session == RECORDED
    d = managed.load(TARGET_PANE)
    assert d is not None and (d.session, d.checkpoint, d.harness) == (RECORDED, "active", "omp")


def test_recovery_refuses_an_omp_session_with_no_uuid_before_any_herdr_call(
    lost: FakeHerdr,
) -> None:
    _descriptor(SOURCE_PANE, session=None)
    op = recovery.Operation(_recover())
    with pytest.raises(managed.ManagedError, match=rf"omp session .*{SOURCE_PANE}.*no recorded"):
        op.inspect()
    assert lost.calls == []


def test_recovery_refuses_without_herdrs_omp_integration(lost: FakeHerdr) -> None:
    lost.integration = "outdated"
    with pytest.raises(managed.ManagedError, match="herdr integration install omp"):
        recovery.Operation(_recover()).inspect()
    assert lost.calls == [["integration", "status"]]


def test_a_recovered_session_that_resumes_its_turn_gets_the_hold_once_it_takes_input(
    lost: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = FakeHerdr.__call__
    polls = {"n": 0}

    def resumes(self: FakeHerdr, args: list[str], **kw: Any) -> dict[str, Any]:
        out = real(self, args, **kw)
        if args[:2] == ["agent", "start"]:
            self.status = "working"
        elif args[:2] == ["agent", "list"] and self.status == "working" and not self.shell:
            polls["n"] += 1
            if polls["n"] > 3:  # the resumed turn ends; the prompt is not yet sent
                self.status = "idle"
        return out

    monkeypatch.setattr(FakeHerdr, "__call__", resumes)
    op = recovery.Operation(_recover())
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
    assert result.ok, result
    (prompt,) = [c for c in lost.calls if c[:2] == ["agent", "prompt"]]
    assert prompt[3].startswith("HOLD")


def test_a_hold_that_cannot_be_delivered_is_submission_uncertain(
    lost: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = FakeHerdr.__call__

    def busy(self: FakeHerdr, args: list[str], **kw: Any) -> dict[str, Any]:
        out = real(self, args, **kw)
        if args[:2] == ["agent", "start"]:
            self.status = "working"
        return out

    monkeypatch.setattr(FakeHerdr, "__call__", busy)
    ticks = iter(range(0, 100000, 10))
    monkeypatch.setattr(omp, "_clock", lambda: float(next(ticks)))
    op = recovery.Operation(_recover())
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
    assert not result.ok
    assert result.phase == "submission-uncertain"
    assert not any(c[:2] == ["agent", "prompt"] for c in lost.calls)
    d = managed.load(TARGET_PANE)
    assert d is not None and d.checkpoint == "submission-uncertain"


# ------------------------------------------------------------- dispatch, adopt


def test_dispatch_saves_submission_started_before_the_brief_is_sent(
    herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def submit(name: str, brief: str, *, harness: str) -> None:
        d = managed.load(TARGET_PANE)
        seen.append(d.checkpoint if d else "none")

    monkeypatch.setattr(herdr_runner, "_submit", submit)
    HerdrRunner.from_env().dispatch(_item(brief="/fr-goal omp batch"))
    assert seen == ["submission-started"]


@pytest.mark.parametrize(("state", "refused"), [("current", False), ("not-installed", True)])
def test_adopt_of_an_omp_session_reads_herdrs_integration(
    herdr: FakeHerdr, state: str, refused: bool
) -> None:
    herdr.shell, herdr.name, herdr.label = False, "fr-omp-probe", "1 · omp"
    herdr.argv = ["omp", "--session-id", RECORDED, "--model", "anthropic/x"]
    herdr.integration = state
    runner = HerdrRunner.from_env()
    if refused:
        with pytest.raises(HerdrError, match="herdr integration install omp"):
            runner.adopt(_item(), herdr.tab)
        assert not any(c[1] == "rename" for c in herdr.calls if len(c) > 1)
    else:
        assert runner.adopt(_item(), herdr.tab) == herdr.tab
        assert ["integration", "status"] in herdr.calls


# ------------------------------------------- lens review l-tests-r1: the failed paths
#
# Restart and replacement each exit omp and relaunch it in the SAME pane. Every way that can go
# wrong after the first pane call must end failed, with a checkpoint that is not `active` (so no
# later restart treats the pane as healthy), with no second `agent start`, and with the pane
# never closed. The fake answers from the same captures: an omp that ignores C-c C-c keeps
# answering `process-info-restore.json` (never `process-info-exited.json`), and
# `send-keys-exit.json` is herdr's own answer to the keys either way.


class _Clock:
    """A monotonic clock each poll advances, so a bounded wait ends at once."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


class FailingHerdr(FakeHerdr):
    """FakeHerdr with one failure mode switched on."""

    def __init__(self, mode: str) -> None:
        super().__init__()
        self.mode = mode

    def __call__(self, args: list[str], **kw: Any) -> dict[str, Any]:
        if args[:2] == ["agent", "send-keys"] and self.mode == "never-exits":
            self.calls.append(list(args))
            return _json("omp/send-keys-exit.json")  # herdr took the keys; omp did not exit
        if args[:2] == ["agent", "start"]:
            if self.mode == "start-fails":
                self.calls.append(list(args))
                raise HerdrError("herdr agent start failed: boom", code="agent_start_failed")
            out = super().__call__(args, **kw)
            if self.mode == "lands-in-shell":
                self.shell = True  # the restore exited at once: the pane is its shell again
            elif self.mode == "missing":
                self.panes_exist = False  # the pane went away under the restore
            return out
        return super().__call__(args, **kw)


FAILURES = ["never-exits", "start-fails", "lands-in-shell", "missing"]


@pytest.fixture
def failing(herdr: FakeHerdr, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Install a FailingHerdr of the given mode at every seam the `herdr` fixture patched."""

    def install(mode: str) -> FailingHerdr:
        fake = FailingHerdr(mode)
        for module in (herdr_runner, omp, replacement, recovery, restart):
            monkeypatch.setattr(module, "_run_herdr", fake)
        clock = _Clock()
        monkeypatch.setattr(omp, "_clock", clock)
        monkeypatch.setattr(omp, "_sleep", lambda s: None)
        from fr_herdr import opencode as opencode_mod

        monkeypatch.setattr(opencode_mod, "_clock", clock)
        monkeypatch.setattr(opencode_mod, "_sleep", lambda s: None)
        return fake

    return install


def _assert_failed_safely(fake: FakeHerdr, mode: str) -> None:
    starts = [c for c in fake.calls if c[:2] == ["agent", "start"]]
    assert len(starts) == (0 if mode == "never-exits" else 1), starts
    closes = [c for c in fake.calls if c[:2] in (["pane", "close"], ["tab", "close"])]
    assert closes == []
    assert not any(c[:2] == ["agent", "prompt"] for c in fake.calls)
    d = managed.load(TARGET_PANE)
    assert d is not None and d.checkpoint != "active", d


@pytest.mark.parametrize("mode", FAILURES)
def test_l_tests_r1_a_failed_restart_is_failed_pending_and_never_retried(
    failing: Any, mode: str
) -> None:
    fake = failing(mode)
    _running(fake, _descriptor(TARGET_PANE, model="anthropic/current"))

    (line,) = restart.restart_idle(yes=True, omp_discard_drafts=True).lines

    assert line.verdict == "fail", line
    _assert_failed_safely(fake, mode)
    if mode == "never-exits":
        assert "exit-timeout" in line.detail


@pytest.mark.parametrize("mode", FAILURES)
def test_l_tests_r1_a_failed_replacement_execute_is_failed_pending_and_never_retried(
    failing: Any, mode: str
) -> None:
    fake = failing(mode)
    _running(fake, _descriptor(TARGET_PANE))
    op = replacement.Operation(_request())

    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()

    assert result.ok is False, result
    assert "never blindly resubmit" in result.detail
    _assert_failed_safely(fake, mode)
