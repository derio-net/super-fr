"""`HerdrCoreRunner` — run-unit work in herdr-core (hc) terminals (spec
2026-12-herdr-core-runner R1-R6, R12).

hc is faked at `fr_herdr._hc._run_hc`, the one subprocess seam; its answers are the
live captures under `tests/fixtures/hc/` (see the README there). No hc is driven.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.registry import runner_units
from fr_dispatch.testing import check_constructible, check_run_unit_contract, run_item
from fr_herdr import _hc, hc_session, managed
from fr_herdr import hc_runner as hcr
from fr_herdr.hc_runner import HerdrCoreRunner


def test_herdr_core_is_a_registered_runner() -> None:
    from fr_herdr.hc_runner import HerdrCoreRunner

    assert runner_units("herdr-core") == {"run"}
    check_constructible(HerdrCoreRunner)
    assert HerdrCoreRunner.name == "herdr-core"


# --- dispatch (spec R3, R4, R5; Test Plan 2) -------------------------------------------

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "hc"
CORE = "540fb6ee4af4e72d3f3e19c2c3977705"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeHc:
    """Answers `_run_hc` from the captures: a terminal starts as the captured shell and
    becomes the captured ready harness once the launch command is sent."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.terminals: dict[str, dict[str, Any]] = {}
        self.sent: list[str] = []
        self.reply = _fixture("send-started.json")
        self.read_text = (FIXTURES / "opencode-ready.txt").read_text()
        self.own_labels: dict[str, str] = {"where": "alpha-space / tab-one"}
        self.fail_on: str | None = None
        self.status_override: dict[str, Any] | None = None

    def __call__(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        self.calls.append(list(args))
        verb = args[0]
        if self.fail_on == verb:
            raise _hc.HcError(f"hc {verb} failed", "boom")
        if verb == "server":
            return {"core": {"id": CORE, "name": "machine"}}
        if verb == "run":
            name = args[args.index("--name") + 1]
            address = f"t{len(self.terminals) + 100}"
            labels = {
                a.split("=", 1)[0]: a.split("=", 1)[1]
                for i, a in enumerate(args)
                if i and args[i - 1] == "--label"
            }
            info = {
                **_fixture("shell.json"),
                "address": address,
                "name": name,
                "labels": labels,
                "cwd": args[args.index("--cwd") + 1],
            }
            self.terminals[address] = info
            return {"address": address, "name": name, "state": "live"}
        if verb == "get":
            ref = args[1]
            for address, info in self.terminals.items():
                if ref in (address, info["name"]):
                    got = dict(info)
                    if self.status_override and got.get("status"):
                        got["status"] = self.status_override
                    return got
            if ref == "t-own":
                return {"address": "t-own", "labels": self.own_labels, "state": "live"}
            raise _hc.HcError(f'no terminal "{ref}"', "not_found")
        if verb == "ls":
            return {
                "terminals": [
                    {"address": a, "name": i["name"], "state": i["state"]}
                    for a, i in self.terminals.items()
                ]
            }
        if verb == "send":
            address, text = args[1], args[2]
            self.sent.append(text)
            if text.startswith(("claude ", "opencode ", "omp ")):
                argv = shlex.split(text)
                ready = _fixture(f"{argv[0]}-ready.json")
                self.terminals[address] = {
                    **ready,
                    "address": address,
                    "name": self.terminals[address]["name"],
                    "labels": self.terminals[address]["labels"],
                    "foreground": {**ready["foreground"], "argv": argv},
                }
                return {"started": None, "status": None, "turn": 0}
            return self.reply
        if verb == "read":
            return {"complete": True, "how": "screen", "text": self.read_text}
        if verb in ("kill", "rm"):
            return {}
        raise AssertionError(f"unexpected hc call {args}")

    def argvs(self, verb: str) -> list[list[str]]:
        return [c for c in self.calls if c[0] == verb]


@pytest.fixture
def hc(monkeypatch: pytest.MonkeyPatch, native_herdr_cache: Path) -> FakeHc:
    fake = FakeHc()
    monkeypatch.setattr(_hc, "_run_hc", fake)
    monkeypatch.setattr(hcr, "stable_checkout", lambda path: path)
    monkeypatch.setattr(hcr.opencode, "create_session", lambda model, checkout: "ses_test")
    ticks = iter(range(10**6))
    monkeypatch.setattr(hc_session, "_sleep", lambda _s: None)
    monkeypatch.setattr(hc_session, "_clock", lambda: float(next(ticks)))
    monkeypatch.setenv("HC_TERMINAL_ID", "t-own")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    return fake


def _item(**kw: Any) -> Any:
    return run_item(**kw)


def test_the_contract_passes_and_brief_and_model_reach_hc(hc: FakeHc) -> None:
    item = _item(checkout="/work/alpha")
    check_run_unit_contract(HerdrCoreRunner(), item, sent=lambda: " ".join(hc.sent))


def test_hc_run_argv_carries_flags_labels_and_the_callers_space(hc: FakeHc) -> None:
    item = _item(checkout="/work/alpha")
    address = HerdrCoreRunner().dispatch(item)
    (run,) = hc.argvs("run")
    assert run[:2] == ["run", "--bg"]
    assert run[run.index("--name") + 1] == hcr.agent_name(item.id)
    assert run[run.index("--cwd") + 1] == "/work/alpha"
    assert "--outlive-parent" in run
    assert "--no-notify" in run
    labels = [run[i + 1] for i, a in enumerate(run) if a == "--label"]
    assert f"fr_item={item.id}" in labels
    assert f"where=alpha-space / {item.id.rsplit('/', 1)[-1]}" in labels
    assert address == next(iter(hc.terminals))


def test_the_group_is_the_space(hc: FakeHc) -> None:
    item = _item(checkout="/work/alpha", group="Wave 7")
    HerdrCoreRunner().dispatch(item)
    (run,) = hc.argvs("run")
    labels = [run[i + 1] for i, a in enumerate(run) if a == "--label"]
    assert f"where=Wave 7 / {item.id.rsplit('/', 1)[-1]}" in labels


@pytest.mark.parametrize(
    ("harness", "model", "needle"),
    [
        ("claude", "claude-opus-5-5", ["claude", "--model", "claude-opus-5-5", "--session-id"]),
        ("omp", "p/m", ["omp", "--session-id"]),
        ("opencode", "p/m", ["opencode", "--session", "ses_test", "--auto"]),
    ],
)
def test_the_launch_command_per_harness_carries_fr_session_id(
    hc: FakeHc, harness: str, model: str, needle: list[str]
) -> None:
    item = _item(checkout="/work/alpha", harness=harness, model=model)
    HerdrCoreRunner().dispatch(item)
    argv = shlex.split(hc.sent[0])
    assert argv[0] == harness
    for token in needle:
        assert token in argv
    d = managed.load(hc.argvs("send")[0][1], "hc")
    assert d is not None
    assert d.host == "hc"
    assert d.session and d.session in argv
    assert d.checkpoint == "active"
    assert d.server == f"hc:{CORE}"


def test_a_model_with_spaces_and_quotes_stays_one_argument(hc: FakeHc) -> None:
    item = _item(checkout="/work/alpha", model='odd model\'s "name" $HOME')
    HerdrCoreRunner().dispatch(item)
    argv = shlex.split(hc.sent[0])
    assert argv[argv.index("--model") + 1] == 'odd model\'s "name" $HOME'


def test_the_brief_is_sent_only_after_ready(hc: FakeHc) -> None:
    HerdrCoreRunner().dispatch(_item(checkout="/work/alpha"))
    assert hc.sent[0].startswith("claude ")
    assert hc.sent[1] == "/fr-goal contract brief"
    order = [c[0] for c in hc.calls if c[0] in ("send", "get")]
    assert order.index("send") < len(order) - 1


def test_opencode_waits_for_an_empty_input_box(hc: FakeHc) -> None:
    hc.read_text = (FIXTURES / "opencode-draft.txt").read_text()
    item = _item(checkout="/work/alpha", harness="opencode", model="p/m")
    with pytest.raises(hc_session.SessionError, match="did not report ready"):
        hcr.HerdrCoreRunner().dispatch(item)


def test_opencode_draft_and_ready_screens() -> None:
    assert hc_session.opencode_input_empty((FIXTURES / "opencode-ready.txt").read_text()) is True
    assert hc_session.opencode_input_empty((FIXTURES / "opencode-draft.txt").read_text()) is False
    assert hc_session.opencode_input_empty("no box here") is None


def test_the_handle_is_the_address_only_when_a_turn_started(hc: FakeHc) -> None:
    hc.reply = {"started": False, "status": None, "turn": 0}
    with pytest.raises(hc_session.SessionError, match="did not start a turn"):
        HerdrCoreRunner().dispatch(_item(checkout="/work/alpha"))
    assert hc.argvs("kill") and hc.argvs("rm")


@pytest.mark.parametrize("verb", ["send", "get"])
def test_each_failure_after_the_terminal_exists_kills_and_removes_it(hc: FakeHc, verb: str) -> None:
    hc.fail_on = verb
    with pytest.raises(_hc.HcError):
        HerdrCoreRunner().dispatch(_item(checkout="/work/alpha"))
    (run,) = hc.argvs("run")
    address = next(iter(hc.terminals))
    assert ["kill", address] in hc.calls
    assert ["rm", address] in hc.calls
    assert run


def test_a_blocked_harness_fails_the_dispatch_and_removes_the_terminal(hc: FakeHc) -> None:
    hc.status_override = _fixture("claude-blocked-trust.json")["status"]
    with pytest.raises(hc_session.SessionError, match="blocked"):
        HerdrCoreRunner().dispatch(_item(checkout="/work/alpha"))
    assert hc.argvs("kill")


def test_preflight_names_what_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = HerdrCoreRunner()
    monkeypatch.setattr(hcr.shutil, "which", lambda name: None)
    assert "hc is not on PATH" in str(runner.preflight([]))
    monkeypatch.setattr(hcr.shutil, "which", lambda name: "/bin/hc")
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
    assert "HC_TERMINAL_ID" in str(runner.preflight([]))
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    assert runner.preflight([]) is None
