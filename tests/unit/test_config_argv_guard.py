"""Configuration argv runs only from the protected tip (spec 2026-11-28-s1-followups
R11-R13, issue #1699).

R13 pins S1's whole-manifest guard: a repo workflow shape and a repo strategy under quiet are
taken from the fetched `fr-config` tip when the branch is enforced, and the shipped manifest is
used when the forge answers the free-plan 403. R11 and R12 close the argv the guard did not
reach: a walk argv element, or a `kind: cli` `run:`, that names a `.fr/` path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.config import protection
from fr.config.space import quiet_checkout

from tests.unit.test_config_protection_executors import (
    SLUG,
    _quiet_with_config,
    _Rules,
    _walk,
)

pytestmark = pytest.mark.own_artifacts

SHIPPED = Path(__file__).resolve().parents[2] / "plugins/super-fr/defaults"


class _FreePlan:
    def branch_rules(self, repo: str, branch: str) -> Any:
        raise RuntimeError(
            "gh: Upgrade to GitHub Pro or make this repository public to enable this "
            "feature. (HTTP 403)"
        )


def _enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(protection, "_origin_slug", lambda r: SLUG)
    monkeypatch.setattr(protection, "_default_client", lambda space: _Rules())


def _free_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(protection, "_origin_slug", lambda r: SLUG)
    monkeypatch.setattr(protection, "_default_client", lambda space: _FreePlan())


def _workflow_text(description: str) -> str:
    text = (SHIPPED / "workflows/fr-debugging.yaml").read_text()
    return text.replace("workflow: fr-debugging", "workflow: mine").replace(
        "description: Debug a failure to a reviewed fix-PR, with a run cursor.",
        f"description: {description}",
    )


def _strategy_text(description: str) -> str:
    text = (SHIPPED / "verifications/candidate.yaml").read_text()
    return text.replace("verification: candidate", "verification: mine").replace(
        "description: Install the PR's build into a throwaway prefix and run scripted "
        "scenarios in a fresh fixture repo.",
        f"description: {description}",
    )


def _edit_checkout(root: Path, rel: str, text: str) -> None:
    (quiet_checkout(root) / rel).write_text(text)


# --- R13: the whole-manifest guard, pinned ------------------------------------------------


def test_a_repo_workflow_comes_from_the_tip_when_enforced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.workflow.resolve import resolve_workflow

    root = _quiet_with_config(tmp_path, {".fr/workflows/mine.yaml": _workflow_text("from-tip")})
    _edit_checkout(root, ".fr/workflows/mine.yaml", _workflow_text("from-checkout"))
    _enforced(monkeypatch)
    assert resolve_workflow("mine", root).description == "from-tip"


def test_a_repo_workflow_is_the_shipped_one_when_the_forge_answers_free_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.workflow.resolve import WorkflowError, resolve_workflow

    root = _quiet_with_config(
        tmp_path,
        {
            ".fr/workflows/mine.yaml": _workflow_text("from-tip"),
            ".fr/workflows/fr-debugging.yaml": _workflow_text("from-tip").replace(
                "workflow: mine", "workflow: fr-debugging"
            ),
        },
    )
    _free_plan(monkeypatch)
    assert resolve_workflow("fr-debugging", root).description != "from-tip"
    with pytest.raises(WorkflowError, match="unknown workflow shape"):
        resolve_workflow("mine", root)


def test_a_repo_strategy_comes_from_the_tip_when_enforced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification.resolve import resolve_strategy

    root = _quiet_with_config(tmp_path, {".fr/verifications/mine.yaml": _strategy_text("from-tip")})
    _edit_checkout(root, ".fr/verifications/mine.yaml", _strategy_text("from-checkout"))
    _enforced(monkeypatch)
    assert resolve_strategy("mine", root).description == "from-tip"


def test_a_repo_strategy_is_the_shipped_one_when_the_forge_answers_free_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification.resolve import StrategyError, resolve_strategy

    root = _quiet_with_config(
        tmp_path,
        {
            ".fr/verifications/mine.yaml": _strategy_text("from-tip"),
            ".fr/verifications/candidate.yaml": _strategy_text("from-tip").replace(
                "verification: mine", "verification: candidate"
            ),
        },
    )
    _free_plan(monkeypatch)
    assert resolve_strategy("candidate", root).description != "from-tip"
    with pytest.raises(StrategyError):
        resolve_strategy("mine", root)


# --- R11: the walk argv --------------------------------------------------------------------

SCEN = """#!/bin/sh
echo "$0" >> "{log}"
"""


def _scenario_manifest(scenario: list[str]) -> Any:
    from fr.verification.model import StrategyManifest

    return StrategyManifest.model_validate(
        {
            "verification": "candidate", "schema": 1, "when": "pre-merge", "driver": "agent",
            "install": ["./install.sh", "{prefix}"],
            "scenario": scenario, "source": "worktree",
        }
    )  # fmt: skip


def _walk_scenario(
    root: Path, tmp_path: Path, scenario: list[str], forge: object | None = None
) -> Path:
    """Walk one row under *scenario*; returns the log the install records its run in."""
    from types import SimpleNamespace

    from tests.unit.test_config_protection_executors import INSTALL

    installed = tmp_path / "installed"
    (root / "install.sh").write_text(INSTALL.format(sentinel=installed))
    (root / "install.sh").chmod(0o755)
    (root / "s.sh").write_text("#!/bin/sh\n")
    row = SimpleNamespace(id="r1", scenario="s.sh")
    _walk(root, forge=forge, manifest=_scenario_manifest(scenario), rows=(row,))
    return installed


@pytest.mark.parametrize("element", [".fr/scen.sh", "{repo}/.fr/scen.sh"])
def test_a_config_path_in_a_scenario_argv_runs_from_the_exported_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, element: str
) -> None:
    log = tmp_path / "scen.log"
    root = _quiet_with_config(tmp_path, {".fr/scen.sh": SCEN.format(log=log)})
    _edit_checkout(root, ".fr/scen.sh", SCEN.format(log=log).replace("$0", "checkout"))
    _enforced(monkeypatch)
    _walk_scenario(root, tmp_path, ["sh", element], forge=_Rules())
    ran = log.read_text().strip()
    assert Path(ran).name == "scen.sh" and "fr-config-tip-" in ran
    assert not Path(ran).is_relative_to(root) and not Path(ran).is_relative_to(quiet_checkout(root))


def test_a_config_path_in_an_install_argv_runs_from_the_exported_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification.model import StrategyManifest

    log = tmp_path / "ran.log"
    root = _quiet_with_config(
        tmp_path,
        {".fr/helper.sh": f'#!/bin/sh\necho "$0" >> "{log}"\n'},
    )
    (root / "install.sh").write_text(
        '#!/bin/sh\nsh "$2"\nmkdir -p "$1/bin"\nprintf "#!/bin/sh\\n" > "$1/bin/t"\n'
        'chmod +x "$1/bin/t"\necho t\n'
    )
    (root / "install.sh").chmod(0o755)
    manifest = StrategyManifest.model_validate(
        {
            "verification": "candidate", "schema": 1, "when": "pre-merge", "driver": "agent",
            "install": ["./install.sh", "{prefix}", "{repo}/.fr/helper.sh"],
            "source": "worktree",
        }
    )  # fmt: skip
    _enforced(monkeypatch)
    _walk(root, forge=_Rules(), manifest=manifest)
    assert "fr-config-tip-" in log.read_text()


@pytest.mark.parametrize("which", ["scenario", "install"])
def test_another_form_holding_a_config_segment_is_refused_before_anything_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    from fr.verification.model import StrategyManifest
    from fr.verification.walk import WalkError

    from tests.unit.test_config_protection_executors import INSTALL

    installed = tmp_path / "installed"
    root = _quiet_with_config(tmp_path, {".fr/x": "x\n"})
    (root / "install.sh").write_text(INSTALL.format(sentinel=installed))
    (root / "install.sh").chmod(0o755)
    (root / "s.sh").write_text("#!/bin/sh\n")
    body: dict[str, Any] = {
        "verification": "candidate", "schema": 1, "when": "pre-merge", "driver": "agent",
        "install": ["./install.sh", "{prefix}"], "source": "worktree",
    }  # fmt: skip
    body[which] = (
        ["./install.sh", "{prefix}", "--cfg=.fr/x"]
        if which == "install"
        else ["prog", "--cfg=.fr/x", "{scenario}"]
    )
    from types import SimpleNamespace

    _enforced(monkeypatch)
    with pytest.raises(WalkError, match=r"--cfg=\.fr/x"):
        _walk(
            root, forge=_Rules(), manifest=StrategyManifest.model_validate(body),
            rows=(SimpleNamespace(id="r1", scenario="s.sh"),),
        )  # fmt: skip
    assert not installed.exists()


def test_under_repo_the_argv_is_unchanged(tmp_path: Path) -> None:
    """Under `repo` nothing is mapped to a tip: the scenario receives `--cfg=.fr/x` and the
    checkout's own path exactly as the manifest spelled them (l-tests-r2)."""
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "x").write_text("x\n")
    args = tmp_path / "args.log"
    (root / "logger.sh").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{args}"\n')
    (root / "logger.sh").chmod(0o755)
    installed = _walk_scenario(
        root, tmp_path, ["sh", "{repo}/logger.sh", "--cfg=.fr/x", "{repo}/.fr/x"]
    )
    assert installed.exists()
    assert args.read_text().split() == ["--cfg=.fr/x", f"{root}/.fr/x"]


# --- R12: a `kind: cli` step naming `.fr/` ----------------------------------------------------

CLI_SHAPE = """
workflow: cli-fr
schema: 1
unit: run
steps:
  - id: touch
    kind: cli
    run: {run}
"""


def _advance_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: str, *, quiet: bool
) -> tuple[int, str, Path]:
    """Start `cli-fr` (one cli step running *run*) and advance it; the sentinel path."""
    import json
    import os

    from fr.artifacts.paths import KIND_DIRS
    from fr.cli import app
    from fr.isolation.hostworktree import HostWorktreeTarget
    from typer.testing import CliRunner

    from tests.unit.settings_repo import make_repo
    from tests.unit.shipped_env import defaults_root
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    repo = make_repo(tmp_path)
    if quiet:
        push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    shipped = tmp_path / "shape" / "workflows"
    shipped.mkdir(parents=True)
    sentinel = tmp_path / "ran"
    (shipped / "cli-fr.yaml").write_text(
        CLI_SHAPE.format(run=json.dumps(run.format(sentinel=sentinel)))
    )
    env = {
        **os.environ,
        "FR_REPO_ROOT": str(state.worktree),
        "FR_ISOLATION_TARGET": "worktree",
        "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(shipped, "workflows")),
    }
    started = CliRunner().invoke(app, ["run", "start", "cli-fr", "--branch", "feat/q"], env=env)
    assert started.exit_code == 0, started.output
    home = Path(os.environ["HOME"])
    cursors = [*(home / ".cache/fr/worktrees").rglob("runs/*/run.yaml")] or [
        *state.worktree.glob(f"{KIND_DIRS['run']}/*.yaml")
    ]
    (cursor,) = cursors
    run_id = yaml.safe_load(cursor.read_text())["run"]
    done = CliRunner().invoke(app, ["run", "advance", run_id], env=env)
    return done.exit_code, done.output, sentinel


SEGMENT_AS_WRITTEN = {
    "sh .fr/x.sh; touch {sentinel}": ".fr/x.sh",
    "touch {sentinel};.fr/x": ".fr/x",
    "cat <.fr/x; touch {sentinel}": ".fr/x",
    "touch {sentinel} --opt=.fr/x": "--opt=.fr/x",
}


@pytest.mark.parametrize(
    "run",
    [
        "sh .fr/x.sh; touch {sentinel}",
        "touch {sentinel};.fr/x",
        "cat <.fr/x; touch {sentinel}",
        "touch {sentinel} --opt=.fr/x",
    ],
)
def test_a_cli_step_naming_a_config_path_is_refused_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: str
) -> None:
    code, out, sentinel = _advance_cli(tmp_path, monkeypatch, run, quiet=True)
    assert code == 2, out
    assert "touch" in out and ".fr/" in out
    flat = " ".join(out.split())
    # R12 names the step AND the segment, as the command spelled it (l-errors-r3)
    assert f"holds `{SEGMENT_AS_WRITTEN[run]}`" in flat, flat
    assert not sentinel.exists()


def test_a_cli_step_naming_a_config_path_runs_under_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, out, sentinel = _advance_cli(
        # GNU touch refuses an unknown long option, so the `.fr` path rides on `echo`.
        tmp_path,
        monkeypatch,
        "touch {sentinel}; echo --opt=.fr/x",
        quiet=False,
    )
    assert code == 0 or sentinel.exists(), out
    assert sentinel.exists()


# --- review hardening (plan decision p3-guard-hardening) ------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "cd .fr && ./x",
        '".fr"/x',
        "'.fr'/x",
        "sh .FR/x",
        "cat .\\fr/x",
        "ls .fr",
        "ls;.fr;ls",
        "cat <.fr",
        "echo $(ls .fr)",
        "x --opt=.fr",
        'sh ".F"R/x',
    ],
)
def test_the_segment_matches_the_forms_a_shell_reads_as_the_directory(text: str) -> None:
    from fr.config.space import holds_segment

    assert holds_segment(text)


@pytest.mark.parametrize(
    "text", ["echo my.fr/x", "cat .fr-isolation", "ls x.fr", "cat .fr.bak", "echo hello"]
)
def test_the_segment_ignores_names_that_only_contain_it(text: str) -> None:
    from fr.config.space import holds_segment

    assert not holds_segment(text)


@pytest.mark.parametrize(
    "run",
    ["cd .fr && touch {sentinel}", "cat '.fr'/x; touch {sentinel}", "sh .FR/x; touch {sentinel}"],
)
def test_a_cli_step_spelling_the_directory_another_way_is_refused_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: str
) -> None:
    code, out, sentinel = _advance_cli(tmp_path, monkeypatch, run, quiet=True)
    assert code == 2, out
    assert not sentinel.exists()


def test_a_cli_step_naming_a_lookalike_runs_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, out, sentinel = _advance_cli(
        tmp_path, monkeypatch, "touch {sentinel}; echo my.fr/x", quiet=True
    )
    assert code == 0 and sentinel.exists(), out


@pytest.mark.parametrize("element", ["link/scen.sh", ".FR/scen.sh", "{repo}/link/scen.sh"])
def test_an_element_resolving_into_the_config_space_runs_from_the_exported_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, element: str
) -> None:
    log = tmp_path / "scen.log"
    root = _quiet_with_config(tmp_path, {".fr/scen.sh": SCEN.format(log=log)})
    (root / "link").symlink_to(".fr")  # an untracked alias of the checkout's configuration
    _enforced(monkeypatch)
    _walk_scenario(root, tmp_path, ["sh", element], forge=_Rules())
    ran = log.read_text().strip()
    assert Path(ran).name == "scen.sh" and "fr-config-tip-" in ran


def test_the_config_directory_itself_runs_from_the_exported_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "dir.log"
    root = _quiet_with_config(tmp_path, {".fr/scen.sh": "x\n"})
    _enforced(monkeypatch)
    _walk_scenario(
        root, tmp_path, ["sh", "-c", f'echo "$1" >> {log}', "x", "{repo}/.fr"], forge=_Rules()
    )
    ran = log.read_text().strip()
    assert ran.endswith("/.fr") and "fr-config-tip-" in ran


# --- review p3-r1, p3-r2, p3-r3 ---------------------------------------------------------------


def _row_walk(root: Path, tmp_path: Path, scenario: str, forge: object | None = None) -> Path:
    """Walk one row whose scenario file is *scenario* under the default scenario template;
    returns the sentinel the install touches."""
    from types import SimpleNamespace

    from fr.verification.model import StrategyManifest

    from tests.unit.test_config_protection_executors import INSTALL

    installed = tmp_path / "installed"
    (root / "install.sh").write_text(INSTALL.format(sentinel=installed))
    (root / "install.sh").chmod(0o755)
    manifest = StrategyManifest.model_validate(
        {
            "verification": "candidate", "schema": 1, "when": "pre-merge", "driver": "agent",
            "install": ["./install.sh", "{prefix}"], "source": "worktree",
        }
    )  # fmt: skip
    row = SimpleNamespace(id="r1", scenario=scenario)
    _walk(root, forge=forge, manifest=manifest, rows=(row,))
    return installed


def test_a_row_scenario_holding_a_config_segment_is_refused_before_the_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification.walk import WalkError

    root = _quiet_with_config(tmp_path, {".fr/x": "x\n"})
    (root / "sub" / ".fr").mkdir(parents=True)
    (root / "sub" / ".fr" / "s.sh").write_text("#!/bin/sh\n")
    _enforced(monkeypatch)
    with pytest.raises(WalkError, match="sub/.fr/s.sh"):
        _row_walk(root, tmp_path, "sub/.fr/s.sh", forge=_Rules())
    assert not (tmp_path / "installed").exists()


def test_a_row_scenario_resolving_into_the_config_space_asks_protection_before_the_install(
    tmp_path: Path,
) -> None:
    from fr.verification.walk import WalkError

    root = _quiet_with_config(tmp_path, {".fr/s.sh": "#!/bin/sh\n"})
    (root / "link").symlink_to(".fr")
    with pytest.raises(WalkError, match=FIX_TEXT):
        _row_walk(root, tmp_path, "link/s.sh")  # a local origin: not enforced
    assert not (tmp_path / "installed").exists()


FIX_TEXT = "protect fr-config with a ruleset requiring pull requests"


@pytest.mark.parametrize(
    "text",
    ["PATH=.fr:$PATH tool", "PATH=.fr:/usr/bin", "{a,.fr}/x", "a,.fr,b"],
)
def test_the_segment_ends_at_a_colon_comma_or_brace(text: str) -> None:
    from fr.config.space import holds_segment

    assert holds_segment(text)


def test_a_lookalike_before_a_colon_is_no_segment() -> None:
    from fr.config.space import holds_segment

    assert not holds_segment("my.fr:x") and not holds_segment("a.fr,b")


def test_an_element_through_a_link_into_the_fr_config_worktree_is_mapped_to_the_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "scen.log"
    root = _quiet_with_config(tmp_path, {".fr/scen.sh": SCEN.format(log=log)})
    (root / "alias").symlink_to(quiet_checkout(root) / ".fr")
    _enforced(monkeypatch)
    _walk_scenario(root, tmp_path, ["sh", "alias/scen.sh"], forge=_Rules())
    assert "fr-config-tip-" in log.read_text()


def test_config_relpath_maps_the_config_checkouts_own_path(tmp_path: Path) -> None:
    from fr.config.space import config_relpath

    root = _quiet_with_config(tmp_path, {".fr/scen.sh": "x\n"})
    where = quiet_checkout(root) / ".fr" / "scen.sh"
    assert config_relpath(str(where), root) == ".fr/scen.sh"
