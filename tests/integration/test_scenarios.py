"""Candidate-install contract and the acceptance scenarios (spec
2026-10-06-verification-strategies R8-R10, §I).

`.fr/candidate-install <prefix> <source>` installs this checkout into a tmp
prefix (the operator's `fr` link stays exactly as found: gh#683, also enforced
for the whole session by `tests/conftest.py`), then every
`tests/scenarios/<row>.sh` runs against that installed `fr` from a fresh git
fixture, the way `fr verification walk` runs them. One test per matrix row, so
each row can cite its own evidence by name.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT, link_state, runner_packages, uv_tool_bin_dir

pytestmark = pytest.mark.own_artifacts


def _install(config_root: Path) -> Path:
    """The candidate-install contract: this repo's `.fr/candidate-install`, from the
    checkout under `repo` and from `origin/fr-config` under quiet (spec
    2026-12-09-quiet-cutover R25); the `own_config_root` fixture fails when it is absent."""
    return config_root / ".fr" / "candidate-install"


SCENARIOS = REPO_ROOT / "tests" / "scenarios"


def _git_scope_vars() -> set[str]:
    """Every variable git scopes a repository by (`GIT_DIR`, `GIT_INDEX_FILE`, ...).

    A pytest started by a git hook or `git rebase -x` carries them, naming the
    caller's checkout; passed on, a scenario's git writes there (gh#1468)."""
    out = subprocess.run(
        ["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True
    ).stdout
    return set(out.split())


def _env(prefix: Path) -> dict[str, str]:
    drop = {"FR_HARNESS_FR", "CI"} | _git_scope_vars()
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.update(
        UV_TOOL_DIR=str(prefix / "uv-tools"),
        UV_TOOL_BIN_DIR=str(prefix / "bin"),
        PATH=f"{prefix / 'bin'}{os.pathsep}{env.get('PATH', '')}",
    )
    return env


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory, own_config_root: Path) -> Iterator[Path]:
    """The candidate installed into a throwaway prefix, once for the module."""
    real = uv_tool_bin_dir(os.environ) / "fr"
    before = link_state(real)
    prefix = tmp_path_factory.mktemp("candidate-prefix")
    done = subprocess.run(
        [str(_install(own_config_root)), str(prefix), str(REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip().splitlines()[-1] == "fr", done.stdout
    assert link_state(real) == before, "the candidate install relinked the operator's fr"
    yield prefix
    assert link_state(real) == before


def _scenario(name: str, prefix: Path, tmp_path: Path, **extra_env: str) -> None:
    script = SCENARIOS / f"{name}.sh"
    assert script.is_file() and os.access(script, os.X_OK), script
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = {**_env(prefix), **extra_env}
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(script)], cwd=fixture, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"{name}:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert f"ok: {name}" in done.stdout


def test_the_install_prints_fr_and_the_tool_runs(installed: Path) -> None:
    done = subprocess.run(
        [str(installed / "bin" / "fr"), "--version"],
        env=_env(installed),
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_the_install_exposes_the_fr_herdr_console_script(installed: Path) -> None:
    """`--with-executables-from fr-herdr`: the script is in `<prefix>/bin` beside fr."""
    exe = installed / "bin" / "fr-herdr"
    assert exe.exists()
    done = subprocess.run(
        [str(exe), "restart-idle", "--help"], env=_env(installed), capture_output=True, text=True
    )
    assert done.returncode == 0 and "--exclude" in done.stdout, done.stderr


def test_herdr_opencode_launch(installed: Path, tmp_path: Path) -> None:
    _scenario("herdr-opencode", installed, tmp_path)


def test_herdr_opencode_restart(installed: Path, tmp_path: Path) -> None:
    _scenario("herdr-opencode-restart", installed, tmp_path)


def test_herdr_batch_replace(installed: Path, tmp_path: Path) -> None:
    _scenario("herdr-batch-replace", installed, tmp_path)


def test_herdr_omp(installed: Path, tmp_path: Path) -> None:
    """omp under herdr: dispatch on --session-id, replace and recover on --restore (R17, R18)."""
    _scenario("herdr-omp", installed, tmp_path)


def test_herdr_core_dispatch(installed: Path, tmp_path: Path) -> None:
    """herdr-core: the installed runner dispatches a Claude batch into an hc terminal."""
    _scenario("herdr-core-dispatch", installed, tmp_path)


def test_herdr_core_sessions(installed: Path, tmp_path: Path) -> None:
    """herdr-core: status, notes, message, adopt --list and close against a stub hc."""
    _scenario("herdr-core-sessions", installed, tmp_path)


def test_herdr_core_restart(installed: Path, tmp_path: Path) -> None:
    """herdr-core: restart-idle restarts nothing without --discard-drafts, resumes with it."""
    _scenario("herdr-core-restart", installed, tmp_path)


def test_herdr_core_recover(installed: Path, tmp_path: Path) -> None:
    """herdr-core: replace with --discard-drafts, recover a killed terminal, move a classic
    batch whose server is gone onto herdr-core."""
    _scenario("herdr-core-recover", installed, tmp_path)


def test_operator_waits(installed: Path, tmp_path: Path) -> None:
    """The installed session watch against a stub hc: the activity record, the breakdown, a
    restart, a failed read, a replaced session, a second question, CI and the queue, and no
    question text anywhere (spec 2026-12-batch-operator-wait-alerts)."""
    _scenario("operator-waits", installed, tmp_path)


def test_drive_limits(installed: Path, tmp_path: Path) -> None:
    """The installed driver's two limits against a stub forge and a stub hc: wave 40's mix,
    each limit alone, a worker outside the selection, an unread session, a restart after a
    dispatch, a refused start, a red hand-back and a quiet pass after a worker went idle
    (spec 2026-12-batch-worker-capacity)."""
    _scenario("drive-limits", installed, tmp_path)


def test_archived_worker_slots(installed: Path, tmp_path: Path) -> None:
    """The installed driver against a stub forge, a stub hc and an old `herdr` runner that
    cannot be read: archived batches are never adopted again and hold no worker slot over two
    passes and a restart, the counts agree everywhere, and only an unread session in flight
    is a warning on the pages (super-fr#2383)."""
    _scenario("archived-worker-slots", installed, tmp_path)


def test_operator_waits_live_is_owed_with_no_hc(tmp_path: Path) -> None:
    """The live walk itself runs on a host with hc and omp, before the merge; here only its
    refusal: with no hc it exits non-zero, says the walk is owed, and passes nothing."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HC_", "XDG_"))}
    env["PATH"] = "/usr/bin:/bin"
    done = subprocess.run(
        ["bash", str(SCENARIOS / "operator-waits-live.sh")],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert done.returncode != 0, done.stdout
    assert "OWED" in done.stdout and "no hc on PATH" in done.stdout
    assert "ok: operator-waits-live" not in done.stdout


_LIVE_HC_STUB = """#!/bin/sh
echo "$*" >> "$STUB_LOG"
case "$1 $2" in
"server status")
  if [ -z "${HC_SESSION:-}" ]; then
    [ "$STUB_MODE" = unidentifiable ] && exit 1
    echo '{"core":{"id":"operator-core"},"pid":10}'; exit 0
  fi
  echo '{"core":{"id":"own-core"},"pid":20}'; exit 0 ;;
"ls --json")
  [ "$STUB_MODE" = ls-fails ] && exit 1
  [ "$STUB_MODE" = terminals ] && { echo '{"terminals":[{"address":"t1"}]}'; exit 0; }
  echo '{"terminals":[]}'; exit 0 ;;
esac
exit 0
"""


@pytest.mark.parametrize("mode", ["unidentifiable", "terminals", "ls-fails"])
def test_operator_waits_live_refuses_and_touches_no_core_it_did_not_create(
    tmp_path: Path, mode: str
) -> None:
    """Review p2-r2: a refusal of the live walk kills, removes and stops nothing; a stub hc
    logs every call."""
    import sys

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("hc", _LIVE_HC_STUB), ("omp", "#!/bin/sh\nexit 0\n")):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    (bin_dir / "fr").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "fr").chmod(0o755)
    (bin_dir / "python").symlink_to(sys.executable)
    log = tmp_path / "hc.log"
    drop = ("HC_", "XDG_", "HERDR_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update(PATH=f"{bin_dir}{os.pathsep}/usr/bin:/bin", STUB_LOG=str(log), STUB_MODE=mode)
    work = tmp_path / "cwd"
    work.mkdir()
    done = subprocess.run(
        ["bash", str(SCENARIOS / "operator-waits-live.sh")],
        cwd=work,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert done.returncode != 0, done.stdout
    assert "REFUSED" in done.stderr, done.stderr
    calls = log.read_text().splitlines()
    assert not [
        c for c in calls if c.split()[:1] in (["kill"], ["rm"]) or c.startswith("server stop")
    ]
    assert not [c for c in calls if c.split()[:1] in (["run"], ["send"], ["keys"], ["label"])]


def test_herdr_core_visible(installed: Path, tmp_path: Path) -> None:
    """herdr-core: workers shown in named tabs by dispatch and every driver pass, kept off,
    parked and crashed, with no window, against a stub hc and a stub herdr-app."""
    _scenario("herdr-core-visible", installed, tmp_path)


def test_herdr_visible_live_without_herdr_app_is_owed_and_starts_nothing(tmp_path: Path) -> None:
    """The live walk never passes without a window: with no herdr-app on PATH it says the walk
    is owed, exits 3 and runs no hc (a stub hc here records any call)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "hc-calls"
    for name in ("hc", "omp"):
        stub = bin_dir / name
        stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\n')
        stub.chmod(0o755)
    env = {"PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin", "HOME": str(tmp_path)}
    done = subprocess.run(
        ["bash", str(SCENARIOS / "herdr-visible-live.sh")],
        cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, start_new_session=True,
        capture_output=True, text=True, timeout=30,
    )  # fmt: skip
    assert done.returncode == 3, done.stdout + done.stderr
    assert "OWED" in done.stdout and "no herdr-app on PATH" in done.stdout
    assert "ok: herdr-visible-live" not in done.stdout
    assert not calls.exists(), calls.read_text()


def test_herdr_visible_live_refusing_a_core_deletes_nothing_it_did_not_make(
    tmp_path: Path,
) -> None:
    """p1-r6: a walk that refuses the core it reaches (not new and empty) stops nothing and
    removes only its own scratch folder, never a folder an inherited `world` names."""
    import shutil

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    status = '{"core": {"id": "c0ffee"}, "live": 3, "finished": 1, "uptime_ms": 86400000}'
    stubs = {
        "hc": f'echo "hc $*" >> "{calls}"\n[ "$1 $2" = "server status" ] && echo \'{status}\'',
        "herdr-app": f'echo "herdr-app $*" >> "{calls}"',
        "omp": "exit 0",
        "fr": "exit 0",
        "launchctl": "echo Aqua",
    }
    for name, body in stubs.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_dir / name).chmod(0o755)
    for tool in ("jq", "git"):
        found = shutil.which(tool)
        assert found, tool
        (bin_dir / tool).symlink_to(found)
    keep = tmp_path / "operators-world"
    keep.mkdir()
    (keep / "precious").write_text("x")
    fixture = tmp_path / "fixture"
    subprocess.run(["git", "init", "-q", str(fixture)], check=True)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin", "HOME": str(tmp_path),
        "DISPLAY": ":0", "world": str(keep),
    }  # fmt: skip
    done = subprocess.run(
        ["bash", str(SCENARIOS / "herdr-visible-live.sh")],
        cwd=fixture, env=env, stdin=subprocess.DEVNULL, start_new_session=True,
        capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    assert done.returncode == 1, done.stdout + done.stderr
    assert "not new and empty" in done.stderr, done.stderr
    assert (keep / "precious").exists(), "the walk removed a folder it did not make"
    assert "hc server stop" not in calls.read_text()
    assert "herdr-app" not in calls.read_text()


def test_triage_closed_recovery(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-closed-recovery", installed, tmp_path)


def test_herdr_closed_recovery_live_instructions() -> None:
    done = subprocess.run(
        ["bash", str(SCENARIOS / "herdr-closed-recovery-live.sh")],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert done.returncode == 3, done.stderr
    assert "OWED" in done.stdout and "disposable" in done.stdout
    assert "ok: herdr-closed-recovery-live" not in done.stdout


def test_herdr_opencode_live_instructions(tmp_path: Path) -> None:
    """Only the walk's honest instruction/verdict contract; never a live pass."""
    done = subprocess.run(
        ["bash", str(SCENARIOS / "herdr-opencode-live.sh")],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert done.returncode == 3, done.stderr
    assert "OWED" in done.stdout and "disposable" in done.stdout
    assert "ok: herdr-opencode-live" not in done.stdout


def test_the_install_carries_every_runner_package(installed: Path) -> None:
    """The `--with` set mirrors install.sh's: every `fr.runners` package imports."""
    py = installed / "uv-tools" / "fr" / "bin" / "python"
    for pkg in runner_packages():
        mod = pkg.replace("-", "_")
        done = subprocess.run([str(py), "-c", f"import {mod}"], capture_output=True, text=True)
        assert done.returncode == 0, f"{pkg}: {done.stderr}"


_UV_STUB = """#!/bin/sh
if [ "$1 $2 $3" = "tool install --help" ]; then echo "      --with-executables-from <X>"; exit 0; fi
for a in "$@"; do printf '%s\\n' "$a" >> "$UV_STUB_LOG"; done
mkdir -p "$UV_TOOL_BIN_DIR"
printf '#!/bin/sh\\necho "fr 9.9.9"\\n' > "$UV_TOOL_BIN_DIR/fr"
chmod +x "$UV_TOOL_BIN_DIR/fr"
"""


def test_a_git_source_installs_every_package_from_its_subdirectory(
    tmp_path: Path, own_config_root: Path
) -> None:
    """`git+<url>@<ref>` names each package by `#subdirectory=packages/<pkg>`,
    and the git list covers exactly the packages the checkout derivation finds."""
    stub = tmp_path / "bin" / "uv"
    stub.parent.mkdir()
    stub.write_text(_UV_STUB)
    stub.chmod(0o755)
    log = tmp_path / "uv.log"
    env = {**os.environ, "UV_STUB_LOG": str(log), "PATH": f"{stub.parent}{os.pathsep}/usr/bin:/bin"}
    source = "git+https://example.invalid/org/repo@rc/feat-x/abc123def456"

    done = subprocess.run(
        [str(_install(own_config_root)), str(tmp_path / "prefix"), source],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "fr"
    argv = log.read_text().splitlines()
    base = "git+https://example.invalid/org/repo@rc/feat-x/abc123def456"
    assert argv[:3] == ["tool", "install", "--force"]
    assert f"{base}#subdirectory=packages/fr" in argv
    for pkg in runner_packages():
        assert f"{pkg} @ {base}#subdirectory=packages/{pkg}" in argv, pkg


def test_the_install_refuses_a_source_without_the_package(
    tmp_path: Path, own_config_root: Path
) -> None:
    done = subprocess.run(
        [str(_install(own_config_root)), str(tmp_path / "prefix"), str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 2
    assert "packages/fr" in done.stderr


def test_every_scenario_script_has_a_test_here() -> None:
    on_disk = {p.stem for p in SCENARIOS.glob("*.sh") if not p.name.startswith("_")}
    here = {
        "solo-manifests",
        "solo-tickets",
        "ready-tickets",
        "solo-debug",
        "solo-lifecycle",
        "solo-boundaries",
        "solo-ci",
        "solo-live-handoff",
        "omp-parity",
        "herdr-omp",
        "herdr-core-dispatch",
        "herdr-core-sessions",
        "herdr-core-restart",
        "herdr-core-recover",
        "herdr-core-visible",
        "herdr-visible-live",
        "operator-waits",
        "operator-waits-live",
        "drive-limits",
        "archived-worker-slots",
        "omp-stamps",
        "omp-extension",
        "omp-command-visibility",
        "omp-install",
        "omp-upgrade-live",
        "omp-readers",
        "usage-unpriced-reasons",
        "session-evidence",
        "review-fix-check",
        "review-fix-check-refused",
        "review-unusual-unrelated",
        "review-rounds-limit",
        "review-resumed-reviewer",
        "review-upgrade-in-flight",
        "review-reissue-lineage",
        "review-one-procedure",
        "opencode-core-delivery",
        "triage-closed-recovery",
        "run-leftovers",
        "ops-premerge-coverage",
        "ops-premerge-publish",
        "s1-followups",
        "quiet-config-trust",
        "acceptance-reports-derived-published",
        "consumer-ci-pin",
        "herdr-closed-recovery-live",
        "verification-strategy-resolution",
        "shipped-verification-strategies",
        "spec-verification-section",
        "exit-gates-declared-exit",
        "exit-gates-verify-without-section",
        "exit-gates-set-downgrade",
        "walk-recording-prints-close",
        "awaiting-live-triage",
        "matrix-status-split",
        "wave-queue-migratable-validation",
        "wave-queue-closeout-migrates",
        "debt-report",
        "repo-settings-file",
        "repo-settings-policy-off",
        "repo-settings-forge-quiet",
        "repo-settings-git-policy",
        "placement-resolver",
        "placement-quiet",
        "placement-stealth",
        "alacarte-settings",
        "epics",
        "epics-quiet",
        "epics-pending",
        "epic-links",
        "epic-parent-only",
        "wayfinding",
        "placement-merged-status",
        "quiet-closeout",
        "quiet-closeout-handoff",
        "quiet-readers",
        "quiet-default",
        "placement-fr-enabled",
        "placement-move-and-drift",
        "placement-move-clean-layout",
        "push-settings-gate",
        "opencode-store-v2",
        "opencode-plugin-v2",
        "closeout-owed",
        "triage-closed-in-progress",
        "triage-config-skew",
        "triage-nav-pages",
        "history-page-ux",
        "triage-cancelled-terminal",
        "prerelease-command-shape",
        "triage-claims-held",
        "triage-claims-expired",
        "triage-adopt-hold",
        "triage-adopt-list",
        "herdr-restart-idle",
        "herdr-opencode",
        "herdr-opencode-restart",
        "herdr-batch-replace",
        "herdr-opencode-live",
        "model-binding-set-probe",
        "model-binding-replacement",
        "model-binding-check",
        "hosts-check",
        "stations-guarded",
        "cloud-triage-ci-evidence",
        "cloud-triage-state-ref",
        "cloud-triage-privacy-guard",
        "cloud-triage-driver-lease",
        "cloud-triage-version-drift",
        "cloud-triage-repo-agents",
        "cloud-triage-cloud-remedy",
        "merge-train-label-gate",
        "approver-list",
        "gate-pass-comment",
        "approval-shell-guard",
        "triage-board-truth",
        "triage-issue-ref",
        "merge-train-red-recovery",
        "merge-train-queue",
        "batch-merge-skip-held",
        "triage-closed-settle",
        "triage-retire-sync",
        "fr-ops-status-apply",
        "fr-ops-seal",
        "fr-ops-gate-stage",
        "tester-gate-walk",
        "gate-backfill-dry-run",
        "gate-backfill-apply",
        "printed-commands-run",
        "test-plan-repair-covers-refused",
        "fr-ops-gate-probes",
        "ops-gate-split",
        "auto-migrate-workspace",
        "auto-migrate-ci-in-place",
        "docs-check-flags-uncovered-change",
        "docs-check-structure",
        "review-lenses-effective-set",
        "review-lenses-accumulate",
        "review-lenses-path-rules",
        "review-lenses-reviewer-return-checked",
        "review-lenses-shown-on-pr",
        "docs-check-default-base-readonly",
        "docs-check-placement-advice",
        "docs-review-stamps",
        "lenses-reset-shipped",
        "acceptance-effective-matrix-fold",
        "acceptance-matrix-migration",
        "acceptance-fragments-amendments",
        "acceptance-local-status",
        "owed-reuse-uncapped",
        "owed-close-at-merge",
        "archive-refusal-writes-nothing",
        "archive-dry-run",
        "config-homes",
        "cutover-rehearsal",
        "spec-requirements-table",
        "ops-gate-quiet",
        "fr-branch-clean-layout",
        "fr-branch-one-feature-one-branch",
        "queue-trains",
        "fr-branch-release-fragments",
        "fr-branch-convert",
        "fr-branch-convert-refuses",
        "fr-branch-convert-real-copy",
        "fr-branch-unconverted",
        "run-found-anywhere",
        "host-capacity",
        "host-compute",
        "host-overuse",
        "isolation-requires",
        "prerequisite-landings",
        "queue-delivery-evidence",
        "triage-shell",
        "triage-interactions",
        "triage-operations",
        "issue-filters",
        "triage-roadmap",
        "ci-timings-handoff",
        "queue-ci-timeouts",
        "triage-origins-freshness",
        "triage-architecture-coverage",
        "handback-test-policy",
    }
    assert on_disk == here


def test_prerequisite_landings(installed: Path, tmp_path: Path) -> None:
    """Spec 2026-12-batch-prerequisite-ancestry: a dependent starts only from its prerequisites'
    landings, exactly once, or with a waiver; the stub worker enters isolation itself."""
    _scenario("prerequisite-landings", installed, tmp_path)


def test_solo_tickets(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-tickets", installed, tmp_path)


def test_ready_tickets(installed: Path, tmp_path: Path) -> None:
    _scenario("ready-tickets", installed, tmp_path)


def test_solo_debug(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-debug", installed, tmp_path)


@pytest.mark.shipped_defaults  # it drives the shipped schema-2 fr-debugging shape
def test_solo_lifecycle(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-lifecycle", installed, tmp_path)


def test_solo_boundaries(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-boundaries", installed, tmp_path)


def test_solo_ci(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-ci", installed, tmp_path)


def test_solo_live_handoff_requires_operator() -> None:
    result = subprocess.run(
        ["bash", str(SCENARIOS / "solo-live-handoff.sh")],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 3 and "walk still owed" in result.stderr


def test_solo_manifests(installed: Path, tmp_path: Path) -> None:
    _scenario("solo-manifests", installed, tmp_path)


def test_config_homes(installed: Path, tmp_path: Path) -> None:
    """S1 configuration homes under repo, quiet and stealth, shipped defaults and the
    triage cache home (spec 2026-11-19-event-driven-a-la-carte, every row's candidate walk)."""
    _scenario("config-homes", installed, tmp_path)


def test_config_homes_past_the_gate(installed: Path, tmp_path: Path) -> None:
    """The same scenario with S1's transition ended (`FR_OLD_PATHS=refuse`, what fr 9.2 does by
    itself): it asserts the refusals where the pre-9.2 run asserted the transition
    (spec 2026-11-28-s1-followups R10)."""
    _scenario("config-homes", installed, tmp_path, FR_OLD_PATHS="refuse")


def test_cutover_rehearsal(installed: Path, tmp_path: Path) -> None:
    """A repo on the old artifact root is refused, migrated to the new root and valid there
    (spec 2026-12-09-quiet-cutover R47, R48), then moved to quiet, with an in-flight branch
    carried, a plan adopted and a batch landed and closed out (R43-R45), and the release then
    computed from the fragments on `fr` (the clean layout's, spec
    2026-12-12-fr-branch-layout R25)."""
    _scenario("cutover-rehearsal", installed, tmp_path)


def test_quiet_config_trust(installed: Path, tmp_path: Path) -> None:
    """A github.com owner's explicit quiet commit, with synthetic responses and a local remote."""
    _scenario("quiet-config-trust", installed, tmp_path)


def test_s1_followups(installed: Path, tmp_path: Path) -> None:
    """S1's follow-ups with the transition ended: old paths and per-kind variables refused,
    the old settings copy retired, the shell readers and `validate-plans.sh` past it, and
    `.fr/` programs run from the fetched tip (spec 2026-11-28-s1-followups R1-R8, R11, R12)."""
    _scenario("s1-followups", installed, tmp_path)


def test_verification_strategy_resolution(installed: Path, tmp_path: Path) -> None:
    _scenario("verification-strategy-resolution", installed, tmp_path)


def test_shipped_verification_strategies(installed: Path, tmp_path: Path) -> None:
    _scenario("shipped-verification-strategies", installed, tmp_path)


def test_spec_requirements_table(installed: Path, tmp_path: Path) -> None:
    _scenario("spec-requirements-table", installed, tmp_path)


def test_spec_verification_section(installed: Path, tmp_path: Path) -> None:
    _scenario("spec-verification-section", installed, tmp_path)


def test_exit_gates_declared_exit(installed: Path, tmp_path: Path) -> None:
    _scenario("exit-gates-declared-exit", installed, tmp_path)


def test_exit_gates_verify_without_section(installed: Path, tmp_path: Path) -> None:
    _scenario("exit-gates-verify-without-section", installed, tmp_path)


def test_exit_gates_set_downgrade(installed: Path, tmp_path: Path) -> None:
    _scenario("exit-gates-set-downgrade", installed, tmp_path)


def test_walk_recording_prints_close(installed: Path, tmp_path: Path) -> None:
    _scenario("walk-recording-prints-close", installed, tmp_path)


def test_awaiting_live_triage(installed: Path, tmp_path: Path) -> None:
    _scenario("awaiting-live-triage", installed, tmp_path)


def test_matrix_status_split(installed: Path, tmp_path: Path) -> None:
    _scenario("matrix-status-split", installed, tmp_path)


def test_wave_queue_migratable_validation(installed: Path, tmp_path: Path) -> None:
    _scenario("wave-queue-migratable-validation", installed, tmp_path)


def test_wave_queue_closeout_migrates(installed: Path, tmp_path: Path) -> None:
    _scenario("wave-queue-closeout-migrates", installed, tmp_path)


def test_debt_report(installed: Path, tmp_path: Path) -> None:
    _scenario("debt-report", installed, tmp_path)


def test_repo_settings_file(installed: Path, tmp_path: Path) -> None:
    _scenario("repo-settings-file", installed, tmp_path)


def test_repo_settings_policy_off(installed: Path, tmp_path: Path) -> None:
    _scenario("repo-settings-policy-off", installed, tmp_path)


def test_repo_settings_forge_quiet(installed: Path, tmp_path: Path) -> None:
    _scenario("repo-settings-forge-quiet", installed, tmp_path)


def test_placement_resolver(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-resolver", installed, tmp_path)


def test_placement_quiet(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-quiet", installed, tmp_path)


def test_placement_stealth(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-stealth", installed, tmp_path)


def test_alacarte_settings(installed: Path, tmp_path: Path) -> None:
    _scenario("alacarte-settings", installed, tmp_path)


def test_epics(installed: Path, tmp_path: Path) -> None:
    _scenario("epics", installed, tmp_path)


def test_epics_quiet(installed: Path, tmp_path: Path) -> None:
    _scenario("epics-quiet", installed, tmp_path)


def test_epics_pending(installed: Path, tmp_path: Path) -> None:
    """An epic is written, and read back at once, beside another session's unpublished work,
    which that session then publishes itself (spec 2026-12-batch-epic-write-isolation)."""
    _scenario("epics-pending", installed, tmp_path)


def test_epic_links(installed: Path, tmp_path: Path) -> None:
    """Relationships across charts, and the published index that discloses them (spec
    2026-12-batch-epic-relationships)."""
    _scenario("epic-links", installed, tmp_path)


def test_epic_parent_only(installed: Path, tmp_path: Path) -> None:
    """A tracking parent published before the split, and the ordinary publication after it
    (spec 2026-12-batch-epic-relationships R12-R15)."""
    _scenario("epic-parent-only", installed, tmp_path)


def test_wayfinding(installed: Path, tmp_path: Path) -> None:
    _scenario("wayfinding", installed, tmp_path)


def test_fr_branch_clean_layout(installed: Path, tmp_path: Path) -> None:
    """What fr writes for a feature under quiet, start to close-out, is where the clean layout
    has it (spec 2026-12-12-fr-branch-layout R1-R5, R8, R10)."""
    _scenario("fr-branch-clean-layout", installed, tmp_path)


def test_fr_branch_one_feature_one_branch(installed: Path, tmp_path: Path) -> None:
    """One branch owns a feature until it merges, and then its files stay as they merged
    (spec 2026-12-12-fr-branch-layout R5, R6, R7)."""
    _scenario("fr-branch-one-feature-one-branch", installed, tmp_path)


def test_fr_branch_release_fragments(installed: Path, tmp_path: Path) -> None:
    """The release scripts read a fragment in the old tree and in the clean layout, by branch
    and fork (spec 2026-12-12-fr-branch-layout R25)."""
    _scenario("fr-branch-release-fragments", installed, tmp_path)


def test_fr_branch_convert(installed: Path, tmp_path: Path) -> None:
    """`fr placement convert` moves every file and changes no row, debt line or gate, and the
    old names still find their files (spec 2026-12-12-fr-branch-layout R9, R14-R18, R23)."""
    _scenario("fr-branch-convert", installed, tmp_path)


def test_fr_branch_convert_refuses(installed: Path, tmp_path: Path) -> None:
    """What is in the way is named and nothing moves; a moved branch is done again, and a
    killed command leaves the branch whole (spec 2026-12-12-fr-branch-layout R18, R23)."""
    _scenario("fr-branch-convert-refuses", installed, tmp_path)


def test_fr_branch_convert_real_copy(installed: Path, tmp_path: Path) -> None:
    """A copy of this repo's own `fr` branch, from the refs of this checkout: what the last
    released fr says of it before is what the candidate says after. The copy has no remote.
    Without origin/fr or the release's tag the scenario fails, it never skips."""
    _scenario("fr-branch-convert-real-copy", installed, tmp_path)


def test_fr_branch_unconverted(installed: Path, tmp_path: Path) -> None:
    """The released fr beside the candidate: the same answers before the conversion, and what
    the released one pushes after it is named and folded in (R19, R20, R21)."""
    _scenario("fr-branch-unconverted", installed, tmp_path)


def test_run_found_anywhere(installed: Path, tmp_path: Path) -> None:
    """An id finds its run, spec and plan from any checkout, and a rename reopens nothing
    (spec 2026-12-12-fr-branch-layout R11, R12)."""
    _scenario("run-found-anywhere", installed, tmp_path)


def test_placement_merged_status(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-merged-status", installed, tmp_path)


def test_quiet_closeout(installed: Path, tmp_path: Path) -> None:
    _scenario("quiet-closeout", installed, tmp_path)


def test_quiet_closeout_handoff(installed: Path, tmp_path: Path) -> None:
    """From a merged run to its close-out in a clone made afterwards (spec
    2026-12-batch-quiet-closeout-handoff)."""
    _scenario("quiet-closeout-handoff", installed, tmp_path)


def test_quiet_readers(installed: Path, tmp_path: Path) -> None:
    _scenario("quiet-readers", installed, tmp_path)


def test_quiet_default(installed: Path, tmp_path: Path) -> None:
    scratch = tmp_path / "homes"
    scratch.mkdir()
    _scenario("quiet-default", installed, tmp_path, TMPDIR=str(scratch))
    assert not list(scratch.iterdir())
    failed = tmp_path / "failed"
    failed.mkdir()
    with pytest.raises(AssertionError, match="invalid date"):
        _scenario(
            "quiet-default", installed, failed, TMPDIR=str(scratch), GIT_AUTHOR_DATE="bad date"
        )
    assert not list(scratch.iterdir())


def test_placement_fr_enabled(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-fr-enabled", installed, tmp_path)


def test_placement_move_clean_layout(installed: Path, tmp_path: Path) -> None:
    """A move to quiet stopped halfway, resumed by the same command and by no other; the clean
    layout under quiet and stealth, and the way back (spec 2026-12-12-fr-branch-layout R22, R23).
    """
    _scenario("placement-move-clean-layout", installed, tmp_path)


def test_placement_move_and_drift(installed: Path, tmp_path: Path) -> None:
    _scenario("placement-move-and-drift", installed, tmp_path)


def test_push_settings_gate(installed: Path, tmp_path: Path) -> None:
    _scenario("push-settings-gate", installed, tmp_path)


def test_repo_settings_git_policy(installed: Path, tmp_path: Path) -> None:
    _scenario("repo-settings-git-policy", installed, tmp_path)


def test_gate_backfill_dry_run(installed: Path, tmp_path: Path) -> None:
    _scenario("gate-backfill-dry-run", installed, tmp_path)


def test_gate_backfill_apply(installed: Path, tmp_path: Path) -> None:
    _scenario("gate-backfill-apply", installed, tmp_path)


def test_printed_commands_run(installed: Path, tmp_path: Path) -> None:
    _scenario("printed-commands-run", installed, tmp_path)


def test_test_plan_repair_covers_refused(installed: Path, tmp_path: Path) -> None:
    _scenario("test-plan-repair-covers-refused", installed, tmp_path)


def test_closeout_owed(installed: Path, tmp_path: Path) -> None:
    _scenario("closeout-owed", installed, tmp_path)


def test_owed_reuse_uncapped(installed: Path, tmp_path: Path) -> None:
    _scenario("owed-reuse-uncapped", installed, tmp_path)


def test_owed_close_at_merge(installed: Path, tmp_path: Path) -> None:
    _scenario("owed-close-at-merge", installed, tmp_path)


def test_archive_refusal_writes_nothing(installed: Path, tmp_path: Path) -> None:
    _scenario("archive-refusal-writes-nothing", installed, tmp_path)


def test_archive_dry_run(installed: Path, tmp_path: Path) -> None:
    _scenario("archive-dry-run", installed, tmp_path)


def test_auto_migrate_workspace(installed: Path, tmp_path: Path) -> None:
    _scenario("auto-migrate-workspace", installed, tmp_path)


def test_isolation_requires(installed: Path, tmp_path: Path) -> None:
    """`fr isolation up` and `fr run start` refuse a new, reused or resumed checkout that lacks
    a landing recorded for its branch, and change nothing; a branch with no record behaves as
    before (spec 2026-12-batch-prerequisite-ancestry R7, R8, R15)."""
    _scenario("isolation-requires", installed, tmp_path)


def test_auto_migrate_ci_in_place(installed: Path, tmp_path: Path) -> None:
    _scenario("auto-migrate-ci-in-place", installed, tmp_path)


def test_triage_closed_in_progress(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-closed-in-progress", installed, tmp_path)


def test_triage_cancelled_terminal(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-cancelled-terminal", installed, tmp_path)


def test_triage_config_skew(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-config-skew", installed, tmp_path)


def test_triage_nav_pages(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-nav-pages", installed, tmp_path)


def test_history_page_ux(installed: Path, tmp_path: Path) -> None:
    _scenario("history-page-ux", installed, tmp_path)


def test_prerelease_command_shape(installed: Path, tmp_path: Path) -> None:
    _scenario("prerelease-command-shape", installed, tmp_path)


def test_triage_claims_held(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-claims-held", installed, tmp_path)


def test_triage_claims_expired(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-claims-expired", installed, tmp_path)


def test_model_binding_set_probe(installed: Path, tmp_path: Path) -> None:
    _scenario("model-binding-set-probe", installed, tmp_path)


def test_model_binding_replacement(installed: Path, tmp_path: Path) -> None:
    _scenario("model-binding-replacement", installed, tmp_path)


def test_model_binding_check(installed: Path, tmp_path: Path) -> None:
    _scenario("model-binding-check", installed, tmp_path)


def test_hosts_check(installed: Path, tmp_path: Path) -> None:
    _scenario("hosts-check", installed, tmp_path)


def test_stations_guarded(installed: Path, tmp_path: Path) -> None:
    _scenario("stations-guarded", installed, tmp_path)


def test_herdr_restart_idle(installed: Path, tmp_path: Path) -> None:
    _scenario("herdr-restart-idle", installed, tmp_path)


def test_cloud_triage_ci_evidence(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-ci-evidence", installed, tmp_path)


def test_cloud_triage_state_ref(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-state-ref", installed, tmp_path)


def test_cloud_triage_privacy_guard(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-privacy-guard", installed, tmp_path)


def test_cloud_triage_driver_lease(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-driver-lease", installed, tmp_path)


def test_cloud_triage_version_drift(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-version-drift", installed, tmp_path)


def test_cloud_triage_repo_agents(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-repo-agents", installed, tmp_path)


def test_cloud_triage_cloud_remedy(installed: Path, tmp_path: Path) -> None:
    _scenario("cloud-triage-cloud-remedy", installed, tmp_path)


def test_merge_train_label_gate(installed: Path, tmp_path: Path) -> None:
    _scenario("merge-train-label-gate", installed, tmp_path)


def test_approver_list(installed: Path, tmp_path: Path) -> None:
    _scenario("approver-list", installed, tmp_path)


def test_gate_pass_comment(installed: Path, tmp_path: Path) -> None:
    _scenario("gate-pass-comment", installed, tmp_path)


def test_approval_shell_guard(installed: Path, tmp_path: Path) -> None:
    """Its OpenCode and omp part needs `bun`: without it the script exits 3 once the Claude Code
    and Hermes parts passed, a skip, or a failure where FR_REQUIRE_BUN is set (CI's bun job)."""
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = _env(installed)
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(SCENARIOS / "approval-shell-guard.sh")],
        cwd=fixture, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    if done.returncode == 3 and not os.environ.get("FR_REQUIRE_BUN"):
        pytest.skip(done.stdout.strip())
    said = f"approval-shell-guard:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert done.returncode == 0, said
    assert "ok: approval-shell-guard" in done.stdout


def test_triage_board_truth(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-board-truth", installed, tmp_path)


def test_triage_issue_ref(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-issue-ref", installed, tmp_path)


def test_merge_train_red_recovery(installed: Path, tmp_path: Path) -> None:
    _scenario("merge-train-red-recovery", installed, tmp_path)


def test_handback_test_policy(installed: Path, tmp_path: Path) -> None:
    """Rows handback-test-policy-brief and -unread (spec 2026-12-batch-handback-test-policy
    R1-R7): the installed driver's conflict and red-CI briefs under `tests: ci` with and
    without a fast tier and without `tests: ci`, and a policy it cannot read held over two
    passes of one driver, then handed back once it reads again. The forge and herdr are fakes."""
    _scenario("handback-test-policy", installed, tmp_path)


def test_merge_train_queue(installed: Path, tmp_path: Path) -> None:
    _scenario("merge-train-queue", installed, tmp_path)


def test_batch_merge_skip_held(installed: Path, tmp_path: Path) -> None:
    _scenario("batch-merge-skip-held", installed, tmp_path)


def test_triage_adopt_hold(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-adopt-hold", installed, tmp_path)


def test_triage_adopt_list(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-adopt-list", installed, tmp_path)


def test_triage_closed_settle(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-closed-settle", installed, tmp_path)


def test_triage_retire_sync(installed: Path, tmp_path: Path) -> None:
    _scenario("triage-retire-sync", installed, tmp_path)


def test_fr_ops_status_apply(installed: Path, tmp_path: Path) -> None:
    _scenario("fr-ops-status-apply", installed, tmp_path)


def test_fr_ops_seal(installed: Path, tmp_path: Path) -> None:
    _scenario("fr-ops-seal", installed, tmp_path)


def test_fr_ops_gate_stage(installed: Path, tmp_path: Path) -> None:
    _scenario("fr-ops-gate-stage", installed, tmp_path)


def test_ops_gate_quiet(installed: Path, tmp_path: Path) -> None:
    _scenario("ops-gate-quiet", installed, tmp_path)


def test_tester_gate_walk(installed: Path, tmp_path: Path) -> None:
    _scenario("tester-gate-walk", installed, tmp_path)


def test_fr_ops_gate_probes(installed: Path, tmp_path: Path) -> None:
    _scenario("fr-ops-gate-probes", installed, tmp_path)


def test_ops_gate_split(installed: Path, tmp_path: Path) -> None:
    _scenario("ops-gate-split", installed, tmp_path)


def test_ops_premerge_coverage(installed: Path, tmp_path: Path) -> None:
    """Rows premerge-row-needs-op, premerge-row-left-out-with-reason, debug-premerge-row-needs-op
    and premerge-steps-not-prose (spec 2026-12-batch-premerge-ops-coverage)."""
    _scenario("ops-premerge-coverage", installed, tmp_path)


def test_ops_premerge_publish(installed: Path, tmp_path: Path) -> None:
    """Rows late-ops-published, op-closes-with-its-row and op-proof-bound-to-build (spec
    2026-12-batch-premerge-ops-coverage)."""
    _scenario("ops-premerge-publish", installed, tmp_path)


def test_opencode_store_v2(installed: Path, tmp_path: Path) -> None:
    _scenario("opencode-store-v2", installed, tmp_path)


def test_opencode_plugin_v2(installed: Path, tmp_path: Path) -> None:
    _scenario("opencode-plugin-v2", installed, tmp_path)


def test_docs_check_flags_uncovered_change(installed: Path, tmp_path: Path) -> None:
    _scenario("docs-check-flags-uncovered-change", installed, tmp_path)


def test_docs_check_structure(installed: Path, tmp_path: Path) -> None:
    _scenario("docs-check-structure", installed, tmp_path)


def test_review_lenses_effective_set(installed: Path, tmp_path: Path) -> None:
    _scenario("review-lenses-effective-set", installed, tmp_path)


def test_review_lenses_accumulate(installed: Path, tmp_path: Path) -> None:
    _scenario("review-lenses-accumulate", installed, tmp_path)


def test_review_lenses_path_rules(installed: Path, tmp_path: Path) -> None:
    _scenario("review-lenses-path-rules", installed, tmp_path)


def test_review_lenses_reviewer_return_checked(installed: Path, tmp_path: Path) -> None:
    _scenario("review-lenses-reviewer-return-checked", installed, tmp_path)


def test_review_lenses_shown_on_pr(installed: Path, tmp_path: Path) -> None:
    _scenario("review-lenses-shown-on-pr", installed, tmp_path)


def test_review_fix_check(installed: Path, tmp_path: Path) -> None:
    """Row review-fix-check-resolves (spec 2026-12-batch-review-convergence R1, R2, R5, R9)."""
    _scenario("review-fix-check", installed, tmp_path)


def test_review_fix_check_refused(installed: Path, tmp_path: Path) -> None:
    """Row review-unrelated-change-voids (spec 2026-12-batch-review-convergence R3, R4, R10)."""
    _scenario("review-fix-check-refused", installed, tmp_path)


def test_review_unusual_unrelated(installed: Path, tmp_path: Path) -> None:
    """Rows review-unusual-unrelated-holds and review-slips-stay-curable (spec
    2026-12-batch-review-unrelated R1 to R6)."""
    _scenario("review-unusual-unrelated", installed, tmp_path)


def test_review_rounds_limit(installed: Path, tmp_path: Path) -> None:
    """Row review-rounds-end-with-the-operator (spec 2026-12-batch-review-convergence R6-R8)."""
    _scenario("review-rounds-limit", installed, tmp_path)


def test_review_resumed_reviewer(installed: Path, tmp_path: Path) -> None:
    """Row review-who-counts-before-dispatch (spec 2026-12-batch-review-convergence R11-R13)."""
    _scenario("review-resumed-reviewer", installed, tmp_path)


def test_review_upgrade_in_flight(installed: Path, tmp_path: Path) -> None:
    """Row review-upgrade-keeps-runs (spec 2026-12-batch-review-convergence R18)."""
    _scenario("review-upgrade-in-flight", installed, tmp_path)


def test_review_reissue_lineage(installed: Path, tmp_path: Path) -> None:
    """Row review-reissue-keeps-findings (spec 2026-12-batch-review-convergence R14-R16)."""
    _scenario("review-reissue-lineage", installed, tmp_path)


def test_review_one_procedure(installed: Path, tmp_path: Path) -> None:
    """Row review-one-procedure-everywhere (spec 2026-12-batch-review-convergence R17)."""
    _scenario("review-one-procedure", installed, tmp_path)


def test_run_leftovers(installed: Path, tmp_path: Path) -> None:
    """Rows run-leftovers-phase and run-leftovers-lens-return (spec
    2026-12-01-run-leftovers-phase R6–R10)."""
    _scenario("run-leftovers", installed, tmp_path)


def test_docs_check_default_base_readonly(installed: Path, tmp_path: Path) -> None:
    _scenario("docs-check-default-base-readonly", installed, tmp_path)


def test_docs_check_placement_advice(installed: Path, tmp_path: Path) -> None:
    """Row docs-check-placement-advice (spec 2026-12-docs-placement-accuracy R5, R8, R9)."""
    _scenario("docs-check-placement-advice", installed, tmp_path)


def test_docs_review_stamps(installed: Path, tmp_path: Path) -> None:
    """Rows docs-stamps-merge-clean and docs-stamp-must-be-new (spec
    2026-12-batch-reviewed-note-conflicts R2, R4, R5, R7)."""
    _scenario("docs-review-stamps", installed, tmp_path)


def test_lenses_reset_shipped(installed: Path, tmp_path: Path) -> None:
    """Row docs-accuracy-lens-shipped (spec 2026-12-docs-placement-accuracy R10, R11)."""
    _scenario("lenses-reset-shipped", installed, tmp_path)


def test_acceptance_effective_matrix_fold(installed: Path, tmp_path: Path) -> None:
    _scenario("acceptance-effective-matrix-fold", installed, tmp_path)


def test_acceptance_matrix_migration(installed: Path, tmp_path: Path) -> None:
    _scenario("acceptance-matrix-migration", installed, tmp_path)


def test_acceptance_fragments_amendments(installed: Path, tmp_path: Path) -> None:
    _scenario("acceptance-fragments-amendments", installed, tmp_path)


def test_acceptance_local_status(installed: Path, tmp_path: Path) -> None:
    _scenario("acceptance-local-status", installed, tmp_path)


def test_acceptance_reports_derived_published(installed: Path, tmp_path: Path) -> None:
    _scenario("acceptance-reports-derived-published", installed, tmp_path)


def test_omp_parity(installed: Path, tmp_path: Path) -> None:
    """Row omp-harness-vocabulary (spec 2026-12-15-omp-harness R1-R3)."""
    _scenario("omp-parity", installed, tmp_path)


def test_omp_stamps(installed: Path, tmp_path: Path) -> None:
    """Row omp-harness-stamps (spec 2026-12-15-omp-harness R22)."""
    _scenario("omp-stamps", installed, tmp_path)


def test_omp_readers(installed: Path, tmp_path: Path) -> None:
    """Rows omp-subagent-dispatch, omp-session-store-evidence, omp-usage-and-bindings (spec
    2026-12-15-omp-harness R12, R14-R16)."""
    _scenario("omp-readers", installed, tmp_path)


def test_usage_unpriced_reasons(installed: Path, tmp_path: Path) -> None:
    """Rows usage-missing-price-explained, usage-price-recoverable and
    usage-partial-price-withheld (spec 2026-12-batch-cloud-cost-diagnostics R1-R10)."""
    _scenario("usage-unpriced-reasons", installed, tmp_path)


def test_session_evidence(installed: Path, tmp_path: Path) -> None:
    """Rows operator-answer-moved-store, operator-claim-unread-session and
    tests-log-shows-a-pass (spec 2026-12-batch-session-evidence R1, R3, R5)."""
    _scenario("session-evidence", installed, tmp_path)


def test_omp_extension(installed: Path, tmp_path: Path) -> None:
    """Row omp-extension (spec 2026-12-15-omp-harness R5-R10): omp installs the plugin and its
    installed bundle gates. Needs `omp` and `bun`; without them the script exits 3, a skip."""
    script = SCENARIOS / "omp-extension.sh"
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = _env(installed)
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(script)], cwd=fixture, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode == 3:
        pytest.skip(done.stdout.strip())
    assert done.returncode == 0, f"omp-extension:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert "ok: omp-extension" in done.stdout


def test_omp_command_visibility(installed: Path, tmp_path: Path) -> None:
    """Rows omp-command-as-written, omp-pin-survives-without-prefix and omp-pin-keeps-fr-working
    (spec 2026-12-batch-omp-command-visibility, super-fr#2390): the real `omp acp` shows and
    approves the command the agent wrote, and the pin still reaches the shell. Needs `omp`, `bun`
    and `python3`; without one the script exits 3, a skip."""
    script = SCENARIOS / "omp-command-visibility.sh"
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = _env(installed)
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(script)], cwd=fixture, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode == 3:
        pytest.skip(done.stdout.strip())
    assert done.returncode == 0, (
        f"omp-command-visibility:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    )
    assert "ok: omp-command-visibility" in done.stdout


def test_omp_install(installed: Path, tmp_path: Path) -> None:
    """Row omp-install (spec 2026-12-15-omp-harness R19): install.sh hands the plugin to the real
    omp, and --uninstall takes it back. Needs `omp`; without it the script exits 3, a skip."""
    script = SCENARIOS / "omp-install.sh"
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = _env(installed)
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(script)], cwd=fixture, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode == 3:
        pytest.skip(done.stdout.strip())
    assert done.returncode == 0, f"omp-install:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert "ok: omp-install" in done.stdout


def test_omp_upgrade_live(installed: Path, tmp_path: Path) -> None:
    """Rows omp-upgrade-keeps-agents, omp-fixed-path-move, omp-reload-keeps-workspace,
    omp-subagents-keep-rules and omp-stale-guard-notice (spec 2027-01-omp-plugin-recovery R1-R8):
    open omp sessions keep working across install.sh upgrades. Needs `omp`, `python3`, `tmux`,
    `jq`, `rsync`, `git` and `fr`; without one the script exits 3, a skip."""
    script = SCENARIOS / "omp-upgrade-live.sh"
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    env = _env(installed)
    subprocess.run(["git", "init", "-q", str(fixture)], check=True, env=env)
    done = subprocess.run(
        [str(script)], cwd=fixture, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode == 3:
        pytest.skip(done.stdout.strip())
    assert done.returncode == 0, f"omp-upgrade-live:\n{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert "ok: omp-upgrade-live" in done.stdout


def test_opencode_core_delivery(installed: Path, tmp_path: Path) -> None:
    """Row shared-ts-core (spec 2026-12-15-omp-harness R4): delivery builds over the core."""
    _scenario("opencode-core-delivery", installed, tmp_path)


def test_consumer_ci_pin(installed: Path, tmp_path: Path) -> None:
    """Row consumer-pipeline-migrates (spec 2026-12-02-consumer-ci-pin R4, R8)."""
    _scenario("consumer-ci-pin", installed, tmp_path)


# The scenario tier (spec 2026-11-19-local-suite-cost R5): every test above drives
# the installed fr or a scenario script, and a plain local run deselects them.
# `test_every_scenario_script_has_a_test_here` is the one exemption: it is cheap and
# it is the guard that every script has a test, so it runs everywhere. A module
# `pytestmark` cannot be lifted from one test, so the mark is applied here instead.
_UNMARKED = {"test_every_scenario_script_has_a_test_here"}


def test_queue_trains(installed: Path, tmp_path: Path) -> None:
    """Rows queue-continuous and queue-entry-states (gates-and-queue R28, R30, R31, R32): a
    `repo` repo refused, two waves' PRs built into one queue with no open, drain or hold,
    a red PR shown `red at <sha>` and handed back, and on the installed CLI `queue add`'s
    red and conflicting-head notes and `queue list` printing two added, unbuilt PRs."""
    _scenario("queue-trains", installed, tmp_path)


def test_host_capacity(installed: Path, tmp_path: Path) -> None:
    """Rows host-capacity-one-count, -slot-until-gone, -limits and -command (spec
    2026-12-batch-host-capacity R1-R10): the installed fr's ledger against a stub herdr and
    docker, its HOME, config and host cache in scratch directories."""
    _scenario("host-capacity", installed, tmp_path)


def test_host_compute(installed: Path, tmp_path: Path) -> None:
    """Rows host-compute-one-budget, -fits-command, -queue, -ends-with-its-processes and -shown
    (spec 2026-12-batch-compute-admission R1-R12): the installed fr's `fr hosts run` with real
    processes, a real make and a stand-in pytest, a scratch ledger and a budget of 9."""
    _scenario("host-compute", installed, tmp_path)


def test_host_overuse(installed: Path, tmp_path: Path) -> None:
    """Rows custom-work-declared, overuse-measured, overuse-unknown, overuse-warned and
    overuse-shown (spec 2027-01-batch-custom-compute-budget R1, R2, R5-R13): the installed fr's
    `fr hosts run` with a stand-in sweep that starts as many workers as it is told, elastic and
    fixed side by side, undeclared, serial, nested and without `fr hosts run`, against a scratch
    ledger and a budget of 9; then, with a window of 6 seconds, a busy job warned once and
    cleared, idle ones, a killed helper, a `--container` one, a stub `docker`, nested ones and a
    piped one, with no helper left at the end."""
    _scenario("host-overuse", installed, tmp_path)


def test_queue_delivery_evidence(installed: Path, tmp_path: Path) -> None:
    """Rows queue-evidence-main-advances, -lapse and -standalone (spec
    2026-12-batch-queue-delivery-evidence R1-R7, R9, R10): the installed build delivers with
    `fr run resolve` after two main advances, recovers an interrupted delivery after a third,
    rechecks the recorded witness under each weakened fact and a failed read, is held and then
    landed by the driver, binds a local log across an advance, and keeps the current-base
    rule on a branch that is not a batch branch. The forge is a fake `gh`."""
    _scenario("queue-delivery-evidence", installed, tmp_path)


# What queue-delivery-evidence.sh does before its first assertion: one world, whose commits are
# dated in December 2026, and its run read back by the names the world gave it.
QUEUE_WORLD = """
here="$1"
. "$here/_common.sh"
. "$here/_queue_evidence.sh"
export PATH="$here/fixtures/queue-delivery-evidence/bin:$PATH" FR_FORGE_API=rest
export FR_ISOLATION_TARGET=worktree FR_HOST_ID=0123456789abcdef
world "$2" batch-b1
issue
grep -qx "run: $RID" "$RUN_FILE" || fail "$RUN_FILE does not hold the run $RID"
echo "run=$RID"
"""
# Runs in every python the scenario starts: the installed fr names a new feature by $FAKE_MONTH.
# Only that month moves, so nothing else the scenario measures does.
MONTH_SHIM = """
import importlib.util, os
def month():
    import os
    return os.environ["FAKE_MONTH"]
if importlib.util.find_spec("fr") is not None:
    from fr.artifacts.clean_layout import month_of_today
    month_of_today.__code__ = month.__code__
"""


@pytest.mark.parametrize("month", ["2026-12", "2027-01", "2027-02"])
def test_the_queue_world_names_the_run_fr_started(
    installed: Path, tmp_path: Path, month: str
) -> None:
    """The month its commits are of, the next year's first, and an ordinary later one."""
    (shim := tmp_path / "shim").mkdir()
    (shim / "sitecustomize.py").write_text(MONTH_SHIM)
    (top := tmp_path / "world").mkdir()
    (cwd := tmp_path / "cwd").mkdir()
    env = {**_env(installed), "PYTHONPATH": str(shim), "FAKE_MONTH": month}
    done = subprocess.run(
        ["bash", "-c", QUEUE_WORLD, "queue-world", str(SCENARIOS), str(top)],
        cwd=cwd, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, f"{done.stdout[-1500:]}\n{done.stderr[-2500:]}"
    assert done.stdout.splitlines()[-1] == f"run={month}-batch-b1"


def test_triage_shell(installed: Path, tmp_path: Path) -> None:
    """Rows triage-shell-one-frame, -offline, -source-dates and triage-folds-remembered (spec
    2026-12-batch-triage-shell R1-R9): the seven pages the installed fr writes from one fixture
    state share one bar, date their sources, embed their fonts, load nothing and carry the
    fold attributes."""
    _scenario("triage-shell", installed, tmp_path)


def test_triage_interactions(installed: Path, tmp_path: Path) -> None:
    """Rows triage-inspect-issue, -content, -keys, -phone and triage-interactions-offline (spec
    2026-12-batch-triage-interactions R1-R12, R20-R22): the seven pages the installed fr writes
    from one fixture state mark their issue keys, embed one record per marked key, word each
    record from the facts and the ranking, keep their anchors, load nothing, and publish a
    Batches copy with no inspector content, the same bytes from a second render."""
    _scenario("triage-interactions", installed, tmp_path)


def test_triage_operations(installed: Path, tmp_path: Path) -> None:
    """Rows triage-operations-flow, -owner, -ci, -gates, -summaries, -everywhere, -safe,
    -inspect-batch, -links and -published (spec 2027-01-batch-wave-operations R1-R25): the
    installed fr writes Operations from one fixture state with each stage, party, gate and
    section the spec names and each batch's record with its four tabs, forwards the old file,
    answers the old commands, loads nothing, writes the same bytes twice and publishes a copy,
    still called batches.html, that holds none of the fixture's session values."""
    _scenario("triage-operations", installed, tmp_path)


def test_issue_filters(installed: Path, tmp_path: Path) -> None:
    """Rows issue-filters-sides, -list, -not-done, -parked-debt-duplicates, -counts, -links and
    -offline (spec 2027-01-batch-issue-filters R1-R16): the Issues page the installed fr writes
    from one fixture state lists every issue once in the group R2 gives it, with the values, the
    reasons and the debt links each carries, on two sides with a bar each; an old manifest still
    renders and is named; hostile text stays inert, and a second render gives the same bytes."""
    _scenario("issue-filters", installed, tmp_path)


def test_triage_roadmap(installed: Path, tmp_path: Path) -> None:
    """Rows triage-roadmap-one-card, -rank, -assessment-age, -parked, -completed-unknown,
    -filter-links and triage-ranking-names-chart (spec 2027-01-batch-roadmap-priority R1-R20):
    the installed fr, in a clone whose fetched branch holds the scope's charts, writes Roadmap
    with one card per initiative, in its section and with its words; Issues and Next up link
    to it; a chart nobody ranked or published is named on Roadmap only; a second render gives
    the same bytes; a low stamp with a new key is refused."""
    _scenario("triage-roadmap", installed, tmp_path)


def test_ci_timings_handoff(installed: Path, tmp_path: Path) -> None:
    """Row ci-timings-handoff (spec 2026-12-batch-ci-reliability R1-R5): ci.yml's own
    commands, on a real queue run's shard files, seal its timings, store them on the
    landing with no test run and split a later plan by them; a cut-off shard, an incomplete
    set, another run's file, an older one and a corrupt one leave them as they were, and
    with nothing stored the plan takes the committed `.test_durations` and says so."""
    _scenario("ci-timings-handoff", installed, tmp_path)


def test_queue_ci_timeouts(installed: Path, tmp_path: Path) -> None:
    """Row queue-ci-timeout-hold (spec 2026-12-batch-ci-reliability R10-R19): on a disposable
    origin and a fake forge fed the captured shapes of two timed-out queue runs, the installed
    build retries a confirmed timeout twice on the same commit and then sets the PR aside;
    a real failure, a mixed one, a manual cancel and a replaced run keep today's recovery; two
    slots timing out together retry the front one; a new head, a restart between the record
    and the request and the operator's `fr triage queue retry` each go on as they should, and
    `main` is checked after every step."""
    _scenario("queue-ci-timeouts", installed, tmp_path)


def test_triage_origins_freshness(installed: Path, tmp_path: Path) -> None:
    """Rows origins-separate-dates, origins-coverage and origins-refresh-path (spec
    2026-12-batch-origins-freshness R1-R7): the installed fr's Origins page dates its sources
    apart, tells classified, unclassified and not collected yet apart (a dash with its reason
    when facts.json gives no answer), lists the last two and gives the scope's refresh
    commands; `check` prints the same and exits 0."""
    _scenario("triage-origins-freshness", installed, tmp_path)


def test_triage_architecture_coverage(installed: Path, tmp_path: Path) -> None:
    """Rows architecture-residual, architecture-definition-changes, architecture-source-dates
    and triage-authored-dates (spec 2026-12-batch-origins-freshness R8-R17): the installed fr's
    Architecture page breaks Other down by theme and by directory with a coverage figure,
    records a definition change with what it moved apart from growth (and none it cannot
    measure), dates its four sources, and shows a fragment's authored date."""
    _scenario("triage-architecture-coverage", installed, tmp_path)


for _name, _fn in list(globals().items()):
    if _name.startswith("test_") and callable(_fn) and _name not in _UNMARKED:
        globals()[_name] = pytest.mark.scenario(_fn)
del _name, _fn
