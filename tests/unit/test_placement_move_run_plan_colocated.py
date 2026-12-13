"""A run's live plan and plan journal move into the run's own feature root (cut-over,
2026-12-11).

`fr placement move` gave a run's cursor to the run's branch (`features/<branch id>`) and
its plan, plan journal and spec to `moved/<spec slug>`. Every reader that finds a run's
plan beside its cursor then found none: the DevOps gate of the run doing the cut-over
read `features/feat__quiet-cutover/docs/fr/plans/<slug>`, which did not exist, while the
plan sat in `features/moved__<spec slug>`. A live plan a run names now joins that run's
feature root, with its plan journal; the spec, spec journal and fragment stay in
`moved/<spec slug>`, as `fr run adopt` leaves them when it re-homes a plan. A plan no run
names, an archived plan, and a plan two branches' runs name keep the old rule."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_bookkeeping
from fr.placement import move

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
    """repo-layout path -> the owner branch of the feature root it was put in."""
    out: dict[str, str] = {}
    for group in move._repo_groups(root, "origin/main", emit=lambda _line: None):
        for rel in group.files:
            if not is_bookkeeping(rel):
                out[rel] = group.owner
    return out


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
    # the spec, its journal stay where `fr run adopt` leaves them
    assert owners[f"{ROOT}/specs/2026-01-01-alpha-design.md"] == "moved/2026-01-01-alpha"
    assert owners[f"{ROOT}/journals/specs/2026-01-01-alpha.md"] == "moved/2026-01-01-alpha"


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
    assert owners[f"{ROOT}/plans/2026-01-02-alpha-plan/_meta.yaml"] == "moved/2026-01-01-alpha"
    assert owners[f"{ROOT}/journals/plans/2026-01-02-alpha-plan.md"] == "moved/2026-01-01-alpha"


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
    assert _owners(root)[f"{plan}/_meta.yaml"] == "moved/2026-01-01-alpha"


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
    assert held == {"moved/2026-01-01-alpha"}
