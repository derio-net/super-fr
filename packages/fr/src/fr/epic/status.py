"""`fr epic status`: four facts per sub-feature, derived on every read and stored nowhere
(spec 2026-11-29-epics-architect R11): the issue's state, the spec that names it, its plan
and its run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.layout import layout_for
from fr.epic.check import load_epic
from fr.epic.ready import IssueStates, OfflineIssues
from fr.epic.speclink import SpecLink, specs_naming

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


def _run_specs(root: Path) -> list[tuple[str, str]]:
    """`(run id, spec file name)` for every run cursor, live and archived, that recorded one."""
    found: list[tuple[str, str]] = []
    layout = layout_for(Path(root), read_only=True)
    for feature in layout.features():
        for kind in ("run", "run-archived"):
            directory = layout.path(kind, feature=feature.id)
            if not directory.is_dir():
                continue
            for cursor in sorted(directory.glob("*.yaml")):
                try:
                    data: Any = yaml.safe_load(cursor.read_text())
                except yaml.YAMLError, OSError:
                    continue
                steps = data.get("steps") if isinstance(data, dict) else None
                if not isinstance(steps, dict):
                    continue
                for step in steps.values():
                    emitted = step.get("emitted") if isinstance(step, dict) else None
                    spec = emitted.get("spec") if isinstance(emitted, dict) else None
                    if isinstance(spec, str):
                        found.append((cursor.stem, Path(spec).name))
    return found


def _run_of(spec: SpecLink | None, runs: list[tuple[str, str]]) -> str | None:
    if spec is None:
        return None
    ids = sorted({run for run, name in runs if name == spec.path.name})
    return ", ".join(ids) or None


def status(root: Path, slug: str, issues: IssueStates) -> list[SubStatus]:
    """One `SubStatus` per sub-feature of epic *slug*, in table order. Writes nothing."""
    epic = load_epic(root, slug).epic
    links = specs_naming(root, slug)
    runs = _run_specs(root)
    rows: list[SubStatus] = []
    for sub in epic.sub_features:
        named = [link for link in links if link.sub_feature == sub.id]
        spec = next((link for link in named if not link.archived), named[0] if named else None)
        rows.append(
            SubStatus(
                id=sub.id,
                slug=sub.slug,
                issue=_issue_text(sub.issue, issues),
                spec=spec.path.name if spec else None,
                archived=spec.archived if spec else False,
                plan=_plans(spec.path) if spec else None,
                run=_run_of(spec, runs),
            )
        )
    return rows
