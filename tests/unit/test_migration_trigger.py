"""The obligatory trigger at CLI entry, context-aware (spec §3.C).

A callback runs before *every* `fr` command. If any live artifact is stale it
either migrates (interactive: the operator's "pause, migrate, resume", where
the pause is invisible because the typed command still runs) or refuses loudly
and exits non-zero (daemon / CI). It must **never** auto-commit in the second
case: the bridge `reset --hard`s its checkout to `origin/main` every tick
(#286), so a commit there is discarded on the next pass — pointless *and*
actively misleading.

Two things this file guards that are easy to lose:

1. **The exemption list is exactly four things.** An over-broad exemption
   silently disables the whole mechanism, and it would disable it in the
   quietest possible way — everything keeps working, nothing migrates.
2. **The gate never lets a traceback out.** `is_stale` raises
   `MigrationChainError` on an artifact no migration moves; a gate that lets
   that escape turns a registry bug into a crash in an unrelated command.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest
import typer
from fr.artifacts import trigger
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, ArtifactKind
from fr.artifacts.runner import MigrationRegistry, SchemaMigration
from fr.cli import app
from fr.version_floor import CEILING_VERSION
from typer.testing import CliRunner

pytestmark = pytest.mark.own_artifacts

runner_cli = CliRunner()


# --- fixtures ------------------------------------------------------------


def _plan(root: Path, slug: str = "p", *, fr_version: str = ">=3.0.0,<4.0.0") -> Path:
    """A live plan whose `fr_version` ceiling excludes this fr — i.e. stale."""
    d = root / ARTIFACT_ROOT / "plans" / slug
    d.mkdir(parents=True, exist_ok=True)
    p = d / "_meta.yaml"
    p.write_text(
        f"schema_version: 2\nplan: {slug}\ntarget_repo: derio-net/super-fr\n"
        f"fr_version: '{fr_version}'\n"
    )
    return p


class _Stream:
    def __init__(self, tty: bool) -> None:
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


GATED_COMMAND = ["models", "get", "--harness", "claude-code"]
"""An ordinary, non-exempt command that prints something identifiable."""


def _tty() -> _Stream:
    return _Stream(True)


def _pipe() -> _Stream:
    return _Stream(False)


def _gap_registry() -> MigrationRegistry:
    """A registry whose plan chain has a hole: version 2 -> 4 with no 2 -> 3."""
    kind: ArtifactKind = replace(ARTIFACT_KINDS["plan"], current_version=4)
    reg = MigrationRegistry(kinds={kind.name: kind})
    reg.register(SchemaMigration(kind="plan", from_version=3, to_version=4, fn=lambda p: None))
    return reg


# --- the exemption list --------------------------------------------------


def test_the_exemption_list_is_exactly_these_things() -> None:
    """Spec §3.C: "exemptions, narrow and explicit".

    Pinned as a literal rather than derived, because the failure mode of an
    extra entry is silence: every command keeps working and nothing ever
    migrates. Another exemption has to be argued for in a diff to this line.

    The read-only five were added by review r4-f5/r4-f11 and are a *narrowing*,
    not a widening: `fr status` is registered as "Read-only plan report
    (allowlist-safe; never mutates)" and was rewriting artifacts and creating
    commits, and `fr validate artifacts` could never report a stale artifact to
    a human because the gate migrated it away first.

    `harness` was added by 2026-09-18 harness-parity-matrix phase 6 (r1-m8),
    same shape as `validate`: `fr harness parity` is a pure render (no repo,
    no registration files needed — spec §3.F says it must work on a pod with
    no super-fr checkout at all), so gating it behind *this* checkout's own
    stale plan/journal/run artifacts would be the most visibly wrong case —
    the command's whole point is to work where there is nothing to be stale.

    `triage` was added by 2026-09-21 fr-triage phase 1 (spec §3.F′, r3): it
    never reads or writes a registered artifact and writes only under its own
    state directory, so gating it protects nothing and refuses an org triage
    run from inside some unrelated repo over artifacts it never touches.

    `usage` was added by 2026-09-25 lean-cost-aware-process phase 1 (spec
    §5.A.5): it reads a run cursor and harness transcripts and writes only
    under `$HOME/.cache/fr/usage/` — never a registered artifact — and must
    report on an old run whose cursor is stale, which is the audit's job.

    `services` was added by 2026-09-28 fr-profiles-services phase 1 (spec §3.F):
    it reads fr-profiles.yaml and the CI files, writes nothing, and must report
    an unmigrated version-1 file as `source: legacy` rather than be refused.

    `init` stays exempt (2026-09-28 fr-profiles-services phase 5, spec §3.E.1):
    `fr init scaffold` writes only the fr-profiles artifact, always at its
    current version, and migrates a version-1 file in process before merging
    into it — so the gate has nothing to protect it from and never runs first.
    `fr init agents` (2026-10-07 cloud-triage R19) likewise writes the `agents`
    artifact only at its current version.

    `cloud` was added by 2026-10-07 cloud-triage phase 7 (R23): `fr cloud doctor`
    reads and `fr cloud setup-script` prints; neither writes, and doctor must
    diagnose an environment that is not yet fit for fr.

    `debt` was added by 2026-10-11 debt-engine phase 2 (R25): `fr debt` writes
    nothing, `issue` writes only to the forge with `--yes`, and `archive-pr`
    mutates artifacts only through a nested `fr archive`, which the gate checks
    on its own. The gate matches the top-level subcommand, so all three are covered.

    `gate` was added by 2026-10-14 exit-gates phase 4 (§D): `fr gate pass` writes only
    to the forge (a merged PR's labels and a comment, with `--yes`); the gate ledger is
    the PR's labels, so it touches no registered artifact.

    `release` was added by 2026-10-14 exit-gates phase 7 (R21): `fr release status` reads
    tags and the forge and writes nothing; `release_forge.py` runs it on the default branch.

    `docs` was added by 2026-11-11 docs-currency phase 1 (R8): `fr docs` reads
    `.fr/docs.yaml`, page files and read-only git and writes nothing.

    `lenses` was added by 2026-11-12 review-lenses phase 1 (R3): `fr lenses` reads
    `.fr/lenses.yaml` and the shipped lens manifests and writes nothing.

    `hosts` was added by 2026-12-batch-station-bindings (R9): `fr hosts check` reads the
    stations, the profile declarations and the host file, and writes only the probe cache.
    2026-12-batch-host-capacity added `capacity` and `release`, which write only the host's
    capacity ledger.

    `run ready` was added by 2026-12 batch-ready-tickets (R10), as one verb: it lists what
    other verbs of `run` write, moves remote-tracking refs and writes nothing else.
    """
    assert trigger.EXEMPT_OPTIONS == frozenset({"--help", "--version"})
    assert trigger.EXEMPT_COMMANDS == frozenset(
        {
            "migrate",
            "status",
            "skills",
            "isolation",
            "init",
            "validate",
            "harness",
            "triage",
            "usage",
            "services",
            "cloud",
            "debt",
            "gate",
            "release",
            "settings",
            "docs",
            "lenses",
            "hosts",
        }
    )
    assert trigger.READ_ONLY_VERBS == frozenset({"run ready"})
    assert trigger.SKIP_ENV_VAR == "FR_SKIP_MIGRATION"
    assert trigger.EXEMPTIONS == (
        "--help",
        "--version",
        "migrate",
        "status",
        "skills",
        "isolation",
        "init",
        "validate",
        "harness",
        "triage",
        "usage",
        "services",
        "cloud",
        "debt",
        "gate",
        "release",
        "settings",
        "docs",
        "lenses",
        "hosts",
        "run ready",
        "FR_SKIP_MIGRATION=1",
    )


def test_the_rule_prose_names_every_read_only_command() -> None:
    """The rule's "Exempt commands" paragraph must name every member of the tuple.

    It said "the read-only five" for a list that had grown to six (`harness`) and
    then seven (`triage`) before anyone noticed — a count in prose rots silently,
    because nothing reads it back against the code. This makes the prose a
    reader of the tuple rather than a second, drifting copy of it.
    """
    rule = Path(__file__).resolve().parents[2] / ".claude" / "rules" / "artifact-versioning.md"
    text = rule.read_text()
    start = text.index("**Exempt commands**")
    paragraph = text[start : text.index("\n\n", start)]
    names = (*trigger.READ_ONLY_COMMANDS, *trigger.READ_ONLY_VERBS)
    missing = [name for name in names if f"`{name}`" not in paragraph]
    assert not missing, (
        f"{rule.name}'s Exempt commands paragraph does not name {missing}; "
        "it must name every member of fr.artifacts.trigger.READ_ONLY_COMMANDS and "
        "READ_ONLY_VERBS"
    )


def test_a_read_only_command_never_migrates_or_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """r4-f5 / r4-f11. Each of these either promises not to mutate a registered
    artifact through the gate, or is the diagnostic whose whole job is to REPORT
    the state the gate would silently repair: the gate never migrates or commits
    on their behalf. (Not "never writes": `init scaffold` writes and commits its
    own profile — super-fr#806.)"""
    _plan(tmp_path)  # stale
    ran: list[int] = []
    monkeypatch.setattr(trigger, "is_stale", lambda *a, **k: ran.append(1) or True)
    for command in ("status", "skills", "isolation", "init", "validate"):
        trigger.ensure_artifacts_current(
            argv=[command],
            invoked_subcommand=command,
            env={},
            repo_root=tmp_path,
            context="interactive",
        )
    assert ran == [], "an exempt command must not even look at the tree"


def test_help_and_version_are_exempt_wherever_they_appear() -> None:
    for argv in (["--version"], ["--help"], ["plan", "--help"], ["plan", "create", "--help"]):
        assert trigger.is_exempt(argv=argv, invoked_subcommand=argv[0], env={}), argv


def test_migrate_cannot_require_itself() -> None:
    assert trigger.is_exempt(argv=["migrate", "artifacts"], invoked_subcommand="migrate", env={})


def test_a_migrate_shaped_argument_to_another_command_is_not_exempt() -> None:
    """The exemption is the *command*, not the word appearing anywhere."""
    assert not trigger.is_exempt(argv=["pickup", "migrate"], invoked_subcommand="pickup", env={})


def test_fr_skip_migration_exempts_and_zero_does_not() -> None:
    assert trigger.is_exempt(
        argv=["apply"], invoked_subcommand="apply", env={"FR_SKIP_MIGRATION": "1"}
    )
    assert not trigger.is_exempt(
        argv=["apply"], invoked_subcommand="apply", env={"FR_SKIP_MIGRATION": "0"}
    )
    assert not trigger.is_exempt(
        argv=["apply"], invoked_subcommand="apply", env={"FR_SKIP_MIGRATION": ""}
    )


@pytest.mark.parametrize("value", [None, "", "0", "false", " FALSE ", "no", "off", "Off"])
def test_a_falsy_fr_skip_migration_does_not_skip(value: str | None) -> None:
    env = {} if value is None else {"FR_SKIP_MIGRATION": value}
    assert not trigger.is_exempt(argv=["apply"], invoked_subcommand="apply", env=env)


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", "anything"])
def test_a_truthy_fr_skip_migration_skips(value: str) -> None:
    assert trigger.is_exempt(
        argv=["apply"], invoked_subcommand="apply", env={"FR_SKIP_MIGRATION": value}
    )


def test_the_skip_check_keeps_no_falsy_list_of_its_own() -> None:
    assert not hasattr(trigger, "_SKIP_FALSY")


def test_an_ordinary_command_is_not_exempt() -> None:
    assert not trigger.is_exempt(argv=["apply"], invoked_subcommand="apply", env={})
    assert not trigger.is_exempt(argv=["plan", "edit"], invoked_subcommand="plan", env={})


# --- context detection ---------------------------------------------------


def test_ci_is_never_interactive() -> None:
    assert not trigger.is_interactive(env={"CI": "true"}, stdin=_tty(), stdout=_tty())
    assert not trigger.is_interactive(env={"CI": "1"}, stdin=_tty(), stdout=_tty())


def test_an_empty_ci_reads_as_unset() -> None:
    assert trigger.is_interactive(env={"CI": ""}, stdin=_tty(), stdout=_tty())


def test_no_tty_is_never_interactive() -> None:
    """The daemon and every CI runner land here even with `CI` unset."""
    assert not trigger.is_interactive(env={}, stdin=_pipe(), stdout=_tty())
    assert not trigger.is_interactive(env={}, stdin=_tty(), stdout=_pipe())


def test_a_tty_without_ci_is_interactive() -> None:
    assert trigger.is_interactive(env={}, stdin=_tty(), stdout=_tty())


def test_a_stream_that_cannot_answer_is_not_interactive() -> None:
    """Prefer refusing: an unanswerable question is not a yes."""

    class _Broken:
        def isatty(self) -> bool:
            raise ValueError("detached")

    assert not trigger.is_interactive(env={}, stdin=_Broken(), stdout=_tty())


# --- the gate ------------------------------------------------------------


def test_an_exempt_invocation_never_even_looks_at_the_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cheapness is part of the contract: this runs before every command."""
    _plan(tmp_path)
    looked = []
    monkeypatch.setattr(trigger, "is_stale", lambda *a, **k: looked.append(1) or True)
    trigger.ensure_artifacts_current(
        argv=["migrate", "artifacts"],
        invoked_subcommand="migrate",
        env={},
        repo_root=tmp_path,
    )
    assert looked == []


def test_a_current_tree_neither_migrates_nor_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`is_stale` short-circuits; nothing else may walk the tree behind it."""
    _plan(tmp_path, fr_version=f">=4.0.0,<{CEILING_VERSION}")
    ran, committed = [], []
    monkeypatch.setattr(trigger, "run_migrations", lambda *a, **k: ran.append(1))
    monkeypatch.setattr(trigger, "commit_migration", lambda *a, **k: committed.append(1))
    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
    )
    assert ran == [] and committed == []


def test_interactive_migrates_commits_and_returns(tmp_path: Path) -> None:
    """Migrate, commit, continue — returning is how the typed command resumes."""
    p = _plan(tmp_path)
    committed: list[object] = []
    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: committed.append(report),
    )
    assert f"<{CEILING_VERSION}" in p.read_text()
    assert len(committed) == 1


def test_the_refuse_context_refuses_without_migrating_or_committing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The single highest-value behaviour in the spec: a loud refusal."""
    p = _plan(tmp_path)
    before = p.read_text()
    committed: list[object] = []
    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="refuse",
            commit=lambda root, report: committed.append(report),
        )
    assert e.value.exit_code != 0
    assert p.read_text() == before, "a non-interactive context must never migrate"
    assert committed == [], "a non-interactive context must never commit"
    out = capsys.readouterr()
    assert "fr migrate artifacts" in out.err, "the refusal must name the command to run"
    assert trigger.SKIP_ENV_VAR in out.err


def test_a_chain_gap_refuses_instead_of_escaping_as_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`is_stale` raises on a gap; a gate that lets it out crashes `fr status`."""
    _plan(tmp_path)
    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            registry=_gap_registry(),
        )
    assert e.value.exit_code == 2
    assert "chain" in capsys.readouterr().err.lower()


def test_a_half_migrated_tree_is_exit_two_not_a_silent_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A malformed constraint is reported, never rewritten — and never ignored.

    Two plans: one the repair can widen, one whose constraint it refuses to
    guess at. The good one migrates (so `is_stale` said yes and the runner
    ran), the bad one lands in `report.failed`, and the gate refuses to let the
    command run over the resulting half-migrated tree.
    """
    good = _plan(tmp_path, "good")
    bad = _plan(tmp_path, "bad", fr_version="not a specifier")
    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: None,
        )
    assert e.value.exit_code == 2
    assert f"<{CEILING_VERSION}" in good.read_text(), "one bad artifact must not stop the others"
    assert "not a specifier" in bad.read_text(), "a constraint fr cannot parse is never rewritten"
    assert "FAILED" in capsys.readouterr().err


# --- wired into the real app ---------------------------------------------
#
# The callback reads the *process* argv for the `--help` / `--version` tokens,
# because click's group context does not expose the subcommand's own arguments
# (`ctx.args` is empty by the time the group callback runs, verified on click
# 8.3). These tests therefore set `sys.argv` to what the operator would have
# typed rather than leaving pytest's argv in place.


def _invoke(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: list[str], *, interactive: bool = True
):
    # `conftest._skip_artifact_migration_gate` sets FR_SKIP_MIGRATION for the
    # whole suite; these are the invocations that must actually see the gate,
    # so it goes away here. `CliRunner(env=...)` *updates* os.environ rather
    # than replacing it, which is why this is a delenv and not an omission.
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(sys, "argv", ["fr", *argv])
    monkeypatch.setattr(trigger, "is_interactive", lambda **k: interactive)
    monkeypatch.setattr(trigger, "commit_migration", lambda root, report: None)
    return runner_cli.invoke(app, argv, env={"FR_REPO_ROOT": str(tmp_path)})


@pytest.fixture
def omp_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clean primary checkout, with a stale plan unrelated to its acceptance rows."""
    from tests.unit.acceptance_helpers import fragment_of, make_repo, row

    root = make_repo(tmp_path, row(status="failing"), git=False)
    fragment = fragment_of(root, "r1")
    fragment.write_text(fragment.read_text().replace("schema_version: 1", "schema_version: 2"))
    _plan(root)
    _g(root, "init", "-q", "-b", "main")
    _g(root, "add", "-A")
    _g(root, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "seed")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.delenv("FR_SKIP_MIGRATION")
    monkeypatch.setenv("FR_HARNESS", "omp")
    monkeypatch.setenv("CI", "true")
    return root


@pytest.mark.parametrize(
    ("args", "code", "message"),
    [
        (["check", "--no-fetch"], 2, "failing acceptance rows"),
        (["status", "--brief"], 0, "r1 [failing]"),
        (["report", "--format", "md"], 0, "wrote "),
        (["report", "--format", "bad"], 2, "--format must be"),
    ],
)
@pytest.mark.parametrize("provider", [False, True])
def test_acceptance_reads_run_without_migrating(
    omp_base: Path, tmp_path: Path, args: list[str], code: int, message: str, provider: bool
) -> None:
    head = _g(omp_base, "rev-parse", "HEAD")
    out = tmp_path / "report.md"
    argv = ["acceptance", *args]
    if args[0] == "report":
        argv.extend(["--out", str(out)])
    env = {"GITHUB_ACTIONS": "true"} if provider else {"FR_NON_INTERACTIVE": "1"}
    if provider:
        argv[1] = argv[1].upper()
    result = runner_cli.invoke(app, argv, env=env, token_normalize_func=str.lower)
    assert result.exit_code == code, result.output
    assert message in result.output
    if args[0] == "report" and code == 0:
        assert "Operator can do X" in out.read_text()
    assert _g(omp_base, "status", "--porcelain") == ""
    assert _g(omp_base, "rev-parse", "HEAD") == head


def test_omp_check_keeps_the_ci_missing_default_ref_refusal(omp_base: Path) -> None:
    _g(omp_base, "remote", "add", "origin", str(omp_base.parent / "missing.git"))
    result = runner_cli.invoke(app, ["acceptance", "check", "--no-fetch"])
    assert "ERROR: the repo has a remote but no default ref" in result.output
    assert "refused" in result.output
    assert result.exit_code != 0
    assert _g(omp_base, "status", "--porcelain") == ""


@pytest.mark.parametrize("verb", ["check", "status", "report"])
@pytest.mark.parametrize("legacy", ["old-root", "matrix", "invalid-v1", "future"])
def test_acceptance_reads_refuse_obsolete_inputs(
    tmp_path: Path, verb: str, legacy: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.acceptance_helpers import (
        RETIRED_MATRIX_REL,
        make_matrix_repo,
        row,
        write_fragments,
    )

    if legacy == "old-root":
        path = _old_root_plan(tmp_path)
    elif legacy == "matrix":
        tmp_path = make_matrix_repo(tmp_path, row())
        path = tmp_path / RETIRED_MATRIX_REL
    else:
        (path,) = write_fragments(tmp_path, row(status="local"))
        if legacy == "future":
            path.write_text(path.read_text().replace("schema_version: 1", "schema_version: 99"))
    before = path.read_bytes()
    monkeypatch.delenv("FR_SKIP_MIGRATION")
    result = runner_cli.invoke(
        app, ["--", "acceptance", "--", verb], env={"FR_REPO_ROOT": str(tmp_path), "CI": "1"}
    )
    assert result.exit_code == 2, result.output
    if legacy == "future":
        assert str(path) in result.output
        assert "schema_version: 99" in result.output
        assert "supports up to 2" in result.output and "upgrade fr" in result.output
        assert "fr migrate artifacts" not in result.output
    else:
        assert "fr migrate artifacts --yes" in result.output
    if legacy == "invalid-v1":
        assert "carries `local`" in result.output
    assert path.read_bytes() == before


def test_readable_v1_fragment_still_reports_failing_rows(omp_base: Path) -> None:
    from tests.unit.acceptance_helpers import fragment_of

    path = fragment_of(omp_base, "r1")
    path.write_text(path.read_text().replace("schema_version: 2", "schema_version: 1"))
    before = path.read_bytes()
    result = runner_cli.invoke(app, ["acceptance", "check", "--no-fetch"])
    assert result.exit_code == 2 and "failing acceptance rows" in result.output
    assert path.read_bytes() == before


@pytest.mark.parametrize("verb", ["add", "set-status", "amend"])
def test_omp_acceptance_writes_still_meet_the_gate(
    omp_base: Path, verb: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An embedding process's argv and a note are not the verb Click is running.
    monkeypatch.setattr(sys, "argv", ["fr", "acceptance", "check"])
    argv = ["acceptance", verb, "--id", "r1"]
    if verb == "set-status":
        argv.extend(["--status", "manual", "--notes", "status"])
    result = runner_cli.invoke(app, argv)
    assert result.exit_code == 2, result.output
    assert trigger.STALE_REFUSAL in result.output
    assert _g(omp_base, "status", "--porcelain") == ""


def test_hosted_ci_still_migrates_before_an_acceptance_write(omp_base: Path) -> None:
    head = _g(omp_base, "rev-parse", "HEAD")
    result = runner_cli.invoke(
        app,
        ["acceptance", "SET-STATUS", "--id", "missing", "--status", "manual", "--notes", "check"],
        env={"GITHUB_ACTIONS": "true", "FR_NON_INTERACTIVE": "1"},
        token_normalize_func=str.lower,
    )
    assert "migrated in place" in result.output
    assert f"<{CEILING_VERSION}" in (omp_base / ARTIFACT_ROOT / "plans/p/_meta.yaml").read_text()
    assert _g(omp_base, "rev-parse", "HEAD") == head


def test_the_callback_runs_before_the_invoked_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Interactive: the migration happens and the typed command still prints.

    `fr models get` and not `fr skills`: `skills` is read-only and therefore
    exempt from the gate now (review r4-f5/r4-f11), so it would prove nothing.
    """
    p = _plan(tmp_path)
    result = _invoke(monkeypatch, tmp_path, GATED_COMMAND)
    assert result.exit_code == 0, result.output
    assert f"<{CEILING_VERSION}" in p.read_text()
    assert "claude-code" in result.output, "the typed command must still run"


def test_the_callback_refuses_the_command_in_ci(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = _plan(tmp_path)
    before = p.read_text()
    result = _invoke(monkeypatch, tmp_path, GATED_COMMAND, interactive=False)
    assert result.exit_code != 0
    assert p.read_text() == before
    assert "claude-code" not in result.output, "the command must not run on stale artifacts"


def test_the_callback_does_not_fire_for_migrate_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr migrate artifacts --dry-run` must stay a preview, not a migration."""
    p = _plan(tmp_path)
    before = p.read_text()
    result = _invoke(monkeypatch, tmp_path, ["migrate", "artifacts"])
    assert result.exit_code == 0, result.output
    assert p.read_text() == before, "the entry callback migrated behind a dry-run"


def test_subcommand_help_is_exempt_at_the_app_level(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr plan --help` reaches the callback (top-level `--help` does not)."""
    p = _plan(tmp_path)
    before = p.read_text()
    result = _invoke(monkeypatch, tmp_path, ["plan", "--help"])
    assert result.exit_code == 0, result.output
    assert p.read_text() == before, "asking for help migrated the tree"


# --- the offer of adoption (spec §3.E) -----------------------------------


def _in_flight_plan(root: Path, slug: str = "2019-03-04-thermosiphon-rebuild") -> Path:
    """A parseable, current, HALF-DONE plan — the adoption case."""
    d = root / ARTIFACT_ROOT / "plans" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "_meta.yaml").write_text(
        f"schema_version: 2\nplan: {slug}\ntarget_repo: derio-net/super-fr\ncreated: 2019-03-04\n"
    )
    (d / "_prose.md").write_text("# Prose\n")
    for n, tick in ((1, "x"), (2, '" "')):
        (d / f"{n:02d}.yaml").write_text(
            f"schema_version: 2\nphase:\n  number: {n}\n  title: P{n}\n  tag: agentic\n"
            f"  depends_on: []\n  tracking_issue: null\n"
            f"tasks:\n  - number: 1\n    title: T\n    steps:\n"
            f"      - id: P{n}.T1.S1\n        text: s\n"
            f"state:\n  steps:\n    P{n}.T1.S1:\n      state: {tick}\n"
            f"      ticked_at: null\n      note: null\n"
            f"  completion:\n    at: null\n    note: null\n    observed_prs: []\n"
        )
    return d


def test_the_gate_reports_in_flight_plans_with_no_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Spec §3.E: the migration reports in-flight work that has no cursor, and
    names the command that gives it one."""
    _plan(tmp_path)  # something stale, so the gate does its work
    _in_flight_plan(tmp_path)

    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: None,
    )

    err = capsys.readouterr().err
    assert f"fr run adopt {ARTIFACT_ROOT}/plans/2019-03-04-thermosiphon-rebuild" in err
    assert "not forced" in err


def test_the_gate_creates_no_run_of_its_own(tmp_path: Path) -> None:
    """The constraint that outranks the spec's wording: this callback fires
    before an UNRELATED command. An operator who typed `fr status` must not
    come back to new git-tracked files. Adoption is `fr run adopt` /
    `fr migrate artifacts --adopt`, both of which the operator typed on
    purpose."""
    _plan(tmp_path)
    _in_flight_plan(tmp_path)

    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: None,
    )

    assert not (tmp_path / ARTIFACT_ROOT / "runs").exists()


def test_a_complete_plan_is_not_offered_by_the_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The other direction — a cursor over finished work is noise."""
    _plan(tmp_path)
    plan_dir = _in_flight_plan(tmp_path)
    (plan_dir / "02.yaml").write_text((plan_dir / "02.yaml").read_text().replace('" "', "x"))

    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: None,
    )

    assert "fr run adopt" not in capsys.readouterr().err


def test_the_refuse_context_does_not_reach_the_offer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A refusal is a refusal: nothing migrated, so there is no "your fr
    changed under this work" moment to report an offer in."""
    _plan(tmp_path)
    _in_flight_plan(tmp_path)

    with pytest.raises(typer.Exit):
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="refuse",
        )

    assert "fr run adopt" not in capsys.readouterr().err


# --- review r4-f4 / r4-f5 / r4-f2: what the gate must refuse -------------


def test_an_artifact_the_gate_cannot_inspect_is_refused_not_waved_through(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """r4-f4. This module's docstring promises "refusing rather than running
    over a tree of unknown state", but that only ever fired for exceptions that
    ESCAPED — and a stamp error or a raising repair predicate never escapes,
    it becomes a `FailedAction`. `is_stale` discarded those, so the single
    unreadable artifact below produced `stale=False` and the command ran.

    One plan, and it is the broken one: with a second, healthy-but-stale plan
    the old code passed by accident.
    """
    bad = _plan(tmp_path, "bad", fr_version="not a specifier")
    before = bad.read_text()
    committed: list[object] = []

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: committed.append(report),
        )

    assert e.value.exit_code == 2
    assert bad.read_text() == before
    assert committed == []
    err = capsys.readouterr().err
    assert "FAILED" in err and "bad" in err


def test_an_unreadable_stamp_is_refused_not_waved_through(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same hole reached through the stamp rather than a predicate."""
    d = tmp_path / ARTIFACT_ROOT / "plans" / "bad"
    d.mkdir(parents=True)
    (d / "_meta.yaml").write_text("schema_version: two\nplan: bad\n")

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: None,
        )

    assert e.value.exit_code == 2
    assert "FAILED" in capsys.readouterr().err


def test_the_gate_refuses_on_the_repositorys_default_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """r4-f5. Running `fr` in the base clone on `main` migrated the tree and
    made a local commit on a protected branch, automatically, before a command
    typed for some other reason. Refusing is the operator's standing preference
    when the situation is ambiguous, and this repo's own doctrine is that the
    base clone is not where work happens."""
    p = _plan(tmp_path)
    before = p.read_text()
    committed: list[object] = []
    # SEAM MOVED, behaviour identical (review r5-c2): the gate now reads ONE
    # `git_context` snapshot instead of calling `on_default_branch` and
    # `uncommitted_paths` separately, each swallowing its own git failures.
    monkeypatch.setattr(
        trigger,
        "git_context",
        lambda root: trigger.GitContext(
            toplevel=tmp_path.resolve(),
            branch="main",
            default_branch="main",
            dirty=frozenset(),
            has_head=True,
        ),
    )

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: committed.append(report),
        )

    assert e.value.exit_code == 2
    assert p.read_text() == before, "the default branch must never be migrated automatically"
    assert committed == []
    err = capsys.readouterr().err
    assert "main" in err, "the refusal must name the branch"
    assert "fr migrate artifacts" in err, "and the command to run instead"
    assert trigger.SKIP_ENV_VAR in err


def test_a_feature_branch_is_migrated_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal is scoped to the default branch and nothing else."""
    p = _plan(tmp_path)
    monkeypatch.setattr(
        trigger,
        "git_context",
        lambda root: trigger.GitContext(
            toplevel=tmp_path.resolve(),
            branch="feat/x",
            default_branch="main",
            dirty=frozenset(),
            has_head=True,
        ),
    )

    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: None,
    )

    assert f"<{CEILING_VERSION}" in p.read_text()


def test_the_gate_holds_back_an_artifact_with_uncommitted_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """r4-f2, at the gate: the veto is consulted, and a held-back artifact is a
    refusal rather than a silent skip."""
    p = _plan(tmp_path)
    before = p.read_text()
    monkeypatch.setattr(
        trigger, "uncommitted_veto", lambda root: lambda path: "has uncommitted changes"
    )

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: None,
        )

    assert e.value.exit_code == 2
    assert p.read_text() == before
    assert "uncommitted" in capsys.readouterr().err


# =========================================================================
# review r5-c5 / r5-e7 / r5-e8 / r5-e9
# =========================================================================


def test_a_help_shaped_option_value_does_not_exempt_a_writing_command() -> None:
    """`fr journal add --text --help` is somebody's entry text, not a request
    for help — and it silently disabled the gate for a command that writes."""
    assert not trigger.is_exempt(
        argv=["journal", "add", "--text", "--help"], invoked_subcommand="journal", env={}
    )
    assert not trigger.is_exempt(
        argv=["journal", "add", "--title", "--version"], invoked_subcommand="journal", env={}
    )


def test_a_genuine_help_request_is_still_exempt_at_every_depth() -> None:
    for argv in (
        ["--help"],
        ["--version"],
        ["plan", "--help"],
        ["plan", "create", "--help"],
        ["apply", "--format", "json", "--help"],
        ["apply", "--format=json", "--help"],
    ):
        assert trigger.is_exempt(argv=argv, invoked_subcommand=argv[0], env={}), argv


def test_help_after_a_bare_double_dash_is_a_positional_not_a_request() -> None:
    assert not trigger.is_exempt(
        argv=["journal", "add", "--", "--help"], invoked_subcommand="journal", env={}
    )


# --- r5-e8: CI markers, and CI=false meaning "not CI" --------------------


def test_the_ci_marker_list_is_exactly_these() -> None:
    """Pinned literally: an over-broad list makes an operator's terminal
    non-interactive and a too-narrow one lets a runner commit."""
    assert trigger.CI_ENV_VARS == (
        "CI",
        "GITHUB_ACTIONS",
        "GITLAB_CI",
        "BUILDKITE",
        "JENKINS_URL",
        "TF_BUILD",
        "TEAMCITY_VERSION",
        "CIRCLECI",
    )


class _Tty:
    def isatty(self) -> bool:
        return True


@pytest.mark.parametrize("marker", trigger.CI_ENV_VARS)
def test_every_ci_marker_makes_the_context_non_interactive(marker: str) -> None:
    assert not trigger.is_interactive(env={marker: "true"}, stdin=_Tty(), stdout=_Tty())


@pytest.mark.parametrize("falsy", ["false", "0", "no", "off", ""])
def test_a_falsy_ci_marker_is_someone_saying_not_ci(falsy: str) -> None:
    """`CI=false` meant "CI is set" — so an operator whose shell exports it
    (many do, defensively) could never get an automatic migration."""
    assert trigger.is_interactive(env={"CI": falsy}, stdin=_Tty(), stdout=_Tty())


def test_fr_non_interactive_is_an_explicit_opt_out() -> None:
    assert not trigger.is_interactive(
        env={trigger.NON_INTERACTIVE_ENV_VAR: "1"}, stdin=_Tty(), stdout=_Tty()
    )
    assert trigger.is_interactive(
        env={trigger.NON_INTERACTIVE_ENV_VAR: "0"}, stdin=_Tty(), stdout=_Tty()
    )


# --- r5-e7: one migration at a time --------------------------------------


def test_the_gate_refuses_while_another_fr_holds_the_migration_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Deterministic by construction: the test itself holds the lock, so there
    is no sleep and no second process to race."""
    from fr.artifacts.atomic import migration_lock

    p = _plan(tmp_path)
    before = p.read_text()
    lock = tmp_path / "fr-migrate.lock"
    monkeypatch.setattr(trigger, "lock_path", lambda root: lock)

    with migration_lock(lock) as held:
        assert held
        with pytest.raises(typer.Exit) as e:
            trigger.ensure_artifacts_current(
                argv=["apply"],
                invoked_subcommand="apply",
                env={},
                repo_root=tmp_path,
                context="interactive",
                commit=lambda root, report: None,
            )

    assert e.value.exit_code == 2
    assert p.read_text() == before, "the loser of the race must write nothing"
    assert "another fr process is migrating" in capsys.readouterr().err


def test_the_loser_proceeds_when_the_winner_already_migrated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The common shape of the race: by the time we look, there is nothing
    left to do. Refusing there would turn a resolved race into an error."""
    from fr.artifacts.atomic import migration_lock

    _plan(tmp_path, fr_version=f">=3.0.0,<{CEILING_VERSION}")  # already current
    lock = tmp_path / "fr-migrate.lock"
    monkeypatch.setattr(trigger, "lock_path", lambda root: lock)
    # Force the "stale" verdict once so the gate reaches the lock at all.
    monkeypatch.setattr(trigger, "is_stale", lambda root, registry=None: True)
    monkeypatch.setattr(trigger, "_still_stale", lambda root, registry: False)

    with migration_lock(lock) as held:
        assert held
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: None,
        )

    assert "another fr process migrated this tree" in capsys.readouterr().err


def test_a_lock_free_repo_still_migrates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No git dir to put a lock in is not a reason to stop migrating."""
    p = _plan(tmp_path)
    monkeypatch.setattr(trigger, "lock_path", lambda root: None)

    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: None,
    )

    assert f"<{CEILING_VERSION}" in p.read_text()


# --- r5-c5: partial success is its own outcome ---------------------------


def test_a_partial_migration_says_how_many_landed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One plan migrated, one refused on a `~=` ceiling fr will not guess at.
    "N could not be migrated" alone reads as though nothing happened."""
    good = _plan(tmp_path, slug="good")
    _plan(tmp_path, slug="bad", fr_version="~=3.19")

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="interactive",
            commit=lambda root, report: None,
        )

    assert e.value.exit_code == 2
    assert f"<{CEILING_VERSION}" in good.read_text()
    err = capsys.readouterr().err
    assert "1 artifact(s) migrated" in err
    assert "1 left unmodified" in err


# --- #812: an unreadable artifact is not a stale one ----------------------


def _scratch(tmp_path: Path, name: str, text: str) -> Path:
    d = tmp_path / ARTIFACT_ROOT / "runs" / "r1.records"
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text)
    return p


@pytest.mark.parametrize(
    ("name", "text", "why"),
    [
        # take 10 run A: `fr plan create`'s phase list parked under .records/
        ("phases.yaml", "- title: one\n- title: two\n", "top level must be a mapping, got list"),
        # take 10 run B: a record with an unquoted colon
        ("code__phase-1.yaml", "step: code\nnote: a: b\n", "line 2"),
    ],
)
def test_a_non_interactive_refusal_names_an_unreadable_file_not_a_migration(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, text: str, why: str
) -> None:
    """#812: the refusal said "written for a different fr and must be migrated"
    about a file that is not stale but unreadable, and `fr migrate` could never
    fix it. The operator needs the file, the parse error, and where scratch
    inputs belong."""
    bad = _scratch(tmp_path, name, text)

    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["plan", "create"],
            invoked_subcommand="plan",
            env={},
            repo_root=tmp_path,
            context="refuse",
            commit=lambda root, report: None,
        )

    assert e.value.exit_code == 2
    assert bad.read_text() == text
    err = " ".join(capsys.readouterr().err.split())
    assert "must be migrated" not in err
    assert f"{ARTIFACT_ROOT}/runs/r1.records/" + name in err
    assert why in err
    assert "outside the repository" in err


# =========================================================================
# spec 2026-11-01-auto-migrate-own-commit — which contexts migrate (§A)
# =========================================================================


@pytest.mark.parametrize("marker", [{"FR_HARNESS": "omp"}, {"OMP_BASH_SESSION": "0"}])
def test_omp_ci_flag_is_neither_a_runner_nor_an_operator(marker: dict[str, str]) -> None:
    env = {"CI": "true", **marker}
    assert trigger.in_ci(env)
    assert trigger.classify(env, _tty(), _tty()) is None
    env["FR_NON_INTERACTIVE"] = "1"
    assert trigger.classify(env, _pipe(), _pipe()) == "opt-out"
    env["GITLAB_CI"] = "true"
    assert trigger.classify(env, _tty(), _tty()) == "ci"


def test_a_ci_marker_wins_over_a_tty() -> None:
    assert trigger.classify({"CI": "true"}, _tty(), _tty()) == "ci"


def test_github_actions_alone_is_ci() -> None:
    assert trigger.classify({"GITHUB_ACTIONS": "true"}, _pipe(), _pipe()) == "ci"


def test_ci_false_is_not_ci() -> None:
    assert trigger.classify({"CI": "false"}, _tty(), _tty()) == "interactive"
    assert trigger.classify({"CI": "false"}, _pipe(), _pipe()) is None


def test_fr_non_interactive_wins_over_a_tty() -> None:
    env = {trigger.NON_INTERACTIVE_ENV_VAR: "1"}
    assert trigger.classify(env, _tty(), _tty()) == "opt-out"


def test_a_ci_marker_wins_over_fr_non_interactive() -> None:
    env = {"CI": "1", trigger.NON_INTERACTIVE_ENV_VAR: "1"}
    assert trigger.classify(env, _pipe(), _pipe()) == "ci"


def test_a_tty_on_both_streams_is_interactive() -> None:
    assert trigger.classify({}, _tty(), _tty()) == "interactive"


def test_pipes_leave_the_workspace_or_refuse_decision_to_git() -> None:
    assert trigger.classify({}, _pipe(), _pipe()) is None
    assert trigger.classify({}, _tty(), _pipe()) is None


# --- the workspace context, on real git (§B, R1 R3 R4 R6 R7 R8) ----------


def _g(cwd: Path, *args: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _workspace_marker(wt: Path, branch: str = "feat/x", **over: object) -> None:
    import json

    data: dict[str, object] = {"toplevel": str(wt.resolve()), "branch": branch, "mode": "worktree"}
    data.update(over)
    (wt / ".fr-isolation").write_text(json.dumps(data))


class _Fixture:
    """A bare origin, `main` as its default, a stale plan, and a linked worktree
    on `feat/x` with a valid marker and one work commit on top."""

    def __init__(self, tmp_path: Path) -> None:
        self.origin = tmp_path / "origin.git"
        _g(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.primary = tmp_path / "primary"
        self.primary.mkdir()
        p = self.primary
        _g(p, "init", "-q", "-b", "main")
        _g(p, "config", "user.email", "t@example.com")
        _g(p, "config", "user.name", "T")
        _g(p, "config", "commit.gpgsign", "false")
        (p / ".git" / "info" / "exclude").write_text(".fr-isolation\n")
        _plan(p)
        _g(p, "add", "-A")
        _g(p, "commit", "-qm", "seed")
        _g(p, "remote", "add", "origin", str(self.origin))
        _g(p, "push", "-q", "origin", "main")
        _g(p, "remote", "set-head", "origin", "main")
        self.wt = tmp_path / "wt"
        _g(p, "worktree", "add", "-q", "-b", "feat/x", str(self.wt))
        _workspace_marker(self.wt)
        (self.wt / "work.md").write_text("work\n")
        _g(self.wt, "add", "work.md")
        _g(self.wt, "commit", "-qm", "work commit")
        self.work_sha = _g(self.wt, "rev-parse", "HEAD")

    def meta(self, root: Path) -> Path:
        return root / ARTIFACT_ROOT / "plans" / "p" / "_meta.yaml"


def _gate(root: Path, env: dict[str, str] | None = None, **kw: object) -> tuple[int, list[str]]:
    lines: list[str] = []
    try:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env=env or {},
            repo_root=root,
            err=lines.append,
            **kw,  # type: ignore[arg-type]
        )
    except typer.Exit as e:
        return e.exit_code, lines
    return 0, lines


def _flat(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def test_a_workspace_migrates_and_commits_the_migration_alone(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    code, lines = _gate(fx.wt)
    assert code == 0, lines
    subject = _g(fx.wt, "log", "-1", "--format=%s")
    assert subject.startswith("chore(fr): migrate")
    assert _g(fx.wt, "rev-parse", "HEAD~1") == fx.work_sha, "on top of the work (R7)"
    touched = _g(fx.wt, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert touched == [f"{ARTIFACT_ROOT}/plans/p/_meta.yaml"], "the commit is alone (R1)"
    assert f"<{CEILING_VERSION}" in fx.meta(fx.wt).read_text(), "the ceiling is widened (R8)"
    short = _g(fx.wt, "rev-parse", "--short", "HEAD")
    assert any(
        line.startswith("fr: migrated and committed 1 artifact(s): ")
        and subject in line
        and f"({short})" in line
        for line in lines
    ), lines


def test_a_detached_workspace_gets_the_detached_refusal_not_enter_isolation(
    tmp_path: Path,
) -> None:
    fx = _Fixture(tmp_path)
    _g(fx.wt, "checkout", "-q", "--detach")
    before = fx.meta(fx.wt).read_text()
    code, lines = _gate(fx.wt)
    assert code == 2
    text = _flat(lines)
    assert "HEAD is detached" in text
    assert "carry it:" not in text
    assert fx.meta(fx.wt).read_text() == before


def test_a_base_clone_on_a_branch_with_no_marker_refuses_and_names_isolation(
    tmp_path: Path,
) -> None:
    fx = _Fixture(tmp_path)
    _g(fx.primary, "checkout", "-q", "-b", "feat/y")
    head = _g(fx.primary, "rev-parse", "HEAD")
    before = fx.meta(fx.primary).read_bytes()
    status = _g(fx.primary, "status", "--porcelain")
    code, lines = _gate(fx.primary)
    assert code == 2
    text = _flat(lines)
    assert "carry it: fr isolation up --branch" in text
    assert "not an fr-isolation workspace" in text
    assert "no .fr-isolation marker" in text
    assert fx.meta(fx.primary).read_bytes() == before
    assert _g(fx.primary, "rev-parse", "HEAD") == head
    assert _g(fx.primary, "status", "--porcelain") == status


def test_a_workspace_on_the_default_branch_gets_the_default_branch_refusal(
    tmp_path: Path,
) -> None:
    fx = _Fixture(tmp_path)
    _g(fx.primary, "checkout", "-q", "-b", "elsewhere")
    wt2 = tmp_path / "wt-main"
    _g(fx.primary, "worktree", "add", "-q", str(wt2), "main")
    _workspace_marker(wt2, branch="main")
    head = _g(wt2, "rev-parse", "HEAD")
    code, lines = _gate(wt2)
    assert code == 2
    assert "this repository's default branch" in _flat(lines)
    assert _g(wt2, "rev-parse", "HEAD") == head


def test_fr_non_interactive_in_a_valid_workspace_refuses(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    code, lines = _gate(fx.wt, env={trigger.NON_INTERACTIVE_ENV_VAR: "1"})
    assert code == 2
    assert _g(fx.wt, "rev-parse", "HEAD") == fx.work_sha
    assert "FR_NON_INTERACTIVE" in _flat(lines)
    # Review p1-r3: "enter isolation and the next command migrates" is false
    # while the opt-out stays set, so the opt-out refusal does not offer it.
    assert "carry it:" not in _flat(lines)


def test_a_drifted_workspace_refuses_naming_drift(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    _g(fx.wt, "checkout", "-q", "-b", "feat/z")
    head = _g(fx.wt, "rev-parse", "HEAD")
    code, lines = _gate(fx.wt)
    assert code == 2
    assert "drift" in _flat(lines)
    assert _g(fx.wt, "rev-parse", "HEAD") == head


def test_an_uncommitted_edit_in_a_workspace_is_held_back(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    meta = fx.meta(fx.wt)
    meta.write_text(meta.read_text() + "workflow: fr-goal@1\n")
    before = meta.read_text()
    code, _ = _gate(fx.wt)
    assert code == 2, "a held-back artifact is a refusal, not a silent skip"
    assert meta.read_text() == before
    assert _g(fx.wt, "rev-parse", "HEAD") == fx.work_sha


# --- the ci context: in place, never committed (§C, R5 R10) --------------


@pytest.mark.parametrize("marker", ["CI", "GITHUB_ACTIONS"])
def test_ci_migrates_in_place_on_main_and_never_commits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    marker: str,
) -> None:
    fx = _Fixture(tmp_path)
    offered: list[Path] = []
    monkeypatch.setattr(trigger, "_adoption_offer", lambda root: offered.append(root) or ())
    head = _g(fx.primary, "rev-parse", "HEAD")
    assert _g(fx.primary, "branch", "--show-current") == "main"

    code, lines = _gate(fx.primary, env={marker: "true"})

    assert code == 0, lines
    assert f"<{CEILING_VERSION}" in fx.meta(fx.primary).read_text(), "migrated in the tree"
    assert _g(fx.primary, "rev-parse", "HEAD") == head, "CI never commits"
    text = _flat(lines)
    assert "migrated in place for this run (NOT committed)" in text
    assert "Do not commit these files with other work." in text
    assert offered == [], "CI makes no adoption offer"
    annotation = [line for line in lines if line.startswith("::warning title=fr artifacts stale::")]
    assert len(annotation) == (1 if marker == "GITHUB_ACTIONS" else 0)
    assert capsys.readouterr().out == "", "the gate never writes stdout"


def test_ci_writes_its_warning_on_stderr_never_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default emitter, not the test's `err=`: stdout stays clean for a
    `--json` command or a `>> $GITHUB_STEP_SUMMARY` redirect."""
    fx = _Fixture(tmp_path)
    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={"GITHUB_ACTIONS": "true"},
        repo_root=fx.primary,
    )
    out = capsys.readouterr()
    assert out.out == ""
    assert "::warning title=fr artifacts stale::" in out.err
    assert "NOT committed" in out.err


def test_ci_holds_back_an_uncommitted_edit(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    meta = fx.meta(fx.primary)
    meta.write_text(meta.read_text() + "workflow: fr-goal@1\n")
    before = meta.read_text()
    code, _ = _gate(fx.primary, env={"CI": "true"})
    assert code == 2
    assert meta.read_text() == before, "the veto holds in CI too"


def test_ci_refuses_when_git_cannot_say_what_is_uncommitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r1: an unreadable git state is not a clean one. The CI veto
    used to swallow every error and hold nothing back, so a local shell with
    `CI=1` and a broken git context had edited artifacts rewritten in place."""
    from fr.artifacts import commit as commit_mod

    fx = _Fixture(tmp_path)
    meta = fx.meta(fx.primary)
    before = meta.read_text()
    monkeypatch.setattr(
        commit_mod, "git_context", lambda root: commit_mod.GitRefusal(reason="git exploded")
    )

    code, lines = _gate(fx.primary, env={"CI": "true"})

    assert code == 2, lines
    assert "git exploded" in _flat(lines)
    assert meta.read_text() == before, "nothing is migrated over an unknown tree"


def test_a_failing_migration_in_ci_refuses(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)

    def boom(path: Path) -> None:
        raise RuntimeError("migration exploded")

    kind: ArtifactKind = replace(ARTIFACT_KINDS["plan"], current_version=3)
    reg = MigrationRegistry(kinds={kind.name: kind})
    reg.register(SchemaMigration(kind="plan", from_version=2, to_version=3, fn=boom))
    head = _g(fx.primary, "rev-parse", "HEAD")

    code, lines = _gate(fx.primary, env={"CI": "true"}, registry=reg)

    assert code == 2, lines
    assert "migration exploded" in _flat(lines)
    assert _g(fx.primary, "rev-parse", "HEAD") == head


def test_a_drifted_workspace_is_refused_naming_migrate_branch_and_nothing_migrates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-11-04 R28: the gate only detects a workspace whose recorded placement the
    switch no longer names, and refuses naming `fr placement migrate-branch`, in every
    context (CI included); the exemption list is unchanged and `fr placement` passes."""
    from fr.placement import drift as drift_mod

    found = drift_mod.Drift("repo", "quiet")
    monkeypatch.setattr(drift_mod, "marker_drift", lambda root: found)
    lines: list[str] = []
    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=[], invoked_subcommand="run", env={"CI": "true"}, repo_root=tmp_path,
            err=lines.append,
        )  # fmt: skip
    assert e.value.exit_code == 2
    assert "fr placement migrate-branch" in "\n".join(lines)
    assert not list(tmp_path.iterdir())  # nothing written
    for sub in ("placement", "status"):
        trigger.ensure_artifacts_current(
            argv=[], invoked_subcommand=sub, env={"CI": "true"}, repo_root=tmp_path,
            err=lines.append,
        )  # fmt: skip


# --- `fr archive --dry-run` may not write (review p3-r3) ---------------------------


def _gate_argv(
    root: Path, argv: list[str], env: dict[str, str] | None = None
) -> tuple[int, list[str]]:
    lines: list[str] = []
    try:
        trigger.ensure_artifacts_current(
            argv=argv,
            invoked_subcommand=argv[0],
            env=env or {},
            repo_root=root,
            err=lines.append,
        )
    except typer.Exit as e:
        return e.exit_code, lines
    return 0, lines


def test_asks_for_dry_run_reads_the_flag_of_archive_only() -> None:
    assert trigger.asks_for_dry_run(
        argv=["archive", "--all", "--dry-run"], invoked_subcommand="archive"
    )
    assert not trigger.asks_for_dry_run(argv=["archive", "--all"], invoked_subcommand="archive")
    assert not trigger.asks_for_dry_run(argv=["apply", "--dry-run"], invoked_subcommand="apply")
    assert not trigger.asks_for_dry_run(
        argv=["archive", "--", "--dry-run"], invoked_subcommand="archive"
    )
    assert "archive" not in trigger.READ_ONLY_COMMANDS


@pytest.mark.parametrize("env", [{}, {"CI": "true"}], ids=["workspace", "ci"])
def test_an_archive_dry_run_over_stale_artifacts_refuses_and_writes_nothing(
    tmp_path: Path, env: dict[str, str]
) -> None:
    fx = _Fixture(tmp_path)
    before = fx.meta(fx.wt).read_text()
    code, lines = _gate_argv(fx.wt, ["archive", "--all", "--dry-run"], env)
    assert code == 2, lines
    flat = _flat(lines)
    assert "`fr archive --dry-run` writes nothing" in flat
    assert "fr migrate artifacts --yes" in flat
    assert fx.meta(fx.wt).read_text() == before
    assert _g(fx.wt, "rev-parse", "HEAD") == fx.work_sha
    assert _g(fx.wt, "status", "--porcelain") == ""


def test_an_archive_dry_run_over_current_artifacts_proceeds(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    assert _gate(fx.wt)[0] == 0  # the workspace migrates and commits first
    head = _g(fx.wt, "rev-parse", "HEAD")
    code, lines = _gate_argv(fx.wt, ["archive", "--all", "--dry-run"])
    assert code == 0, lines
    assert _g(fx.wt, "rev-parse", "HEAD") == head


def test_an_archive_without_dry_run_still_migrates(tmp_path: Path) -> None:
    fx = _Fixture(tmp_path)
    code, lines = _gate_argv(fx.wt, ["archive", "--all"])
    assert code == 0, lines
    assert _g(fx.wt, "rev-parse", "HEAD~1") == fx.work_sha


def test_the_commit_notice_counts_artifacts_as_the_commit_subject_does() -> None:
    """A relocation stages both sides of a move; the notice must say what the
    subject says (one artifact per move), not the number of staged paths."""
    from types import SimpleNamespace

    from fr.artifacts.trigger import _commit_notice

    outcome = SimpleNamespace(
        committed=True,
        paths=tuple(Path(f"p{i}") for i in range(14)),
        message="chore(fr): migrate 7 artifacts to fr 9.1.0\n\n- profiles (2 files)\n",
        sha="abc1234",
    )
    assert _commit_notice(outcome) == (
        "fr: migrated and committed 7 artifact(s): "
        "chore(fr): migrate 7 artifacts to fr 9.1.0 (abc1234)"
    )


def test_the_carry_line_names_the_migrate_command_to_run_in_the_new_workspace() -> None:
    """R10: the refusal must not promise that ANY next command migrates: the read-only ones
    (`fr isolation status`, `fr migrate artifacts` without `--yes`) never do."""
    from fr.artifacts.trigger import CARRY_LINE

    flat = " ".join(CARRY_LINE.split())
    assert flat.startswith("carry it: fr isolation up --branch <branch>")
    assert "`fr migrate artifacts --yes`" in flat
    assert "not read-only" in flat
    assert "the next fr command" not in flat


def test_epic_writes_a_registered_kind_so_the_artifact_trigger_gates_it() -> None:
    """Spec 2026-11-29-epics-architect R26: `fr epic` is not a read-only command."""
    assert "epic" not in trigger.READ_ONLY_COMMANDS
    assert "epic" not in trigger.EXEMPT_COMMANDS


# --- R48: a repo still on the old root is stale --------------------------------------


def _old_root_plan(root: Path, *, fr_version: str = f">=4.0.0,<{CEILING_VERSION}") -> Path:
    """A plan whose stamp is current, below the OLD root (spec 2026-12-09-quiet-cutover R48)."""
    from fr.artifacts.paths import OLD_ARTIFACT_ROOT

    new = _plan(root, fr_version=fr_version)
    old = root / OLD_ARTIFACT_ROOT / new.relative_to(root / ARTIFACT_ROOT)
    old.parent.mkdir(parents=True)
    new.rename(old)
    (root / ARTIFACT_ROOT).joinpath("plans", "p").rmdir()
    return old


def test_an_artifact_below_the_old_root_makes_the_tree_stale(tmp_path: Path) -> None:
    from fr.artifacts.runner import is_stale

    _old_root_plan(tmp_path)
    assert is_stale(tmp_path)


def test_a_tree_on_the_new_root_alone_is_not_stale(tmp_path: Path) -> None:
    from fr.artifacts.runner import is_stale

    _plan(tmp_path, fr_version=f">=4.0.0,<{CEILING_VERSION}")
    assert not is_stale(tmp_path)


def test_the_planner_finds_artifacts_below_the_old_root_through_the_map(tmp_path: Path) -> None:
    """A stale plan below the old root is planned (its schema/repair step) beside the
    rename itself, so a dry run says everything the real run will do."""
    from fr.artifacts.runner import run_migrations

    old = _old_root_plan(tmp_path, fr_version=">=3.0.0,<4.0.0")
    report = run_migrations(tmp_path, dry_run=True)
    assert report.ok, report.failed
    assert any(a.path == old and a.moved_to is not None for a in report.applied)
    assert any(a.path == old and a.moved_to is None for a in report.applied), report.applied


def test_the_refuse_context_refuses_over_the_old_root_naming_the_migration(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _old_root_plan(tmp_path)
    committed: list[object] = []
    with pytest.raises(typer.Exit) as e:
        trigger.ensure_artifacts_current(
            argv=["apply"],
            invoked_subcommand="apply",
            env={},
            repo_root=tmp_path,
            context="refuse",
            commit=lambda root, report: committed.append(report),
        )
    assert e.value.exit_code != 0
    assert old.is_file(), "a refusing context moves nothing"
    assert committed == []
    err = capsys.readouterr().err
    assert "fr migrate artifacts --yes" in err
    assert trigger.SKIP_ENV_VAR in err


@pytest.mark.parametrize(
    "argv",
    [
        ["migrate", "artifacts"],
        ["validate", "artifacts"],
        ["status"],
        ["lenses", "list"],
        ["hosts", "check"],
    ],
)
def test_the_exempt_commands_still_run_over_the_old_root(tmp_path: Path, argv: list[str]) -> None:
    _old_root_plan(tmp_path)
    trigger.ensure_artifacts_current(
        argv=argv, invoked_subcommand=argv[0], env={}, repo_root=tmp_path, context="refuse"
    )


def test_an_interactive_context_renames_the_root_and_commits_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _old_root_plan(tmp_path)
    text = old.read_bytes()
    monkeypatch.setattr(
        trigger,
        "git_context",
        lambda root: trigger.GitContext(
            toplevel=tmp_path.resolve(),
            branch="feat/x",
            default_branch="main",
            dirty=frozenset(),
            has_head=True,
        ),
    )
    monkeypatch.setattr(trigger, "uncommitted_veto", lambda root: lambda path: None)
    committed: list[object] = []
    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=tmp_path,
        context="interactive",
        commit=lambda root, report: committed.append(report),
    )
    new = tmp_path / ARTIFACT_ROOT / "plans" / "p" / "_meta.yaml"
    assert new.read_bytes() == text
    assert not old.exists()
    assert len(committed) == 1
    changed = set(committed[0].changed_paths)  # type: ignore[attr-defined]
    assert {old, new} <= changed
