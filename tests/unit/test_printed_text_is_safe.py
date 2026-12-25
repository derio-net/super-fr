"""What fr prints of a configuration branch, a remote URL or git's own words holds no terminal
escape (super-fr#2205) and no credential (super-fr#2206)."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from fr.artifacts.structure import validate_profiles
from fr.config import degraded, protection
from fr.config.space import quiet_config_space
from fr.isolation.types import profiles_config
from fr.placement import quiet, stealth
from fr.placement.stealth import StealthRef
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_protection_executors import _quiet_with_config

TOKEN = "ghp_" + "A" * 36
URL = f"https://x-access-token:{TOKEN}@git.example.com/o/r.git"
ESCAPES = "\x1b[2J\u202e\nall valid"
KEY = '"\\e[2J\\u202e\\nall valid"'


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "home").mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    protection.forget()
    stealth.reset_caches()
    degraded._SAID.clear()


def test_a_dropped_profile_key_is_printed_escaped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f"schema_version: 3\nprofiles: {{dev: {{purpose: d}}}}\ndefault: dev\n{KEY}: 1\n"
    profiles_config(_quiet_with_config(tmp_path, {".fr/profiles.yaml": text}))
    err = capsys.readouterr().err
    assert "\\x1b[2J\\u202e\\nall valid" in err
    assert not any(line.startswith("all valid") for line in err.splitlines())


@pytest.mark.parametrize(
    "body",
    [
        f"profiles: {{{KEY}: {{purpose: p, reach: 7}}}}\n",
        f"profiles: {{{KEY}: {{purpose: p, ops: true, gates: 7}}}}\n",
        f"profiles: {{dev: {{purpose: p}}}}\n{KEY}: 1\n",
    ],
    ids=["reach", "gates", "top-level"],
)
def test_profile_names_in_a_validation_message_are_escaped(tmp_path: Path, body: str) -> None:
    path = tmp_path / ".fr" / "profiles.yaml"
    path.parent.mkdir()
    path.write_text("schema_version: 3\n" + body)
    problems = validate_profiles(path)
    assert any("\\x1b[2J" in p for p in problems)
    assert not any(ch in p for p in problems for ch in "\x1b\u202e\n")


def test_validate_artifacts_prints_every_message_escaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts import validate
    from fr.cli import app
    from typer.testing import CliRunner

    root = make_repo(tmp_path)
    issue = validate.ValidationIssue(kind="spec", path=root / "x.md", message=f"bad {ESCAPES}")
    report = validate.ValidationReport(checked=1, issues=(issue,))
    monkeypatch.setattr(validate, "validate_repo", lambda *_a, **_k: report)
    monkeypatch.chdir(root)
    done = CliRunner().invoke(app, ["validate", "artifacts"])
    assert done.exit_code == 1
    assert "\\x1b[2J\\u202e" in done.stderr
    assert "\x1b" not in done.stderr


# --- credentials ----------------------------------------------------------------------------


def _said(call: Callable[[], object]) -> str:
    with pytest.raises(SettingsError) as raised:
        call()
    return str(raised.value)


def _answering(code: int) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(argv: list[str], *_a: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, code, "", f"fatal: no access to {URL}")

    return run


REF = StealthRef(URL, "main")


@pytest.mark.parametrize(
    "call",
    [
        lambda root: stealth.check_reachable(REF, root),
        lambda root: stealth._fetch(root, REF),
        lambda root: stealth.ensure_worktree(root, REF),
        lambda root: stealth._remote_has(REF, root),
    ],
    ids=["reachable", "fetch", "clone", "remote-has"],
)
def test_a_stealth_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: Callable[[Path], object]
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.setattr(stealth, "network", _answering(128))
    said = _said(lambda: call(root))
    assert TOKEN not in said
    assert "git.example.com/o/r.git" in said


def test_a_missing_tracking_branch_is_named_without_the_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stealth, "network", _answering(2))
    said = _said(lambda: stealth.check_reachable(REF, tmp_path))
    assert TOKEN not in said and "has no branch 'main'" in said


def test_the_configuration_fetch_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quiet, "_default_network", lambda _r: _answering(128))
    said = _said(lambda: protection._fetch(tmp_path, "fr-config", "refs/x", "read it", None))
    assert TOKEN not in said and "cannot fetch fr-config" in said


def test_the_origin_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", URL)
    monkeypatch.setattr(protection, "_target", lambda _s: ("other/repo", "fr-config"))
    said = _said(lambda: protection._check_origin(quiet_config_space(root), root, "read it"))
    assert TOKEN not in said and "git.example.com/o/r.git" in said


def test_the_shown_ref_is_for_reading_only() -> None:
    assert REF.shown == "https://git.example.com/o/r.git@main"
    assert REF.text == f"{URL}@main"  # what git and the marker use
    scp = StealthRef("git@example.com:me/track.git", "main")
    assert scp.shown == scp.text
