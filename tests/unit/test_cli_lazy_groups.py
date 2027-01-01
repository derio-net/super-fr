"""`fr.cli` loads a command group's module when its entry is read (#2354, spec
2026-12-batch-ci-reliability §B): `fr --version` imported every command module, about half a
second of every fr process. The root group's `commands` stays a complete mapping, so every
reader that walks it sees the whole tree, and each entry is the command it was."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import click
import pytest
import typer
import typer.main
from fr.cli import app
from typer.testing import CliRunner

from tests.cli_tree import Entry, pinned

pytestmark = pytest.mark.own_artifacts

# How fr.cli registered its root entries before (name, module, attribute, help given there),
# in that order: the reference each lazily read entry is compared with.
BEFORE: list[tuple[str, str, str, str | None]] = [
    ("apply", "fr.commands.apply_cmd", "apply_command",
     "Render + observe + diff + apply for a plan."),
    ("status", "fr.commands.status_cmd", "status_command", None),
    ("archive", "fr.commands.archive_cmd", "archive_command",
     "Move finished plans (and specs) to implemented/ under repo; under quiet and "
     "stealth, --branch records a merged branch and moves nothing."),
    ("undispatch", "fr.commands.undispatch_cmd", "undispatch_command",
     "Close a plan's tracking Issues and null the fields."),
    ("pickup", "fr.commands.pickup_cmd", "pickup_command",
     "Output phase scope (markdown) for an agent."),
    ("repair", "fr.commands.repair_cmd", "repair_command",
     "Normalize stale plan/spec refs + strip dead plan-config keys (dry-run; --yes to write)."),
    ("push", "fr.commands.push_cmd", "push_cmd",
     "Push this run's feature branch under the repo's git policy."),
    ("skills", "fr.commands.skills_cmd", "skills", None),
    ("services", "fr.commands.services_cmd", "services_command",
     "Read-only: the resolved forge / ci / tracking services."),
    ("acceptance", "fr.commands.acceptance_cmd", "acceptance_app", None),
    ("plan", "fr.commands.plan_cmd", "plan_app", None),
    ("spec", "fr.commands.spec_cmd", "spec_app", None),
    ("migrate", "fr.commands.migrate_cmd", "migrate_app", None),
    ("isolation", "fr.commands.isolation_cmd", "isolation_app", None),
    ("init", "fr.commands.init_cmd", "init_app", None),
    ("cloud", "fr.commands.cloud_cmd", "cloud_app", None),
    ("repos", "fr.commands.repos_cmd", "repos_app", None),
    ("journal", "fr.commands.journal_cmd", "journal_app", None),
    ("models", "fr.commands.models_cmd", "models_app", None),
    ("harness", "fr.commands.harness_cmd", "harness_app", None),
    ("hermes", "fr.commands.hermes_cmd", "hermes_app", None),
    ("workflow", "fr.commands.workflow_cmd", "workflow_app", None),
    ("verification", "fr.commands.verification_cmd", "verification_app", None),
    ("run", "fr.commands.run_cmd", "run_app", None),
    ("validate", "fr.commands.validate_cmd", "validate_app", None),
    ("triage", "fr.commands.triage", "triage_app", None),
    ("usage", "fr.commands.usage_cmd", "usage_app", None),
    ("debt", "fr.commands.debt_cmd", "debt_app", None),
    ("settings", "fr.commands.settings_cmd", "settings_app", None),
    ("placement", "fr.commands.placement_cmd", "placement_app", None),
    ("docs", "fr.commands.docs_cmd", "docs_app", None),
    ("lenses", "fr.commands.lenses_cmd", "lenses_app", None),
    ("hosts", "fr.commands.hosts_cmd", "hosts_app", None),
    ("change", "fr.commands.change_cmd", "change_app", None),
    ("epic", "fr.commands.epic_cmd", "epic_app", None),
    ("gate", "fr.commands.gate_cmd", "gate_app", None),
    ("ops", "fr.commands.ops_cmd", "ops_app", None),
    ("tester", "fr.commands.tester_cmd", "tester_app", None),
    ("release", "fr.commands.release_cmd", "release_app", None),
    ("closeout", "fr.commands.closeout_cmd", "closeout_app", None),
    ("pr", "fr.commands.pr_cmd", "pr_app", None),
]  # fmt: skip

# The modules each root entry is defined in: `run` is extended by two more, `triage` is the
# package of its siblings.
OWN: dict[str, set[str]] = {name: {module} for name, module, _, _ in BEFORE}
OWN["run"] |= {"fr.commands.dod_cmd", "fr.commands.run_ready_cmd"}
OWN["triage"] |= {
    f"fr.commands.{p.stem}"
    for p in (Path(importlib.import_module("fr.commands").__file__ or "").parent).glob(
        "triage_*.py"
    )
}

_LOADED = """
import json, sys
from fr.cli import app
import typer.main
names = None
if sys.argv[2:] == ["--names"]:
    names = list(typer.main.get_command(app).commands)
else:
    try:
        app(sys.argv[2:], prog_name="fr")
    except SystemExit:
        pass
loaded = sorted(m for m in sys.modules if m.startswith("fr.commands."))
open(sys.argv[1], "w").write(json.dumps({"loaded": loaded, "names": names}))
"""


def _fresh(tmp_path: Path, *args: str) -> dict[str, Any]:
    """What a fresh fr process imported, running *args*."""
    out = tmp_path / "loaded.json"
    subprocess.run(
        [sys.executable, "-P", "-c", _LOADED, str(out), *args],
        check=True,
        capture_output=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "FR_SKIP_IDENTITY": "1"},
        cwd=tmp_path,
    )
    return json.loads(out.read_text())


def _others(loaded: list[str], *mine: str) -> set[str]:
    theirs = set().union(*(m for name, m in OWN.items() if name not in mine))
    return theirs & set(loaded)


def test_version_imports_no_command_module(tmp_path: Path) -> None:
    assert _others(_fresh(tmp_path, "--version")["loaded"]) == set()


def test_run_help_imports_no_module_of_another_group(tmp_path: Path) -> None:
    loaded = _fresh(tmp_path, "run", "--help")["loaded"]
    assert OWN["run"] <= set(loaded)
    assert _others(loaded, "run") == set()


def test_the_root_lists_every_name_in_order_before_any_group_loads(tmp_path: Path) -> None:
    fresh = _fresh(tmp_path, "--names")
    assert fresh["names"] == [name for name, *_ in BEFORE]
    assert _others(fresh["loaded"]) == set()


def _as_before(name: str, module: str, attr: str, help_: str | None) -> click.Command:
    """The root entry *name* as `app.add_typer` / `app.command` made it before."""
    from fr.cli import _acceptance_gate

    target = getattr(importlib.import_module(module), attr)
    holder = typer.Typer()
    if isinstance(target, typer.Typer):
        extra = {"callback": _acceptance_gate} if name == "acceptance" else {}
        holder.add_typer(target, name=name, **extra)
    else:
        holder.command(name=name, help=help_)(target)
    holder.command(name="-")(lambda: None)  # two entries: typer then builds a group
    built = typer.main.get_command(holder)
    assert isinstance(built, click.Group)
    return built.commands[name]


@pytest.mark.parametrize(("name", "module", "attr", "help_"), BEFORE, ids=[b[0] for b in BEFORE])
def test_each_entry_reads_as_the_command_it_was(
    name: str, module: str, attr: str, help_: str | None
) -> None:
    root = typer.main.get_command(app)
    assert isinstance(root, click.Group)
    now, before = root.commands[name], _as_before(name, module, attr, help_)
    assert type(now) is type(before)
    assert (now.help, now.short_help, now.hidden) == (before.help, before.short_help, before.hidden)
    assert [p.name for p in now.params] == [p.name for p in before.params]
    if isinstance(before, click.Group):
        assert isinstance(now, click.Group)
        assert list(now.commands) == list(before.commands)


def test_the_tree_is_every_command_it_was(tmp_path: Path) -> None:
    """In a fresh interpreter, as an fr process sees it: a test that imported one triage
    module before `fr.commands.triage` registers that group's commands in another order."""
    out = tmp_path / "tree.json"
    walk = (
        "import json, sys, typer.main\n"
        "from fr.cli import app\n"
        "from tests.cli_tree import seen\n"
        "found = [[e.path, e.kind, e.hidden] for e in seen(typer.main.get_command(app))]\n"
        "open(sys.argv[1], 'w').write(json.dumps(found))\n"
    )
    root_dir = Path(__file__).resolve().parents[2]
    subprocess.run([sys.executable, "-c", walk, str(out)], check=True, cwd=root_dir)
    found = [Entry(path, kind, hidden) for path, kind, hidden in json.loads(out.read_text())]
    assert [e for e in found if not e.hidden] == [e for e in pinned() if not e.hidden]
    assert {e for e in found if e.hidden} == {e for e in pinned() if e.hidden}
    assert {"run dod", "run ready", "triage batch queue-retry"} <= {e.path for e in found}


def test_the_acceptance_gate_still_runs_before_its_verbs(monkeypatch: pytest.MonkeyPatch) -> None:
    import fr.cli

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(fr.cli, "ensure_artifacts_current", lambda **kw: calls.append(kw))
    monkeypatch.setenv("FR_SKIP_IDENTITY", "1")
    result = CliRunner().invoke(app, ["acceptance", "check", "--help"])
    assert result.exit_code == 0, result.output
    assert [(c["invoked_subcommand"], c["invoked_verb"]) for c in calls] == [
        ("acceptance", "check")
    ]


def test_an_unknown_command_is_refused_as_before() -> None:
    result = CliRunner().invoke(app, ["runn"])
    assert result.exit_code == 2
    assert "No such command 'runn'" in result.output
    assert "Did you mean 'run'?" in result.output
