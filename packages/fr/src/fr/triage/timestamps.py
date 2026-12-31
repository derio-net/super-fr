"""The one reader of a forge or fact timestamp that must be timezone-aware.

`parse_aware` returns an aware `datetime`, or `None` when the stamp is missing,
unparseable or naive. Callers skip a time they cannot compare; none raises.

`parse_day` reads a date an author writes in YAML.

Readers that treat a naive time as UTC (usage, debt) are a different contract and
do not belong here.
"""

from __future__ import annotations

import re
from contextlib import suppress
from datetime import date, datetime


def parse_aware(stamp: str | None) -> datetime | None:
    """*stamp* as an aware datetime; None when it is missing, unparseable or naive."""
    if not stamp:
        return None
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def parse_day(raw: object) -> date | None:
    """*raw*, a value YAML read, as a date: a date, or the text `YYYY-MM-DD`. None for
    anything else, a time included; the caller refuses it by its key."""
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", raw):
        with suppress(ValueError):  # no such day, like 2026-13-40
            return date.fromisoformat(raw)
    return None
