"""gh#2067: an alias or function the user's shell defines under a harness's name never changes
what fr's launch line runs. Each line goes through a REAL interactive bash or zsh whose rc file
defines one, with a stub harness first on PATH that records its argv."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from fr_herdr import hc_restart, hc_session, managed, omp

from tests.unit.hc_shells import SHELLS

SESSION = "11111111-2222-4333-8444-555555555555"
HARNESSES = ("claude", "opencode", "omp")
SHADOWS = {
    "alias": "alias {h}='{h} --user-flag'\n",
    "function": "function {h} {{ echo shadowed; }}\n",
}


@pytest.fixture(autouse=True)
def _brief_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The brief file lands in the test's directory: its real path names the running hc."""
    monkeypatch.setattr(hc_session, "brief_file", lambda address: tmp_path / f"{address}.brief")


def _ran(shell: str, shadow: str, harness: str, line: str, tmp: Path) -> list[str]:
    """The argv the PATH's own *harness* was started with when an interactive *shell* reads
    *line* after an rc file that shadows the name."""
    out, stubs = tmp / "argv", tmp / "stubs"
    stubs.mkdir()
    stub = stubs / harness
    stub.write_text('#!/bin/sh\nprintf \'%s\\0\' "$@" > "$STUB_OUT"\n')
    stub.chmod(0o755)
    rc = f'PATH="{stubs}:$PATH"\n' + SHADOWS[shadow].format(h=harness)
    (tmp / ".zshrc").write_text(rc)
    argv = [shell, "--rcfile", str(tmp / ".zshrc"), "-i"] if shell == "bash" else [shell, "-i"]
    done = subprocess.run(
        argv,
        input=line + "\n",
        cwd=tmp,
        env={**os.environ, "ZDOTDIR": str(tmp), "STUB_OUT": str(out)},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert out.exists(), f"the harness on PATH never ran: {done.stdout}{done.stderr}"
    return out.read_text().split("\0")[:-1]


@pytest.mark.parametrize("shadow", SHADOWS)
@pytest.mark.parametrize("harness", HARNESSES)
@pytest.mark.parametrize("shell", SHELLS)
def test_a_dispatch_line_runs_the_program_not_the_users_alias_or_function(
    shell: str, harness: str, shadow: str, tmp_path: Path
) -> None:
    line = hc_session.launch_line("t1", harness, SESSION, "prov/model", "/fr-goal do it")
    want = hc_session.launch_argv(harness, SESSION, "prov/model", brief="/fr-goal do it")
    assert _ran(shell, shadow, harness, line, tmp_path) == want[1:]


@pytest.mark.parametrize("shadow", SHADOWS)
@pytest.mark.parametrize("harness", HARNESSES)
@pytest.mark.parametrize("shell", SHELLS)
def test_a_typed_relaunch_runs_the_program_not_the_users_alias_or_function(
    shell: str, harness: str, shadow: str, tmp_path: Path
) -> None:
    argv = hc_session.launch_argv(harness, SESSION, "prov/model", resume=True)
    keys = hc_session.typable(hc_session.shell_line(argv))
    typed = "".join(" " if key == "space" else key for key in keys)
    assert _ran(shell, shadow, harness, typed, tmp_path) == argv[1:]


@pytest.mark.parametrize("shadow", SHADOWS)
@pytest.mark.parametrize("shell", SHELLS)
def test_the_plain_herdr_omp_command_runs_the_program_too(
    shell: str, shadow: str, tmp_path: Path
) -> None:
    d = managed.Descriptor.model_construct(
        harness="omp", session=SESSION, model="prov/model", checkout=str(tmp_path)
    )
    want = omp.restore_args(SESSION, "prov/model")
    assert _ran(shell, shadow, "omp", omp.hand_command(d), tmp_path) == want


@pytest.mark.parametrize("shadow", SHADOWS)
@pytest.mark.parametrize("harness", ["claude", "omp"])
@pytest.mark.parametrize("shell", SHELLS)
def test_the_command_printed_for_the_operator_runs_the_program_too(
    shell: str, harness: str, shadow: str, tmp_path: Path
) -> None:
    d = managed.Descriptor.model_construct(
        harness=harness, session=SESSION, model="prov/model", checkout=str(tmp_path)
    )
    by_hand = hc_restart._by_hand(d).removeprefix(" (by hand: ").removesuffix(")")
    want = hc_session.launch_argv(harness, SESSION, "prov/model", resume=True)
    assert _ran(shell, shadow, harness, by_hand, tmp_path) == want[1:]
