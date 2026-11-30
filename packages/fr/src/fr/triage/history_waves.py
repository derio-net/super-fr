"""One wave's figures on the History page (spec 2026-11-30-history-page-ux R2, R5a).

Pure: no clock, no I/O.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from fr.triage.model import Facts, Judgements
from fr.triage.wave_report import WaveReport


def wave_rows(
    facts: Facts,
    judgements: Judgements,
    reports: Sequence[WaveReport],
    finished: Collection[str],
) -> list[object]:
    return []
