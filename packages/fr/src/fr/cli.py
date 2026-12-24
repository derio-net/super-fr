"""fr CLI — main entry point.

Exit code conventions (uniform across every subcommand):
  0 = success
  1 = lint failure (e.g. `fr plan self-review` found errors)
  2 = usage error or plan-edit refusal (bad flags, missing args,
      `plan_errors.PlanEditError`)
  4 = gh / network failure during `fr apply`
  5 = plan parse error (`PlanSchemaError`)

A `SettingsError` from any command (and an id that more than one feature holds) is
caught once, here, at the root group:
`fr: settings: <message>` on stderr and exit 2, never a traceback (spec
2026-11-04-repo-feature-settings R2).

Mutating commands (`fr apply`, `fr migrate v1-to-v2`) default to a
dry-run. Pass `--yes` to actually write changes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
from typer.core import TyperGroup

from fr import __version__
from fr.artifacts.trigger import ensure_artifacts_current
from fr.binary_identity import current_identity
from fr.binary_identity import enforce as enforce_binary_identity
from fr.commands import dod_cmd as _dod_cmd  # noqa: F401 — `fr run dod` on run_app (R18)
from fr.commands import run_ready_cmd as _run_ready_cmd  # noqa: F401 — `fr run ready`
from fr.commands.acceptance_cmd import acceptance_app
from fr.commands.apply_cmd import apply_command
from fr.commands.archive_cmd import archive_command
from fr.commands.change_cmd import change_app
from fr.commands.closeout_cmd import closeout_app
from fr.commands.cloud_cmd import cloud_app
from fr.commands.debt_cmd import debt_app
from fr.commands.docs_cmd import docs_app
from fr.commands.epic_cmd import epic_app
from fr.commands.gate_cmd import gate_app
from fr.commands.harness_cmd import harness_app
from fr.commands.hermes_cmd import hermes_app
from fr.commands.hosts_cmd import hosts_app
from fr.commands.init_cmd import init_app
from fr.commands.isolation_cmd import isolation_app
from fr.commands.journal_cmd import journal_app
from fr.commands.lenses_cmd import lenses_app
from fr.commands.migrate_cmd import migrate_app
from fr.commands.models_cmd import models_app
from fr.commands.ops_cmd import ops_app
from fr.commands.pickup_cmd import pickup_command
from fr.commands.placement_cmd import placement_app
from fr.commands.plan_cmd import plan_app
from fr.commands.pr_cmd import pr_app
from fr.commands.push_cmd import push_cmd
from fr.commands.release_cmd import release_app
from fr.commands.repair_cmd import repair_command
from fr.commands.repos_cmd import repos_app
from fr.commands.run_cmd import run_app
from fr.commands.services_cmd import services_command
from fr.commands.settings_cmd import settings_app
from fr.commands.skills_cmd import skills as skills_command
from fr.commands.spec_cmd import spec_app
from fr.commands.status_cmd import status_command
from fr.commands.tester_cmd import tester_app
from fr.commands.triage_cmd import triage_app
from fr.commands.undispatch_cmd import undispatch_command
from fr.commands.usage_cmd import usage_app
from fr.commands.validate_cmd import validate_app
from fr.commands.verification_cmd import verification_app
from fr.commands.workflow_cmd import workflow_app


class _FrGroup(TyperGroup):
    """The root group: opens the git answer cache's scope around each command and maps a
    settings refusal from any subcommand to a clean exit 2."""

    def invoke(self, ctx: Any) -> Any:  # a click Context; fr never imports click
        from fr import git_cache
        from fr.artifacts.paths import AmbiguousArtifactError
        from fr.placement import notice
        from fr.placement.modes import running
        from fr.settings import SettingsError

        # Click consumes these before the root callback. An embedded invocation
        # (including CliRunner) need not have anything to do with sys.argv.
        tokens = [*getattr(ctx, "_protected_args", ()), *ctx.args]
        ctx.meta["fr_argv"] = tokens
        command = self._command(tokens)
        ctx.meta["fr_verb"] = command.partition(" ")[2] if command else None
        ctx.meta["unit_projection"] = command in {"run status", "pickup"} and "--json" in tokens
        try:
            # One git answer cache per command (spec 2026-11-19-local-suite-cost R1).
            with git_cache.scope():
                if command is None:
                    return super().invoke(ctx)
                from fr.artifacts.trigger import asks_for_dry_run

                preview = command in {"run adopt", "run reshape"} and asks_for_dry_run(
                    argv=tokens, invoked_subcommand="run"
                )
                with running(command, self._root, preview=preview or ctx.meta["unit_projection"]):
                    notice.notify(self._root, command)
                    return super().invoke(ctx)
        except (SettingsError, AmbiguousArtifactError) as e:
            typer.echo(f"fr: settings: {e}", err=True)
            raise typer.Exit(2) from e

    @staticmethod
    def _root() -> Path | None:
        """The checkout the command runs in; None in a directory that is gone, which the
        command itself refuses in its own words."""
        from fr.commands.common import resolve_repo_root

        try:
            return resolve_repo_root()
        except FileNotFoundError:
            return None

    def _command(self, tokens: list[str]) -> str | None:
        """The command that is run (`run start`), as `fr.placement.modes` lists them; None for
        one that only asks for help."""
        if "--help" in tokens[: tokens.index("--")] if "--" in tokens else "--help" in tokens:
            return None
        names: list[str] = []
        group: Any = self
        for token in tokens:
            found = getattr(group, "commands", {}).get(token)
            if found is None:
                if token.startswith("-"):
                    continue
                break
            names.append(token)
            group = found
        return " ".join(names) or None


app = typer.Typer(
    cls=_FrGroup,
    name="fr",
    help="super-fr: plan-as-folder superpowers toolchain, render → observe → diff → apply.",
    epilog="Acceptance report: `fr acceptance report --open` (derived, never committed).",
    no_args_is_help=True,
)

app.command(name="apply", help="Render + observe + diff + apply for a plan.")(apply_command)
app.command(name="status", help="Read-only plan report (allowlist-safe; never mutates).")(
    status_command
)
app.command(
    name="archive",
    help="Move finished plans (and specs) to implemented/ under repo; under quiet and "
    "stealth, --branch records a merged branch and moves nothing.",
)(archive_command)
app.command(name="undispatch", help="Close a plan's tracking Issues and null the fields.")(
    undispatch_command
)
app.command(name="pickup", help="Output phase scope (markdown) for an agent.")(pickup_command)
app.command(
    name="repair",
    help="Normalize stale plan/spec refs + strip dead plan-config keys (dry-run; --yes to write).",
)(repair_command)


def _acceptance_gate(ctx: typer.Context) -> None:
    # Only here has Click resolved the verb (including token normalization).
    ensure_artifacts_current(
        argv=ctx.meta["fr_argv"],
        invoked_subcommand="acceptance",
        invoked_verb=ctx.invoked_subcommand,
    )


app.add_typer(acceptance_app, name="acceptance", callback=_acceptance_gate)
app.add_typer(plan_app, name="plan")
app.add_typer(spec_app, name="spec")
app.add_typer(migrate_app, name="migrate")
app.add_typer(isolation_app, name="isolation")
app.add_typer(init_app, name="init")
app.add_typer(cloud_app, name="cloud")
app.add_typer(repos_app, name="repos")
app.add_typer(journal_app, name="journal")
app.add_typer(models_app, name="models")
app.add_typer(harness_app, name="harness")
app.add_typer(hermes_app, name="hermes")
app.add_typer(workflow_app, name="workflow")
app.add_typer(verification_app, name="verification")
app.add_typer(run_app, name="run")
app.add_typer(validate_app, name="validate")
app.add_typer(triage_app, name="triage")
app.add_typer(usage_app, name="usage")
app.add_typer(debt_app, name="debt")
app.add_typer(settings_app, name="settings")
app.add_typer(placement_app, name="placement")
app.add_typer(docs_app, name="docs")
app.add_typer(lenses_app, name="lenses")
app.add_typer(hosts_app, name="hosts")
app.add_typer(change_app, name="change")
app.add_typer(epic_app, name="epic")
app.add_typer(gate_app, name="gate")
app.add_typer(ops_app, name="ops")
app.add_typer(tester_app, name="tester")
app.add_typer(release_app, name="release")
app.add_typer(closeout_app, name="closeout")
app.add_typer(pr_app, name="pr")
app.command(name="push", help="Push this run's feature branch under the repo's git policy.")(
    push_cmd
)
app.command(name="skills")(skills_command)
app.command(name="services", help="Read-only: the resolved forge / ci / tracking services.")(
    services_command
)


def _print_cloud_remedy() -> None:
    from fr import cloud

    if (block := cloud.take_remedy()) is not None:
        typer.echo("\n" + block, err=True)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"fr {__version__}")
        raise typer.Exit()


def identity_callback(value: bool) -> None:
    if value:
        typer.echo(current_identity())
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
    identity: bool | None = typer.Option(
        None,
        "--identity",
        callback=identity_callback,
        is_eager=True,
        help="Show which fr this is (version and package directory) and exit.",
    ),
) -> None:
    """fr toolchain: v2 plan-as-folder, render → observe → diff → apply."""
    # The cloud remedy block (spec 2026-10-07-cloud-triage R23, §H), once, after fr's own
    # error: failures note their items instead of appending it (p7-r3).
    ctx.call_on_close(_print_cloud_remedy)
    # Spec 2026-11-19-event-driven-a-la-carte R7: a branch's protection answer is this
    # command's, never an earlier one's (a test's CliRunner reuses one process).
    from fr.config.protection import forget as _forget_protection

    _forget_protection()
    # super-fr#1511: a cursor's lost-update check compares against what THIS
    # command read, so an earlier invocation in the same process (CliRunner, an
    # embedding host) never counts as this one's read.
    from fr.run.model import forget_observed_run_states

    forget_observed_run_states()
    # super-fr#746: before anything else — a wrong fr must not migrate
    # artifacts either. Refuses a PATH-reached fr that disagrees with the fr the
    # harness's integrations pinned; see fr.binary_identity.
    enforce_binary_identity()
    if ctx.invoked_subcommand != "acceptance" and not ctx.meta.get("unit_projection"):
        ensure_artifacts_current(
            argv=ctx.meta["fr_argv"],
            invoked_subcommand=ctx.invoked_subcommand,
            invoked_verb=ctx.meta["fr_verb"],
        )
