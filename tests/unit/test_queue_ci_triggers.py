"""This repo's own CI runs on the wave merge queue's slot branches (spec
2026-11-19-wave-merge-queue R7, R21): `ci.yml` and `acceptance-report.yml` trigger on pushes
to `fr-queue/**`. `--allow-migratable` is used by one job, `ci.yml`'s `validate-artifacts`,
on every event, `main` included (spec 2026-12-09-quiet-cutover R27): the release migrates no
artifact and a merged feature root stays at its stamp, so a stale but migratable artifact on
`main` is expected. `fr validate artifacts` itself stays strict by default."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
QUEUE_BRANCHES = "fr-queue/**"


def _load(name: str) -> dict[str, Any]:
    doc = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    assert isinstance(doc, dict)
    return doc


def _triggers(doc: dict[str, Any]) -> dict[str, Any]:
    return doc.get("on") or doc.get(True)  # YAML 1.1 reads a bare `on` as True


@pytest.mark.parametrize("name", ["ci.yml", "acceptance-report.yml"])
def test_the_workflow_runs_on_pushes_to_the_queues_slot_branches(name: str) -> None:
    branches = _triggers(_load(name))["push"]["branches"]
    assert QUEUE_BRANCHES in branches and "main" in branches


@pytest.mark.parametrize("name", ["ci.yml", "acceptance-report.yml"])
def test_the_push_trigger_is_never_unscoped(name: str) -> None:
    """An unscoped push overlaps pull_request and ran every PR push twice (#941)."""
    assert set(_triggers(_load(name))["push"]["branches"]) == {"main", QUEUE_BRANCHES}


def test_allow_migratable_is_used_only_where_a_stale_artifact_is_expected() -> None:
    """R27: only `validate-artifacts` passes the flag, and on every event (no `if:`), the
    default branch included, because the release migrates nothing."""
    uses: list[tuple[str, str, str]] = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job, body in (doc.get("jobs") or {}).items():
            for step in body.get("steps") or []:
                if "--allow-migratable" in str(step.get("run") or ""):
                    uses.append((path.name, job, str(step.get("if") or "")))
    assert [(w, j) for w, j, _ in uses] == [("ci.yml", "validate-artifacts")]
    assert uses[0][2] == "", "the flag runs on every event, main included (R27)"


def test_the_default_branch_validates_with_the_one_migratable_check() -> None:
    """R27: `validate-artifacts` runs exactly one validation step, the same on a pull
    request, an `fr-queue/**` push and a push to `main`; no event-split strict step."""
    steps = _load("ci.yml")["jobs"]["validate-artifacts"]["steps"]
    validations = [s for s in steps if "fr validate artifacts" in str(s.get("run") or "")]
    assert [str(s["run"]).strip() for s in validations] == [
        "fr validate artifacts --allow-migratable"
    ]
    assert "if" not in validations[0]


def test_plain_validate_artifacts_stays_strict_by_default() -> None:
    """R27 widens this repo's CI only: a consumer's plain `fr validate artifacts` (and
    `validate_repo`) still fails a stale artifact unless asked otherwise."""
    import inspect

    from fr.artifacts.validate import validate_repo
    from fr.commands.validate_cmd import artifacts_cmd

    assert inspect.signature(validate_repo).parameters["allow_migratable"].default is False
    option = inspect.signature(artifacts_cmd).parameters["allow_migratable"].default
    assert option.default is False
