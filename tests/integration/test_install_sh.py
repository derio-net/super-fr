"""Integration tests for scripts/install.sh.

Each test runs install.sh with a fake $HOME so nothing touches the real
user directory.

install.sh handles Claude Code plugin registration, OpenCode skill/command
delivery, rules, the fr CLI, stale skill cleanup, removal of what earlier
installs wrote for the retired VibeKanban runner, and the PostToolUse hook hint.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

# Every test here runs install.sh into a sandboxed home: the scenario tier, which a
# plain local run deselects (spec 2026-11-19-local-suite-cost R5).
pytestmark = [pytest.mark.scenario, pytest.mark.own_artifacts]

REPO_ROOT = Path(__file__).parent.parent.parent
INSTALL_SH = REPO_ROOT / "scripts" / "install.sh"


def _plugin_version(name: str = "super-fr") -> str:
    pj = REPO_ROOT / "plugins" / name / ".claude-plugin" / "plugin.json"
    return json.loads(pj.read_text())["version"]


@pytest.fixture()
def fake_home(tmp_path: Path) -> Path:
    """Set up a fake HOME with the minimal structure install.sh expects."""
    home = tmp_path / "home"
    home.mkdir()
    # $HOME/bin is on _run_install's PATH; callers drop stubs (uv, fr) there.
    (home / "bin").mkdir()
    seed_claude_files(home)
    return home


def _fresh_home(root: Path) -> Path:
    home = root / "home"
    home.mkdir()
    (home / "bin").mkdir()
    seed_claude_files(home)
    return home


@pytest.fixture(scope="module")
def installed_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """ONE plain install into a fresh fake HOME, shared by the tests that only READ what it
    left (spec 2026-11-19-local-suite-cost R3: each used to run install.sh itself). A test that
    changes the home, or installs twice, takes `fake_home` instead."""
    home = _fresh_home(tmp_path_factory.mktemp("installed"))
    _run_install(home)
    return home


@pytest.fixture(scope="module")
def installed_home_with_plugins(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """`installed_home`, from a home whose `installed_plugins.json` is the version-1 file
    that gates step 4 (what `TestPluginCacheDirectory` reads)."""
    home = _fresh_home(tmp_path_factory.mktemp("installed-plugins"))
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(
        json.dumps({"plugins": {}, "version": 1})
    )
    _run_install(home)
    return home


def seed_claude_files(home: Path) -> None:
    """The two files install.sh registers the plugin in, as the cloud setup script
    seeds them (spec 2026-10-07-cloud-triage §H): without them it now fails."""
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    installed = plugins / "installed_plugins.json"
    if not installed.exists():
        installed.write_text(json.dumps({"version": 2, "plugins": {}}))
    settings = home / ".claude" / "settings.json"
    if not settings.exists():
        settings.write_text("{}")


def _run_install(
    fake_home: Path,
    *extra_args: str,
    expect_fail: bool = False,
    xdg_config_home: Path | None = None,
    install_sh: Path = INSTALL_SH,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run install.sh with fake HOME, stubbing uv so step 10 is a no-op.

    Args:
        fake_home: The fake home directory to use as $HOME
        extra_args: Additional arguments to pass to install.sh
        expect_fail: If True, do not assert on return code
        xdg_config_home: If provided, set $XDG_CONFIG_HOME to this path (defaults to $HOME/.config)
    """
    # install.sh preflights `uv` on PATH. setup-uv@v4 on CI installs it to
    # $HOME/.local/bin, which isn't in the hermetic PATH below. Drop an
    # executable stub in $HOME/bin so the preflight passes and step 10's
    # `uv tool install` no-ops instead of polluting the runner's real uv.
    bin_dir = fake_home / "bin"
    bin_dir.mkdir(exist_ok=True)
    uv_stub = bin_dir / "uv"
    if not uv_stub.exists():
        uv_stub.write_text("#!/bin/sh\nexit 0\n")
        uv_stub.chmod(0o755)

    if xdg_config_home is None:
        xdg_config_home = fake_home / ".config"

    env = {
        "HOME": str(fake_home),
        "XDG_CONFIG_HOME": str(xdg_config_home),
        "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/local/bin",
        # Bypass the main/clean/in-sync gate: integration tests run install.sh
        # from the repo checkout (often detached HEAD on CI), which would
        # always fail the gate. The escape hatch is documented in install.sh.
        "FR_INSTALL_SKIP_PREFLIGHT": "1",
        **(extra_env or {}),
    }
    # In the fake home, not the checkout under test: a real `fr` the installer calls judges
    # the repository it runs in, and that one's refs move under a parallel suite (gh#2177).
    result = subprocess.run(
        ["bash", str(install_sh), *extra_args],
        capture_output=True,
        text=True,
        env=env,
        cwd=fake_home,
    )
    if not expect_fail:
        assert result.returncode == 0, (
            f"install.sh failed (rc={result.returncode}):\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
    return result


# ── Registration prerequisites (cloud-triage R19) ─────────────────────


class TestInstallRefusesWithoutRegistrationFiles:
    """install.sh used to warn and exit 0 when it could not register the plugin,
    so a cloud environment's setup script reported success over a session with no
    plugin (spec 2026-10-07-cloud-triage R19, §H). It now fails, naming the file."""

    @pytest.mark.parametrize(
        "missing", [".claude/plugins/installed_plugins.json", ".claude/settings.json"]
    )
    def test_a_missing_registration_file_fails_naming_it(
        self, fake_home: Path, missing: str
    ) -> None:
        (fake_home / missing).unlink()

        result = _run_install(fake_home, expect_fail=True)

        assert result.returncode != 0
        assert missing.rsplit("/", 1)[-1] in result.stderr
        assert "fr cloud setup-script" in result.stderr

    def test_with_both_files_it_registers_the_plugin(self, installed_home: Path) -> None:
        installed = json.loads(
            (installed_home / ".claude" / "plugins" / "installed_plugins.json").read_text()
        )
        assert "super-fr@derio-net--super-fr" in installed["plugins"]


def _skill_files(plugin_root: Path) -> dict[str, bytes]:
    skills = plugin_root / "skills"
    return {
        str(p.relative_to(skills)): p.read_bytes()
        for p in skills.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }


@pytest.mark.parametrize("plugin", ["super-fr", "super-fr-dispatch"])
def test_the_skills_claude_code_loads_are_the_shipped_ones(tmp_path: Path, plugin: str) -> None:
    """gh#2173: Claude Code runs a plugin from the `installPath` it was registered with, not
    from the marketplace copy, so that directory is what an install and an upgrade must
    bring to the source, whatever an older release left in it."""
    home = _fresh_home(tmp_path)
    shipped = _skill_files(REPO_ROOT / "plugins" / plugin)
    assert shipped

    def runtime() -> Path:
        registry = home / ".claude" / "plugins" / "installed_plugins.json"
        entry = json.loads(registry.read_text())["plugins"][f"{plugin}@derio-net--super-fr"]
        return Path(entry[0]["installPath"])

    _run_install(home)
    assert _skill_files(runtime()) == shipped

    # An older release: one skill's text differs at the same length and mtime (what rsync's
    # quick check skips), one skill it lacks, and one that is retired since.
    skills = runtime() / "skills"
    changed, *others = sorted(skills.glob("*/SKILL.md"))
    before = changed.stat()
    changed.write_bytes(bytes(reversed(changed.read_bytes())))
    os.utime(changed, ns=(before.st_atime_ns, before.st_mtime_ns))
    for other in others[:1]:
        shutil.rmtree(other.parent)
    (skills / "retired").mkdir()
    (skills / "retired" / "SKILL.md").write_text("retired\n")
    assert _skill_files(runtime()) != shipped

    _run_install(home)
    assert _skill_files(runtime()) == shipped


def test_every_shipped_skill_reaches_every_harness(tmp_path: Path) -> None:
    """The core plugin's skills in the marketplace, OpenCode and Hermes trees. What Claude
    Code itself loads, the dispatch plugin included, is the test above."""
    home = _fresh_home(tmp_path)
    _run_install(home, extra_env={"OPENCODE_SKILLS_INSTALL": "1", "HERMES_SKILLS_INSTALL": "1"})
    canonical = REPO_ROOT / "plugins" / "super-fr" / "skills"
    shipped = {p.parent.name: p.read_bytes() for p in canonical.glob("*/SKILL.md")}
    assert {"fr-goal", "fr-wayfinding"} <= set(shipped)
    for tree in (
        ".claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/skills",
        ".config/opencode/skills",
        ".hermes/skills/fr",
    ):
        installed = {p.parent.name: p.read_bytes() for p in (home / tree).glob("*/SKILL.md")}
        assert installed == shipped, tree


class TestOpenCodeOnlyHomeStillInstalls:
    """p7-r2: the refusal is for homes where Claude Code is in play (`~/.claude`
    present, `claude` on PATH, or FR_REQUIRE_PLUGIN=1, which the cloud setup script
    sets). An OpenCode- or Hermes-only home keeps warning and skipping the plugin
    registration — including on a re-run, after install.sh made `~/.claude/rules`."""

    @pytest.fixture()
    def opencode_home(self, tmp_path: Path) -> Path:
        home = tmp_path / "home"
        (home / ".config" / "opencode").mkdir(parents=True)
        return home

    def test_it_installs_and_reinstalls_without_claude_code(self, opencode_home: Path) -> None:
        first = _run_install(opencode_home)
        second = _run_install(opencode_home)

        for result in (first, second):
            assert "cannot register the super-fr plugin" not in result.stderr
        assert (opencode_home / ".config" / "opencode" / "skills" / "fr-goal").is_dir()
        assert not (opencode_home / ".claude" / "plugins" / "installed_plugins.json").exists()

    def test_fr_require_plugin_refuses_there(self, opencode_home: Path) -> None:
        result = _run_install(opencode_home, expect_fail=True, extra_env={"FR_REQUIRE_PLUGIN": "1"})

        assert result.returncode != 0
        assert "installed_plugins.json" in result.stderr

    def test_claude_on_path_refuses_there(self, opencode_home: Path) -> None:
        claude = opencode_home / "bin" / "claude"
        claude.parent.mkdir(parents=True)
        claude.write_text("#!/bin/sh\nexit 0\n")
        claude.chmod(0o755)

        result = _run_install(opencode_home, expect_fail=True)

        assert result.returncode != 0
        assert "installed_plugins.json" in result.stderr


def test_the_cloud_setup_script_requires_the_plugin() -> None:
    """p7-r2: the cloud setup script asks install.sh to refuse a missing registration."""
    from fr import cloud

    script = cloud.setup_script()
    assert "FR_REQUIRE_PLUGIN=1" in script
    assert 'FR_REQUIRE_PLUGIN=1 bash -c "$bootstrap" bootstrap.sh' in script


# ── Rules ────────────────────────────────────────────────────────────


class TestInstallRules:
    def test_installs_rule_file(self, installed_home: Path) -> None:
        rule = installed_home / ".claude" / "rules" / "fr-plan-override.md"
        assert rule.exists()
        assert "fr-plan" in rule.read_text().lower()

    def test_replaces_stale_symlink_rule(self, fake_home: Path) -> None:
        """If the rule is a symlink to a removed target, install still succeeds."""
        rules_dir = fake_home / ".claude" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        stale = rules_dir / "fr-plan-override.md"
        stale.symlink_to("/nonexistent/old/path")

        _run_install(fake_home)

        assert stale.exists()
        assert not stale.is_symlink()

    def test_idempotent(self, fake_home: Path) -> None:
        """Running install twice doesn't fail or corrupt anything."""
        _run_install(fake_home)
        _run_install(fake_home)

        assert (fake_home / ".claude" / "rules" / "fr-plan-override.md").exists()


# ── VibeKanban residue (spec 2026-11-14-retire-vibekanban R5) ───────

# What `install.sh --install-bridge` wrote before VK support was removed.
_FR_WRAPPER = '#!/bin/bash\nexec "/opt/py/bin/python" -m fr_vk.bridge "$@"\n'


class TestVkResidue:
    def test_install_writes_no_vk_mcp_entry_and_no_vk_warning(self, fake_home: Path) -> None:
        result = _run_install(fake_home)

        assert not (fake_home / ".claude" / ".mcp.json").exists()
        assert "vibe-kanban" not in result.stdout + result.stderr
        assert "VK MCP" not in result.stdout + result.stderr

    def test_an_existing_mcp_config_gains_no_vk_entry(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        servers = {"mcpServers": {"other-server": {"command": "other", "args": []}}}
        mcp.write_text(json.dumps(servers))

        _run_install(fake_home)

        data = json.loads(mcp.read_text())
        assert "vibe_kanban" not in data["mcpServers"]
        assert data == servers

    def test_removal_keeps_the_config_files_mode(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.write_text(json.dumps({"mcpServers": {"vibe_kanban": {"command": "/old"}}}))
        mcp.chmod(0o600)

        _run_install(fake_home)

        assert "vibe_kanban" not in json.loads(mcp.read_text())["mcpServers"]
        assert stat.S_IMODE(mcp.stat().st_mode) == 0o600

    def test_removal_writes_through_a_symlinked_config(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        target = tmp_path / "dotfiles" / "mcp.json"
        target.parent.mkdir()
        target.write_text(json.dumps({"mcpServers": {"vibe_kanban": {"command": "/old"}}}))
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.symlink_to(target)

        _run_install(fake_home)

        assert mcp.is_symlink() and mcp.resolve() == target.resolve()
        assert json.loads(target.read_text())["mcpServers"] == {}

    def test_removes_only_the_vibe_kanban_entry_and_says_so(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        other = {"command": "other", "args": []}
        mcp.write_text(
            json.dumps({"mcpServers": {"other-server": other, "vibe_kanban": {"command": "/old"}}})
        )

        result = _run_install(fake_home)

        assert json.loads(mcp.read_text())["mcpServers"] == {"other-server": other}
        lines = [ln for ln in result.stdout.splitlines() if "vibe_kanban" in ln]
        assert len(lines) == 1 and "Removed" in lines[0], result.stdout

    def test_an_mcp_config_without_the_entry_is_byte_identical(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        original = '{ "mcpServers": {"other-server": {"command": "other"}} }\n'
        mcp.write_text(original)

        result = _run_install(fake_home)

        assert mcp.read_text() == original
        assert "vibe_kanban" not in result.stdout

    def test_removes_an_fr_written_wrapper_at_the_default_path(self, fake_home: Path) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(_FR_WRAPPER)

        result = _run_install(fake_home)

        assert not wrapper.exists()
        assert f"Removed {wrapper}" in result.stdout

    def test_removes_an_fr_written_wrapper_at_vk_bridge_wrapper_path(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        wrapper = tmp_path / "opt" / "vk-bridge" / "run.sh"
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text(_FR_WRAPPER)

        result = _run_install(fake_home, extra_env={"VK_BRIDGE_WRAPPER_PATH": str(wrapper)})

        assert not wrapper.exists()
        assert f"Removed {wrapper}" in result.stdout

    def test_keeps_a_foreign_file_at_the_wrapper_path(self, fake_home: Path) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text("#!/bin/sh\necho my own tool\n")

        result = _run_install(fake_home)

        assert wrapper.read_text() == "#!/bin/sh\necho my own tool\n"
        assert str(wrapper) not in result.stdout

    def test_keeps_a_file_that_only_mentions_the_bridge_module(self, fake_home: Path) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        body = '#!/bin/sh\n# replaces the old fr_vk.bridge wrapper\nexec my-bridge "$@"\n'
        wrapper.write_text(body)

        result = _run_install(fake_home)

        assert wrapper.read_text() == body
        assert str(wrapper) not in result.stdout

    def test_install_bridge_refuses_naming_the_removal(self, fake_home: Path) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"

        result = _run_install(fake_home, "--install-bridge", expect_fail=True)

        assert result.returncode == 2
        assert "VibeKanban support was removed" in result.stdout + result.stderr
        assert "crontab" in result.stderr
        assert not wrapper.exists()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root writes a 0400 file")
    def test_an_unwritable_config_warns_and_the_install_continues(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        original = json.dumps({"mcpServers": {"vibe_kanban": {"command": "/old"}}})
        mcp.write_text(original)
        mcp.chmod(0o400)
        # A stale world-readable sidecar must not keep its mode: the copy is made 0600.
        sidecar = mcp.with_name(".mcp.json.tmp")
        sidecar.write_text("stale")
        sidecar.chmod(0o644)

        result = _run_install(fake_home)

        assert "WARNING: could not remove vibe_kanban from" in result.stderr
        assert "delete mcpServers.vibe_kanban by hand" in result.stderr
        assert str(sidecar) in result.stderr  # the recoverable copy is named
        assert mcp.read_text() == original
        assert stat.S_IMODE(sidecar.stat().st_mode) & 0o077 == 0
        assert "vibe_kanban" not in json.loads(sidecar.read_text())["mcpServers"]

    def test_the_sidecar_is_gone_after_a_removal(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.write_text(json.dumps({"mcpServers": {"vibe_kanban": {"command": "/old"}}}))
        sidecar = mcp.with_name(".mcp.json.tmp")
        sidecar.write_text("stale")
        sidecar.chmod(0o644)

        _run_install(fake_home)

        assert "vibe_kanban" not in json.loads(mcp.read_text())["mcpServers"]
        assert not sidecar.exists()

    def test_a_config_jq_cannot_parse_is_left_alone(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.write_text('{"mcpServers": {"vibe_kanban": {}}}\n')
        jq = shutil.which("jq")
        assert jq
        # A jq whose `del` fails: the sidecar is removed and the config untouched.
        stub = fake_home / "bin" / "jq"
        stub.write_text(f'#!/bin/sh\ncase "$1" in del*) exit 5;; esac\nexec {jq} "$@"\n')
        stub.chmod(0o755)

        result = _run_install(fake_home)

        assert mcp.read_text() == '{"mcpServers": {"vibe_kanban": {}}}\n'
        assert "WARNING: could not remove vibe_kanban from" in result.stderr
        assert not mcp.with_name(".mcp.json.tmp").exists()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root removes from a 0555 directory")
    def test_a_wrapper_that_cannot_be_removed_warns_and_the_install_continues(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        locked = tmp_path / "locked"
        locked.mkdir()
        wrapper = locked / "vk-bridge"
        wrapper.write_text(_FR_WRAPPER)
        locked.chmod(0o555)
        try:
            result = _run_install(fake_home, extra_env={"VK_BRIDGE_WRAPPER_PATH": str(wrapper)})
        finally:
            locked.chmod(0o755)

        assert wrapper.exists()
        assert f"WARNING: could not remove {wrapper}" in result.stderr
        assert f"Removed {wrapper}" not in result.stdout
        assert (fake_home / ".claude" / "rules" / "fr-plan-override.md").exists()

    @staticmethod
    def _crontab_stub(home: Path, line: str) -> None:
        stub = home / "bin" / "crontab"
        stub.write_text(f"#!/bin/sh\n[ \"$1\" = -l ] && echo '{line}'\nexit 0\n")
        stub.chmod(0o755)

    @pytest.mark.parametrize("fr_written", [True, False])
    def test_a_crontab_entry_naming_the_wrapper_gets_a_hint(
        self, fake_home: Path, fr_written: bool
    ) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(_FR_WRAPPER if fr_written else "#!/bin/sh\necho mine\n")
        self._crontab_stub(fake_home, f"*/5 * * * * {wrapper} --tick")

        result = _run_install(fake_home)

        assert wrapper.exists() is not fr_written
        assert "crontab -e" in result.stdout, result.stdout

    def test_no_crontab_hint_without_a_wrapper(self, fake_home: Path) -> None:
        self._crontab_stub(fake_home, "*/5 * * * * /usr/local/bin/vk-bridge --tick")

        result = _run_install(fake_home)

        assert "crontab -e" not in result.stdout


# ── Stale skill cleanup ─────────────────────────────────────────────


class TestUserSkillsUntouched:
    def test_preserves_user_skills(self, fake_home: Path) -> None:
        """Other user-level skills should not be touched."""
        skills_dir = fake_home / ".claude" / "skills"
        skills_dir.mkdir(parents=True)
        other = skills_dir / "my-custom-skill"
        other.mkdir()
        (other / "SKILL.md").write_text("keep me")

        _run_install(fake_home)

        assert other.exists()

    def test_installs_with_no_skills_dir(self, fake_home: Path) -> None:
        """A home with no user-level skills directory installs cleanly."""
        _run_install(fake_home)  # no skills dir pre-existing


# ── Uninstall path ───────────────────────────────────────────────────


class TestUninstall:
    def _extract_installed_rule_filenames(self) -> set[str]:
        """Extract rule filenames from install.sh's installation declarations."""
        script = INSTALL_SH.read_text()
        import re

        # Prefer the install-side array so this remains coupled to the same
        # authoritative list used by both install and uninstall.
        array = re.search(r"CLAUDE_RULES=\(([^)]*)\)", script)
        assert array, "CLAUDE_RULES array not found in install.sh"
        return set(re.findall(r"[\w.-]+\.md", array.group(1)))

    def test_removes_all_installed_rules_on_uninstall(self, fake_home: Path) -> None:
        """Uninstall removes every rule that install.sh installs.

        This derives the rule filenames from install.sh, installs, and asserts
        each is absent after uninstall.
        """
        # Install
        _run_install(fake_home)

        # Get expected installed rules from install.sh
        installed_rules = self._extract_installed_rule_filenames()
        assert installed_rules, "No rules found in install.sh"

        # Verify they were actually installed
        rules_dir = fake_home / ".claude" / "rules"
        for rule_file in installed_rules:
            assert (rules_dir / rule_file).exists(), (
                f"Rule {rule_file} should be installed by install.sh"
            )

        # Uninstall
        _run_install(fake_home, "--uninstall")

        # Verify all installed rules are removed
        for rule_file in installed_rules:
            assert not (rules_dir / rule_file).exists(), (
                f"Rule {rule_file} should be removed by --uninstall but still exists"
            )

    def test_removes_rules(self, fake_home: Path) -> None:
        _run_install(fake_home)
        _run_install(fake_home, "--uninstall")

        assert not (fake_home / ".claude" / "rules" / "fr-plan-override.md").exists()

    def test_removes_vk_from_mcp_config(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.write_text(json.dumps({"mcpServers": {"vibe_kanban": {"command": "/old"}}}))

        _run_install(fake_home, "--uninstall")

        data = json.loads(mcp.read_text())
        assert "vibe_kanban" not in data["mcpServers"]

    def test_removes_an_fr_written_wrapper_on_uninstall(self, fake_home: Path) -> None:
        wrapper = fake_home / ".local" / "bin" / "vk-bridge"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(_FR_WRAPPER)

        _run_install(fake_home, "--uninstall")

        assert not wrapper.exists()

    def test_preserves_other_mcp_servers_on_uninstall(self, fake_home: Path) -> None:
        mcp = fake_home / ".claude" / ".mcp.json"
        mcp.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "other-server": {"command": "other", "args": []},
                        "vibe_kanban": {"command": "/old", "args": []},
                    }
                }
            )
        )

        _run_install(fake_home, "--uninstall")

        data = json.loads(mcp.read_text())
        assert "other-server" in data["mcpServers"]
        assert "vibe_kanban" not in data["mcpServers"]

    def test_uninstall_idempotent(self, fake_home: Path) -> None:
        """Uninstalling when nothing is installed should not fail."""
        result = _run_install(fake_home, "--uninstall")
        assert result.returncode == 0


def test_install_sh_smokes_fr_binary_not_vk():
    """The uv stub hides step 10 from CI — at least pin the script text:
    the smoke check must probe the `fr` entry point (the `vk` script was
    deleted in v3; probing it fails every real install)."""
    script = INSTALL_SH.read_text()
    assert 'fr_bin="$(uv tool dir 2>/dev/null)/fr/bin/fr"' in script
    assert '"$fr_bin" --version' in script
    assert "/fr/bin/vk" not in script


def test_install_sh_no_longer_prints_validator_wrapper_per_repo_step(fake_home: Path) -> None:
    result = _run_install(fake_home)

    assert "Per-repo step" not in result.stdout
    assert "install-validator-wrapper.sh" not in result.stdout


# ── fr CLI install resilience (transient uv-tool flakiness) ──────────
#
# Root cause (docs/superpowers/debugging/2026-07-05-install-uv-tool-flaky.md):
# `uv tool install --force` removes the tool env in place; on macOS that rmdir
# intermittently fails with "Directory not empty" (ENOTEMPTY), and a freshly
# built env can fail a one-shot `fr --version` before it quiesces. Both are
# transient (the operator saw fail→fail→succeed with no manual fix). Step 10
# must retry rather than turn a momentary hiccup into a hard install abort.

# A stateful `uv` stub: `tool install` fails its first $UV_STUB_INSTALL_FAILS
# invocations with the real ENOTEMPTY message, then installs an `fr` entry
# point that fails its first $UV_STUB_SMOKE_FAILS `--version` calls.
_UV_RESILIENCE_STUB = r"""#!/bin/sh
case "$1 $2" in
"tool dir")
  printf '%s\n' "$UV_STUB_TOOLDIR"
  ;;
"tool install")
  c="$UV_STUB_STATE/install_count"
  n=$(cat "$c" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$c"
  if [ "$n" -le "${UV_STUB_INSTALL_FAILS:-0}" ]; then
    echo "error: failed to remove directory \`$UV_STUB_TOOLDIR/fr/lib\`:" \
         "Directory not empty (os error 66)" >&2
    exit 2
  fi
  mkdir -p "$UV_STUB_TOOLDIR/fr/bin"
  cat > "$UV_STUB_TOOLDIR/fr/bin/fr" <<'FR'
#!/bin/sh
if [ "$1" = "--version" ]; then
  sc="$UV_STUB_STATE/smoke_count"
  m=$(cat "$sc" 2>/dev/null || echo 0); m=$((m + 1)); echo "$m" > "$sc"
  if [ "$m" -le "${UV_STUB_SMOKE_FAILS:-0}" ]; then exit 1; fi
  echo "fr 9.9.9"
fi
FR
  chmod +x "$UV_STUB_TOOLDIR/fr/bin/fr"
  echo "Installed 1 executable: fr"
  ;;
"tool uninstall")
  rm -rf "$UV_STUB_TOOLDIR/fr"
  ;;
*)
  exit 0
  ;;
esac
"""


class TestFrCliInstallResilience:
    def _run(
        self,
        fake_home: Path,
        tmp_path: Path,
        *,
        install_fails: int = 0,
        smoke_fails: int = 0,
    ) -> tuple[subprocess.CompletedProcess[str], Path]:
        bin_dir = fake_home / "bin"
        bin_dir.mkdir(exist_ok=True)
        uv_stub = bin_dir / "uv"
        uv_stub.write_text(_UV_RESILIENCE_STUB)
        uv_stub.chmod(0o755)

        tooldir = tmp_path / "uv-tools"
        tooldir.mkdir()
        state = tmp_path / "uv-state"
        state.mkdir()

        env = {
            "HOME": str(fake_home),
            "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/local/bin",
            "FR_INSTALL_SKIP_PREFLIGHT": "1",
            "UV_STUB_TOOLDIR": str(tooldir),
            "UV_STUB_STATE": str(state),
            "UV_STUB_INSTALL_FAILS": str(install_fails),
            "UV_STUB_SMOKE_FAILS": str(smoke_fails),
            # Keep retries instant in CI.
            "FR_INSTALL_RETRY_SLEEP": "0",
        }
        result = subprocess.run(
            ["bash", str(INSTALL_SH)],
            capture_output=True,
            text=True,
            env=env,
        )
        return result, state

    def _install_count(self, state: Path) -> int:
        f = state / "install_count"
        return int(f.read_text()) if f.exists() else 0

    def test_retries_transient_enotempty_then_succeeds(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        """One ENOTEMPTY from `uv tool install` must not abort the install —
        step 10 retries and recovers (the operator's fail→succeed)."""
        result, state = self._run(fake_home, tmp_path, install_fails=1)

        assert result.returncode == 0, (
            f"transient ENOTEMPTY should be retried, not fatal:\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        assert self._install_count(state) >= 2, "install should have been retried"
        assert "Installation complete" in result.stdout

    def test_retries_flaky_smoke_check(self, fake_home: Path, tmp_path: Path) -> None:
        """A freshly built env that fails its first `fr --version` must be
        retried, not reported as 'installed but does not run'."""
        result, _ = self._run(fake_home, tmp_path, install_fails=0, smoke_fails=1)

        assert result.returncode == 0, (
            f"transient smoke-check failure should be retried:\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        assert "does not run" not in result.stderr
        assert "Installation complete" in result.stdout

    def test_gives_up_loudly_after_max_install_attempts(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        """A persistent (non-transient) install failure must still fail loud —
        retry must be bounded, never an infinite loop or a silent pass."""
        result, state = self._run(fake_home, tmp_path, install_fails=99)

        assert result.returncode != 0, "persistent failure must not be masked"
        assert self._install_count(state) >= 2, "should have retried before giving up"
        assert "Directory not empty" in (result.stdout + result.stderr)


# ── Plugin cache: `current` is one real directory, synced in place ──


class TestPluginCacheDirectory:
    """installPath is `<cache>/<plugin>/current`, a real directory updated in
    place. It used to be a symlink to a version dir with current + one
    previous kept, which assumed a session keeps installPath literal
    (docs/superpowers/debugging/2026-06-21-plugin-cache-symlink-installpath.md).
    It does not: Claude Code runs a session's hooks from the RESOLVED path, so
    the prune deleted it two releases later (gh#938; the release-by-release
    regression is tests/integration/test_install_atomic.py)."""

    @pytest.fixture()
    def home_with_plugins(self, fake_home: Path) -> Path:
        """fake_home plus the installed_plugins.json that gates step 4."""
        plugins = fake_home / ".claude" / "plugins"
        plugins.mkdir(parents=True, exist_ok=True)
        (plugins / "installed_plugins.json").write_text(json.dumps({"plugins": {}, "version": 1}))
        return fake_home

    def _cache_dir(self, home: Path, plugin: str = "super-fr") -> Path:
        return home / ".claude" / "plugins" / "cache" / "derio-net--super-fr" / plugin

    def _installed(self, home: Path) -> dict:
        return json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())

    def test_installpath_is_the_current_directory(self, installed_home_with_plugins: Path) -> None:
        home_with_plugins = installed_home_with_plugins
        entry = self._installed(home_with_plugins)["plugins"]["super-fr@derio-net--super-fr"][0]
        assert entry["installPath"].endswith("/cache/derio-net--super-fr/super-fr/current")
        current = Path(entry["installPath"])
        assert current.is_dir() and not current.is_symlink(), "current must be a real directory"
        # The recorded version still tracks the real plugin version, and so does the content.
        assert entry["version"] == _plugin_version("super-fr")
        pj = json.loads((current / ".claude-plugin" / "plugin.json").read_text())
        assert pj["version"] == _plugin_version("super-fr")

    def test_first_install_leaves_only_current(self, installed_home_with_plugins: Path) -> None:
        home_with_plugins = installed_home_with_plugins
        cache = self._cache_dir(home_with_plugins)
        assert sorted(p.name for p in cache.iterdir()) == ["current"]

    def test_reinstall_updates_in_place(self, home_with_plugins: Path) -> None:
        _run_install(home_with_plugins)
        current = self._cache_dir(home_with_plugins) / "current"
        inode = current.stat().st_ino
        stray = current / "hooks" / "removed-upstream.sh"
        stray.write_text("exit 0\n")
        _run_install(home_with_plugins)
        assert current.stat().st_ino == inode, "the directory a session holds must not be replaced"
        assert not stray.exists(), "a file gone from the source is gone from current"

    def test_legacy_version_dirs_go_by_age_not_by_count(self, home_with_plugins: Path) -> None:
        cache = self._cache_dir(home_with_plugins)
        for name in ("1.0.0", "1.0.1", "1.0.2", "9.9.9"):
            (cache / name).mkdir(parents=True)
        os.utime(cache / "9.9.9", (1, 1))  # over a week old
        _run_install(home_with_plugins)
        assert not (cache / "9.9.9").exists()
        for name in ("1.0.0", "1.0.1", "1.0.2"):
            assert (cache / name).is_dir(), f"{name} is recent: a session may still hold it"

    def test_dispatch_plugin_gets_the_same_layout(self, installed_home_with_plugins: Path) -> None:
        home_with_plugins = installed_home_with_plugins
        current = self._cache_dir(home_with_plugins, "super-fr-dispatch") / "current"
        assert current.is_dir() and not current.is_symlink()
        entry = self._installed(home_with_plugins)["plugins"][
            "super-fr-dispatch@derio-net--super-fr"
        ][0]
        assert entry["installPath"].endswith("/cache/derio-net--super-fr/super-fr-dispatch/current")


# ── Workflow manifests ──────────────────────────────────────────────


class TestMarketplaceRsyncSkipsLocalState:
    """gh#630: the marketplace rsync copies the repo root wholesale. Local
    state there (coverage data, which xdist workers create and delete while
    the rsync walks it, and the container venv) must not ship, and must not
    be able to fail the copy. Runs from a copy of the tracked tree, so the
    stray files never touch the real checkout."""

    STRAYS = (".coverage", ".coverage.host.1234.XyZ", ".venv-container/bin/python")

    def test_local_state_never_reaches_the_marketplace(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        tracked = (
            subprocess.run(
                ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
                capture_output=True,
                check=True,
            )
            .stdout.decode()
            .split("\0")
        )
        checkout = tmp_path / "checkout"
        for rel in filter(None, tracked):
            src = REPO_ROOT / rel
            if src.is_file():
                (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, checkout / rel)
        for rel in self.STRAYS:
            (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
            (checkout / rel).write_text("local state\n")

        _run_install(fake_home, install_sh=checkout / "scripts" / "install.sh")

        marketplace = fake_home / ".claude" / "plugins" / "marketplaces" / "derio-net--super-fr"
        assert (marketplace / "scripts" / "install.sh").is_file()
        shipped = [rel for rel in self.STRAYS if (marketplace / rel).exists()]
        assert not shipped, f"local state copied into the marketplace: {shipped}"


class TestInstallWorkflows:
    """Drift guard for shipped workflow manifests (spec §4.A, Phase 11).

    Unlike rules (test_install_copies_rules.py) or the OpenCode skill mirror
    (test_install_copies_opencode_skills.py), a shipped workflow manifest
    needs NO per-file `cp` line: `plugins/super-fr/defaults/workflows/` lives inside
    `plugins/super-fr/`, so it rides the same wholesale, un-excluded rsync
    (`$PLUGIN_ROOT/` -> `$MARKETPLACE_DIR/`) every other file under
    `plugins/super-fr/` already takes. These tests prove that delivery for
    real rather than trusting the absence of an `--exclude` — an install.sh
    edit that added one (or moved the rsync source) would fail this loudly,
    which is the whole point of a drift guard.

    `fr._shipped.marketplace_dir("workflows")`, the walk's last source, is
    literally `$HOME/.claude/plugins/marketplaces/derio-net--super-fr/
    plugins/super-fr/defaults/workflows` — i.e. `$MARKETPLACE_DIR/plugins/super-fr/
    defaults/workflows` — so the marketplace directory (not the version-pinned cache)
    is the one this module's own runtime lookup actually reads.
    """

    @staticmethod
    def _installed(home: Path, kind: str) -> Path:
        from fr._shipped import MARKETPLACE_ROOT, plugin_rel

        return home / MARKETPLACE_ROOT / plugin_rel(kind)

    def test_shipped_manifest_lands_in_the_marketplace_directory(
        self, installed_home: Path
    ) -> None:
        manifest = self._installed(installed_home, "workflows") / "fr-goal.yaml"
        assert manifest.exists(), (
            "plugins/super-fr/defaults/workflows/fr-goal.yaml must be delivered by install.sh's "
            "marketplace-directory rsync"
        )
        assert "workflow: fr-goal" in manifest.read_text()

    def test_shipped_manifest_matches_the_repo_source_byte_for_byte(
        self, installed_home: Path
    ) -> None:
        installed = self._installed(installed_home, "workflows") / "fr-goal.yaml"
        source = REPO_ROOT / "plugins" / "super-fr" / "defaults" / "workflows" / "fr-goal.yaml"
        assert installed.read_text() == source.read_text()

    @pytest.mark.parametrize("kind", ["workflows", "verifications", "lenses", "stations"])
    def test_every_shipped_default_is_delivered(self, installed_home: Path, kind: str) -> None:
        """Every kind of the one defaults tree (spec 2026-11-19-event-driven-a-la-carte
        R15) rides the same rsync, byte for byte."""
        source_dir = REPO_ROOT / "plugins" / "super-fr" / "defaults" / kind
        installed_dir = self._installed(installed_home, kind)
        source_names = sorted(p.name for p in source_dir.glob("*.yaml"))
        assert source_names, f"expected at least one shipped {kind} manifest"
        installed_names = sorted(p.name for p in installed_dir.glob("*.yaml"))
        assert installed_names == source_names
        for name in source_names:
            assert (installed_dir / name).read_bytes() == (source_dir / name).read_bytes()


# ── fr-herdr rides beside fr: `--with-executables-from` and a second PATH link ──

_UV_PATH_LINK_STUB = r"""#!/bin/sh
# Records each `uv tool install` and builds the tool env the way uv does: the entry
# points live under <tool dir>/fr/bin, and `fr-herdr` only when asked for it.
case "$1 $2 $3" in
"tool install --help")
  echo "Usage: uv tool install [OPTIONS] <PACKAGE>"
  echo "      --with <WITH>"
  [ -n "${UV_STUB_OLD_UV:-}" ] || echo "      --with-executables-from <WITH_EXECUTABLES_FROM>"
  ;;
"tool dir --bin") printf '%s\n' "$UV_STUB_BINDIR" ;;
"tool dir "*) printf '%s\n' "${UV_TOOL_DIR:-$UV_STUB_TOOLDIR}" ;;
"tool install "*)
  td="${UV_TOOL_DIR:-$UV_STUB_TOOLDIR}"
  echo "INSTALL tooldir=$td" >> "$UV_STUB_LOG"
  for a in "$@"; do printf '  %s\n' "$a" >> "$UV_STUB_LOG"; done
  # what the PATH link names while this install is running (staged, or uv's own env)
  echo "link-fr-herdr=$(readlink "$UV_STUB_BINDIR/fr-herdr" 2>/dev/null)" >> "$UV_STUB_LOG"
  mkdir -p "$td/fr/bin"
  printf '#!/bin/sh\necho "fr 9.9.9"\n' > "$td/fr/bin/fr"
  chmod +x "$td/fr/bin/fr"
  # `--with fr-herdr` puts its script in the tool env's bin whatever the flag says;
  # the flag only makes uv link it into the bin dir (this stub never does that part).
  if [ -z "${UV_STUB_NO_HERDR:-}" ]; then
    printf '#!/bin/sh\nexit 0\n' > "$td/fr/bin/fr-herdr"
    chmod +x "$td/fr/bin/fr-herdr"
  fi
  ;;
*) exit 0 ;;
esac
"""


class TestFrHerdrOnPath:
    @staticmethod
    def _run(
        fake_home: Path,
        tmp_path: Path,
        *,
        preexisting_fr: bool,
        no_herdr: bool = False,
        old_uv: bool = False,
    ) -> tuple[subprocess.CompletedProcess[str], Path, Path, Path]:
        bin_dir = fake_home / "bin"
        bin_dir.mkdir(exist_ok=True)
        (bin_dir / "uv").write_text(_UV_PATH_LINK_STUB)
        (bin_dir / "uv").chmod(0o755)
        path_bin = tmp_path / "path-bin"
        path_bin.mkdir()
        tooldir = tmp_path / "uv-tools"
        tooldir.mkdir()
        log = tmp_path / "uv.log"
        if preexisting_fr:  # a live fr link makes install.sh stage a copy aside first
            old = tmp_path / "old-fr"
            old.write_text("#!/bin/sh\n")
            (path_bin / "fr").symlink_to(old)
        env = {
            "HOME": str(fake_home),
            "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/local/bin",
            "FR_INSTALL_SKIP_PREFLIGHT": "1",
            "FR_INSTALL_RETRY_SLEEP": "0",
            "FR_INSTALL_DRAIN_SECONDS": "0",
            "UV_STUB_BINDIR": str(path_bin),
            "UV_STUB_TOOLDIR": str(tooldir),
            "UV_STUB_LOG": str(log),
        }
        if no_herdr:
            env["UV_STUB_NO_HERDR"] = "1"
        if old_uv:
            env["UV_STUB_OLD_UV"] = "1"
        result = subprocess.run(["bash", str(INSTALL_SH)], capture_output=True, text=True, env=env)
        assert result.returncode == 0, f"stdout: {result.stdout}\nstderr: {result.stderr}"
        return result, path_bin, tooldir, log

    @staticmethod
    def _installs(log: Path) -> list[list[str]]:
        blocks: list[list[str]] = []
        for line in log.read_text().splitlines():
            if line.startswith("INSTALL"):
                blocks.append([])
            elif blocks:
                blocks[-1].append(line.strip())
        return blocks

    def test_both_installs_ask_for_fr_herdrs_executables(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        _, _, _, log = self._run(fake_home, tmp_path, preexisting_fr=True)
        installs = self._installs(log)
        assert len(installs) == 2, "a staged install, then the final one"
        for block in installs:
            i = block.index("--with-executables-from")
            assert block[i + 1] == "fr-herdr"

    def test_the_fr_herdr_link_is_staged_then_repointed_like_frs(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        _, path_bin, tooldir, log = self._run(fake_home, tmp_path, preexisting_fr=True)
        link = path_bin / "fr-herdr"
        assert link.is_symlink()
        assert os.readlink(link) == str(tooldir / "fr" / "bin" / "fr-herdr")
        assert os.readlink(path_bin / "fr") == str(tooldir / "fr" / "bin" / "fr")
        # while the final install ran, the link already named the staged copy
        final = [ln for ln in log.read_text().splitlines() if ln.startswith("link-fr-herdr=")][-1]
        assert "/install-stage/" in final

    def test_a_first_install_creates_the_link(self, fake_home: Path, tmp_path: Path) -> None:
        _, path_bin, tooldir, _ = self._run(fake_home, tmp_path, preexisting_fr=False)
        assert os.readlink(path_bin / "fr-herdr") == str(tooldir / "fr" / "bin" / "fr-herdr")

    def test_an_older_uv_without_the_flag_still_installs_and_links_fr_herdr(
        self, fake_home: Path, tmp_path: Path
    ) -> None:
        """`--with-executables-from` is only passed when `uv tool install --help` lists it
        (an older uv refuses the whole install over an unknown flag); the link is made from
        the tool env's bin all the same."""
        _, path_bin, tooldir, log = self._run(fake_home, tmp_path, preexisting_fr=True, old_uv=True)
        installs = self._installs(log)
        assert len(installs) == 2
        assert all("--with-executables-from" not in block for block in installs)
        assert os.readlink(path_bin / "fr-herdr") == str(tooldir / "fr" / "bin" / "fr-herdr")

    def test_no_link_when_fr_herdr_was_not_installed(self, fake_home: Path, tmp_path: Path) -> None:
        _, path_bin, _, _ = self._run(fake_home, tmp_path, preexisting_fr=True, no_herdr=True)
        assert not (path_bin / "fr-herdr").exists() and not (path_bin / "fr-herdr").is_symlink()


def _candidate_install(
    tmp_path: Path, config_root: Path, *, old_uv: bool
) -> tuple[Path, list[str]]:
    bin_dir = tmp_path / "stub"
    bin_dir.mkdir()
    log = tmp_path / "argv"
    uv = bin_dir / "uv"
    help_flag = "" if old_uv else 'echo "      --with-executables-from <X>"; '
    uv.write_text(
        "#!/bin/sh\n"
        'if [ "$3" = "--help" ]; then '
        f'echo "Usage: uv tool install"; {help_flag}exit 0; fi\n'
        'for a in "$@"; do printf "%s\\n" "$a" >> "$UV_STUB_LOG"; done\n'
        'mkdir -p "$UV_TOOL_DIR/fr/bin" "$UV_TOOL_BIN_DIR"\n'
        'printf "#!/bin/sh\\necho fr 9\\n" > "$UV_TOOL_BIN_DIR/fr"\n'
        'printf "#!/bin/sh\\n" > "$UV_TOOL_DIR/fr/bin/fr-herdr"\n'
        'chmod +x "$UV_TOOL_BIN_DIR/fr" "$UV_TOOL_DIR/fr/bin/fr-herdr"\n'
    )
    uv.chmod(0o755)
    prefix = tmp_path / "prefix"
    result = subprocess.run(
        [str(config_root / ".fr" / "candidate-install"), str(prefix), str(REPO_ROOT)],
        capture_output=True,
        text=True,
        env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "UV_STUB_LOG": str(log)},
    )
    assert result.returncode == 0, result.stderr
    return prefix, log.read_text().splitlines()


def test_candidate_install_without_the_flag_links_fr_herdr_from_the_tool_env(
    tmp_path: Path, own_config_root: Path
) -> None:
    prefix, argv = _candidate_install(tmp_path, own_config_root, old_uv=True)
    assert "--with-executables-from" not in argv
    assert os.readlink(prefix / "bin" / "fr-herdr") == str(
        prefix / "uv-tools" / "fr" / "bin" / "fr-herdr"
    )


def test_candidate_install_asks_for_fr_herdrs_executables(
    tmp_path: Path, own_config_root: Path
) -> None:
    """`.fr/candidate-install` installs into `<prefix>/bin`, which is on the walk's PATH:
    the flag alone puts `fr-herdr` there (when this uv has the flag)."""
    _, argv = _candidate_install(tmp_path, own_config_root, old_uv=False)
    assert argv[argv.index("--with-executables-from") + 1] == "fr-herdr"
    assert "--refresh" in argv
