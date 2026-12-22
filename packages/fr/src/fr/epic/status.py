"""`fr epic status`: four facts per sub-feature, derived on every read and stored nowhere
(spec 2026-11-29-epics-architect R11): the issue's state, the spec that names it, its plan
and its run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.layout import Layout, layout_for
from fr.epic.check import load_epic
from fr.epic.ready import IssueStates, OfflineIssues
from fr.epic.speclink import spec_name, specs_naming

NO_STATE = "—"
"""Printed where the issue's state was not read (`--offline`)."""


@dataclass(frozen=True)
class SubStatus:
    id: str
    slug: str
    issue: str
    """`open`, `closed`, `unreadable`, `no issue`, or `—` when the forge was not read."""
    spec: str | None
    """The file name of the spec that names the sub-feature, live or archived."""
    archived: bool
    plan: str | None
    run: str | None


@dataclass(frozen=True)
class EpicStatus:
    rows: list[SubStatus]
    """One per sub-feature, in table order."""
    unreadable: list[str]
    """Each run cursor fr could not read, with why. It cannot say which sub-feature the run
    is for, so a row with no run may be that run's."""


def _issue_text(ref: str | None, issues: IssueStates) -> str:
    if ref is None:
        return "no issue"
    if isinstance(issues, OfflineIssues):
        return NO_STATE
    return issues.state(ref) or "unreadable"


def _plans(spec: Path) -> str | None:
    from fr.spec import parse_spec

    names = [p.name for p in parse_spec(spec).plans if p.name and p.name != "—"]
    return ", ".join(names) or None


def _run_specs(layout: Layout) -> tuple[list[tuple[str, str]], list[str]]:
    """`(run id, spec name)` for every run cursor, live and archived, that recorded one; and
    each cursor that cannot be read, with why."""
    found: list[tuple[str, str]] = []
    unreadable: list[str] = []
    for feature in layout.features():
        for kind in ("run", "run-archived"):
            for run, cursor in layout.held(kind, feature=feature.id).items():
                try:
                    data: Any = yaml.safe_load(cursor.read_text())
                except (yaml.YAMLError, OSError, UnicodeError) as e:
                    unreadable.append(f"{run} ({cursor}): {' '.join(str(e).split())}")
                    continue
                steps = data.get("steps") if isinstance(data, dict) else None
                if not isinstance(steps, dict):
                    unreadable.append(f"{run} ({cursor}): it holds no `steps` mapping")
                    continue
                for step in steps.values():
                    emitted = step.get("emitted") if isinstance(step, dict) else None
                    spec = emitted.get("spec") if isinstance(emitted, dict) else None
                    if isinstance(spec, str):
                        at = Path(spec) if layout.archives else layout.emitted(
                            spec, feature=feature.id
                        )  # fmt: skip
                        found.append((run, spec_name(layout, at)))
    return found, unreadable


def _run_of(spec: str | None, runs: list[tuple[str, str]]) -> str | None:
    ids = sorted({run for run, name in runs if name == spec})
    return ", ".join(ids) or None


def status(root: Path, slug: str, issues: IssueStates) -> EpicStatus:
    """The sub-features of epic *slug* and the run cursors that could not be read. Writes
    nothing."""
    epic = load_epic(root, slug).epic
    links = specs_naming(root, slug)
    layout = layout_for(root, read_only=True)
    runs, unreadable = _run_specs(layout)
    rows: list[SubStatus] = []
    for sub in epic.sub_features:
        named = [link for link in links if link.sub_feature == sub.id]
        spec = next((link for link in named if not link.archived), named[0] if named else None)
        name = spec_name(layout, spec.path) if spec else None
        rows.append(
            SubStatus(
                id=sub.id,
                slug=sub.slug,
                issue=_issue_text(sub.issue, issues),
                spec=name,
                archived=spec.archived if spec else False,
                plan=_plans(spec.path) if spec else None,
                run=_run_of(name, runs),
            )
        )
    return EpicStatus(rows, unreadable)
