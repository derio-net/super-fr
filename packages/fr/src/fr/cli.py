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

import importlib
from collections.abc import Iterator, MutableMapping
from pathlib import Path
from typing import Any

import typer
import typer.main
from typer.core import TyperGroup
from typer.models import TyperInfo

from fr import __version__
from fr.artifacts.trigger import ensure_artifacts_current
from fr.binary_identity import current_identity
from fr.binary_identity import enforce as enforce_binary_identity


class _FrGroup(TyperGroup):
    """The root group: opens the git answer cache's scope around each command and maps a
    settings refusal from any subcommand to a clean exit 2. Its `commands` names every entry
    from the start and loads an entry's module when the entry is read (#2354)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.commands = _Commands()

    def list_commands(self, ctx: Any) -> list[str]:
        # TyperGroup's reads every entry for its names; the order is the same
        return list(self.commands)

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


def _acceptance_gate(ctx: typer.Context) -> None:
    # Only here has Click resolved the verb (including token normalization).
    ensure_artifacts_current(
        argv=ctx.meta["fr_argv"],
        invoked_subcommand="acceptance",
        invoked_verb=ctx.invoked_subcommand,
    )


# Every root entry in the order `fr --help` lists it: its name, the module and attribute that
# define it, and what `app.command` (a function) or `app.add_typer` (an app) is given for it.
_ENTRIES: tuple[tuple[str, str, str, dict[str, Any]], ...] = (
    ("apply", "fr.commands.apply_cmd", "apply_command",
     {"help": "Render + observe + diff + apply for a plan."}),
    ("status", "fr.commands.status_cmd", "status_command", {}),
    ("archive", "fr.commands.archive_cmd", "archive_command",
     {"help": "Move finished plans (and specs) to implemented/ under repo; under quiet and "
              "stealth, --branch records a merged branch and moves nothing."}),
    ("undispatch", "fr.commands.undispatch_cmd", "undispatch_command",
     {"help": "Close a plan's tracking Issues and null the fields."}),
    ("pickup", "fr.commands.pickup_cmd", "pickup_command",
     {"help": "Output phase scope (markdown) for an agent."}),
    ("repair", "fr.commands.repair_cmd", "repair_command",
     {"help": "Normalize stale plan/spec refs + strip dead plan-config keys (dry-run; --yes to "
              "write)."}),
    ("push", "fr.commands.push_cmd", "push_cmd",
     {"help": "Push this run's feature branch under the repo's git policy."}),
    ("skills", "fr.commands.skills_cmd", "skills", {}),
    ("services", "fr.commands.services_cmd", "services_command",
     {"help": "Read-only: the resolved forge / ci / tracking services."}),
    ("acceptance", "fr.commands.acceptance_cmd", "acceptance_app", {"callback": _acceptance_gate}),
    ("plan", "fr.commands.plan_cmd", "plan_app", {}),
    ("spec", "fr.commands.spec_cmd", "spec_app", {}),
    ("migrate", "fr.commands.migrate_cmd", "migrate_app", {}),
    ("isolation", "fr.commands.isolation_cmd", "isolation_app", {}),
    ("init", "fr.commands.init_cmd", "init_app", {}),
    ("cloud", "fr.commands.cloud_cmd", "cloud_app", {}),
    ("repos", "fr.commands.repos_cmd", "repos_app", {}),
    ("journal", "fr.commands.journal_cmd", "journal_app", {}),
    ("models", "fr.commands.models_cmd", "models_app", {}),
    ("harness", "fr.commands.harness_cmd", "harness_app", {}),
    ("hermes", "fr.commands.hermes_cmd", "hermes_app", {}),
    ("workflow", "fr.commands.workflow_cmd", "workflow_app", {}),
    ("verification", "fr.commands.verification_cmd", "verification_app", {}),
    ("run", "fr.commands.run_cmd", "run_app", {}),
    ("validate", "fr.commands.validate_cmd", "validate_app", {}),
    ("triage", "fr.commands.triage", "triage_app", {}),
    ("usage", "fr.commands.usage_cmd", "usage_app", {}),
    ("debt", "fr.commands.debt_cmd", "debt_app", {}),
    ("settings", "fr.commands.settings_cmd", "settings_app", {}),
    ("placement", "fr.commands.placement_cmd", "placement_app", {}),
    ("docs", "fr.commands.docs_cmd", "docs_app", {}),
    ("lenses", "fr.commands.lenses_cmd", "lenses_app", {}),
    ("hosts", "fr.commands.hosts_cmd", "hosts_app", {}),
    ("change", "fr.commands.change_cmd", "change_app", {}),
    ("epic", "fr.commands.epic_cmd", "epic_app", {}),
    ("gate", "fr.commands.gate_cmd", "gate_app", {}),
    ("ops", "fr.commands.ops_cmd", "ops_app", {}),
    ("tester", "fr.commands.tester_cmd", "tester_app", {}),
    ("release", "fr.commands.release_cmd", "release_app", {}),
    ("closeout", "fr.commands.closeout_cmd", "closeout_app", {}),
    ("pr", "fr.commands.pr_cmd", "pr_app", {}),
)  # fmt: skip
_BY_NAME = {entry[0]: entry for entry in _ENTRIES}
# Modules that add commands to an entry's app when imported, loaded with it: `fr run dod` (R18)
# and `fr run ready`.
_EXTENDS: dict[str, tuple[str, ...]] = {
    "run": ("fr.commands.dod_cmd", "fr.commands.run_ready_cmd"),
}


def _built(name: str) -> Any:
    """The click command of the root entry *name*, made as `app.command` / `app.add_typer`
    makes it."""
    _, module, attr, given = _BY_NAME[name]
    for extension in _EXTENDS.get(name, ()):
        importlib.import_module(extension)
    target = getattr(importlib.import_module(module), attr)
    holder = typer.Typer()
    if isinstance(target, typer.Typer):
        holder.add_typer(target, name=name, **given)
    else:
        holder.command(name=name, **given)(target)
    group = typer.main.get_group_from_info(
        TyperInfo(holder),
        pretty_exceptions_short=app.pretty_exceptions_short,
        suggest_commands=app.suggest_commands,
        rich_markup_mode=app.rich_markup_mode,
    )
    return group.commands[name]


class _Commands(MutableMapping[str, Any]):
    """The root group's commands: every name from the start, each built when first read."""

    def __init__(self) -> None:
        self._read: dict[str, Any] = dict.fromkeys(_BY_NAME)

    def __getitem__(self, name: str) -> Any:
        command = self._read[name]
        if command is None:
            command = self._read[name] = _built(name)
        return command

    def __setitem__(self, name: str, command: Any) -> None:
        self._read[name] = command

    def __delitem__(self, name: str) -> None:
        del self._read[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._read)

    def __len__(self) -> int:
        return len(self._read)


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
