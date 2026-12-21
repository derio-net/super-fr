"""A real fr-goal run in a real linked worktree, walked to `implement`, for
the step-record tests (spec 2026-09-25 §7 items 10-13).

The walk reuses the integration suite's own helpers, so the run these tests
resolve records against is the one the shipped shape actually produces.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.version_floor import CEILING_VERSION

from tests.integration.test_fr_goal_shape import (
    _drive_to_implement,
    _fr,
    _workspace,
)
from tests.unit import fixture_templates

__all__ = [
    "LAST_BRIEF",
    "RUN",
    "SLUG",
    "commit_all",
    "fr",
    "git",
    "head",
    "implement_record",
    "issued_ticket",
    "keep_suite_log_out",
    "reissue",
    "resolve_empty_lens_review",
    "snapshot",
    "started_run",
    "write_record",
]

RUN = "r1"
LAST_BRIEF: dict[str, object] = {}
"""The `implement-phase phase/1` brief the last `started_run` printed."""
SLUG = "2026-09-25-rec"
PLAN_REL = f"{ARTIFACT_ROOT}/plans/{SLUG}"
SEEDED_ROW = "req-r1"
"""The matrix row `requirements_support.seed_requirements` writes."""
fr = _fr


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


def head(root: Path) -> str:
    return git(root, "rev-parse", "HEAD").strip()


def commit_all(root: Path, message: str = "work") -> None:
    """Commit whatever is dirty — nothing, when fr already committed its own."""
    git(root, "add", "-A")
    if git(root, "status", "--porcelain").strip():
        git(root, "commit", "-qm", message, "--no-verify")


def suite_ran_last(root: Path, log: str = "suite.log") -> None:
    """The suite log as if the suite ran after every change the test made to the
    tree: deliver refuses a fresh log older than any code path (gh#1454)."""
    newest = max(p.lstat().st_mtime for p in [root, *root.rglob("*")] if ".git" not in p.parts)
    os.utime(root / log, (newest + 5, newest + 5))


def snapshot(root: Path) -> dict[str, str]:
    """sha256 of every file outside `.git` — what "nothing changed" means."""
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if ".git" in p.relative_to(root).parts or not p.is_file():
            continue
        out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _plan(root: Path) -> None:
    """One agentic phase: T1 ran red → green with no refactor step (the
    refactor gate's case), T2 is a single step (exempt)."""
    from fr.plan_ops import PhaseSpec, create

    create(
        repo_root=root,
        slug=SLUG,
        spec="docs/spec.md",
        target_repo="derio-net/super-fr",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="Phase 1",
                tasks=(
                    {
                        "number": 1,
                        "title": "t1",
                        "steps": [
                            {"id": "P1.T1.S1", "text": "RED: write the test"},
                            {"id": "P1.T1.S2", "text": "GREEN: make it pass"},
                        ],
                    },
                    {
                        "number": 2,
                        "title": "t2",
                        "steps": [{"id": "P1.T2.S1", "text": "Run the checks"}],
                    },
                ),
                skeleton=True,
                # The row `seed_requirements` writes (citing R1), so the
                # run-walk's plan-review exercises the sizing gate's normal
                # floor path (2026-09-28 phase-sizing §B, review r7).
                acceptance=(SEEDED_ROW,),
            )
        ],
        prose="# rec\n",
    )
    # One agentic phase that is also the skeleton: the operator override the
    # skeleton gate names, so plan-review (which EXECUTES self-review) passes.
    from datetime import datetime

    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    append_journal_entry(
        journal_path(root, "spec", "spec"),
        "spec",
        JournalEntry(
            kind="decision",
            scope="spec",
            id=f"skeleton-override-{SLUG}",
            created=datetime.now().replace(microsecond=0).isoformat(),
            title="too small to smoke separately",
            body="one phase",
        ),
    )


def _build_started_run(
    directory: Path, *, branch: str = "feat/rec", verification: str = ""
) -> dict[str, object]:
    """Build the template: a workspace whose run `r1` has just briefed
    `implement-phase phase/1`; returns that brief."""
    root = _workspace(directory, branch)
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "spec.md").write_text(
        "# spec\n\n## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n"
        "|------|------|------|------------|\n"
        + (f"\n## Verification\n\n{verification}\n" if verification else "")
    )
    _plan(root)
    commit_all(root, "spec and plan")
    # plan-review's advance goes on to brief implement-phase phase/1 (R5).
    brief = _drive_to_implement(root, RUN, branch, "docs/spec.md", PLAN_REL)
    assert (brief["step"], brief["item"]) == ("implement-phase", "phase/1"), brief
    commit_all(root, "cursor")
    # the self-check: a template built wrong fails here, naming itself (review p2-r1)
    from fr.run import units
    from fr.run.model import load_run_state

    state = load_run_state(root, RUN)
    assert units.last_attempt(state, "phase/1/implement-phase") is not None, "not briefed"
    assert git(root, "status", "--porcelain").strip() == "", "the template tree is dirty"
    return brief


def started_run(tmp_path: Path) -> Path:
    """A workspace whose run `r1` has just briefed `implement-phase phase/1`: an
    independent copy of the worker's template (`fixture_templates`, spec
    2026-11-19-local-suite-cost §3.B), with `LAST_BRIEF` set to its brief."""
    brief = fixture_templates.current().copy("started_run", _build_started_run, tmp_path)
    LAST_BRIEF.clear()
    LAST_BRIEF.update(brief)
    return tmp_path / "workspace"


def implement_record(**overrides: object) -> dict[str, object]:
    from fr.record.model import RECORD_SCHEMA_VERSION

    record: dict[str, object] = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": RUN,
        "step": "implement-phase",
        "item": "phase/1",
        "outcome": "done",
        "ticks": ["P1.T1.S1", "P1.T1.S2", "P1.T2.S1"],
        "refactor": {"P1.T1": "none: one function, nothing to extract"},
        "journal": [
            {"kind": "decision", "id": "d-p1", "title": "kept it flat", "body": "why"},
            {
                "kind": "finding",
                "id": "p1-f1",
                "title": "edge case",
                "body": "b",
                "review_scope": "in",
            },
        ],
        "resolves": [{"id": "p1-f1", "state": "fixed", "body": "covered by a test"}],
    }
    record.update(overrides)
    return {k: v for k, v in record.items() if v is not None}


def issued_ticket(root: Path, owner: str, key: str | None = None) -> str | None:
    """The ticket of *owner*'s open attempt at *key* (`step/<owner>` by default): a record
    for a reissued unit names it (spec 2026-12-batch-workflow-solo §C, R5)."""
    from fr.run import units
    from fr.run.model import load_run_state

    record = load_run_state(root, RUN).steps[owner]
    attempt = units.open_attempt(record, key or f"step/{owner}")
    return attempt.ticket.id if attempt and attempt.ticket else None


def keep_suite_log_out(root: Path, log: str = "suite.log") -> None:
    """The suite log is the suite's output, never committed code: keep `commit_all` from
    sweeping it into the code tree an open attempt was issued for (spec
    2026-12-batch-workflow-solo §C: an issued attempt's code tree is immutable)."""
    exclude = Path(git(root, "rev-parse", "--git-path", "info/exclude").strip())
    exclude = exclude if exclude.is_absolute() else root / exclude
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with exclude.open("a") as f:
        f.write(f"/{log}\n")


def reissue(root: Path) -> None:
    """Abandon the open attempt and brief it again over what the test changed under it: an
    issued attempt's inputs and code tree are immutable, so a change made while it was open
    is taken up by a new ticket (spec 2026-12-batch-workflow-solo §A, §C)."""
    out = fr(root, ["run", "advance", RUN, "--redispatch"])
    assert out.exit_code == 0, out.output
    commit_all(root, "reissued")


def write_record(root: Path, data: dict[str, object], name: str | None = None) -> Path:
    step = str(data.get("step", "implement-phase"))
    item = data.get("item")
    name = name or (f"{step}__{str(item).replace('/', '-')}" if item else step)
    path = root / ARTIFACT_ROOT / "runs" / f"{RUN}.records" / f"{name}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path


def resolve_empty_lens_review(root: Path) -> None:
    """Resolve the shipped `lens-review` with an empty lens set — no reviewer, no
    review (spec 2026-11-12-review-lenses R11) — through its record, which
    advances to brief `deliver`."""
    record = write_record(
        root, {"schema_version": _record_version(), "run": RUN, "step": "lens-review",
               "outcome": "done"},
    )  # fmt: skip
    commit_all(root, "lens-review record")
    out = fr(root, ["run", "resolve", RUN, "--step", "lens-review", "--record", str(record)])
    assert out.exit_code == 0, out.output


def _record_version() -> int:
    from fr.record.model import RECORD_SCHEMA_VERSION

    return RECORD_SCHEMA_VERSION
