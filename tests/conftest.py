"""Shared pytest fixtures."""

import importlib
import json
import os
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fr.ci_env import on_ci_runner

from tests.unit.fixture_templates import (
    FixtureTemplates,
    build_paths,
    forget_baseline,
    home_sandbox,
    note_baseline,
)
from tests.unit.fixture_templates import install as install_templates

REPO_ROOT = Path(__file__).parent.parent
FIXTURES_DIR = Path(__file__).parent / "fixtures"
OPERATOR_HOME = Path(os.environ.get("HOME") or Path.home())
"""The home the suite started with: the operator's own, which no test may write
(`_home_off_the_operators_machine`, review p3-r6)."""

OPERATOR_GITCONFIG = Path(os.environ.get("GIT_CONFIG_GLOBAL") or OPERATOR_HOME / ".gitconfig")
"""git's global config as the suite found it: the operator's, never lent to a test (p4-o1)."""


def _operator_git_identity() -> dict[str, str]:
    """`user.name`/`user.email` from the operator's global git config, read ONCE, at
    session start: the only thing a test's git borrows from it (p4-o1). A key that is
    unset (or a git that cannot say) is left out."""
    found: dict[str, str] = {}
    for key in ("user.name", "user.email"):
        try:
            got = subprocess.run(
                ["git", "config", "--global", "--get", key],
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
        except OSError, subprocess.SubprocessError:
            continue
        if got.returncode == 0 and got.stdout.strip():
            found[key] = got.stdout.strip()
    return found


OPERATOR_GIT_IDENTITY = _operator_git_identity()


def _real_home() -> Path:
    """The operator's home from the password database, never from `$HOME`, which a test (or
    this suite) may have pointed elsewhere."""
    import pwd

    return Path(pwd.getpwuid(os.getuid()).pw_dir)


REAL_TRIAGE_CACHE = _real_home() / ".cache" / "fr" / "triage"
"""The operator's real triage cache (spec 2026-11-19 R17): no test may add an entry to it."""


def _listing(path: Path) -> frozenset[str]:
    try:
        return frozenset(p.name for p in path.iterdir())
    except OSError:
        return frozenset()


def new_cache_entries(before: frozenset[str], after: frozenset[str]) -> list[str]:
    """What the suite added to a directory listed before and after it ran."""
    return sorted(after - before)


@pytest.fixture(scope="session", autouse=True)
def _session_home_off_the_operators_machine(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[None]:
    """`HOME` is a session sandbox for the whole run (review p6-r10), set in `os.environ`
    before any test runs: an `fr` child a test starts inherits it, and a test's
    `monkeypatch.undo()` restores this sandbox, never the operator's home. The per-test
    `_home_off_the_operators_machine` still gives each test a fresh one, and a test that
    needs a specific `HOME` still sets its own. At session end the operator's real triage
    cache (`REAL_TRIAGE_CACHE`, read from the password database) must hold no entry it did
    not hold at the start."""
    before = _listing(REAL_TRIAGE_CACHE)
    sandbox = home_sandbox(
        tmp_path_factory.mktemp("session-home"), OPERATOR_GIT_IDENTITY, OPERATOR_HOME
    )
    # A pytest a test starts cleans its temp root at exit: give it one inside this
    # session's, never the host's shared root, where it would delete other sessions'
    # gigabytes while the test waits (gh#1940, tests/unit/test_suite_child_temproot.py).
    sandbox["PYTEST_DEBUG_TEMPROOT"] = str(tmp_path_factory.mktemp("child-pytest-root"))
    saved = {k: os.environ.get(k) for k in sandbox}
    os.environ.update(sandbox)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    added = new_cache_entries(before, _listing(REAL_TRIAGE_CACHE))
    assert not added, (
        f"the suite added {', '.join(added)} to the operator's {REAL_TRIAGE_CACHE}: a test "
        "reached the real triage cache. Remove what it added only after checking it is the "
        "suite's, not live triage state"
    )


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def own_artifact_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A root laid out as this repo keeps its artifacts under `repo` (`docs/fr/`,
    `docs/acceptance/`): the checkout, or under quiet the feature roots of `origin/fr`
    merged into a session directory. FAILS, naming the fetch, when the ref is absent: a
    test of the repo's own artifacts never passes over an empty tree (spec
    2026-12-09-quiet-cutover R26)."""
    from tests import own_roots

    try:
        return own_roots.own_artifact_root(REPO_ROOT, tmp_path_factory.mktemp("own-artifacts"))
    except own_roots.OwnRootError as exc:
        pytest.fail(str(exc), pytrace=False)


@pytest.fixture(scope="session")
def own_config_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A root whose `.fr/` is this repo's configuration: the checkout, or under quiet the
    tip of `origin/fr-config` exported into a session directory. FAILS when the ref is
    absent (R25, R26)."""
    from tests import own_roots

    try:
        return own_roots.own_config_root(REPO_ROOT, tmp_path_factory.mktemp("own-config"))
    except own_roots.OwnRootError as exc:
        pytest.fail(str(exc), pytrace=False)


@pytest.fixture
def native_herdr_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Isolated real advisory-lock storage; host-share FUSE may silently ignore flock."""
    import tempfile

    parent = "/dev/shm" if Path("/dev/shm").is_dir() else None
    with tempfile.TemporaryDirectory(prefix="fr-herdr-test-", dir=parent) as cache:
        monkeypatch.setenv("FR_HERDR_CACHE_DIR", cache)
        yield Path(cache)


@pytest.fixture(autouse=True)
def _fresh_checkout_caches() -> None:
    """What fr keeps per process (the checkouts `product_checkout_for` named, the plans `parse`
    said had none, gh#1438, what it read of a placement branch): a test must never meet a
    previous test's answer."""
    from fr.artifacts import clean_index
    from fr.artifacts.paths import clear_checkout_cache
    from fr.parser import clear_checkout_notices
    from fr.placement import own, refhistory, unconverted

    clear_checkout_cache()
    clear_checkout_notices()
    clean_index.clear()
    refhistory.clear()
    unconverted.clear()
    own._OWN.clear()


@pytest.fixture(autouse=True)
def _fresh_hc_core_identity() -> None:
    """`fr_herdr.managed` asks `hc server status` once per process for the core id; a test's
    fake core must never meet the id a previous test's fake gave."""
    from fr_herdr import managed

    managed._hc_core = None


@pytest.fixture(autouse=True)
def _fresh_git_system_config_memo() -> None:
    """`fr.git_cache._SYSTEM_MEMO` keeps git's system config path for the process, a
    failed probe (`_UNKNOWN`) included; a test that fakes git away must not make every
    later cached question on its xdist worker decline (PR #1625's CI)."""
    from fr import git_cache

    git_cache._SYSTEM_MEMO.clear()


@pytest.fixture(autouse=True)
def _fresh_protection_cache() -> None:
    """`fr.config.protection` keeps a branch's protection answer for the command; a test's
    fake forge must never meet an answer a previous test's forge gave."""
    from fr.config.protection import forget
    from fr.run.ci_evidence import _IGNORED_SAID as _CI_IGNORED_SAID
    from fr.triage.collect import _IGNORED_SAID

    forget()
    _IGNORED_SAID.clear()
    _CI_IGNORED_SAID.clear()


@pytest.fixture(autouse=True)
def _fresh_merged_views() -> None:
    """`fr.placement.merged` keeps its merged views for the process (one `fr debt` asks
    twice); a test must never meet a view a previous test's repository produced."""
    from fr.placement import merged

    merged._VIEWS.clear()


@pytest.fixture(autouse=True)
def _workflow_defaults(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Which shipped workflows a test's new runs start on. By default the shipped ones, schema 2
    since spec 2026-12-batch-workflow-solo's phase 5. A test of how a legacy `@1` run behaves
    marks itself `legacy_workflows` and gets the frozen version-1 definitions a recorded `@1`
    cursor keeps resolving to; a test that reads the shipped tree as it is (a contract test)
    marks itself `shipped_defaults`, which drops any `FR_SHIPPED_DEFAULTS_DIR` the host set."""
    if request.node.get_closest_marker("shipped_defaults") is not None:
        monkeypatch.delenv("FR_SHIPPED_DEFAULTS_DIR", raising=False)
        return
    if request.node.get_closest_marker("legacy_workflows") is None:
        return
    # Imported only for a marked test: a session that copies this conftest alone (the
    # `--fr-scope` sessions `test_fr_scope.py` runs) has no `tests/unit` helpers.
    from tests.unit.shipped_env import legacy_defaults

    monkeypatch.setenv(
        "FR_SHIPPED_DEFAULTS_DIR", str(legacy_defaults(tmp_path_factory.getbasetemp()))
    )


@pytest.fixture(autouse=True)
def _fresh_forge_policy_cache() -> None:
    """`fr.settings.remote.client_policy` keeps a repo's policy per client for minutes; a
    test's fake client must never meet an answer a previous test's client read."""
    from fr.settings.remote import clear_client_cache

    clear_client_cache()


@pytest.fixture(autouse=True)
def _fresh_default_fetches() -> None:
    """`fr.run.ci_evidence.fresh_default_ref` fetches a checkout's default ref once per
    process; a test that moves its origin's default must not meet an earlier test's fetch."""
    from fr.run.ci_evidence import _FETCHED_DEFAULT

    _FETCHED_DEFAULT.clear()


@pytest.fixture(autouse=True)
def _quiet_placement_notice() -> Iterator[None]:
    """`fr.triage.placement_notice` prints once per process when the working directory is
    a checkout of a scope repo at placement `repo` (spec 2026-12-09-quiet-cutover R30), and
    the suite runs from this repo's own checkout. Left alone, whichever triage batch or queue
    test a worker runs first gets the notice, so a test's output depended on the shard split
    (Release run 48598501913). Every test starts with it already said; the notice's own tests
    call `reset()` to see it."""
    from fr.triage import placement_notice

    placement_notice.mark_said()
    yield
    placement_notice.reset()


@pytest.fixture(autouse=True)
def _skip_artifact_migration_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the CLI-entry migration gate out of the rest of the suite.

    `fr.cli`'s root callback migrates stale artifacts before every command
    (spec §3.C). In-process `CliRunner` tests and `fr` subprocesses inherit the
    *pytest process's* cwd, so without this the gate resolves super-fr's own
    repo root and refuses ~100 unrelated CLI tests the moment any live plan in
    this repo carries a pre-4.0.0 `fr_version` ceiling — i.e. the suite's
    result would depend on the repo's own artifact state rather than on the
    code under test.

    `FR_SKIP_MIGRATION=1` is the mechanism's own documented bypass, so this is
    using the escape hatch it ships rather than a hole cut for tests.
    `tests/unit/test_migration_trigger.py` owns the gate and deletes this
    variable for the invocations that must see it.
    """
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")


@pytest.fixture(autouse=True)
def _no_inherited_ci_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """No CI marker and no `FR_NON_INTERACTIVE` reaches a test unless it sets one.

    The migration gate classifies its context from the environment (spec
    2026-11-01-auto-migrate-own-commit §A): any truthy `CI_ENV_VARS` marker is
    the ci row, which migrates in place. The CI shards and the release's staged
    suite run with `GITHUB_ACTIONS=true`, so without this a test that classifies
    from the environment would be green locally and red in CI. A test that
    wants CI sets the marker itself.

    Drop the invoking omp shell's markers too: a test setting only CI must get
    a generic runner, not the harness that happened to start pytest.
    Drop the checkout and its whole event identity together. Tests and scenarios
    that turn CI back on must not pair a synthetic checkout with the shard's
    queue push (`fr.git.ci_head_event`) or default branch.
    """
    from fr.artifacts.trigger import CI_ENV_VARS, NON_INTERACTIVE_ENV_VAR

    for name in (
        *CI_ENV_VARS,
        NON_INTERACTIVE_ENV_VAR,
        "FR_HARNESS",
        "OMP_BASH_SESSION",
        "CI_DEFAULT_BRANCH",
        "CI_PROJECT_DIR",
        "GITHUB_EVENT_NAME",
        "GITHUB_EVENT_PATH",
        "GITHUB_REF",
        "GITHUB_SHA",
        "GITHUB_HEAD_REF",
        "GITHUB_BASE_REF",
        "GITHUB_WORKSPACE",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _s1_transition_side(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Which side of S1's transition gate a test runs on (spec 2026-11-28-s1-followups R10).

    No inherited `FR_OLD_PATHS` reaches a test. A test marked `s1_open` runs on the pre-9.2
    side in process (`fr.config.transition.refusing` forced False; a test that wants the
    ended side patches `refusing` itself, after this fixture). A test marked
    `s1_open_subprocess` drives an `fr` subprocess on the open side, which no patch reaches,
    so it is skipped whenever the gate has ended for real (fr at 9.2 or above) or under
    `--fr-ended`.

    `--fr-ended` proves that a release into 9.2 turns no test red: every test not marked
    `s1_open` runs with `fr.__version__` patched to 9.2.0 and `FR_OLD_PATHS=refuse` in the
    environment, so an `fr` subprocess is past the gate too; an `s1_open` test gets the same
    environment (its in-process gate stays open), so one that drives an `fr` subprocess
    shows up and is marked `s1_open_subprocess`.
    """
    from fr.config import transition

    monkeypatch.delenv(transition.ENV, raising=False)
    ended = request.config.getoption("--fr-ended")
    if request.node.get_closest_marker("s1_open_subprocess") is not None:
        if ended or transition.refusing():
            pytest.skip("drives an fr subprocess on the pre-9.2 side of S1's transition gate")
        return
    if request.node.get_closest_marker("s1_open") is not None:
        monkeypatch.setattr(transition, "refusing", lambda: False)
        if ended:  # an fr subprocess is past the gate: such a test needs s1_open_subprocess
            monkeypatch.setenv(transition.ENV, "refuse")
        return
    if ended:
        import fr

        monkeypatch.setattr(fr, "__version__", "9.2.0")
        monkeypatch.setenv(transition.ENV, "refuse")


@pytest.fixture(autouse=True)
def _no_git_credential_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may open a credential dialog, or block on the operator's desktop.

    Fixtures routinely `git init` + `remote add origin https://github.com/...`
    (a URL, never a network clone). Nothing in them should reach GitHub, but a
    path that resolves the default branch does: `default_branch()` falls back to
    `git remote set-head origin --auto`, and `ls-remote`/`fetch` do the same,
    when `origin/HEAD` is unset. With no credentials git then falls back to
    `SSH_ASKPASS` — on macOS that is a modal "Username for 'https://github.com'"
    popup, once per shard, raised by a test that meant to stay local.

    `GIT_TERMINAL_PROMPT=0` makes git fail fast instead of asking, and pointing
    `GIT_ASKPASS` at `true` closes the askpass path; `SSH_ASKPASS` and
    `SUDO_ASKPASS` are dropped for the same reason. A test that must answer a
    prompt sets its own values. This does not stop a test from using the
    network — it stops it from asking a HUMAN.
    """
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    monkeypatch.setenv("GIT_ASKPASS", "true")
    monkeypatch.delenv("SSH_ASKPASS", raising=False)
    monkeypatch.delenv("SUDO_ASKPASS", raising=False)


@pytest.fixture(autouse=True)
def _no_inherited_fr_binary_pin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop the session's `FR_HARNESS_FR` pin (super-fr#746).

    A suite run from a harness shell inherits the pin naming the harness's
    global `fr`, while the suite runs the worktree's — so every CLI test would
    warn, or refuse, by where it was launched. `tests/unit/test_fr_binary_identity.py`
    sets the pin itself where it must."""
    monkeypatch.delenv("FR_HARNESS_FR", raising=False)
    monkeypatch.delenv("FR_SKIP_IDENTITY", raising=False)


@pytest.fixture(autouse=True)
def _no_inherited_hc_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop `HC_TERMINAL_ID`: a suite run from a herdr-core terminal inherits it, and
    `fr_herdr.host.host_from_env` would then answer hc for every test that clears
    `HERDR_ENV`. A test of the hc host sets it itself."""
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)


@pytest.fixture(autouse=True)
def _no_herdr_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches the operator's Herdr window: `herdr-app` reads as not on PATH. A test
    of the window seam fakes `_app._run_app` or points `_app.PROGRAM` at its own stub."""
    from fr_herdr import _app

    monkeypatch.setattr(_app, "PROGRAM", "herdr-app-is-not-run-by-tests")


@pytest.fixture(autouse=True)
def _graphql_forge_api_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin `forge.api` to `graphql` (spec 2026-10-07-cloud-triage R3).

    A suite run in a cloud session whose `~/.config/fr/forge.yaml` (or an
    exported `FR_FORGE_API`) says `rest` would otherwise hand every GitHub test
    the REST client. The env var outranks the file; the tests of the setting
    itself delete it."""
    monkeypatch.setenv("FR_FORGE_API", "graphql")


@pytest.fixture(autouse=True)
def _no_live_board_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """The board's live answers (spec 2026-12-batch-triage-board-fixes R4) read the forge and
    the clone the test runs in: a test reads neither unless it installs `read_board` again.
    Here every first label counts and nothing else is known, as the facts alone say."""
    from fr.commands import triage_kanban_cmd
    from fr.triage.approval import First
    from fr.triage.batch import pr_open_queue
    from fr.triage.board_reads import BoardReads
    from fr.triage.views import fact_approvals

    def facts_only(facts: Any, judgements: Any, *_: Any, **__: Any) -> BoardReads:
        queue = pr_open_queue(judgements.batches, facts, judgements.issues)
        firsts = {k: v for k, v in fact_approvals(queue).items() if isinstance(v, First)}
        return BoardReads(approvals=firsts)

    monkeypatch.setattr(triage_kanban_cmd, "read_board", facts_only)


@pytest.fixture(autouse=True)
def _no_live_rate_limit_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer the drive's `/rate_limit` read with an ample budget (spec 2026-10-12-quota-pacing).

    The read is free on GitHub but is still a `gh` call: no drive test may make one, or
    its result would depend on the operator's token. The patch is unconditional (it
    imports the module itself): a test that never imported the drive before would
    otherwise make a real `gh api rate_limit`. Tests of pacing install their own forge
    on `_pace_forge`."""

    class _Ample:
        # Inlined, not imported from `tests.unit.triage_fixtures`: the suite-isolation tests
        # run this conftest in a subprocess from a temp dir, where `tests` is no package.
        def rate_limit(self) -> dict:
            full = {"limit": 5000, "used": 0, "remaining": 5000, "reset": 4_102_444_800}
            return {"resources": {"core": dict(full), "graphql": dict(full)}}

    monkeypatch.setattr("fr.commands.triage_batch_cmd._pace_forge", lambda: _Ample())

    class _Unknown:
        """Every probe a change with no ETag: a paced pass then reads every repo, as an
        unpaced one does, and no probe reaches a real `gh` (spec 2026-10-12-quota-pacing R8).
        Tests of probes install their own forge on `_probe_forge`."""

        def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
            return True, None

    monkeypatch.setattr("fr.commands.triage_batch_cmd._probe_forge", lambda: _Unknown())
    # The board's watch paces itself on the same seams (spec 2026-10-12-quota-pacing R17).
    monkeypatch.setattr("fr.commands.triage_kanban_cmd._pace_forge", lambda: _Ample())
    monkeypatch.setattr("fr.commands.triage_kanban_cmd._probe_forge", lambda: _Unknown())


@pytest.fixture(autouse=True)
def _no_cloud_remedy_carried_between_tests() -> Iterator[None]:
    """The cloud remedy items a failure notes are process-global, printed once by the
    CLI boundary (p7-r3): one test's GraphQL 403 must not print in the next one's CLI."""
    from fr import cloud

    cloud.take_remedy()
    yield
    cloud.take_remedy()


WIDE_TERMINAL_COLUMNS = "200"
"""Terminal width every in-process CLI test renders at (review r5-e15).

Rich wraps to the terminal width, and under `CliRunner` that width comes from
`$COLUMNS` (or a narrow default). So an assertion like
`assert "not under this repo" in result.output` — or any assertion naming a
PATH — passes or fails depending on how long `tmp_path` happens to be on the
machine running the suite: `test_archive_cmd.py::test_archive_refuses_plan_dir_
outside_repo` failed under a long pytest tmp root and passed under a short one.

Pinned here rather than per-test so a new CLI test cannot reintroduce the
fragility by forgetting. It is deliberately WIDE rather than infinite: output
that must survive a NARROW terminal (the `fr run advance` JSON brief) has its
own test that sets `COLUMNS=40` explicitly, and that test still overrides this.
"""


@pytest.fixture(autouse=True)
def _fixed_triage_host_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fixed `FR_HOST_ID` (triage-claims R1), so no test that reaches a triage scope
    id mints `~/.config/fr/host-id` in the real home. Tests of the minting itself
    delete it and point `HOME` at a tmp dir."""
    monkeypatch.setenv("FR_HOST_ID", "feedfacefeedface")


def _main_checkout(root: Path) -> Path:
    """The main checkout of the clone at *root* (the parent of its git common dir)."""
    import subprocess

    done = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    return Path(done.stdout.strip()).parent if done.returncode == 0 else root


_PROTECTED_CLONES = (REPO_ROOT, _main_checkout(REPO_ROOT))


@pytest.fixture(autouse=True)
def _never_move_this_checkouts_triage_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The checkout under test and its main checkout are clones whose old triage state
    (`.fr/triage-state/`) the S1 move must never take into a sandbox home (spec 2026-11-19
    R18): a suite run from the operator's clone would otherwise move live state into a tmp
    dir that is then deleted. Each test's shared move locks (`state_home.hold_shared`, held
    for a process's life) are dropped after it, so the suite holds no file open per test."""
    from fr.triage import state_home

    monkeypatch.setattr(state_home, "PROTECTED_SOURCES", list(_PROTECTED_CLONES))
    # ...and for every `fr` a test starts as a child process (lens review l-tests-r3).
    monkeypatch.setenv(
        state_home.PROTECTED_SOURCES_ENV, os.pathsep.join(str(p) for p in _PROTECTED_CLONES)
    )
    yield
    state_home.release_shared()


@pytest.fixture(autouse=True)
def _never_make_this_checkouts_fr_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test makes the `fr` or `fr-config` worktree of the checkout under test. Git lets one
    worktree hold a branch, so under quiet the second test to try failed and the first did
    not: which one was up to the scheduler, and on the operator's machine the real worktree
    was in the way. The test that tries fails here, every time: run it in a tmp directory,
    or read this repo's own artifacts through `own_artifact_root`.

    A pull request's CI checks out a detached HEAD, where a command reads a copy of
    `origin/fr` instead, so such a test passed there and failed on `main` (gh#1993). A command
    that writes fails too, whatever HEAD is."""
    from fr.artifacts import paths
    from fr.placement import modes, quiet

    own = paths._common_dir(REPO_ROOT)
    real = quiet._ensure_linked

    def guarded(root: Path, path: Path, branch: str, tracking: str) -> Path:
        if own is not None and paths._common_dir(Path(root)) == own:
            raise AssertionError(
                f"this test makes fr create the `{branch}` worktree of the checkout under "
                "test: run it in a tmp directory (`monkeypatch.chdir(tmp_path)`)"
            )
        return real(root, path, branch, tracking)

    refuse = modes.refuse_writing

    def guarded_command(root: Path) -> None:
        ours = own is not None and paths._common_dir(Path(root)) == own
        if ours and paths.outside_repo(Path(root)) == paths.QUIET:
            raise AssertionError(
                "this test runs an fr command that writes in the checkout under test, which makes "
                "its `fr` worktree: run it in a tmp directory (`monkeypatch.chdir(tmp_path)`)"
            )
        refuse(root)

    monkeypatch.setattr(quiet, "_ensure_linked", guarded)
    monkeypatch.setattr(modes, "refuse_writing", guarded_command)


@pytest.fixture(autouse=True)
def _home_off_the_operators_machine(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Point `HOME` at a fresh tmp dir for every test (review p3-r6), so every fr config
    and cache root under it (`~/.config/fr/forge.yaml` and `host-id`, `~/.cache/fr/...`)
    is a sandbox: a test that restores a state ref (`forgeapi.write_default`) once wrote
    the operator's real `forge.yaml`. Its own dir, not `tmp_path`, so a test that lists
    `tmp_path` sees nothing new. A test that sets `HOME` itself still wins.

    git's global config is the sandbox's own `<home>/.gitconfig`, holding the operator's
    identity (`OPERATOR_GIT_IDENTITY`) and git's automatic maintenance off: the real file is
    never lent, so a test's `git config --global` cannot write it (p4-o1). What a real home
    lends the toolchain rather than fr is kept pointing at the operator's: uv's cache and
    managed Pythons, so a `uv run` child neither re-downloads nor loses its interpreter.
    Pinned by `tests/unit/test_suite_home_sandbox.py`."""
    home = tmp_path_factory.mktemp("home")
    for key, value in home_sandbox(home, OPERATOR_GIT_IDENTITY, OPERATOR_HOME).items():
        monkeypatch.setenv(key, value)


@pytest.fixture(autouse=True)
def _template_baseline(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Marks the patches the autouse fixtures made, so a template built inside a test leaves out
    the patches that test made itself (`tests/unit/fixture_templates.py`). It asks for every other
    autouse fixture first, by looking them up rather than naming them, so a new one is covered."""
    for name in request.session._fixturemanager._getautousenames(request.node):  # type: ignore[attr-defined]
        if name != "_template_baseline":
            request.getfixturevalue(name)
    note_baseline(monkeypatch)
    yield
    forget_baseline()


@pytest.fixture(scope="session", autouse=True)
def fixture_templates(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[FixtureTemplates]:
    """The worker's copyable repository templates (spec 2026-11-19-local-suite-cost §3.B).
    Built lazily, on first use, under its OWN sandbox home (the same `home_sandbox` the
    per-test fixture above uses) and handed out as independent copies. See
    `tests/unit/fixture_templates.py`. Pinned by `tests/unit/test_fixture_templates.py`."""
    home = tmp_path_factory.mktemp("template-home")
    factory = FixtureTemplates(
        tmp_path_factory.mktemp("templates"),
        {**home_sandbox(home, OPERATOR_GIT_IDENTITY, OPERATOR_HOME), **build_paths(home)},
    )
    install_templates(factory)
    yield factory
    install_templates(None)


@pytest.fixture(autouse=True)
def _ops_trust_store_off_the_operators_machine(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """`fr ops trust` grants live in a per-operator store (spec 2026-10-22-fr-ops R19);
    `XDG_STATE_HOME` may point past the sandboxed `HOME`, so every test gets its own."""
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path_factory.mktemp("ops-trust")))
    # the DevOps stage's host-side state (R15) likewise
    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path_factory.mktemp("ops-gate")))


@pytest.fixture(autouse=True)
def _no_live_exit_label_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test labels a real PR (exit-gates R7): `sync_exit_labels` reaches its forge
    through `fr.verification.labels.client_for`, here a forge that cannot label a PR (a
    warning, as on GitLab). Tests of the sync install their own fake client."""
    from fr.ghclient import UnsupportedBatchOps
    from fr.verification import labels

    class _NoLabels(UnsupportedBatchOps):
        backend = "test"

        def ensure_labels(self, repo: str, labels: list) -> None:
            raise self._unsupported("ensure_labels")

    monkeypatch.setattr(labels, "client_for", lambda _root: _NoLabels())


@pytest.fixture(autouse=True)
def _wide_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLUMNS", WIDE_TERMINAL_COLUMNS)


# The pin above only reaches a console that reads `$COLUMNS` LIVE. rich
# snapshots it into `_width` in `Console.__init__`, and `fr.commands.*` build
# their consoles at import — i.e. at collection, before any fixture — so a
# `COLUMNS` already in the environment then freezes them for the whole session.
# Under `pytest -n auto` on Linux one always is: pytest's capture plugin imports
# `readline` in the main process, GNU readline `setenv`s COLUMNS=80/LINES=24
# behind `os.environ`'s back, and execnet spawns every worker with that C-level
# environment (PR #615's first CI run: four tests wrapped at 80). This conftest
# is imported before any test module, so dropping them here keeps every
# module-level console live. `NO_COLOR` and `FORCE_COLOR` are read there too: a harness shell
# that exports the first failed 78 tests of captured output. Pinned by
# test_suite_isolation_inherited_columns.
for _inherited in ("COLUMNS", "LINES", "NO_COLOR", "FORCE_COLOR"):
    os.environ.pop(_inherited, None)

# The command groups that sibling modules extend, registered in the order `fr` registers them.
# `fr.cli` imports a group only when it is read (#2354), so a test module that imports one
# sibling first would otherwise reorder that group for every later test of the process (the
# generated cli.md lists them in that order), or invoke one without its siblings' commands.
# Only here, once the terminal is unpinned: these modules build their consoles at import.
for _group in ("fr.commands.dod_cmd", "fr.commands.run_ready_cmd", "fr.commands.triage"):
    importlib.import_module(_group)


def subprocess_timeout(seconds: int, env: Mapping[str, str] = os.environ) -> int:
    """`seconds` for a serial run, times the xdist worker count under `-n`.

    gh#629/gh#640: a child that takes ~2 s alone overran a fixed 120 s under a
    loaded `pytest -n auto` on a macOS host. Every worker competes for the same
    cores, so the budget grows with them; a real hang still fails, later."""
    try:
        workers = int(env.get("PYTEST_XDIST_WORKER_COUNT", "1"))
    except ValueError:
        workers = 1
    return seconds * max(1, workers)


def uv_tool_bin_dir(env: Mapping[str, str]) -> Path:
    """Where `uv tool install` links executables under `env` — uv's own order:
    `UV_TOOL_BIN_DIR`, `XDG_BIN_HOME`, `$XDG_DATA_HOME/../bin`, `~/.local/bin`."""
    for key in ("UV_TOOL_BIN_DIR", "XDG_BIN_HOME"):
        if env.get(key):
            return Path(env[key])
    if env.get("XDG_DATA_HOME"):
        return Path(env["XDG_DATA_HOME"]).parent / "bin"
    return Path(env.get("HOME") or Path.home()) / ".local" / "bin"


def link_state(path: Path) -> str:
    """What `path` is, as a comparable string: a symlink's target, a file's
    size and mtime, or absent."""
    if path.is_symlink():
        return f"symlink to {os.readlink(path)}"
    if path.exists():
        st = path.stat()
        return f"file {st.st_size} {st.st_mtime_ns}"
    return "absent"


def runner_packages() -> list[str]:
    """Every workspace package that registers an `fr.runners` entry point, read
    from `packages/*/pyproject.toml` — what an installed `fr` must carry to see
    the runners `uv run fr` sees (#650, #645)."""
    found = []
    for pyproject in sorted((REPO_ROOT / "packages").glob("*/pyproject.toml")):
        project = tomllib.loads(pyproject.read_text()).get("project", {})
        if "fr.runners" in project.get("entry-points", {}):
            found.append(pyproject.parent.name)
    return found


@pytest.fixture(scope="session", autouse=True)
def _operators_fr_survives_the_suite() -> Iterator[None]:
    """gh#683: an install test that isolated `UV_TOOL_DIR` but not
    `UV_TOOL_BIN_DIR` relinked the operator's real `~/.local/bin/fr` into a
    pytest tmpdir, and every host suite run left `fr` dangling. Whatever a test
    installs, the real `fr` link must be exactly as the suite found it."""
    real = uv_tool_bin_dir(os.environ) / "fr"
    before = link_state(real)
    yield
    after = link_state(real)
    assert after == before, (
        f"the suite changed the operator's {real}: was {before}, now {after}. An install "
        "test is missing UV_TOOL_BIN_DIR isolation. Repair: "
        'ln -sf "$(uv tool dir)/fr/bin/fr" ' + str(real)
    )


@pytest.fixture(autouse=True)
def _session_stores_at_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every harness session store is read at its own place under the test's `HOME`.

    fr reads the harness's own sessions (`~/.claude/projects`, OpenCode's
    `~/.local/share/opencode/opencode.db`, omp's `~/.omp/agent/sessions`), and this
    suite often runs inside a harness session whose id every `CliRunner` call inherits.
    `_home_off_the_operators_machine` makes `HOME` a fresh sandbox, so removing the
    variables that move a store (`FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB`,
    `FR_OMP_SESSIONS_DIR`) and OpenCode's `XDG_DATA_HOME` leaves every store inside it.
    fr refuses to read an operator's answer while one of the three is set, so a test
    that needs an answer lays the session out under `HOME`
    (`tests/unit/session_store.py`); one that reads usage, dispatches or logs may still
    set a variable itself. Pinned by `test_moved_store.py`.
    """
    from fr.run.telemetry import MOVED_STORE_ENVS

    for key in (*MOVED_STORE_ENVS, "XDG_DATA_HOME"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _no_inherited_opencode_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop the OpenCode variables a suite run from inside OpenCode inherits.

    OpenCode 2 places `OPENCODE_SESSION_ID` (plus its own markers) in every
    spawned command's environment, so a suite started from an OpenCode shell
    believes it is under a real session and 46 tests fail by that one fact
    (measured 2026-10-20). A test of the detection sets what it needs."""
    for key in (
        "OPENCODE",
        "OPENCODE_SESSION_ID",
        "OPENCODE_TERMINAL",
        "FR_OPENCODE_SESSION_ID",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _no_live_model_probe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the suite off the real `opencode` CLI and the operator's model cache.

    `fr.bindings.prober_for` is the one factory every caller reaches a prober
    through; here it returns a prober that answers every model live from an
    empty catalogue, so a test that merely binds an OpenCode model is quiet. A
    test of the probing itself monkeypatches the same name over this."""
    import fr.bindings
    from fr.bindings.probe import ProbeResult

    class _AlwaysLive:
        def probe(self, model: str) -> ProbeResult:
            return ProbeResult("live", "", None, 0.0)

        def catalogue(self, provider: str) -> list:
            return []

    monkeypatch.setattr(
        fr.bindings, "prober_for", lambda harness: _AlwaysLive() if harness == "opencode" else None
    )
    monkeypatch.setenv("FR_MODELS_CACHE_DIR", str(tmp_path / "no-models-cache-here"))


@pytest.fixture(autouse=True)
def _sessions_dir_off_the_operators_machine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Point session bindings at a tmp dir for the whole suite.

    Same reason as the transcript root above, one step further: `fr run start`
    and `fr isolation up` now bind the ambient `CLAUDE_CODE_SESSION_ID` when no
    `--session` is given (2026-09-21 debug journal, C4). A suite run inside a
    Claude Code session would otherwise write bindings for the OPERATOR's live
    session into `~/.cache/fr/sessions`. Tests that inspect bindings still set
    `FR_SESSIONS_DIR` themselves, which overrides this.
    """
    monkeypatch.setenv("FR_SESSIONS_DIR", str(tmp_path / "sessions-sandbox"))


@pytest.fixture(autouse=True)
def _host_capacity_off_the_operators_machine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[None]:
    """Keep the host capacity ledger (`~/.cache/fr/host/`) out of the operator's cache: a test
    that reserved a slot or CPUs there would hold them against the real work of this host.

    A test builds its own ledger, so it inherits nothing of a real CPU reservation (spec
    2026-12-batch-compute-admission, Nested commands): the suite's own grant would otherwise
    cap what it asks for, and its own processes would carry the suite's id. `compute.yaml` is
    read from the sandboxed home, never from an `XDG_CONFIG_HOME` of the operator's. A test of
    that cap sets the variables itself. `FR_COMPUTE_OVERUSE_SECONDS`, which shortens the window
    of a command's helper (spec 2027-01-batch-custom-compute-budget), is a test's own too.

    A test that ran `fr hosts run` started a helper beside the command. It would end by itself
    once nothing of the command is left; the teardown ends it at once, so no helper outlives its
    test. tests/unit/test_compute_watch.py and the host-overuse scenario prove that it ends by
    itself."""
    from fr.capacity.parallel import TOOL_VARIABLES

    ledger = tmp_path / "host-cache-sandbox"
    monkeypatch.setenv("FR_HOST_CACHE_DIR", str(ledger))
    dropped = (
        "FR_COMPUTE_HOLD",
        "FR_COMPUTE_WAIT",
        "FR_COMPUTE_OVERUSE_SECONDS",
        "XDG_CONFIG_HOME",
    )
    for name in (*dropped, *TOOL_VARIABLES):
        monkeypatch.delenv(name, raising=False)
    yield
    if any((ledger / "compute").glob("*.use.lock")):
        from tests.unit.compute_helpers import end_helpers

        end_helpers(ledger)


@pytest.fixture(autouse=True)
def _no_ambient_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear the operator's live `CLAUDE_CODE_SESSION_ID` for the whole suite.

    `fr run start`, `fr isolation up` and `down` now default to the ambient
    session (debug journal 2026-09-21 C4), so a suite run INSIDE a Claude Code
    session behaved differently from CI, where no session id exists — found
    when merging main made two `down --all` tests fail locally only. A test
    that needs a session sets one explicitly; nothing inherits the operator's.
    OpenCode's key (`FR_OPENCODE_SESSION_ID`, exported by the super-fr plugin
    into every bash call) is cleared for the same reason.
    """
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("FR_OPENCODE_SESSION_ID", raising=False)


class SettledForge:
    """A read-only forge whose one open PR merges cleanly and has green CI: what `deliver`'s
    `settle` witness reads in a unit test (spec 2026-11-23-pr-readiness-wait R8). Any
    method but these four is a write, and fails the test."""

    HEAD = "c" * 40

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, object] | None:
        return {"number": 1, "url": f"https://github.com/{repo}/pull/1"}

    def pr_view(self, repo: str, number: int) -> dict[str, object]:
        return {
            "state": "OPEN",
            "head_oid": self.HEAD,
            "base_ref": "main",
            "mergeable": "MERGEABLE",
            "merge_state": "CLEAN",
        }

    def pr_checks(self, repo: str, number: int) -> list[dict[str, object]]:
        return [{"name": "ci-ok", "bucket": "pass"}]

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []

    def __getattr__(self, name: str) -> object:
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"the settle witness called {name}: it may only read")


@pytest.fixture(autouse=True)
def _settle_witness_reads_no_forge(monkeypatch: pytest.MonkeyPatch) -> None:
    """`deliver` derives a `settle` witness from the live PR (R8); a unit test's clone has
    no forge. Only the witness's forge seams are replaced (review p2-r4), so its ordering,
    managed and mode logic runs in every `deliver` test; a test replaces them again to
    serve another PR."""
    from fr.settle import witness

    monkeypatch.setattr(witness, "client_for", lambda _root: SettledForge())
    monkeypatch.setattr(witness, "origin_slug", lambda _root: "derio-net/fixture")
    # A unit test's origin is a local bare repository, which names no forge (R11): every
    # settle read sees a GitHub origin unless a test serves another.
    monkeypatch.setattr(
        "fr.settle.read.origin_url", lambda _root: "https://github.com/derio-net/fixture.git"
    )


@pytest.fixture
def complete_live_pr(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve a live PR body carrying every required section, so a `deliver`
    resolve (or any step emitting `pr`) passes the live-PR check (spec
    2026-09-25 §5.C.4, p3-r2) — the check runs; the PR simply complies."""
    import fr.gh
    from fr.record.pr_body import REQUIRED_SECTIONS

    body = "\n\n".join(f"{h}\n\nNone." for h in REQUIRED_SECTIONS)
    monkeypatch.setattr(fr.gh, "view_pr_body", lambda ref, *, cwd=None: body)


@pytest.fixture(autouse=True)
def _no_visibility_etags_carried_between_tests() -> Iterator[None]:
    """`fr.gh`'s visibility ETag map is process-global (quota-pacing R12): one test's
    cached answer must not turn the next test's first read into a 304."""
    from fr import gh

    gh._VISIBILITY.clear()
    yield
    gh._VISIBILITY.clear()


@pytest.fixture(autouse=True)
def _no_approval_label_from_scaffold(monkeypatch: pytest.MonkeyPatch) -> None:
    """`fr init scaffold` creates the `approved-fr` label on a GitHub origin
    (merge-train-safety R4); a test clone pointing at a real repo must never reach
    the forge. Its own tests replace `approval_label_target` again."""
    from fr.commands import init_cmd

    monkeypatch.setattr(init_cmd, "approval_label_target", lambda repo_root: None)


@pytest.fixture(autouse=True)
def _init_reads_no_forge_for_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    """`fr acceptance init` asks the forge whether Pages may publish (R21). A unit test is
    never the place to reach one: the answer is None (not asked), which scaffolds no Pages
    job. A test of the decision patches `pages_allowed` or `_pages_decision` itself."""
    monkeypatch.setattr("fr.commands.acceptance_cmd._pages_decision", lambda root, ci_type: None)


# --- Git commit dates do not outlive the test that set them -------------------
#
# Some helpers move a committer clock by writing these straight into os.environ
# (test_placement_merged.py's `tick()`), safe only where a monkeypatch of the same
# keys restores them. One module that skipped it dated every later commit in its
# worker 2026-11-05 (tests/unit/test_suite_isolation_git_dates.py). Restored to
# what the session started with, so an operator's own setting survives.

GIT_DATE_KEYS = ("GIT_COMMITTER_DATE", "GIT_AUTHOR_DATE")
SESSION_GIT_DATES = {k: os.environ.get(k) for k in GIT_DATE_KEYS}


@pytest.fixture(autouse=True)
def _no_git_date_carried_between_tests() -> Iterator[None]:
    yield
    for key, value in SESSION_GIT_DATES.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


# --- `-n auto` shares the host (gh#1225) -------------------------------------
#
# Four sessions each running `-n auto` on a 16-thread host started 64 workers:
# load ~800, suites 40-80 min, and gh#1280's wall-clock tests failing. Outside CI
# `-n auto` now takes the CPUs the host's load leaves free.

PYTEST_WORKERS_ENV = "FR_PYTEST_WORKERS"
MIN_AUTO_WORKERS = 2


def auto_workers(*, cpus: int, load1: float | None, env: Mapping[str, str]) -> int:
    """`FR_PYTEST_WORKERS` when set; every CPU in CI (a runner belongs to one job);
    else the CPUs the one-minute load leaves free, never fewer than
    `MIN_AUTO_WORKERS`. The load lags by a minute, so sessions starting together
    still each see an idle host: the override bounds those exactly."""
    raw = (env.get(PYTEST_WORKERS_ENV) or "").strip()
    if raw:
        try:
            n = int(raw)
        except ValueError:
            n = 0
        if n < 1:
            raise pytest.UsageError(
                f"{PYTEST_WORKERS_ENV}={raw!r}: expected a whole number of workers, 1 or more"
            )
        return n
    if on_ci_runner(env):
        return cpus
    free = cpus - round(load1 or 0.0)
    return max(MIN_AUTO_WORKERS, min(cpus, free))


def _host_load1() -> float | None:
    try:
        return os.getloadavg()[0]
    except OSError:
        return None


_AUTO_WORKERS = pytest.StashKey[int]()
_SUITE_CPUS = pytest.StashKey[str]()
_PRINTS_ONLY = (
    *("help", "version", "markers", "showfixtures", "show_fixtures_per_test"),
    *("cacheshow", "setupplan"),
)
"""pytest's options that print something and run no test, by the name its config has."""


@pytest.hookimpl(optionalhook=True)  # unknown when xdist is not loaded (`-p no:xdist`)
def pytest_xdist_auto_num_workers(config: pytest.Config) -> int:
    from xdist.plugin import pytest_xdist_auto_num_workers as xdist_default

    n = auto_workers(cpus=xdist_default(config), load1=_host_load1(), env=os.environ)
    config.stash[_AUTO_WORKERS] = n
    return n


@pytest.hookimpl(tryfirst=True)  # before xdist's own, which turns the count into its workers
def pytest_cmdline_main(config: pytest.Config) -> int | None:
    """Reserve the workers' CPUs from this host's budget and start only as many as were
    granted (spec 2026-12-batch-compute-admission R14): in the controller, outside CI (an omp
    shell sets `CI` on the operator's host too, and that alone is not CI), for a run with
    `-n` that does more than collect or print (`--tx` alone reserves nothing). It waits here,
    before `pytest_configure` starts the fast tier's deadline. A wait that runs out ends the
    run with 75; None lets xdist and pytest go on."""
    option = config.option
    said = getattr(option, "numprocesses", None)  # xdist gives a worker none
    if not said or on_ci_runner(os.environ):
        return None
    if option.collectonly or option.usepdb:  # xdist starts no worker with either
        return None
    if any(getattr(option, name, None) for name in _PRINTS_ONLY):
        option.numprocesses = 0  # xdist would start workers that run nothing
        return None
    from fr.capacity.host_compute import (
        WAITED_OUT,
        NotGranted,
        ask_for,
        granted_env,
        host_compute,
        take,
        wait_seconds,
        working_directory,
    )
    from fr.capacity.model import CapacityError

    asked = said
    if said in ("auto", "logical"):
        asked = config.hook.pytest_xdist_auto_num_workers(config=config)
    if option.maxprocesses:
        asked = min(asked, option.maxprocesses)
    if asked < 1:  # xdist starts none either
        return None

    def say(line: str) -> None:
        print(f"super-fr's pytest: {line}", file=sys.stderr, flush=True)

    args = ["pytest", *map(str, config.invocation_params.args)]
    env = dict(os.environ)
    try:
        cap = host_compute()
        ask = ask_for(
            args,
            env,
            working_directory(),
            command="pytest",
            tool="pytest",
            asked=asked,
            lowerable=True,
            workers=None,
            own=True,
        )
        grant, granted = take(cap, ask, wait_seconds(None, env), say)
    except KeyboardInterrupt:
        say("interrupted before it had its CPUs; nothing ran")
        return pytest.ExitCode.INTERRUPTED
    except CapacityError as exc:
        raise pytest.UsageError(f"no CPUs could be reserved for the workers: {exc}") from exc
    except NotGranted as exc:
        if not exc.waited_out:
            raise pytest.UsageError(f"no CPUs for the workers: {exc}") from exc
        say(str(exc))
        return WAITED_OUT
    config.add_cleanup(lambda: cap.end(grant))
    os.environ.update(granted_env(env, grant))  # each worker starts with it
    option.numprocesses = grant.hold.granted
    config.stash[_SUITE_CPUS] = (
        f"-n {said}: asked for {asked} workers, granted {grant.hold.granted} "
        f"({PYTEST_WORKERS_ENV} sets what -n auto asks for; behind `fr hosts run`, its --cpus "
        f"does; `fr hosts capacity` shows {grant.hold.id}; tests/conftest.py)"
    )
    say(granted)
    return None


def pytest_report_header(config: pytest.Config) -> str | None:
    reserved = config.stash.get(_SUITE_CPUS, None)
    if reserved is not None:
        return reserved
    n = config.stash.get(_AUTO_WORKERS, None)
    if n is None:
        return None
    return f"-n auto: {n} workers ({PYTEST_WORKERS_ENV} overrides; tests/conftest.py)"


@pytest.fixture(autouse=True)
def _fr_release_pin_never_hits_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scaffolded pipelines pin fr to its release tag, read with `git ls-remote`
    (R9). No test reaches the network: the default reader answers every tag with one
    fixed commit; a test of the failure path replaces it again. The real reader is kept
    on the stub as `.real`, and `test_acceptance_pin.py`'s argv/env/timeout test runs it
    with `subprocess.run` replaced (p2-r2)."""
    from fr.acceptance import pin

    def stub(tag: str) -> str:
        return f"0123456789abcdef0123456789abcdef01234567\trefs/tags/{tag}\n"

    stub.real = pin.default_ls_remote  # type: ignore[attr-defined]
    monkeypatch.setattr(pin, "default_ls_remote", stub)


# -- the fast advisory tier and its advisory line (spec 2026-11-19-local-suite-cost R6, R7)


def suite_temp_root(checkout: Path) -> Path:
    """This checkout's own pytest temp root, `$TMPDIR/fr-suite-<hash of its path>`."""
    import hashlib
    import tempfile

    digest = hashlib.sha256(str(checkout.resolve()).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"fr-suite-{digest}"


def private_dir(path: Path) -> Path | None:
    """*path*, created if missing, when it is a real directory (no link) owned by this
    user that no one else can enter; else None. Its name is predictable, and a temp dir
    may be shared with other users."""
    import stat

    try:
        path.mkdir(mode=0o700, exist_ok=True)
        st = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        return None
    return path


_ROOT_CHECKOUT = ".checkout"


def claim_root(root: Path, checkout: Path) -> Path | None:
    """*root*, private (`private_dir`), recording the checkout it serves; else None."""
    if private_dir(root) is None:
        return None
    record = root / _ROOT_CHECKOUT
    try:
        if not record.is_file():
            record.write_text(str(checkout.resolve()), encoding="utf-8")
    except OSError:
        return None
    return root


def reap_gone_roots(parent: Path) -> None:
    """Delete every `fr-suite-*` root under *parent* that this user owns and whose
    recorded checkout no longer exists (a reaped worktree): per-checkout roots would
    otherwise pile up, each holding up to three sessions' fixture repositories. A root
    with no record, or one another user owns, is left alone."""
    import shutil

    try:
        candidates = list(parent.glob("fr-suite-*"))
    except OSError:
        return
    for root in candidates:
        if private_dir(root) is None:
            continue
        try:
            checkout = Path((root / _ROOT_CHECKOUT).read_text(encoding="utf-8").strip())
        except OSError:
            continue
        if checkout.is_absolute() and not checkout.exists():
            shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(autouse=True)
def _placement_refusal_only_where_asked(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-12-09-gates-and-queue R30: the batch engine refuses a repo on the `repo`
    placement, and one whose placement is unread. The suite's driver, dispatch, adopt and queue
    fixtures predate it and model a repo whose placement they never state, so the one rule,
    `fr.triage.placement_gate.refusal`, answers "served" here unless a test is marked
    `placement_strict` (tests/unit/test_triage_queue_placement.py and the queue-trains
    scenario hold the refusal itself). Only the refusal is off: each placement is still read,
    and every other path that reads it sees what it saw before."""
    if request.node.get_closest_marker("placement_strict") is not None:
        return
    from fr.triage import placement_gate

    monkeypatch.setattr(placement_gate, "refusal", lambda repo, placement: None)


def _restore_scope_selector(config: pytest.Config) -> None:
    """Undo nargs='?' consuming a pytest selector, before collection on every worker."""
    value = config.getoption("--fr-scope")
    if value is None:
        return

    argv = config.invocation_params.args
    if any(arg.startswith("@") for arg in argv):
        # The flag itself (including a repeated flag) can be in a nested
        # argument file. Use the same expansion as pytest's argparse parser.
        argv = config._parser.optparser._read_args_from_files(argv)
    scope_at = None
    for i, arg in enumerate(argv):
        if arg == "--":
            break
        if arg == "--fr-scope" or arg.startswith("--fr-scope="):
            if scope_at is not None:
                raise pytest.UsageError("give --fr-scope only once; use --fr-scope=BASE")
            scope_at = i
    if not value or scope_at is None or argv[scope_at] != "--fr-scope":
        return  # --fr-scope=BASE is always a base, even if it names a file.

    path, node, _ = value.partition("::")
    if not (config.invocation_params.dir / path).exists():
        return  # Leave refs (including origin/main) and invalid bases to git.
    if (
        not node
        and subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "--end-of-options", f"{value}^{{commit}}"],
            cwd=config.rootpath,
            stdout=subprocess.DEVNULL,
        ).returncode
        == 0
    ):
        raise pytest.UsageError(
            f"--fr-scope: {value!r} is both a path and a revision; "
            f"use --fr-scope={value} for the base or --fr-scope -- {value} for the path"
        )

    from tests.fr_scope import DEFAULT_BASE

    # Count only positionals before the flag. Let pytest distinguish option
    # values (e.g. --ignore B) from selectors named B.
    # Never append to implicit testpaths: that would widen collection.
    selectors = config.option.file_or_dir
    position = 0
    if selectors and scope_at:
        position = len(config._parser.parse(argv[:scope_at]).file_or_dir)
    selectors.insert(position, value)
    config.args = selectors
    config.args_source = pytest.Config.ArgsSource.ARGS
    config.option.fr_scope = DEFAULT_BASE


def pytest_configure(config: pytest.Config) -> None:
    config.pluginmanager.import_plugin("tests.killed_session")
    _restore_scope_selector(config)
    config.addinivalue_line(
        "markers",
        "shipped_defaults: reads the shipped defaults tree itself, whatever "
        "FR_SHIPPED_DEFAULTS_DIR the host set (`_workflow_defaults`)",
    )
    config.addinivalue_line(
        "markers",
        "legacy_workflows: starts its runs on the frozen version-1 workflow definitions, as a "
        "legacy `@1` run does (`_workflow_defaults`)",
    )
    # pytest deletes, at exit, every old numbered dir of its temp root that no live
    # session locks. The default root is shared by every session on the host, so each
    # exit could spend minutes deleting other sessions' gigabytes (gh#1940): a session
    # of this suite uses its checkout's own root, unless told otherwise. A worker takes
    # the controller's basetemp and needs none.
    if (
        getattr(config, "workerinput", None) is None
        and not config.option.basetemp
        and "PYTEST_DEBUG_TEMPROOT" not in os.environ
    ):
        reap_gone_roots(suite_temp_root(config.rootpath).parent)
        root = claim_root(suite_temp_root(config.rootpath), config.rootpath)
        if root is not None:
            os.environ["PYTEST_DEBUG_TEMPROOT"] = str(root)
            config._fr_suite_root = root  # type: ignore[attr-defined]
    for flag in ("--fr-scope-budget", "--fr-scope-deadline"):
        if config.getoption(flag) is not None and config.getoption("--fr-scope") is None:
            raise pytest.UsageError(f"{flag} needs --fr-scope")
    deadline = config.getoption("--fr-scope-deadline")
    if deadline is not None:
        # One wall-clock deadline for the whole session: an xdist worker takes the
        # controller's (`pytest_configure_node`), so all of them stop together.
        workerinput = getattr(config, "workerinput", None)
        if workerinput is not None and "fr_scope_deadline_at" in workerinput:
            at = float(workerinput["fr_scope_deadline_at"])
        else:
            at = time.time() + deadline
        config._fr_scope_deadline_at = at  # type: ignore[attr-defined]


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    """xdist: hand each worker the controller's deadline and its temp root."""
    at = getattr(node.config, "_fr_scope_deadline_at", None)
    if at is not None:
        node.workerinput["fr_scope_deadline_at"] = at
    root = getattr(node.config, "_fr_suite_root", None)
    if root is not None:
        node.workerinput["fr_suite_root"] = str(root)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    """Past `--fr-scope-deadline`, a test that has not started is skipped (gh#1940)."""
    at = getattr(item.config, "_fr_scope_deadline_at", None)
    if at is not None and time.time() > at:
        from tests.fr_scope import DEADLINE_REASON

        pytest.skip(DEADLINE_REASON)


def pytest_sessionfinish(session: pytest.Session) -> None:
    """xdist: a worker sends the fast tier's summary lines to the controller, which
    collects nothing and so would print none of them."""
    workeroutput = getattr(session.config, "workeroutput", None)
    if workeroutput is not None:
        workeroutput["fr_scope_lines"] = list(getattr(session.config, "_fr_scope_unreached", []))


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    """xdist: the controller prints one worker's fast-tier lines (all workers agree)."""
    lines = getattr(node, "workeroutput", {}).get("fr_scope_lines")
    if lines and not getattr(node.config, "_fr_scope_unreached", None):
        node.config._fr_scope_unreached = list(lines)


def pytest_addoption(parser: pytest.Parser) -> None:
    from tests.fr_scope import DEFAULT_BASE

    parser.addoption(
        "--fr-scope",
        nargs="?",
        const=DEFAULT_BASE,
        default=None,
        metavar="BASE",
        help=(
            "fast advisory tier: only the tests the changes since the merge-base with "
            "BASE (default: the remote default ref) reach, plus the smoke set. "
            "A following path or node ID limits collection. If a path is also a ref, "
            "use --fr-scope=BASE or --fr-scope -- PATH. Never deliver evidence (tests/fr_scope.py)"
        ),
    )
    parser.addoption(
        "--fr-scope-budget",
        type=float,
        default=None,
        metavar="SECONDS",
        help=(
            "with --fr-scope: run only the nearest selected test files that fit SECONDS "
            "of CI time (.test_durations), changed test files and the smoke set always; "
            "names how many it left to CI (tests/fr_scope.py, gh#1940)"
        ),
    )
    parser.addoption(
        "--fr-scope-deadline",
        type=float,
        default=None,
        metavar="SECONDS",
        help=(
            "with --fr-scope: run the kept tests nearest first and skip every test not "
            "started SECONDS after the session began; names how many it left to CI "
            "(tests/fr_scope.py, gh#1940)"
        ),
    )
    parser.addoption(
        "--fr-ended",
        action="store_true",
        default=False,
        help=(
            "run every test not marked s1_open past S1's transition gate (fr.__version__ "
            "9.2.0 and FR_OLD_PATHS=refuse), proving a release into 9.2 turns none red "
            "(spec 2026-11-28-s1-followups R10)"
        ),
    )


@dataclass(frozen=True)
class _FrScope:
    index: Any
    changed: set[str]
    selected: set[str]
    own_artifacts: bool


def _fr_scope(config: pytest.Config) -> _FrScope | None:
    """The fast tier's selection, computed once per process (None without `--fr-scope`)."""
    value = config.getoption("--fr-scope")
    if value is None:
        return None
    cached = getattr(config, "_fr_scope", None)
    if cached is not None:
        return cached
    from tests.fr_scope import (
        ImportIndex,
        ScopeError,
        changed_paths,
        resolve_base,
        touches_own_artifacts,
        unparseable_line,
        unreached,
        unreached_line,
    )
    from tests.fr_scope import select as scope_select

    root = config.rootpath
    try:
        changed = changed_paths(root, resolve_base(root, value))
    except ScopeError as exc:
        raise pytest.UsageError(str(exc)) from exc
    index = ImportIndex.build(root)
    scope = _FrScope(index, changed, scope_select(index, changed), touches_own_artifacts(changed))
    # Printed in the terminal summary: what this tier covers with the smoke set alone.
    lines = (unreached_line(unreached(index, changed)), unparseable_line(index))
    config._fr_scope_unreached = [line for line in lines if line]  # type: ignore[attr-defined]
    config._fr_scope = scope  # type: ignore[attr-defined]
    return scope


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """Under `--fr-scope`, a test file the tier cannot keep is not collected (gh#1940)."""
    if config.getoption("--fr-scope") is None or not collection_path.name.startswith("test_"):
        return None
    if collection_path.suffix != ".py":
        return None
    scope = _fr_scope(config)
    if scope is None:
        return None
    from tests.fr_scope import may_collect

    try:
        rel = collection_path.relative_to(config.rootpath).as_posix()
    except ValueError:
        return None
    if may_collect(rel, scope.index, scope.selected, own_artifacts=scope.own_artifacts):
        return None
    return True


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    scope = _fr_scope(config)
    if scope is None:
        return
    from tests.fr_scope import keep_item

    root = config.rootpath
    kept, dropped = [], []
    for item in items:
        rel = item.path.relative_to(root).as_posix()
        marks = [m.name for m in item.iter_markers()]
        keep = keep_item(rel, marks, scope.selected, own_artifacts=scope.own_artifacts)
        (kept if keep else dropped).append(item)
    budget = config.getoption("--fr-scope-budget")
    if budget is not None:
        kept, cut = _fr_scope_budget(
            config, scope.index, scope.changed, scope.selected, kept, budget
        )
        dropped += cut
    if budget is not None or config.getoption("--fr-scope-deadline") is not None:
        kept = _nearest_first(config, scope, kept)
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


def _durations(config: pytest.Config) -> dict[str, float]:
    """`.test_durations` (pytest-split's per-test CI seconds), or nothing."""
    try:
        loaded = json.loads((config.rootpath / ".test_durations").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _nearest_first(
    config: pytest.Config, scope: _FrScope, kept: list[pytest.Item]
) -> list[pytest.Item]:
    """The kept items, smoke first, then nearest file first (`tests.fr_scope.order_key`),
    so a deadline leaves the farthest ones to CI. A file's own order is kept."""
    from tests.fr_scope import file_costs, order_key, rank

    root = config.rootpath
    ranks = rank(scope.index, scope.changed, scope.selected)
    costs = file_costs((i.nodeid for i in kept), _durations(config))

    def key(item: pytest.Item) -> tuple[bool, tuple[int, float, str]]:
        rel = item.path.relative_to(root).as_posix()
        return (item.get_closest_marker("smoke") is None, order_key(rel, ranks, costs))

    return sorted(kept, key=key)


def _fr_scope_budget(
    config: pytest.Config,
    index: object,
    changed: set[str],
    selected: set[str],
    kept: list[pytest.Item],
    budget: float,
) -> tuple[list[pytest.Item], list[pytest.Item]]:
    """Cut the fast tier's items to *budget* CI seconds (gh#1940): smoke items always
    stay; every other file is ranked (`tests.fr_scope.rank`, a file kept only for its
    `own_artifacts` tests last) and kept nearest first while it fits."""
    from tests.fr_scope import budget_line, file_costs, rank, within_budget

    root = config.rootpath
    durations = _durations(config)
    ranks: dict[str, int] = dict(rank(index, changed, selected))  # type: ignore[arg-type]
    budgeted = [i for i in kept if not i.get_closest_marker("smoke")]
    files = {i.path.relative_to(root).as_posix() for i in budgeted}
    ranks = {rel: ranks.get(rel, 4) for rel in files}
    costs = file_costs((i.nodeid for i in budgeted), durations)
    keep_files = within_budget(ranks, costs, budget)
    out: list[pytest.Item] = []
    cut: list[pytest.Item] = []
    for item in kept:
        rel = item.path.relative_to(root).as_posix()
        (out if item.get_closest_marker("smoke") or rel in keep_files else cut).append(item)
    cut_near = sorted(
        (r for r in files if r not in keep_files and ranks[r] <= 2),
        key=lambda r: (ranks[r], r),
    )
    line = budget_line(
        budget,
        kept_files=len(keep_files),
        selected_files=len(files),
        kept_cost=sum(costs.get(r, 0.0) for r in keep_files),
        selected_cost=sum(costs.values()),
        cut_near=cut_near,
    )
    config._fr_scope_unreached.append(line)  # type: ignore[attr-defined]
    return out, cut


def pytest_terminal_summary(terminalreporter: object, config: pytest.Config) -> None:
    from tests.fr_scope import ADVISORY_LINE, reasons_line, session_reasons

    for line in getattr(config, "_fr_scope_unreached", []):
        terminalreporter.write_line(line)  # type: ignore[attr-defined]
    deadline = config.getoption("--fr-scope-deadline")
    if deadline is not None:
        from tests.fr_scope import DEADLINE_REASON, deadline_line

        skipped = terminalreporter.stats.get("skipped", [])  # type: ignore[attr-defined]
        not_run = sum(1 for report in skipped if DEADLINE_REASON in str(report.longrepr))
        if not_run:
            terminalreporter.write_line(deadline_line(deadline, not_run))  # type: ignore[attr-defined]
    reasons = session_reasons(config)
    if reasons:
        # The reasons on a line of their own, then the fixed line fr matches whole.
        terminalreporter.write_line(reasons_line(reasons))  # type: ignore[attr-defined]
        terminalreporter.write_line(ADVISORY_LINE)  # type: ignore[attr-defined]
