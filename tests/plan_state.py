"""Write plan state in a test through the step-record engine.

`fr.plan_ops.tick` / `complete_phase` are gone (spec 2026-11-28-retire-plan-ops-tick):
the engine is the one writer of a plan's ticks and completions, so a test that
needs a ticked or completed plan goes through it exactly as `fr plan edit` does.
The engine's errors pass through untouched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fr.parser import parse
from fr.record import apply as engine
from fr.record.model import CompleteItem, StepRecord, TickItem


def _apply(plan_dir: Path, record: StepRecord, verb: str) -> engine.ApplyOutcome:
    resolved = plan_dir.resolve()
    repo_root = parse(resolved).repo_root or resolved
    return engine.apply_record(
        repo_root,
        None,
        record,
        target=engine.RecordTarget(
            plan_dir=resolved, message=f"chore(fr): plan {resolved.name} — {verb}"
        ),
    )


def tick(
    plan_dir: Path,
    step_id: str,
    *,
    state: Literal["x", "-"] = "x",
    note: str | None = None,
) -> engine.ApplyOutcome:
    item = TickItem(id=step_id, state=state, note=note)
    return _apply(plan_dir, StepRecord(ticks=(item,)), f"tick {step_id}")


def complete_phase(plan_dir: Path, phase_n: int, *, note: str | None = None) -> engine.ApplyOutcome:
    record = StepRecord(complete=CompleteItem(phase=phase_n, note=note))
    return _apply(plan_dir, record, f"complete phase {phase_n}")
