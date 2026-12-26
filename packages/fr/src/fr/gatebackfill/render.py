"""The dry run's summary and the repo-file commands its decisions imply
(spec 2026-11-01-gate-backfill §A, §E, R1, R11).

Backfill never writes a repo file: it prints, for the repo's own chore PR, the exact commands.
"""

from __future__ import annotations

import shlex
from pathlib import Path

from fr.acceptance.amend import feature_flag
from fr.artifacts.layout import layout_for
from fr.gatebackfill.candidates import Candidate, find_spec, split_key
from fr.gatebackfill.model import PlanClose, PlanEntry

ACCEPTED = {
    "plan": "owed, adopt, tick, na, park, review (tick/na only on a live plan)",
    "spec": "owed, adopt, na, park, review",
    "row": "owed, adopt, na, park, review",
    "issue": "owed, adopt, park, review",
}


def _unticked(root: Path, name: str, phase: int) -> tuple[list[str], str | None]:
    """`(unticked step ids, why not)` of a live plan's phase."""
    from fr.gatebackfill import features
    from fr.parser import PlanSchemaError, parse

    if features.outside(root):  # R5: the plan of whichever feature holds it
        found = features.find_plan(root, name)
        if found is None:
            return [], f"plan {name} is not in this checkout"
        if found[1]:
            return [], "an archived plan is frozen"
        d = features.materialised("plan", found[2], folder=True)
    else:
        d = layout_for(root).path("plan", name)
    if not d.is_dir():
        archived = layout_for(root).path("plan-archived", name).is_dir()
        return (
            [],
            "an archived plan is frozen" if archived else f"plan {name} is not in this checkout",
        )
    try:
        plan = parse(d, enforce_fr_version=False)
    except PlanSchemaError as exc:
        return [], f"plan {name} cannot be read: {exc}"
    for doc in plan.phases:
        if doc.phase.number == phase:
            return [sid for sid, st in doc.state.steps.items() if st.state == " "], None
    return [], f"plan {name} has no phase {phase}"


def spec_ref(root: Path, spec: str) -> tuple[str, str]:
    """`(argument, owner note)` to print for a spec `find_spec` found: outside `repo` another
    feature's spec is read from a scratch copy that no printed command may name, so it
    prints as `<spec>` with a note naming the feature that owns it."""
    from fr.gatebackfill import features

    return features.printable(root, spec, "<spec>")


def plan_ref(root: Path, name: str) -> tuple[str, str]:
    """`(shell-quoted plan directory, owner note)` for the `fr plan edit` of plan *name*.
    Outside `repo` a plan this checkout does not hold belongs to another feature: it prints
    as `<plan-dir>` with a note naming that feature, never a path absent from the caller."""
    from fr.gatebackfill import features

    if features.outside(root):
        found = features.find_plan(root, name)
        if found is None:
            return shlex.quote(name), ""
        if found[0] not in layout_for(root, read_only=True).own_parts:
            return "<plan-dir>", features.owner_note(root, found[0])
        return shlex.quote(found[2].name), ""
    return shlex.quote(layout_for(root).rel("plan", name)), ""


def decision_commands(entry: PlanEntry, root: Path) -> tuple[list[str], str | None]:
    """`(commands, refusal)` for a `tick` or `na` decision (R11's table); any other decision
    prints nothing. A refusal names the decisions the key's kind accepts."""
    kind = entry.decision_kind
    if kind not in ("tick", "na"):
        return [], None
    k, name, n = split_key(entry.key)
    accepted = f"; {entry.key} accepts: {ACCEPTED[k]}"
    reason = entry.note.strip()
    if kind == "na" and not reason:
        return [], f"{entry.key}: `na` needs a note (the reason){accepted}"
    if k == "plan" and n is not None:
        steps, why = _unticked(root, name, n)
        if why:
            return [], f"{entry.key}: {kind} refused: {why}{accepted}"
        plan_dir, owner = plan_ref(root, name)
        tail = f"  {owner}" if owner else ""
        if kind == "tick":
            return [f"fr plan edit {plan_dir} --tick {sid}{tail}" for sid in steps], None
        note = shlex.quote(f"n/a: {reason}")
        return [
            f"fr plan edit {plan_dir} --tick {sid} --state - --note {note}{tail}" for sid in steps
        ], None
    if kind == "na" and k == "spec" and n is not None:
        spec = find_spec(root, name)
        if spec is None:
            return [], f"{entry.key}: spec not found in this checkout{accepted}"
        arg, owner = spec_ref(root, spec)
        return [
            f"fr closeout outcome --spec {shlex.quote(arg)} --step {n} --na "
            f"--reason {shlex.quote(reason)} --supersede" + (f"  {owner}" if owner else "")
        ], None
    if kind == "na" and k == "row":
        return [
            f"fr acceptance set-status --id {shlex.quote(name)} --status manual "
            f"--notes {shlex.quote(reason)} {feature_flag(root, name)}"
        ], None
    hint = ""
    if k == "spec" and n is not None:
        arg, owner = spec_ref(root, find_spec(root, name) or "<spec>")
        hint = (
            f"; record it ran: fr closeout outcome --spec {shlex.quote(arg)} --step {n} "
            '--ran --evidence "<what>" --supersede' + (f"  {owner}" if owner else "")
        )
    return [], f"{entry.key}: {kind} refused: no command for this kind{hint}{accepted}"


def open_issue_refusals(entries: list[PlanEntry], candidates: list[Candidate]) -> list[str]:
    """A bare `owed` on a key the fold holds only through an open issue fr did not write. An
    `issue:` key files no tracker and leaves no marker for the closed-issue link (p2-r2); any other
    key is there on a stranger's marker. Adopting that issue is the route. A key held by fr's own
    tracker is the tracker's, and nothing to refuse."""
    by_key = {c.key: c for c in candidates}
    out = []
    for e in entries:
        c = by_key.get(e.key)
        if e.decision_kind != "owed" or c is None or c.source != "issue" or c.tracker_ref:
            continue
        if e.key.startswith("issue:"):
            ref = e.key.removeprefix("issue:")
            out.append(
                f"{e.key}: owed refused: it is itself an open issue; adopt it "
                f"(decision: adopt {ref}) or give the manifest entry an issue:"
            )
        else:
            out.append(
                f"{e.key}: owed refused: only the open issue {c.ref} holds it; adopt it "
                f"(decision: adopt {c.ref})"
            )
    return out


def row_reconcile(root: Path) -> list[str]:
    """`not-implemented` rows whose effective strategy is post-merge, moved to `walk-owed`."""
    from fr.acceptance.fold import load_effective
    from fr.acceptance.model import AcceptanceError
    from fr.gatebackfill.candidates import row_spec
    from fr.verification.effective import is_post_merge
    from fr.verification.rows import spec_verification

    try:
        matrix = load_effective(root)
    except AcceptanceError, OSError:
        return []
    out = []
    for r in matrix.rows:
        if r.status != "not-implemented":
            continue
        try:
            strategy = spec_verification(root, row_spec(root, tuple(r.origin))).strategy(r)
            if is_post_merge(strategy, root):
                out.append(
                    f"fr acceptance set-status --id {shlex.quote(r.id)} --status walk-owed "
                    '--notes "post-merge walk owed (gate backfill)" ' + feature_flag(root, r.id)
                )
        except Exception:  # noqa: BLE001 — an unreadable spec or strategy lists nothing
            continue
    return out


def tracked_rows(entries: list[PlanEntry], root: Path) -> list[str]:
    """`set-status --issue` for each `row:` entry that already has a tracker."""
    out = []
    for e in entries:
        k, name, _ = split_key(e.key)
        if k == "row" and e.tracker.ref and e.decision_kind in ("owed", "adopt"):
            ref = shlex.quote(e.tracker.ref)
            out.append(
                f"fr acceptance set-status --id {shlex.quote(name)} --issue {ref} "
                + feature_flag(root, name)
            )
    return out


def _line(e: PlanEntry) -> str:
    if e.pr is not None:
        pr = f"PR #{e.pr.number} ({e.pr.basis}{', planning' if e.pr.planning else ''})"
    elif e.ambiguous:
        pr = f"PRs {', '.join(f'#{n}' for n in e.ambiguous)} (ambiguous)"
    else:
        pr = "no delivering PR"
    extra = []
    if e.gate_passed and e.pr is not None:
        extra.append(
            f"gate:{e.gate} already passed on PR #{e.pr.number}: tracked only, never re-gated"
        )
    elif e.gate_unread and e.pr is not None:
        extra.append(
            f"whether gate:{e.gate}-passed on PR #{e.pr.number} counts is unknown: {e.gate_unread}"
        )
    if e.age_days is not None:
        extra.append(f"{e.age_days}d old")
    if e.ticked:
        extra.append(f"ticked {e.ticked}")
    if e.why:
        extra.append(e.why)
    tail = f" [{'; '.join(extra)}]" if extra else ""
    return f"  {e.key}  gate={e.gate or '-'}  {pr}  -> {e.decision}{tail}"


def _close_line(c: PlanClose) -> str:
    how = "adopted: fr comments the evidence and prints the close command" if c.adopted else ""
    return f"  {c.key}  {c.ref}{f' ({how})' if how else ''}: {c.evidence}"


def summary(
    entries: list[PlanEntry],
    *,
    plan_file: Path,
    notes: list[str],
    root: Path,
    closes: list[PlanClose] | None = None,
) -> tuple[str, list[str]]:
    """`(text, refusals)`: the dry run's summary. Every candidate is one line; parked ones sit
    under their own heading, as do the trackers `--yes` will close; refusals are the decisions
    whose command does not exist."""
    live = [e for e in entries if e.decision_kind != "park"]
    parked = [e for e in entries if e.decision_kind == "park"]
    lines = [f"Candidates ({len(live)})"]
    lines += [_line(e) for e in live] or ["  none"]
    unresolved = [e for e in live if e.pr is None]
    if unresolved:
        lines += ["", "No delivering PR: add `pr:` in a manifest (--from); never written:"]
        lines += [f"  {e.key}" for e in unresolved]
    if parked:
        lines += ["", f"Parked ({len(parked)})"] + [_line(e) for e in parked]
    if closes:
        lines += ["", f"Trackers to close ({len(closes)})"] + [_close_line(c) for c in closes]
    commands: list[str] = []
    refusals: list[str] = []
    for e in entries:
        cmds, refusal = decision_commands(e, root)
        commands += cmds
        if refusal:
            refusals.append(refusal)
    commands += tracked_rows(entries, root)
    reconcile = row_reconcile(root)
    if commands or reconcile:
        lines += ["", "Commands for the repo's own chore PR (nothing was run):"]
        lines += [f"  {c}" for c in [*commands, *reconcile]]
    if notes:
        lines += ["", "Notes"] + [f"  {n}" for n in notes]
    lines += ["", f"plan file: {plan_file}"]
    return "\n".join(lines), refusals
