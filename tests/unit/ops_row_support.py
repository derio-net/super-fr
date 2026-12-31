"""A planned run whose pre-merge ops name acceptance rows, under the `repo` placement: what
`fr ops prove`, `attest` and `apply` bind a proof to and walk (spec
2026-12-batch-premerge-ops-coverage R10, R11, R15)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.run.model import save_run_state
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_ops_coverage import PLAN_REL, SPEC, SPEC_REL, _planned

cli = CliRunner()
FRAGMENT = FRAGMENTS_REL + "/2026-12-01-walk.yaml"
OPS = """schema_version: 4
ops:
  - id: walk-live
    summary: Walk the live row
    phase: pre-merge
    check: proof
    rows: [live]
  - id: plain
    summary: no row
    phase: pre-merge
    check: proof
"""


class Prompt:
    def __init__(self) -> None:
        self.terminal, self.answer = True, True
        self.asked: list[str] = []

    def has_terminal(self) -> bool:
        return self.terminal

    def confirm(self, text: str) -> bool:
        self.asked.append(text)
        return self.answer


def commit(root: Path, message: str = "change") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)


def trust(root: Path) -> None:
    from fr.ops.load import load_ops, load_ops_config
    from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest

    tree = head_tree(root)
    fp = fingerprint(
        load_ops(root / PLAN_REL, root).ops,
        load_ops_config(root),
        root,
        code_tree=tree_digest(tree),
    )
    grant_trust(root, Path(PLAN_REL).name, fp, tree=tree)
    commit(root, "trust")  # the grant's audit line, as `fr ops trust` commits it


def write_ops(root: Path, text: str) -> None:
    """*text* as the plan's ops, committed and trusted."""
    (root / PLAN_REL / "ops.yaml").write_text(text)
    commit(root, "ops")
    trust(root)


def rows(root: Path) -> dict[str, dict[str, Any]]:
    """The fragment's rows by id, as written."""
    data = yaml.safe_load((root / FRAGMENT).read_text())
    return {r["id"]: r for r in data.get("rows") or []}


def journal(root: Path) -> str:
    return "".join(p.read_text() for p in (root / ARTIFACT_ROOT / "journals").rglob("*.md"))


def ops(*args: str) -> Any:
    return cli.invoke(app, ["ops", *args, "--plan", PLAN_REL])


@pytest.fixture
def prompt(monkeypatch: pytest.MonkeyPatch) -> Prompt:
    p = Prompt()
    monkeypatch.setattr("fr.commands.ops_cmd._prompt", lambda: p)
    return p


@pytest.fixture
def planned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prompt: Prompt) -> Path:
    """A clone on `feat/walk` holding run r1, its spec, its `prerelease` row `live` and its
    plan with `OPS`, all committed and trusted, inside an ops profile."""
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    from fr.plan_ops import PhaseSpec, create
    from fr.version_floor import CEILING_VERSION

    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "feat/walk")
    monkeypatch.chdir(root)
    (root / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / SPEC_REL).write_text(SPEC)
    create(
        repo_root=root,
        slug=Path(PLAN_REL).name,
        spec=SPEC_REL,
        target_repo="o/r",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="One",
                tag="agentic",
                tasks=({"number": 1, "title": "t", "steps": [{"id": "P1.T1.S1", "text": "s"}]},),
            )
        ],  # fmt: skip
        prose="# walk\n",
    )
    save_run_state(root, _planned(root, OPS))
    commit(root, "run r1")
    git(root, "push", "-q", "-u", "origin", "feat/walk")
    trust(root)
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    return root


__all__ = ["FRAGMENT", "OPS", "PLAN_REL", "SPEC", "SPEC_REL", "planned", "prompt"]
