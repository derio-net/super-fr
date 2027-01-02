"""What both renders of Operations are given, and the published copy made from that alone
(spec 2027-01-batch-wave-operations R20, R25).

`Shared` lists in one place the page's sources that no session can fill: the forge facts and
the ranking, what git and the forge answered for them (the approval and proof reads, the plan
overlaps, the environments, the gated window, the merge stops, the repos with no CI), the
scope's claims, the forge budget and the notes made from these alone. The page adds the
session statuses, the background set and notes, the activity record, the dwell ledger, the
last driver's limits record and the driver's log. `Shared.copy` adds none of them: they are
absent from its calls, not blanked in them, so no field a session fills, a new one included,
reaches the copy `--publish` hands out.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from fr.triage.components import Linker
from fr.triage.kanban import Board, BoardStatus, build_board
from fr.triage.operations_render import render_operations
from fr.triage.records import published_copy

if TYPE_CHECKING:
    from fr.triage.board_reads import BoardReads
    from fr.triage.drive_limits import Record as Limits
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.merge_stops import MergeStop
    from fr.triage.model import Facts, Judgements
    from fr.triage.page_notes import Note
    from fr.triage.quota import Budget


@dataclass(frozen=True)
class Shared:
    """The sources both renders are given; *notes* are made from them alone, the page's
    notes of a driver that stopped first."""

    facts: Facts
    judgements: Judgements
    scope_args: Sequence[str]
    rendered_at: datetime
    refresh: int
    notes: Sequence[Note | str]
    me: str | None
    stops: Mapping[str, MergeStop]
    ci_none: Collection[str]
    final_envs: Mapping[str, Mapping[str, bool] | None]
    gated: GatedInputs
    overlaps: Mapping[str, tuple[str, ...]]
    reads: BoardReads
    budget: Budget | None
    banner: str

    def board(
        self,
        statuses: Mapping[str, BoardStatus] | None = None,
        *,
        notes: Mapping[str, str] | None = None,
        background: Collection[str] = frozenset(),
        limits: Limits | None = None,
    ) -> Board:
        """The board of these sources, and of the sessions' *statuses*, *notes* and
        *background* and the driver's *limits* when the page is given them."""
        return build_board(
            self.facts, self.judgements, statuses, stops=self.stops, me=self.me,
            now=self.rendered_at, notes=notes, ci_none=self.ci_none,
            scope_args=self.scope_args, final_envs=self.final_envs, gated=self.gated,
            overlaps=self.overlaps, background=background, reads=self.reads, limits=limits,
        )  # fmt: skip

    def copy(self) -> str:
        """The copy `--publish` hands out: a second board and render of these sources alone,
        without the page links, templates and markers (`published_copy`)."""
        page = render_operations(
            self.board(), scope_args=self.scope_args, rendered_at=self.rendered_at,
            refresh=self.refresh, notes=self.notes, budget=self.budget, banner=self.banner,
            linker=Linker.from_facts(self.facts), published=True,
        )  # fmt: skip
        return published_copy(page)
