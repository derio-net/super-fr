"""Op evidence: the `op` journal entries (spec 2026-10-22-fr-ops R7, §D).

Every apply result, recorded check outcome, proof and attestation is a
plan-journal entry of kind `op`, whose body is `key: value` lines
(`fr.journal.model.OP_BODY_KEYS`) and never secret material. `fold` keeps the
latest entry per op; `JournalEvidence` is the journal port `fr ops status`
reads (a plan op from its own plan's journal, a runbook op from every live and
archived plan journal); `record_op` is the writer `apply`/`attest`/`prove` use, through
the journal's one writer.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.layout import layout_for
from fr.journal.model import (
    JournalEntry,
    append_journal_entry,
    entries_at,
    journal_files,
    journal_now,
    journal_stamp_as_utc,
    op_body,
    op_fields,
)
from fr.ops.mask import passthrough_values, sanitise_reason

if TYPE_CHECKING:
    from fr.ops.load import LoadedOp

WITHHELD = "reason withheld: it looked like a response body"


@dataclass(frozen=True)
class OpEvidence:
    """One op's latest recorded outcome."""

    result: str
    created: str
    identity: str | None = None
    reason: str | None = None
    phase: str | None = None
    attested_by: str | None = None
    entry_id: str | None = None
    head: str | None = None
    """The PR head a proof or an attestation of an op that names rows was made on (R15)."""
    text: str | None = None
    """The digest of the op's definition it was made for (`fr.ops.trust.op_text`, R15)."""
    harness: str | None = None
    model: str | None = None
    """Who walked the op's rows (R11)."""


BOUND_RESULTS = frozenset({"proof", "attested"})
"""The records a person makes, which are bound to what they proved (R15); a check is looked
at again on each run, so it is bound to nothing."""


def unbound(lo: LoadedOp, ev: OpEvidence) -> str | None:
    """Why *ev* no longer counts for *lo*, or None while it does (spec
    2026-12-batch-premerge-ops-coverage R15): a proof or an attestation of an op that names rows
    counts only while it records the PR head it was made on and the digest of the op's
    definition, and that digest is the op's now. Every other record counts as before. The one
    predicate `recorded_close` and `fr.ops.engine.status` share; only the DevOps stage knows
    the PR head, so whether `head` still holds is its own question."""
    if not lo.op.rows or ev.result not in BOUND_RESULTS:
        return None
    from fr.ops.trust import op_text

    if not ev.head or not ev.text:
        return f"its {ev.result} names no PR head or op text; record it again"
    if ev.text != op_text(lo.op):
        return f"the op changed since its {ev.result} was recorded; record it again"
    return None


def _evidence(entry: JournalEntry) -> tuple[str, OpEvidence] | None:
    fields = op_fields(entry)
    op = fields.get("op")
    result = fields.get("result")
    if entry.kind != "op" or not op or not result:
        return None
    return op, OpEvidence(
        result=result,
        created=entry.created,
        identity=fields.get("identity"),
        reason=fields.get("reason"),
        phase=fields.get("phase"),
        attested_by=fields.get("attested_by"),
        entry_id=entry.id,
        head=fields.get("head"),
        text=fields.get("text"),
        harness=fields.get("harness"),
        model=fields.get("model"),
    )


def fold(entries: Iterable[JournalEntry]) -> dict[str, OpEvidence]:
    """Op id -> its latest entry. Ordered by `created` (in UTC), ties kept in
    the order given, so one journal folds in file order and several journals
    interleave by time."""
    found = [e for e in (_evidence(entry) for entry in entries) if e is not None]
    found.sort(key=lambda pair: journal_stamp_as_utc(pair[1].created))
    return dict(found)


def history(entries: Iterable[JournalEntry]) -> dict[str, list[OpEvidence]]:
    """Op id -> every entry of it, oldest first, ordered as `fold` orders them."""
    found = [e for e in (_evidence(entry) for entry in entries) if e is not None]
    found.sort(key=lambda pair: journal_stamp_as_utc(pair[1].created))
    out: dict[str, list[OpEvidence]] = {}
    for op, ev in found:
        out.setdefault(op, []).append(ev)
    return out


def recorded_close(lo: LoadedOp, ev: OpEvidence | None) -> str | None:
    """The DONE/N/A label the RECORDED evidence alone gives `lo`, or `None` when nothing
        recorded closes it. Runs no probe (R13, R14): a legacy `status:` closes the op; an
    `na` entry while the op still carries `na_if` (R7); a
        `proof` op only a `proof` entry; a checkless op only an `attested` one (an apply-only
        op's `result: open` "applied; no check" never does); any other op a `done` entry. A
        record that no longer counts (`unbound`) closes nothing."""
    if lo.legacy == "done":
        return "DONE (legacy)"
    if lo.legacy == "n/a":
        return "N/A (legacy)"
    if ev is None or unbound(lo, ev) is not None:
        return None
    op = lo.op
    if ev.result == "na":
        return "N/A (recorded)" if op.na_if else None
    if op.is_proof:
        return "DONE (proof)" if ev.result == "proof" else None
    if op.check is None:
        return "DONE (attested)" if ev.result == "attested" else None
    return "DONE (checked)" if ev.result == "done" else None


def recorded_state(lo: LoadedOp, ev: OpEvidence | None) -> str:
    """One op's last recorded state, as the PR body and `fr gate pass` show it."""
    closed = recorded_close(lo, ev)
    if closed is not None:
        return closed
    if ev is None:
        return "never checked"
    if (why := unbound(lo, ev)) is not None:
        return f"{ev.result}, which does not count: {why}"
    return f"{ev.result}" + (f": {ev.reason}" if ev.reason else "")


def _all_plan_journals(repo_root: Path) -> list[Path]:
    layout = layout_for(repo_root, read_only=True)
    if layout.archives:
        kinds = ("journal-plans", "journal-archived-plans")
        return [p for kind in kinds for p in layout.held(kind).values()]
    return [
        part
        for feature in layout.features()
        for name in layout.held("journal-plans", feature=feature.id)
        for part in layout.journal_parts("journal-plans", name)
    ]


class JournalEvidence:
    """The journal port over a checkout. Folds lazily, once per source. *journals*: the files
    the plan's evidence is in, when the caller knows them."""

    def __init__(
        self, repo_root: Path, plan_slug: str, journals: Sequence[Path] | None = None
    ) -> None:
        self.repo_root = repo_root
        self.journals = journals
        self.plan_slug = plan_slug
        self._plan: dict[str, OpEvidence] | None = None
        self._every: dict[str, OpEvidence] | None = None
        self._history: dict[str, list[OpEvidence]] | None = None

    def files(self) -> Sequence[Path]:
        found = self.journals
        return journal_files(self.repo_root, "plan", self.plan_slug) if found is None else found

    def entries(self) -> list[JournalEntry]:
        """Every op record of the plan, as its journals hold them."""
        return [e for path in self.files() for e in entries_at(path) if _evidence(e) is not None]

    def history(self, op_id: str) -> list[OpEvidence]:
        """Every entry of the plan op *op_id*, oldest first (`history`)."""
        if self._history is None:
            self._history = history(e for path in self.files() for e in entries_at(path))
        return self._history.get(op_id, [])

    def latest(self, op_id: str, *, runbook: bool) -> OpEvidence | None:
        if runbook:
            if self._every is None:
                self._every = fold(
                    e for p in _all_plan_journals(self.repo_root) for e in entries_at(p)
                )
            return self._every.get(op_id)
        if self._plan is None:
            self._plan = fold(e for path in self.files() for e in entries_at(path))
        return self._plan.get(op_id)


def _config_secrets(repo_root: Path) -> list[str]:
    from fr.ops.load import OpsLoadError, load_ops_config

    try:
        names = load_ops_config(repo_root).env_passthrough
    except OpsLoadError:
        names = ()
    return passthrough_values(names)


def record_op(
    repo_root: Path,
    plan_slug: str,
    *,
    op: str,
    result: str,
    phase: str | None = None,
    identity: str | None = None,
    reason: str | None = None,
    attested_by: str | None = None,
    head: str | None = None,
    text: str | None = None,
    harness: str | None = None,
    model: str | None = None,
    created: str | None = None,
    journal: Path | None = None,
    read: Sequence[Path] = (),
) -> JournalEntry:
    """Append one `op` entry to the plan's journal and return it. Refuses a plan
    that does not exist (R7: a runbook op's evidence needs a named plan). The
    reason goes through `sanitise_reason` once more, with the repo's
    `env_passthrough` values, so no write path can record one unsanitised.

    *journal*: a planless run's evidence file (`fr.ops.source.OpsSource.journal`), its debug
    journal or that journal's `after-merge/` part, with *read* every part of it; *plan_slug*
    then names the debug journal, and the entry is of scope `debug`."""
    from fr.ops.own_records import entry_digest, note
    from fr.ops.placement_writes import ops_journal

    if journal is None:
        if not layout_for(repo_root, read_only=True).path("plan", plan_slug).is_dir():
            raise ValueError(f"no plan {plan_slug!r} to record op {op!r} against")
        path = ops_journal(repo_root, plan_slug)
        read = journal_files(repo_root, "plan", plan_slug)
    else:
        path = journal
    if reason:
        # the operator's note, not a probe's output (p3-r8)
        typed = result in ("attested", "proof")
        reason = sanitise_reason(reason, _config_secrets(repo_root), typed=typed) or WITHHELD
    taken = {e.id for p in (*read, path) for e in entries_at(p)}
    n = 1
    while f"op-{op}-{n}" in taken:
        n += 1
    entry = JournalEntry(
        kind="op",
        scope="plan" if journal is None else "debug",
        id=f"op-{op}-{n}",
        created=created or journal_now(),
        title=f"op {op}: {result}",
        body=op_body(
            op=op,
            result=result,
            identity=identity,
            reason=reason,
            phase=phase,
            attested_by=attested_by,
            head=head,
            text=text,
            harness=harness,
            model=model,
        ),
    )
    append_journal_entry(path, plan_slug, entry)
    note(repo_root, [entry_digest(entry)])
    return entry
