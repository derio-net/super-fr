"""A checklist only: neither prose nor a pending record grants execution."""

from pathlib import Path

from fr.artifacts.clean_layout import unlinked
from fr.artifacts.layout import Layout, layout_for
from fr.journal.model import JournalParseError, effective_finding_states, parse_journal, superseded
from fr.record.model import RecordError, load_record
from fr.run.followup import DEBUG, is_debug
from fr.run.model import RunStateError, load_run_state
from fr.run.ticket_inputs import artifact
from fr.run.units import open_attempt
from fr.settings import SettingsError


def checklist(root: Path, run: str) -> list[str]:
    try:
        state = load_run_state(root, run, read_only=True)
        if not is_debug(state):
            raise ValueError(f"requires {DEBUG}; preview fr run reshape for a legacy fix")
        at = layout_for(root, read_only=True)
        names = {
            step.emitted["debug"]
            for step in state.steps.values()
            if step.emitted and "debug" in step.emitted
        }
        pending = unlinked(at.root, at.path("records", state.run) / "debug.yaml")
        if state.cursor == "debug" and pending.is_file():
            record = load_record(pending)
            attempt = open_attempt(state.steps["debug"], "step/debug")
            if (
                record.step != "debug"
                or record.run != state.run
                or not attempt
                or not attempt.ticket
                or record.ticket != attempt.ticket.id
            ):
                raise ValueError("foreign debug record")
            if name := record.emitted.get("debug"):
                names.add(name)
        if len(names) != 1 or not (value := names.pop()):
            raise ValueError("need one owned emitted.debug journal")
        source = artifact(at, "debug", value, legacy=False)
        entries = parse_journal(unlinked(at.root, source.path).read_text())
    except (OSError, SettingsError, RecordError, JournalParseError, RunStateError) as exc:
        raise ValueError(f"{run}: cannot read debug journal: {exc}") from exc
    if any(e.scope != "debug" for e in entries) or len({e.id for e in entries}) != len(entries):
        raise ValueError("ambiguous or foreign debug entries")
    states = effective_finding_states(entries)
    gone = superseded(entries)  # a finding that came back is one fix, its newest
    fixes = [
        e
        for e in entries
        if e.kind == "finding"
        and not e.resolves
        and e.id not in gone
        and states.get(e.id) == "fixed"
    ]
    if sum(e.kind == "root-cause" for e in entries) != 1:
        raise ValueError("need one confirmed root-cause")
    if not fixes:
        raise ValueError("no fixed finding yet")
    return [
        *(f"{e.kind} {e.id}: {e.title}" for e in entries if e.kind == "root-cause" or e in fixes),
        *(
            f"{e.id}: phase? environment? operation? check? dependencies? "
            "tester alternative and expected result?"
            for e in fixes
        ),
        *_uncovered_rows(root, at, state.run),
        "Preview only. Put followup in the debug record; nothing written.",
    ]


def _uncovered_rows(root: Path, at: Layout, run: str) -> list[str]:
    """Spec 2026-12-batch-premerge-ops-coverage R7, R9: each row of the run's feature a
    person walks before the merge that its declaration (when written) does not cover, with the
    op that would walk it and the reason that would leave it out."""
    from fr.ops.coverage import uncovered_feature_rows
    from fr.ops.stub import walk_op_id
    from fr.run.followup import declaration_path, parse_followup

    path = declaration_path(at, run)
    declaration = parse_followup(path.read_text()) if path.is_file() else None
    return [
        f"row {r.id} ({r.strategy}): its strategy does not resolve ({r.error}); correct its "
        "`verify:` or the strategy manifest"
        if r.error is not None
        else f"row {r.id} ({r.strategy}): a person walks it before the merge. Name it in a "
        f"pre-merge op's `rows:` (`{walk_op_id(r.id)}`, its commands, a real `check:`), or "
        f"leave it out with `rows_without_op: {{{r.id}: <reason>}}` beside the fix's other "
        "steps (a fix with no other step says `none: <reason>` instead)"
        for r in uncovered_feature_rows(root, declaration)
    ]
