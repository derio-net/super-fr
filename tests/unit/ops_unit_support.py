"""The ops-pre unit over real checkouts (spec 2026-12-batch-premerge-ops-coverage R10, R14, R21):
a clone of a local bare origin, the feature's and the ops workspace as `fr isolation up` makes
them, the artifact branch, the stages and every `fr` command they call. Only the forge (the PR,
its checks and labels, the rules of `fr-config`) and the operator's answers are fakes.

`isolated_fr` stands for `run_this_fr`: the same command in this process, in the same checkout,
so the fakes hold in it. For `fr isolation exec … -- fr …` that checkout is the workspace, and the
environment the one an ops container has: `FR_PROFILE` and container evidence."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.config import protection
from fr.ops.gate import Gate, GateTarget, HostGateState
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_ops_gate import REPO, FakeForge, FakePrompt, auto_remote

RULES = Path(__file__).resolve().parents[1] / "fixtures" / "github_rest" / "rules"
SWITCH = "schema: 4\nplacement: quiet\nforge: {labels: on, comments: on}\n"
PROFILES = "profiles:\n  ops: {purpose: operate, ops: true}\n"


class ConfigRules:
    """The forge's rules of `fr-config`: an approved pull request."""

    def branch_rules(self, repo: str, branch: str) -> Any:
        return json.loads((RULES / "pull-request-approved-dismiss-stale.json").read_text())


def commit(repo: Path, files: dict[str, str], message: str = "change") -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def invoke(cwd: Path, *args: str, env: dict[str, str] | None = None) -> Any:
    """This `fr` in *cwd*, in this process."""
    here = Path.cwd()
    os.chdir(cwd)
    protection.forget()  # what a process of its own would not have cached
    try:
        return CliRunner().invoke(app, list(args), env=env)
    finally:
        os.chdir(here)


def ok(cwd: Path, *args: str) -> str:
    done = invoke(cwd, *args)
    assert done.exit_code == 0, (args, done.output, done.exception)
    return str(done.output)


OPS_ENV = {"FR_PROFILE": "ops", "KUBERNETES_SERVICE_HOST": "1"}


def isolated_fr(args: Sequence[str], cwd: Path, *, terminal: bool = False) -> tuple[int, str]:
    args = list(args)
    env = None
    if args[:2] == ["isolation", "exec"]:
        from fr.isolation.types import load_state

        state = load_state(Path(args[args.index("--repo") + 1]), args[args.index("--branch") + 1])
        assert state is not None
        inner = args[args.index("--") + 1 :]
        assert inner[0] == "fr"
        args, cwd, env = inner[1:], Path(state.worktree), OPS_ENV
    done = invoke(cwd, *args, env=env)
    if done.exception is not None and not isinstance(done.exception, SystemExit):
        raise done.exception
    print(done.stderr, end="")  # what the operator reads on the terminal
    return done.exit_code, done.stdout


@pytest.fixture
def operator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The operator's machine: a home and stores of its own, host worktrees, the terminal
    answered yes, and the forge that protects `fr-config`."""
    from fr.commands import ops_cmd

    from tests.unit.test_ops_run_source import Prompt

    for name in ("home", "trust", "gate"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / "gate"))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(ops_cmd, "_prompt", Prompt)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: True)
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    monkeypatch.setattr("fr.triage.gitseam.run_this_fr", isolated_fr)
    monkeypatch.setattr(protection, "_origin_slug", lambda root: REPO)
    monkeypatch.setattr(protection, "_default_client", lambda space: ConfigRules())


def workspace(primary: Path, branch: str) -> Path:
    from fr.isolation.hostworktree import HostWorktreeTarget

    return Path(HostWorktreeTarget(primary).up(profile=None, branch=branch).worktree)


def quiet_repo(tmp_path: Path) -> Path:
    """A clone on main of an origin whose `fr` and `fr-config` branches make it quiet, with an
    ops profile declared."""
    root = make_repo(tmp_path)
    for branch, files in (
        ("fr", {"settings.yaml": SWITCH}),
        ("fr-config", {".fr/settings.yaml": SWITCH, ".fr/profiles.yaml": PROFILES}),
    ):
        git(root, "checkout", "-q", "--orphan", branch)
        git(root, "rm", "-rfq", ".")
        commit(root, files, branch)
        git(root, "push", "-q", "origin", branch)
        git(root, "checkout", "-q", "main")
        git(root, "branch", "-q", "-D", branch)
    return root


def debug_run(ws: Path, run: str, op: dict[str, Any] | None = None, **declared: Any) -> None:
    """Debug run *run* of the workspace *ws*'s branch, its fix pushed, with *op* its one declared
    operation and *declared* the other keys of its declaration, pinned and reviewed: its cursor,
    its declaration and its debug journal `bug`."""
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import outside_repo
    from fr.journal.model import JournalEntry, append_journal_entry
    from fr.run.followup import declaration_path
    from fr.run.tickets import execution
    from fr.workflow.resolve import resolve_workflow

    from tests.unit.test_triage_planless_debug import accept

    space = outside_repo(ws) or "repo"
    layout = layout_for(ws)
    slug = "bug" if space == "repo" else f"{run}--bug"
    journal = layout.path("journal-debug", slug)
    at = "2026-12-01T00:00:00+00:00"
    entry = JournalEntry(kind="root-cause", scope="debug", id="cause", created=at,
                         title="cause", body="x")  # fmt: skip
    journal.parent.mkdir(parents=True, exist_ok=True)
    append_journal_entry(journal, slug, entry)
    work = {"schema_version": 2, **({"ops": [op]} if op else {}), **declared}
    declaration = yaml.safe_dump(work, sort_keys=False)
    doc: dict[str, Any] = {
        "run": run,
        "branch": git(ws, "symbolic-ref", "--short", "HEAD").strip(),
        "cursor": "deliver",
        "started": at,
        "steps": {
            "debug": {"state": "done", "emitted": {"debug": layout.name_of(journal)}},
            "review": {"state": "done"},
            "deliver": {"state": "done"},
        },
    }
    accept(doc, ws, declaration, execution(resolve_workflow("fr-debugging", ws)), space=space)
    for path, text in (
        (layout.path("run", run), yaml.safe_dump(doc)),
        (declaration_path(layout, run), declaration),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class Answers(FakePrompt):
    """Says yes, unless the question starts with one of *refused*; *during* runs once, while the
    operator reads the first question that starts with *when*."""

    def __init__(
        self, *refused: str, when: str = "", during: Callable[[], object] | None = None
    ) -> None:
        super().__init__()
        self.refused, self.when, self.during = refused, when, during

    def confirm(self, text: str) -> bool:
        if self.during is not None and text.startswith(self.when):
            act, self.during = self.during, None
            act()
        return super().confirm(text) and not text.startswith(self.refused or ("\0",))


def pr_forge(primary: Path, branch: str) -> FakeForge:
    """The forge with *branch*'s pushed head as its open PR #5."""
    forge = FakeForge(queue_lands=False)
    head = git(primary, "ls-remote", "origin", f"refs/heads/{branch}").split()[0]
    forge.pr.update(head_oid=head, head_ref=branch, labels=["gate:ops-pre"])
    return forge


def publish(ws: Path, run: str, forge: FakeForge) -> None:
    """The obligations marker that delivery posts on the PR, for the run's ops as they are."""
    from fr.artifacts.layout import layout_for
    from fr.run.model import parse_run_state
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import owed_marker, run_owed

    state = parse_run_state(layout_for(ws, read_only=True).path("run", run).read_text())
    owed = run_owed(ws, state, run_exit(ws, state).gates)
    assert owed is not None and owed.pre
    forge.comment_pr(REPO, 5, owed_marker(owed))


def gate_of(
    primary: Path, run: str, forge: FakeForge, prompt: FakePrompt
) -> tuple[Gate, list[str]]:
    """The gate as `fr ops gate --run <run>` builds it in the base clone, and what it says."""
    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.ops.gate import gate_state_path
    from fr.ops.placement import locate_run
    from fr.ops.source import run_source
    from fr.run.followup import is_debug

    protection.forget()
    found = locate_run(primary, run, None)
    emitted = {k: v for r in found.state.steps.values() for k, v in (r.emitted or {}).items()}
    target = GateTarget(
        run=found.state, repo=REPO, pr=5, plan_rel=emitted.get("plan"), profile="ops",
        primary=primary, placement=found.placement, owner_branch=found.feature_branch,
        feature_root=found.feature_root,
        debug_journal=run_source(primary, run, state=found.state).journal_name
        if is_debug(found.state) else None,
    )  # fmt: skip
    said: list[str] = []
    state = HostGateState(gate_state_path(primary, run))
    gate = Gate(target, HostCheckout(primary), forge, prompt, said.append, state, auto_remote())
    return gate, said


def elsewhere(tmp_path: Path) -> Path:
    """Another machine's clone of the artifact branch."""
    clone = tmp_path / "elsewhere"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(clone))
    git(clone, "config", "user.name", "elsewhere")
    git(clone, "config", "user.email", "elsewhere@example.invalid")
    return clone
