"""super-fr#746 — the shell and the integrations must run the same `fr`.

A harness's shell tool runs `zsh -c`, which re-reads `~/.zshenv` and can
rebuild PATH; its hooks and plugin spawn `fr` without that shell. So PATH order
cannot choose `fr`. The integrations pin the `fr` they resolved in
`FR_HARNESS_FR` (an env var survives `.zshenv`), and `fr` compares itself to the
pin at CLI entry: a PATH-reached `fr` that disagrees refuses, one run from a
project venv (`uv run fr` — a deliberate choice) warns and continues.
"""

from __future__ import annotations

import sys
from pathlib import Path

import fr
import pytest
from fr import __version__
from fr.binary_identity import (
    PIN_ENV,
    SKIP_ENV,
    current_identity,
    judge,
    runs_from_venv,
)
from fr.cli import app
from typer.testing import CliRunner

OTHER = "0.0.1 /elsewhere/site-packages/fr"


def test_the_identity_names_the_version_and_the_package_directory() -> None:
    assert current_identity() == f"{__version__} {Path(fr.__file__).resolve().parent}"


def test_no_pin_is_no_opinion() -> None:
    assert judge({}, identity=OTHER, from_venv=False).action == "ok"


def test_a_pin_naming_this_fr_passes() -> None:
    assert judge({PIN_ENV: OTHER}, identity=OTHER, from_venv=False).action == "ok"


def test_a_path_reached_fr_that_disagrees_with_the_pin_refuses() -> None:
    verdict = judge({PIN_ENV: OTHER}, identity=current_identity(), from_venv=False)
    assert verdict.action == "refuse"
    # Names both binaries, so the reader can tell which one ran.
    assert OTHER in verdict.message
    assert current_identity() in verdict.message
    assert SKIP_ENV in verdict.message


def test_a_venv_fr_that_disagrees_with_the_pin_warns_and_continues() -> None:
    verdict = judge({PIN_ENV: OTHER}, identity=current_identity(), from_venv=True)
    assert verdict.action == "warn"
    assert OTHER in verdict.message


def test_the_skip_escape_silences_a_disagreement() -> None:
    env = {PIN_ENV: OTHER, SKIP_ENV: "1"}
    assert judge(env, identity=current_identity(), from_venv=False).action == "ok"


def test_an_empty_pin_is_no_pin() -> None:
    assert judge({PIN_ENV: ""}, identity=current_identity(), from_venv=False).action == "ok"


def test_uv_run_is_a_venv_and_a_uv_tool_is_not(tmp_path: Path) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    assert runs_from_venv({"VIRTUAL_ENV": str(venv)}, prefix=str(venv))
    # A uv tool's shim sets no VIRTUAL_ENV; another venv activated in the shell
    # is not the one this fr runs from.
    assert not runs_from_venv({}, prefix=str(venv))
    assert not runs_from_venv({"VIRTUAL_ENV": str(tmp_path / "other")}, prefix=str(venv))


def test_fr_identity_prints_the_identity() -> None:
    result = CliRunner().invoke(app, ["--identity"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == current_identity()


def test_fr_identity_is_answered_even_under_a_disagreeing_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PIN_ENV, OTHER)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    result = CliRunner().invoke(app, ["--identity"])
    assert result.exit_code == 0, result.output


def test_the_cli_refuses_a_path_reached_fr_under_a_disagreeing_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PIN_ENV, OTHER)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    result = CliRunner().invoke(app, ["skills"])
    assert result.exit_code == 2
    assert OTHER in result.output


def test_the_cli_warns_and_runs_a_venv_fr_under_a_disagreeing_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PIN_ENV, OTHER)
    monkeypatch.setenv("VIRTUAL_ENV", sys.prefix)
    result = CliRunner().invoke(app, ["skills"])
    assert result.exit_code == 0, result.output
    assert OTHER in result.output


def test_the_cli_is_silent_under_a_pin_naming_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PIN_ENV, current_identity())
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    result = CliRunner().invoke(app, ["skills"])
    assert result.exit_code == 0, result.output
    assert PIN_ENV not in result.output


def test_an_upgraded_install_is_not_a_second_binary() -> None:
    # Review finding 1: install.sh upgrades the global fr mid-session; the pin
    # still names the old version at the SAME package dir. That is one install.
    here = current_identity()
    _, _, package_dir = here.partition(" ")
    verdict = judge({PIN_ENV: f"0.0.1 {package_dir}"}, identity=here, from_venv=False)
    assert verdict.action == "warn"
    assert "restart" in verdict.message
    assert verdict.message.endswith("resume or restart the session to re-pin it.")


def test_an_upgraded_install_in_a_cloud_session_is_silent() -> None:
    """gh#1100: a cloud driver updates its own fr by design (R18), so every later call
    warning "restart the session to re-pin" is noise; a second binary still refuses."""
    here = current_identity()
    _, _, package_dir = here.partition(" ")
    cloud = {PIN_ENV: f"0.0.1 {package_dir}", "CLAUDE_CODE_REMOTE": "true"}
    assert judge(cloud, identity=here, from_venv=False).action == "ok"
    other = {PIN_ENV: OTHER, "CLAUDE_CODE_REMOTE": "true"}
    assert judge(other, identity=here, from_venv=False).action == "refuse"


def test_the_refusal_advises_only_what_passes() -> None:
    # Review finding 2: an absolute venv path sets no VIRTUAL_ENV, so it would
    # be refused too — the advice must not offer it.
    message = judge({PIN_ENV: OTHER}, identity=current_identity(), from_venv=False).message
    assert "absolute path" not in message
    assert "uv run" in message
    assert "restart" in message


def test_subcommand_help_is_answered_under_a_disagreeing_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Review finding 3: the root callback runs before a subcommand's --help.
    monkeypatch.setenv(PIN_ENV, OTHER)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.setattr(sys, "argv", ["fr", "isolation", "--help"])
    result = CliRunner().invoke(app, ["isolation", "--help"])
    assert result.exit_code == 0, result.output


def test_the_refusal_fires_before_the_migration_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    # Review finding 4: a wrong fr must not migrate artifacts either.
    import fr.cli

    calls: list[object] = []
    monkeypatch.setattr(fr.cli, "ensure_artifacts_current", lambda **kw: calls.append(kw))
    monkeypatch.setenv(PIN_ENV, OTHER)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 2
    assert calls == []


def test_installed_identity_runs_fr_identity_and_fingerprints_its_dir(tmp_path: Path) -> None:
    import subprocess

    from fr.binary_identity import installed_identity
    from fr.safe_spawn import fr_argv
    from fr.triage.code_identity import fingerprint

    (tmp_path / "m.py").write_text("x = 1\n")
    seen: dict[str, object] = {}

    def fake(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen["argv"], seen["kwargs"] = argv, kwargs
        return subprocess.CompletedProcess(argv, 0, stdout=f"9.9.9 {tmp_path}\n", stderr="")

    got = installed_identity(run=fake)
    assert got is not None
    assert (got.version, got.package_dir) == ("9.9.9", str(tmp_path))
    assert got.fingerprint == fingerprint(tmp_path)
    assert seen["argv"] == fr_argv("--identity")
    kwargs = seen["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs["timeout"] == 30
    env = kwargs["env"]
    assert isinstance(env, dict)
    assert all(p.startswith("/") for p in env.get("PYTHONPATH", "").split(":") if p)


def _failing(kind: str, tmp_path: Path):  # noqa: ANN202
    import subprocess

    def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if kind == "exit":
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="boom")
        if kind == "timeout":
            raise subprocess.TimeoutExpired(argv, 30)
        if kind == "oserror":
            raise OSError("gone")
        if kind == "garbage":
            return subprocess.CompletedProcess(argv, 0, stdout="garbage\n", stderr="")
        return subprocess.CompletedProcess(
            argv, 0, stdout=f"1.0.0 {tmp_path / 'missing'}\n", stderr=""
        )

    return run


@pytest.mark.parametrize(
    ("kind", "says"),
    [
        ("exit", "exited 1 boom"),
        ("timeout", "did not answer within 30 s"),
        ("oserror", "could not start: gone"),
        ("garbage", "printed 'garbage'"),
        ("nodir", "does not exist"),
    ],
)
def test_installed_identity_says_why_it_could_not_be_read(
    kind: str, says: str, tmp_path: Path
) -> None:
    """An unread identity never restarts, and carries its reason (lens l-errors-r1)."""
    from fr.binary_identity import installed_identity
    from fr.triage.code_identity import IdentityUnread, changed, running

    got = installed_identity(run=_failing(kind, tmp_path))
    assert isinstance(got, IdentityUnread)
    assert says in got.reason
    assert changed(running(), got) is None
