"""`fr triage batch waive <batch> --after <prerequisite> --reason <text>` (spec
2026-12-batch-prerequisite-ancestry R9, R10).

Records on the batch (`Batch.waivers`, judgements schema 21) that it may start without the
landing of a prerequisite its `after` names. Accepted only for a finished prerequisite: merged,
partial, obsolete, cancelled, abandoned or left-scope; the waiver keeps the stage it was given
at and counts only while the prerequisite stays there. It never lifts an `ops-post` hold. A
second waiver of the same prerequisite replaces the first. Like `batch edit` it writes only the
triage state, never the forge; a refusal writes nothing and exits 2.
"""

from __future__ import annotations

from typing import Annotated

import typer

from fr.commands.triage_batch_cmd import _find, _now, _write
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    RepoOpt,
    WorkspaceOpt,
    _load_state,
    _scope,
    batch_app,
    console,
)
from fr.commands.triage_cmd import fail as _fail
from fr.triage.batch import (
    CLOSED_OUT,
    LANDED_STAGES,
    dependency_labels,
    dependency_why,
    derive_batch_stage,
    last_moved,
)
from fr.triage.batch_preflight import _replace
from fr.triage.model import Waiver


@batch_app.command("waive")
def batch_waive_command(
    batch_id: Annotated[str, typer.Argument(help="The batch that may start without it.")],
    after: Annotated[
        str, typer.Option("--after", help="The prerequisite (a batch its `after` names).")
    ],
    reason: Annotated[str, typer.Option("--reason", help="Why it may start without it.")],
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Let a batch start without a finished prerequisite's landing; it counts while that
    prerequisite stays at the stage it is at now, and never lifts an ops-post hold."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    dep_id = after.strip().lower()
    if not reason.strip():
        _fail("a waiver needs a reason: --reason <why it may start without it>")
    if dep_id not in batch.after:
        _fail(
            f"batch {batch.id!r} does not come after {dep_id!r}: only a prerequisite its "
            f"`after` names ({', '.join(batch.after) or 'none'}) is waived"
        )
    dep = _find(judgements.batches, dep_id)
    stage = derive_batch_stage(dep, facts)
    if stage not in CLOSED_OUT:
        _fail(
            f"{dep_id} is {stage}: only a finished prerequisite (merged, partial, obsolete, "
            "cancelled, abandoned or left-scope) is waived; until then the driver waits for it"
        )
    # never before the prerequisite's last move, whose clock may run ahead: else it never counts
    at = max(_now(), last_moved(dep) or _now())
    waiver = Waiver.model_validate(
        {"prerequisite": dep_id, "stage": stage, "reason": reason.strip(), "at": at}
    )
    kept = [w for w in batch.waivers if w.prerequisite != dep_id]
    new = batch.model_copy(update={"waivers": [*kept, waiver]})
    _write(target, _replace(judgements.batches, new), facts, read=judgements.batches)
    console.print(
        f"waived {dep_id} for batch {batch.id} while it is {stage}: {waiver.reason}",
        markup=False,
    )
    held = dependency_why(stage, dependency_labels(dep, facts)) if stage in LANDED_STAGES else ""
    if held:
        console.print(f"its ops-post gate still holds {batch.id}: {held}", markup=False)
