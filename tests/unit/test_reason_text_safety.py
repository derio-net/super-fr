"""Reason text fr stores in facts or shows on a page carries no raw author or error text
(security scan of lens l-errors-r1, r3, r6, r7): control characters, markup and URL
credentials never reach a store or a reader raw."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.own_artifacts

TOKEN = "s3cr3t-t0ken"
URL = f"https://user:{TOKEN}@git.example.invalid/o/r.git"
HOSTILE = f"\x1b]8;;evil\x07<img src=x>`[x](javascript:1)` ‮{URL}"


def _clean(text: str) -> None:
    assert TOKEN not in text, text
    assert not any(c in text for c in "\x1b\x07‮"), repr(text)


def test_the_one_helper_strips_controls_redacts_urls_and_clips() -> None:
    from fr.reason_text import exc_reason, safe_reason

    got = safe_reason(HOSTILE * 20)
    _clean(got)
    assert len(got) <= 200
    named = exc_reason(RuntimeError(HOSTILE))
    _clean(named)
    assert named.startswith("RuntimeError")


def test_a_plans_doubt_names_its_cause_class_never_the_names_or_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r7: the plan and run names come from the PR's branch; the error may hold a
    remote URL. The stored reason is a cause class."""
    import fr.ops.load
    from fr.triage.cursor import plan_pre_ops_read

    from tests.unit.test_gate_split import _POST, _RUN, _plan, _PlanView

    view = _PlanView({"2026-12-x--a": _POST})
    hostile_run = f"2026-12-x--run-1{HOSTILE}"
    for runs in (
        [(hostile_run, [])],
        [(_RUN, [_plan(f"2026-12-other{HOSTILE}")])],
        [(_RUN, [_plan(f"2026-12-x--gone{HOSTILE}")])],
    ):
        held, why = plan_pre_ops_read(view, "feat/x", "c", runs)  # type: ignore[arg-type]
        assert held and why is not None
        _clean(why)
        assert "<img" not in why and "javascript" not in why

    def boom(*_a: object, **_k: object) -> object:
        raise RuntimeError(f"fetch {URL} failed")

    monkeypatch.setattr(fr.ops.load, "plan_op_promotion", boom)
    held, why = plan_pre_ops_read(view, "feat/x", "c", [(_RUN, [_plan("2026-12-x--a")])])  # type: ignore[arg-type]
    assert held and why is not None and "a read failed" in why
    _clean(why)


def test_an_ops_pre_read_error_is_stored_redacted() -> None:
    """l-errors-r1: the unknown reason holds no raw error text."""
    from fr.release_status import GateStateUnknownError
    from fr.triage.ops_pre_pass import OpsPreUnreadError

    _clean(str(OpsPreUnreadError(HOSTILE)))
    _clean(str(GateStateUnknownError(HOSTILE)))


def test_the_release_scripts_unknown_reason_is_redacted() -> None:
    path = Path(__file__).resolve().parents[2] / "scripts" / "release_forge.py"
    spec = importlib.util.spec_from_file_location("_release_for_safety", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    try:
        spec.loader.exec_module(mod)
        _clean(str(mod.GateStateUnknownError(HOSTILE)))
    finally:
        sys.modules.pop(spec.name, None)


def test_the_release_programs_stderr_tail_is_redacted(tmp_path: Path) -> None:
    """l-errors-r3: the tail reaches a queue halt on the board."""
    from datetime import UTC, datetime

    from fr.triage import queue_exec
    from fr.triage.queue_release import ReleaseInputs

    class Checkout:
        def seed_sandbox(self, tree: Path, sha: str, refs: object) -> tuple[list[str], set[str]]:
            return [], set()

        def run_release_program(self, argv: object, cwd: Path, timeout: float) -> Any:
            return 1, "", HOSTILE

    class Wt:
        def snapshot_export(self, tree: Path, tracked: object, *, own_git: bool) -> dict:
            return {}

    inputs = ReleaseInputs(tags={}, last_final=None, since=None, merged=[], earlier={},
                           fr_sha=None)  # fmt: skip
    run = queue_exec.ReleaseRun(program=("./rel",), inputs=lambda e: inputs)
    for code in (1, 3):
        Checkout.run_release_program = lambda self, a, c, t, code=code: (code, "", HOSTILE)  # type: ignore[method-assign]
        with pytest.raises(queue_exec.MergeStopError) as raised:
            queue_exec._release_commit(Checkout(), Wt(), tmp_path, run, inputs, [], "s" * 40,  # type: ignore[arg-type]
                                       set(), datetime(2026, 12, 1, tzinfo=UTC))  # fmt: skip
        _clean(str(raised.value))


@pytest.mark.parametrize("suffix", ["", ": ["])
def test_invalid_release_config_never_shows_a_parser_excerpt(tmp_path: Path, suffix: str) -> None:
    from fr.commands import gate_cmd

    from tests.unit.settings_repo import make_repo
    from tests.unit.test_config_space import _commit

    root = make_repo(tmp_path)
    _commit(root, ".fr/triage.yaml", f'queue:\n  release: "{URL * 3}"{suffix}\n')
    mode = gate_cmd.queue_release_mode(root)
    assert isinstance(mode, gate_cmd.ModeUnknown)
    _clean(gate_cmd.release_line(mode))


def test_the_release_mode_and_environment_reads_keep_a_redacted_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r6."""
    from fr.commands import gate_cmd
    from fr.triage import wave_driver_reads
    from fr.triage.gitseam import GitError

    def unreadable(root: Path) -> None:
        raise RuntimeError(HOSTILE)

    monkeypatch.setattr("fr.config.space.config_space", unreadable)
    mode = gate_cmd.queue_release_mode(tmp_path)
    assert isinstance(mode, gate_cmd.ModeUnknown) and "RuntimeError" in mode.why
    _clean(mode.why)

    class Stub:
        def _placement_of(self, repo: str) -> str:
            return "repo"

        def _fetched_reader(self, repo: str) -> object:
            raise GitError(HOSTILE)

    _, unread = wave_driver_reads.ReadsMixin._final_envs(Stub(), {"o/r"})  # type: ignore[arg-type]
    _clean(unread["o/r"])


def test_a_token_after_a_colour_code_or_split_by_a_control_is_masked() -> None:
    """triage-board-fixes l-security-r4: masked before the ESC is stripped, and after."""
    from fr.reason_text import safe_reason

    token = "ghp_" + "d" * 36
    assert "ghp_" not in safe_reason(f"HTTP 401: \x1b[31m{token}\x1b[0m")
    assert "dddd" not in safe_reason(f"HTTP 401: ghp_\x07{'d' * 36}")
