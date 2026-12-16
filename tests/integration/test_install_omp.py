"""install.sh delivers the super-fr plugin to omp (spec 2026-12-15-omp-harness R19).

Every test runs install.sh in a throwaway HOME with stub `omp` and `herdr` programs that log
their argument vectors, so no real omp or herdr state is touched. The real omp, in a
throwaway HOME, is `tests/scenarios/omp-install.sh`.
"""

from __future__ import annotations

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
case "$*" in
  "plugin marketplace list")
    [ -f "$HOME/omp-marketplaces" ] && cat "$HOME/omp-marketplaces" ;;
  "plugin list --json")
    if [ -f "$HOME/omp-installed" ]; then
      echo '{"marketplace":[{"id":"super-fr@derio-net--super-fr"}]}'
    else
      echo '{"marketplace":[]}'
    fi ;;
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


def test_a_fresh_install_adds_the_marketplace_and_installs_the_plugin(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    mutations = _mutations(_log(fake_home, "omp.log"))
    marketplace_dir = fake_home / ".claude" / "plugins" / "marketplaces" / MARKETPLACE
    assert mutations == [f"plugin marketplace add {marketplace_dir}", f"plugin install {PLUGIN}"]


def test_an_installed_plugin_is_upgraded_not_installed_again(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-marketplaces").write_text(
        f"Configured Marketplaces:\n\n  {MARKETPLACE}  /x\n"
    )
    (fake_home / "omp-installed").write_text("")
    _run_install(fake_home)
    mutations = _mutations(_log(fake_home, "omp.log"))
    assert mutations == [f"plugin marketplace update {MARKETPLACE}", f"plugin upgrade {PLUGIN}"]


def test_the_upgrade_names_only_this_plugin(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-installed").write_text("")
    _run_install(fake_home)
    upgrades = [ln for ln in _log(fake_home, "omp.log") if ln.startswith("plugin upgrade")]
    assert upgrades == [f"plugin upgrade {PLUGIN}"]


def test_a_silent_refusal_that_leaves_the_plugin_absent_warns_by_name(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)  # exits 0 everywhere and never records an install
    result = _run_install(fake_home)
    assert f"omp does not list plugin {PLUGIN}" in result.stderr
    assert f"omp does not list marketplace {MARKETPLACE}" in result.stderr


def test_an_id_that_only_contains_ours_does_not_count_as_installed(
    fake_home: Path,  # noqa: F811
) -> None:
    body = _OMP_STUB.replace(
        '{"marketplace":[{"id":"super-fr@derio-net--super-fr"}]}',
        '{"marketplace":[{"id":"xsuper-fr@derio-net--super-fr"},'
        '{"id":"super-fr@derio-net--super-fr-fork"}]}',
    )
    _stub(fake_home, "omp", body)
    (fake_home / "omp-installed").write_text("")
    result = _run_install(fake_home)
    assert f"omp does not list plugin {PLUGIN}" in result.stderr
    assert f"plugin install {PLUGIN}" in _log(fake_home, "omp.log")


def test_a_listed_plugin_and_marketplace_produce_no_omp_warning(
    fake_home: Path,  # noqa: F811
) -> None:
    _stub(fake_home, "omp", _OMP_STUB)
    (fake_home / "omp-marketplaces").write_text(f"  {MARKETPLACE}  /x\n")
    (fake_home / "omp-installed").write_text("")
    result = _run_install(fake_home)
    assert "omp does not list" not in result.stderr


def test_no_omp_on_path_runs_nothing_omp_related(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home)
    assert not (fake_home / "omp.log").exists()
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
    (fake_home / "omp.log").unlink()
    _run_install(fake_home, "--uninstall")
    assert _log(fake_home, "omp.log") == [
        f"plugin uninstall {PLUGIN}",
        f"plugin marketplace remove {MARKETPLACE}",
    ]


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


def test_uninstall_with_no_omp_runs_nothing_omp_related(fake_home: Path) -> None:  # noqa: F811
    _stub(fake_home, "herdr", _HERDR_STUB)
    _run_install(fake_home, "--uninstall")
    assert not (fake_home / "omp.log").exists()
    assert _log(fake_home, "herdr.log") == []


def test_the_marketplace_copy_of_the_omp_bundle_is_the_committed_one(fake_home: Path) -> None:  # noqa: F811
    """l-tests-r2: tests/scenarios/omp-install.sh and omp-extension.sh check the installed
    bundle only where a real omp runs (exit 3 elsewhere, so never in CI). Here, with no omp,
    install.sh's marketplace copy of the bundle, the directory `omp plugin marketplace add`
    is given, must be byte-equal to the committed one; the committed one is driven through
    packages/fr-omp-extension/test/drive.ts by test/bundle.test.ts in CI's bun job."""
    _stub(fake_home, "omp", _OMP_STUB)
    _run_install(fake_home)
    repo = Path(__file__).resolve().parents[2]
    committed = repo / "plugins" / "super-fr" / "hooks" / "pre" / "fr-omp.js"
    copied = (
        fake_home
        / ".claude"
        / "plugins"
        / "marketplaces"
        / MARKETPLACE
        / "plugins"
        / "super-fr"
        / "hooks"
        / "pre"
        / "fr-omp.js"
    )
    assert copied.is_file(), f"install.sh delivered no {copied}"
    assert copied.read_bytes() == committed.read_bytes()
