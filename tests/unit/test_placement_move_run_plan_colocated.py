"""Whose a run's live plan and plan journal are, when `fr placement move` reads the default
branch (cut-over, 2026-12-11).

A run's cursor names its branch, and a live plan that the run names is that branch's, with its
plan journal: every reader that finds a run's plan beside its cursor found none while the plan
went with its spec alone. What no branch owns is grouped by its spec. A plan no run names, an
archived plan, and a plan two branches' runs name are their spec's. Which of these parts are one
feature is for `fr.placement.join` to say (`test_placement_move_clean.py`)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.placement import move_tree
from fr.placement.move_git import MoveError

ROOT = paths.ARTIFACT_ROOT


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=fr-test", "-c", "user.email=fr-test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return root


def _owners(root: Path) -> dict[str, str]:
    """repo-layout path -> the branch of the part it was read into, or the part's own name."""
    commit = _git(root, "rev-parse", "origin/main")
    source = move_tree.read(root, commit, "main", emit=lambda _line: None)
    return {rel: part.branch or part.id for part in source.parts for rel in part.files}


def _cursor(run: str, branch: str, plan: str | None) -> str:
    text = f"run: {run}\nbranch: {branch}\n"
    if plan is not None:
        text += f"steps:\n  plan:\n    state: done\n    emitted:\n      plan: {plan}\n"
    return text


def _plan(slug: str, spec: str) -> dict[str, str]:
    return {
        f"{ROOT}/plans/{slug}/_meta.yaml": f"spec: {ROOT}/specs/{spec}-design.md\n",
        f"{ROOT}/plans/{slug}/01.yaml": "phase: 1\n",
        f"{ROOT}/journals/plans/{slug}.md": f"# {slug}\n",
    }


def _spec(spec: str) -> dict[str, str]:
    return {
        f"{ROOT}/specs/{spec}-design.md": f"# {spec}\n",
        f"{ROOT}/journals/specs/{spec}.md": f"# {spec}\n",
    }


def test_a_live_plan_a_run_names_joins_the_runs_feature_root(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            **_spec("2026-01-01-alpha"),
            **_plan("2026-01-02-alpha-plan", "2026-01-01-alpha"),
            f"{ROOT}/runs/r-alpha.yaml": _cursor(
                "r-alpha", "feat/alpha", f"{ROOT}/plans/2026-01-02-alpha-plan"
            ),
        },
    )
    owners = _owners(root)
    assert owners[f"{ROOT}/runs/r-alpha.yaml"] == "feat/alpha"
    assert owners[f"{ROOT}/plans/2026-01-02-alpha-plan/_meta.yaml"] == "feat/alpha"
    assert owners[f"{ROOT}/plans/2026-01-02-alpha-plan/01.yaml"] == "feat/alpha"
    assert owners[f"{ROOT}/journals/plans/2026-01-02-alpha-plan.md"] == "feat/alpha"
    # the spec and its journal are no branch's: `join` puts them beside the run
    assert owners[f"{ROOT}/specs/2026-01-01-alpha-design.md"] == "2026-01-01-alpha"
    assert owners[f"{ROOT}/journals/specs/2026-01-01-alpha.md"] == "2026-01-01-alpha"


def test_a_plan_named_with_a_trailing_slash_or_the_old_root_still_joins(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            **_spec("2026-01-01-alpha"),
            **_plan("2026-01-02-alpha-plan", "2026-01-01-alpha"),
            f"{ROOT}/runs/r-alpha.yaml": _cursor(
                "r-alpha", "feat/alpha", "docs/superpowers/plans/2026-01-02-alpha-plan/"
            ),
        },
    )
    assert _owners(root)[f"{ROOT}/plans/2026-01-02-alpha-plan/_meta.yaml"] == "feat/alpha"


def test_a_plan_no_run_names_keeps_its_spec_root(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            **_spec("2026-01-01-alpha"),
            **_plan("2026-01-02-alpha-plan", "2026-01-01-alpha"),
            f"{ROOT}/runs/r-other.yaml": _cursor("r-other", "feat/other", None),
        },
    )
    owners = _owners(root)
    assert owners[f"{ROOT}/plans/2026-01-02-alpha-plan/_meta.yaml"] == "2026-01-01-alpha"
    assert owners[f"{ROOT}/journals/plans/2026-01-02-alpha-plan.md"] == "2026-01-01-alpha"


def test_a_plan_two_branches_name_keeps_its_spec_root(tmp_path: Path) -> None:
    plan = f"{ROOT}/plans/2026-01-02-alpha-plan"
    root = _repo(
        tmp_path,
        {
            **_spec("2026-01-01-alpha"),
            **_plan("2026-01-02-alpha-plan", "2026-01-01-alpha"),
            f"{ROOT}/runs/r-a.yaml": _cursor("r-a", "feat/a", plan),
            f"{ROOT}/runs/r-b.yaml": _cursor("r-b", "feat/b", plan),
        },
    )
    assert _owners(root)[f"{plan}/_meta.yaml"] == "2026-01-01-alpha"


def test_an_archived_plan_keeps_its_spec_root(tmp_path: Path) -> None:
    archived = f"{ROOT}/implemented/plans/2026-01-02-alpha-plan"
    root = _repo(
        tmp_path,
        {
            f"{ROOT}/implemented/specs/2026-01-01-alpha-design.md": "# alpha\n",
            f"{archived}/_meta.yaml": f"spec: {ROOT}/specs/2026-01-01-alpha-design.md\n",
            f"{ROOT}/implemented/runs/r-alpha.yaml": _cursor("r-alpha", "feat/alpha", archived),
        },
    )
    # an archived feature is written at live paths, so find the plan by its name
    held = {
        owner
        for rel, owner in _owners(root).items()
        if rel.endswith("2026-01-02-alpha-plan/_meta.yaml")
    }
    assert held == {"2026-01-01-alpha"}


@pytest.mark.parametrize(
    ("rel", "text"),
    [
        (f"{ROOT}/plans/2026-01-02-alpha-plan/_meta.yaml", "spec: [\n"),
        (f"{ROOT}/runs/r-1.yaml", "run: r-1\nbranch: [\n"),
        (f"{ROOT}/runs/r-1.yaml", b"branch: feat/x\n\xff\n"),
    ],
    ids=["plan", "cursor", "not utf-8"],
)
def test_a_plan_or_cursor_that_cannot_be_read_is_refused_by_path(
    tmp_path: Path, rel: str, text: str | bytes
) -> None:
    """Read as naming nothing, its files would go to another feature (lens l-errors-r2)."""
    root = _repo(tmp_path, {**_spec("2026-01-01-alpha"),
                            **_plan("2026-01-02-alpha-plan", "2026-01-01-alpha")})  # fmt: skip
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(text if isinstance(text, bytes) else text.encode())
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "broken")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    with pytest.raises(MoveError, match="cannot be read") as refused:
        _owners(root)
    assert rel in str(refused.value)
