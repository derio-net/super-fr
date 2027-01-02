"""install.sh delivers the super-fr plugin to omp (spec 2026-12-15-omp-harness R19), from a copy
whose version is always `current`, so omp's plugin directory never moves under an open session
(spec 2027-01-omp-plugin-recovery R2-R4, R8).

Every test runs install.sh in a throwaway HOME with stub `omp` and `herdr` programs that log
their argument vectors, so no real omp or herdr state is touched. The stub omp keeps the one
marketplace and plugin it was given in files under HOME. The real omp, in a throwaway HOME, is
`tests/scenarios/omp-install.sh` and `tests/scenarios/omp-upgrade-live.sh`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.integration.test_install_sh import (  # noqa: F401  (fake_home is a fixture)
    _run_install,
    fake_home,
)

pytestmark = pytest.mark.own_artifacts

PLUGIN = "super-fr@derio-net--super-fr"
MARKETPLACE = "derio-net--super-fr"

_OMP_STUB = """#!/bin/sh
echo "$*" >> "$HOME/omp.log"
# A step named in omp-fails exits 1; with omp-refuses every step exits 0 and changes nothing.
[ -f "$HOME/omp-fails" ] && grep -qxF -- "$*" "$HOME/omp-fails" && exit 1
[ -f "$HOME/omp-refuses" ] && case "$*" in *" list"*) ;; *) exit 0 ;; esac
case "$*" in
  "plugin marketplace list")
    [ -f "$HOME/omp-marketplaces" ] && cat "$HOME/omp-marketplaces" ;;
  "plugin list --json")
    if [ -f "$HOME/omp-installed" ]; then
      echo '{"marketplace":[{"id":"super-fr@derio-net--super-fr",' \\
        '"entries":[{"version":"'"$(cat "$HOME/omp-installed")"'"}]}]}'
    else
      echo '{"marketplace":[]}'
    fi ;;
  "plugin marketplace add "*)
    [ -f "$HOME/omp-marketplaces" ] && exit 1 # omp refuses a name it has
    printf 'Configured Marketplaces:\\n\\n  derio-net--super-fr  %s\\n' "$4" \\
      > "$HOME/omp-marketplaces" ;;
  "plugin marketplace remove "*) rm -f "$HOME/omp-marketplaces" ;;
  "plugin install "* | "plugin upgrade "*)
    # omp installs the version in the registered source's plugin.json, whatever that source is.
    source="$(sed -n 's/^  derio-net--super-fr  //p' "$HOME/omp-marketplaces" 2>/dev/null)"
    manifest="$source/plugins/super-fr/.claude-plugin/plugin.json"
    [ -f "$manifest" ] || exit 1
    sed -n 's/^ *"version": *"\\([^"]*\\)".*/\\1/p' "$manifest" | head -n 1 | tr -d '\\n' \\
      > "$HOME/omp-installed" ;;
  "plugin uninstall "*) rm -f "$HOME/omp-installed" ;;
esac
exit 0
"""

_HERDR_STUB = """#!/bin/sh
echo "$*" >> "$HOME/herdr.log"
case "$*" in
  "integration status")
    [ -f "$HOME/herdr-omp-present" ] && echo "omp: current (v10)" || echo "omp: not installed" ;;
esac
exit 0
"""


def _stub(home: Path, name: str, body: str) -> None:
    path = home / "bin" / name
    path.write_text(body)
    path.chmod(0o755)


def _log(home: Path, name: str) -> list[str]:
    path = home / name
    return path.read_text().splitlines() if path.exists() else []


def _mutations(lines: list[str]) -> list[str]:
    return [ln for ln in lines if ln not in ("plugin marketplace list", "plugin list --json")]


REPO = Path(__file__).resolve().parents[2]
# The recovery message of the one-time move (R3): its parts, in this order.
RECOVERY = (
    "/reload keep",
    "fr isolation up --branch",
    "skill://fr-goal",
    "without fr's rules until",
)
OLD_VERSION = "11.0.0"


def _copy(home: Path) -> Path:
    """omp's copy of the plugin, the marketplace install.sh registers with omp."""
    return home / ".cache" / "fr" / "omp" / "marketplace"


def _claude_marketplace(home: Path) -> Path:
    return home / ".claude" / "plugins" / "marketplaces" / MARKETPLACE


def _registered(home: Path, source: Path | str) -> None:
    """omp lists our marketplace at `source` and the plugin as installed from it."""
    listed = f"Configured Marketplaces:\n\n  {MARKETPLACE}  {source}\n"
    (home / "omp-marketplaces").write_text(listed)
    (home / "omp-installed").write_text("current" if source == _copy(home) else OLD_VERSION)


def _version(plugin: Path) -> str:
    return json.loads((plugin / ".claude-plugin" / "plugin.json").read_text())["version"]


def test_a_fresh_install_builds_the_copy_and_registers_it(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    result = _run_install(fake_home)
    copy = _copy(fake_home)
    mutations = _mutations(_log(fake_home, "omp.log"))
    assert mutations == [f"plugin marketplace add {copy}", f"plugin install {PLUGIN}"]
    catalog = json.loads((copy / ".claude-plugin" / "marketplace.json").read_text())
    assert catalog["name"] == MARKETPLACE
    assert [(p["name"], p["version"]) for p in catalog["plugins"]] == [("super-fr", "current")]
    plugin = copy / "plugins" / "super-fr"
    assert _version(plugin) == "current"
    release = _version(REPO / "plugins" / "super-fr")
    assert (plugin / "hooks" / "VERSION").read_text() == f"{release}\n"
    for part in ("skills", "rules", "agents", "hooks/pre/fr-omp.js"):
        assert (plugin / part).exists(), part
    assert not any(part in result.stdout for part in RECOVERY[1:])


def test_claude_codes_marketplace_and_manifest_are_unchanged(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    claude = _claude_marketplace(fake_home)
    manifest = ".claude-plugin/marketplace.json"
    assert (claude / manifest).read_bytes() == (REPO / manifest).read_bytes()
    plugin_json = "plugins/super-fr/.claude-plugin/plugin.json"
    assert (claude / plugin_json).read_bytes() == (REPO / plugin_json).read_bytes()
    assert not (claude / "plugins" / "super-fr" / "hooks" / "VERSION").exists()


def test_an_installed_plugin_is_upgraded_not_installed_again(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _copy(fake_home))
    result = _run_install(fake_home)
    mutations = _mutations(_log(fake_home, "omp.log"))
    assert mutations == [f"plugin marketplace update {MARKETPLACE}", f"plugin upgrade {PLUGIN}"]
    assert not any(part in result.stdout for part in RECOVERY[1:])


def test_a_second_install_leaves_no_file_the_new_source_lacks(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    stale = _copy(fake_home) / "plugins" / "super-fr" / "rules" / "retired-rule.md"
    stale.write_text("a rule a later release dropped\n")
    (fake_home / "omp.log").unlink()
    _run_install(fake_home)
    assert not stale.exists()
    assert _mutations(_log(fake_home, "omp.log")) == [
        f"plugin marketplace update {MARKETPLACE}",
        f"plugin upgrade {PLUGIN}",
    ]


def test_a_versioned_install_moves_to_the_copy_and_says_how_sessions_recover(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    result = _run_install(fake_home)
    assert _mutations(_log(fake_home, "omp.log")) == [
        f"plugin marketplace remove {MARKETPLACE}",
        f"plugin marketplace add {_copy(fake_home)}",
        f"plugin upgrade {PLUGIN}",
    ]
    where = [result.stdout.find(part) for part in RECOVERY]
    assert -1 not in where, result.stdout
    assert where == sorted(where), result.stdout
    assert "omp does not list" not in result.stderr


def test_the_recovery_message_appears_on_the_move_only(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    _run_install(fake_home)
    again = _run_install(fake_home)
    assert not any(part in again.stdout for part in RECOVERY[1:])


def test_a_failed_omp_step_warns_by_name_and_never_fails_the_install(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    (fake_home / "omp-fails").write_text(f"plugin marketplace remove {MARKETPLACE}\n")
    result = _run_install(fake_home)
    assert result.returncode == 0
    assert f"omp could not remove marketplace {MARKETPLACE}" in result.stderr
    assert f"omp could not add marketplace {_copy(fake_home)}" in result.stderr
    assert f"{PLUGIN} was not upgraded in omp" in result.stderr


def test_the_move_never_prints_the_old_source(fake_home: Path) -> None:  # noqa: F811
    """omp lists a marketplace added from a Git URL with the login that URL holds."""
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, "https://someone:SECRETTOKEN@example.invalid/super-fr")
    (fake_home / "omp-fails").write_text(f"plugin marketplace remove {MARKETPLACE}\n")
    result = _run_install(fake_home)
    assert f"omp could not remove marketplace {MARKETPLACE}" in result.stderr
    assert "Moving omp's" in result.stdout
    assert "SECRETTOKEN" not in result.stdout + result.stderr


def test_a_move_omp_refused_leaves_the_plugin_alone_and_prints_no_steps(
    fake_home: Path,  # noqa: F811
) -> None:
    """omp kept the old registration, whose directory holds the new release by now: an upgrade
    from it would delete the versioned directory open sessions use. The next install tries the
    move again."""
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    (fake_home / "omp-fails").write_text(
        f"plugin marketplace remove {MARKETPLACE}\nplugin marketplace add {_copy(fake_home)}\n"
    )
    result = _run_install(fake_home)
    assert result.returncode == 0
    assert f"omp could not add marketplace {_copy(fake_home)}" in result.stderr
    assert f"plugin upgrade {PLUGIN}" not in _log(fake_home, "omp.log")
    assert (fake_home / "omp-installed").read_text() == OLD_VERSION
    assert not any(part in result.stdout for part in RECOVERY[1:]), result.stdout


def test_the_steps_are_printed_by_the_install_that_replaces_the_versioned_plugin(
    fake_home: Path,  # noqa: F811
) -> None:
    """The marketplace moved but the upgrade failed: omp still has the versioned directory, so
    that install says nothing, and the one whose upgrade works does."""
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    (fake_home / "omp-fails").write_text(f"plugin upgrade {PLUGIN}\n")
    first = _run_install(fake_home)
    assert f"omp could not upgrade {PLUGIN}" in first.stderr
    assert not any(part in first.stdout for part in RECOVERY[1:]), first.stdout
    (fake_home / "omp-fails").unlink()
    second = _run_install(fake_home)
    assert all(part in second.stdout for part in RECOVERY), second.stdout


def test_a_move_with_no_plugin_installed_prints_no_recovery_steps(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _claude_marketplace(fake_home))
    (fake_home / "omp-installed").unlink()
    result = _run_install(fake_home)
    assert f"plugin install {PLUGIN}" in _log(fake_home, "omp.log")
    assert not any(part in result.stdout for part in RECOVERY[1:]), result.stdout


def test_the_copy_is_recognised_under_another_spelling_of_its_path(fake_home: Path) -> None:  # noqa: F811
    """omp stores a normalised source; a HOME with a trailing slash spells the same directory
    differently, which is no move."""
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _copy(fake_home))
    _run_install(fake_home, extra_env={"HOME": f"{fake_home}/"})
    assert _mutations(_log(fake_home, "omp.log")) == [
        f"plugin marketplace update {MARKETPLACE}",
        f"plugin upgrade {PLUGIN}",
    ]


def test_an_interrupted_builds_directories_are_cleared_by_the_next_install(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    for name in ("marketplace.new", "marketplace.old"):
        (_copy(fake_home).parent / name / "plugins").mkdir(parents=True)
    _run_install(fake_home)
    assert [p.name for p in _copy(fake_home).parent.iterdir()] == ["marketplace"]


def test_a_swap_that_fails_puts_the_old_copy_back(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    mark = _copy(fake_home) / "first-copy"
    mark.write_text("")
    (fake_home / "omp.log").unlink()
    _stub(
        fake_home,
        "mv",
        '#!/bin/sh\ncase "$1" in */omp/marketplace.new) exit 1 ;; esac\nexec /bin/mv "$@"\n',
    )
    result = _run_install(fake_home)
    assert result.returncode == 0
    assert "omp was left as it was" in result.stderr
    assert mark.exists()
    assert [p.name for p in _copy(fake_home).parent.iterdir()] == ["marketplace"]
    assert _mutations(_log(fake_home, "omp.log")) == []


def test_the_install_after_a_half_done_move_prints_the_recovery_steps(
    fake_home: Path,  # noqa: F811
) -> None:
    """omp removed the old marketplace but refused the copy: the plugin stays installed in its
    versioned directory, which the next install's upgrade replaces under open sessions."""
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-installed").write_text(OLD_VERSION)
    result = _run_install(fake_home)
    assert _mutations(_log(fake_home, "omp.log")) == [
        f"plugin marketplace add {_copy(fake_home)}",
        f"plugin upgrade {PLUGIN}",
    ]
    where = [result.stdout.find(part) for part in RECOVERY]
    assert -1 not in where, result.stdout


def test_a_copy_that_cannot_be_built_warns_and_registers_nothing(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    # A file where the directory belongs: root cannot build there either.
    parent = _copy(fake_home).parent
    parent.parent.mkdir(parents=True, exist_ok=True)
    parent.write_text("")
    result = _run_install(fake_home)
    assert result.returncode == 0
    assert f"could not build omp's copy of the plugin in {_copy(fake_home)}" in result.stderr
    assert _mutations(_log(fake_home, "omp.log")) == []


def test_the_upgrade_names_only_this_plugin(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-installed").write_text("")
    _run_install(fake_home)
    upgrades = [ln for ln in _log(fake_home, "omp.log") if ln.startswith("plugin upgrade")]
    assert upgrades == [f"plugin upgrade {PLUGIN}"]


def test_a_silent_refusal_that_leaves_the_plugin_absent_warns_by_name(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-refuses").write_text("")  # exits 0 everywhere and records nothing
    result = _run_install(fake_home)
    assert f"omp does not list plugin {PLUGIN}" in result.stderr
    assert f"omp does not list marketplace {MARKETPLACE}" in result.stderr


def test_an_id_that_only_contains_ours_does_not_count_as_installed(
    fake_home: Path,  # noqa: F811
) -> None:
    body = _OMP_STUB.replace(
        '{"marketplace":[{"id":"super-fr@derio-net--super-fr",',
        '{"marketplace":[{"id":"xsuper-fr@derio-net--super-fr"},'
        '{"id":"super-fr@derio-net--super-fr-fork",',
    )
    assert "-fork" in body
    _stub(fake_home, "omp", body)
    _registered(fake_home, _copy(fake_home))
    result = _run_install(fake_home)
    assert f"omp does not list plugin {PLUGIN}" in result.stderr
    assert f"plugin install {PLUGIN}" in _log(fake_home, "omp.log")


def test_a_listed_plugin_and_marketplace_produce_no_omp_warning(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    _registered(fake_home, _copy(fake_home))
    result = _run_install(fake_home)
    assert "omp does not list" not in result.stderr


def test_no_omp_on_path_runs_nothing_omp_related(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home)
    assert not (fake_home / "omp.log").exists()
    assert not _copy(fake_home).parent.exists()
    assert _log(fake_home, "herdr.log") == []


def test_herdr_on_path_with_omp_runs_the_integration_install(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home)
    assert "integration install omp" in _log(fake_home, "herdr.log")


def test_herdr_without_omp_is_left_alone(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home)
    assert _log(fake_home, "herdr.log") == []


def test_no_rules_file_is_written_into_omp(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    assert not list(fake_home.rglob("RULES.md"))


def test_uninstall_reverses_exactly_the_omp_install(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    assert _copy(fake_home).is_dir()
    (_copy(fake_home).parent / "marketplace.new").mkdir()  # an interrupted build's
    (fake_home / "omp.log").unlink()
    result = _run_install(fake_home, "--uninstall")
    assert _log(fake_home, "omp.log") == [
        f"plugin uninstall {PLUGIN}",
        f"plugin marketplace remove {MARKETPLACE}",
    ]
    assert not _copy(fake_home).parent.exists()
    assert str(_copy(fake_home)) in result.stdout


def test_uninstall_removes_the_herdr_integration_only_when_install_made_it(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home)
    (fake_home / "herdr.log").unlink()
    _run_install(fake_home, "--uninstall")
    assert _log(fake_home, "herdr.log") == ["integration uninstall omp"]


def test_uninstall_leaves_an_operators_own_herdr_integration(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _stub(fake_home, "herdr", _HERDR_STUB)
    (fake_home / "herdr-omp-present").write_text("")  # installed before install.sh ran
    _run_install(fake_home)
    (fake_home / "herdr.log").unlink()
    _run_install(fake_home, "--uninstall")
    assert _log(fake_home, "herdr.log") == []


def test_uninstall_removes_the_copy_when_omp_is_gone(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    assert _copy(fake_home).is_dir()
    (fake_home / "bin" / "omp").unlink()
    _run_install(fake_home, "--uninstall")
    assert not _copy(fake_home).parent.exists()


def test_uninstall_with_no_omp_runs_nothing_omp_related(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home, "--uninstall")
    assert not (fake_home / "omp.log").exists()
    assert _log(fake_home, "herdr.log") == []


def test_the_marketplace_copy_of_the_omp_bundle_is_the_committed_one(fake_home: Path) -> None:  # noqa: F811
    """l-tests-r2: tests/scenarios/omp-install.sh and omp-extension.sh check the installed
    bundle only where a real omp runs (exit 3 elsewhere, so never in CI). Here, with no omp,
    install.sh's copy of the bundle for omp, in the directory `omp plugin marketplace add` is
    given, must be byte-equal to the committed one; the committed one is driven through
    packages/fr-omp-extension/test/drive.ts by test/bundle.test.ts in CI's bun job."""
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    committed = REPO / "plugins" / "super-fr" / "hooks" / "pre" / "fr-omp.js"
    copied = _copy(fake_home) / "plugins" / "super-fr" / "hooks" / "pre" / "fr-omp.js"
    assert copied.is_file(), f"install.sh delivered no {copied}"
    assert copied.read_bytes() == committed.read_bytes()
