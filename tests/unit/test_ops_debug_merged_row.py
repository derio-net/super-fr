"""`fr ops prove` for a debug run under the `repo` placement, on a row that is merged on the
default branch (spec 2026-12-batch-premerge-ops-coverage R7, R10), through the CLI, in a clone of a
local bare origin."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.ops_unit_support import (
    OPS_ENV,
    PROFILES,
    commit,
    debug_run,
    invoke,
    ok,
    operator,
    workspace,
)
from tests.unit.settings_repo import git, make_repo

__all__ = ["operator"]

RUN = "2026-12-bug"
OP = {"id": "enable", "phase": "pre-merge", "summary": "Enable the flag", "check": "proof",
      "rows": ["live"]}  # fmt: skip


def _fragment(feature: str) -> dict[str, str]:
    row = {"id": "live", "capability": "c", "acceptance": "it holds", "status": "walk-owed",
           "origin": [f"spec:{feature}#R1"], "verify": "prerelease"}  # fmt: skip
    data = {"schema_version": 2, "feature": feature, "repo": "derio-net/super-fr", "rows": [row]}
    return {f"{FRAGMENTS_REL}/{feature}.yaml": yaml.safe_dump(data, sort_keys=False)}


@pytest.fixture
def primary(tmp_path: Path, operator: None) -> Path:
    root = make_repo(tmp_path)
    commit(root, {".fr/profiles.yaml": PROFILES, "app.txt": "broken\n"})
    git(root, "push", "-q", "origin", "main")
    return root


def _land(primary: Path, files: dict[str, str]) -> None:
    commit(primary, files, "a feature merged")
    git(primary, "push", "-q", "origin", "main")


def _deliver(ws: Path) -> None:
    """The branch as the fix's delivery leaves it: its run pinned and pushed, its op trusted."""
    git(ws, "push", "-q", "-u", "origin", "HEAD")
    debug_run(ws, RUN, OP)
    commit(ws, {}, "chore(fr): the run")
    git(ws, "push", "-q", "origin", "HEAD")
    ok(ws, "ops", "trust", "--run", RUN)


def _prove(ws: Path) -> Any:
    return invoke(ws, "ops", "prove", "enable", "--run", RUN, "--note", "it is on", env=OPS_ENV)


def _walks(ws: Path) -> list[tuple[str, str]]:
    """`(fragment, evidence)` of each walk the branch's fragments amend the row with."""
    return [
        (path.stem, a["walk"]["evidence"])
        for path in sorted((ws / FRAGMENTS_REL).glob("*.yaml"))
        for a in yaml.safe_load(path.read_text()).get("amendments") or []
        if a.get("walk")
    ]


def _proved(ws: Path, fragment: str) -> None:
    done = _prove(ws)
    assert done.exit_code == 0, (done.output, done.exception)
    assert _walks(ws) == [(fragment, "ops: enable (op-enable-1)")]
    files = {Path(f).name for f in git(ws, "show", "--name-only", "--format=", "HEAD").split()}
    assert files == {"bug.md", f"{fragment}.yaml"}  # the entry and the walk, one commit
    assert git(ws, "status", "--porcelain").strip() == ""


def test_a_merged_row_is_walked_in_the_fragment_of_the_branch_that_amends_it(
    primary: Path,
) -> None:
    _land(primary, _fragment("2026-11-earlier"))
    ws = workspace(primary, "fix/bug")
    commit(ws, {"app.txt": "fixed\n"}, "fix: the bug")
    ok(ws, "acceptance", "amend", "--id", "live", "--op", "set-status", "--status", "walk-owed",
       "--notes", "owed again", "--why", "the fix changes it",
       "--feature", "2026-12-fix")  # fmt: skip
    _deliver(ws)
    _proved(ws, "2026-12-fix")


@pytest.mark.parametrize("main_merged_back", [False, True])
def test_a_merged_row_nothing_amends_refuses_and_the_printed_command_clears_it(
    primary: Path, main_merged_back: bool
) -> None:
    """The branch added the row and pinned its op; then the row landed on the default branch
    alone. A walk is an amendment now, and no fragment of the branch amends the row."""
    ws = workspace(primary, "fix/bug")
    row = _fragment("2026-12-fix")
    commit(ws, {"app.txt": "fixed\n", **row}, "fix: the bug")
    _deliver(ws)
    _land(primary, row)
    git(ws, "fetch", "-q", "origin")
    if main_merged_back:
        git(ws, "merge", "-q", "--no-edit", "origin/main")
        ok(ws, "ops", "trust", "--run", RUN)
    head = git(ws, "rev-parse", "HEAD")

    refused = _prove(ws)

    assert refused.exit_code == 2 and "nothing ran" in refused.output, refused.output
    assert git(ws, "rev-parse", "HEAD") == head
    assert git(ws, "status", "--porcelain").strip() == ""
    (command,) = re.findall(r"`fr (acceptance amend [^`]+)`", refused.output)
    ok(ws, *shlex.split(command))
    _proved(ws, RUN)
