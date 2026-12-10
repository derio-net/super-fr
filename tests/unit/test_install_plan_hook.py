"""install.sh's plan-validation hook matches either artifact root (spec
2026-12-09-quiet-cutover R48; plan 2026-12-07-cutover phase 2, task 4).

fr's own older hook (its pattern names only the old root) is replaced in place; a hook
fr did not write is left alone. The functions are read out of install.sh and run alone.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

pytestmark = [
    pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq"),
    pytest.mark.own_artifacts,
]

INSTALL = Path(__file__).resolve().parents[2] / "scripts" / "install.sh"
_FNS = ("fr_plan_hook_command", "fr_old_plan_hook_command", "ensure_plan_hook", "warn")


def _bash(script: str) -> subprocess.CompletedProcess[str]:
    load = "; ".join(f'eval "$(sed -n \'/^{fn}() {{/,/^}}/p\' "$S")"' for fn in _FNS)
    return subprocess.run(
        ["bash", "-c", f"{load}; {script}"],
        env={
            "S": str(INSTALL),
            "FR_INSTALL_WARNINGS": "/dev/null",
            "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
        },
        capture_output=True,
        text=True,
        check=False,
    )


def _command(fn: str) -> str:
    done = _bash(fn)
    assert done.returncode == 0, done.stderr
    return done.stdout.removesuffix("\n")


def _settings(tmp_path: Path, command: str) -> Path:
    path = tmp_path / "settings.json"
    hook = {"type": "command", "command": command, "statusMessage": "Validating plan..."}
    path.write_text(
        json.dumps({"hooks": {"PostToolUse": [{"matcher": "Edit|Write", "hooks": [hook]}]}, "x": 1})
    )
    return path


def _commands(path: Path) -> list[str]:
    data = json.loads(path.read_text())
    return [h["command"] for group in data["hooks"]["PostToolUse"] for h in group["hooks"]]


def test_the_hook_matches_both_roots_and_the_old_one_only_the_old() -> None:
    new, old = _command("fr_plan_hook_command"), _command("fr_old_plan_hook_command")
    assert f"*/{ARTIFACT_ROOT}/plans/*.md" in new
    assert f"*/{OLD_ARTIFACT_ROOT}/plans/*.md" in new
    assert f"*/{OLD_ARTIFACT_ROOT}/plans/*.md" in old
    assert f"*/{ARTIFACT_ROOT}/plans/" not in old


def test_frs_own_older_hook_is_replaced(tmp_path: Path) -> None:
    path = _settings(tmp_path, _command("fr_old_plan_hook_command"))
    done = _bash(f'ensure_plan_hook "{path}"')
    assert done.returncode == 0, done.stderr
    assert _commands(path) == [_command("fr_plan_hook_command")]
    assert json.loads(path.read_text())["x"] == 1
    assert "updated" in done.stdout


def test_the_current_hook_is_already_present(tmp_path: Path) -> None:
    path = _settings(tmp_path, _command("fr_plan_hook_command"))
    before = path.read_text()
    done = _bash(f'ensure_plan_hook "{path}"')
    assert "already present" in done.stdout
    assert path.read_text() == before


def test_a_hook_fr_did_not_write_is_left_alone(tmp_path: Path) -> None:
    mine = "bash -c 'my-own validate-plans.sh wrapper'"
    path = _settings(tmp_path, mine)
    before = path.read_text()
    done = _bash(f'ensure_plan_hook "{path}"')
    assert path.read_text() == before
    assert "left alone" in done.stdout


def test_no_hook_prints_the_hint_with_both_roots(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{}\n")
    done = _bash(f'ensure_plan_hook "{path}"')
    assert path.read_text() == "{}\n"
    assert "Manual settings.json edit required" in done.stdout
    hint = json.loads(done.stdout[done.stdout.index("{") :])
    assert hint["hooks"][0]["command"] == _command("fr_plan_hook_command")


def test_a_symlinked_settings_file_stays_a_link_with_its_mode(tmp_path: Path) -> None:
    """Review p2-r3: the write-back is in place (`cat` into the file, as the VibeKanban
    cleanup does), so a symlinked settings.json stays a link and keeps its mode."""
    (tmp_path / "dotfiles").mkdir()
    real = _settings(tmp_path / "dotfiles", _command("fr_old_plan_hook_command"))
    real.chmod(0o644)
    link = tmp_path / "settings.json"
    link.symlink_to(real)
    done = _bash(f'ensure_plan_hook "{link}"')
    assert done.returncode == 0, done.stderr
    assert link.is_symlink() and link.resolve() == real.resolve()
    assert _commands(real) == [_command("fr_plan_hook_command")]
    assert real.stat().st_mode & 0o777 == 0o644
    assert not list(tmp_path.glob("settings.json.*"))
