"""The answer grammar both walkers share (spec 2026-11-29-tester-gate-walker R13).

One table of keywords, read by the DevOps stage (`ran`, `na`, `owed`, `retry`) and by the
tester walker (those, plus `dev`, `fail` and `stop`). A walker offers only the keywords it
passes as *allowed*: an answer outside them is echoed with that walker's own grammar and
asked again, and the third miss in a row ends the walk.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

MAX_ANSWERS = 3


@dataclass(frozen=True)
class Answer:
    keyword: str
    grammar: str  # how the echo spells it
    takes_argument: bool = True


ANSWERS: dict[str, Answer] = {
    a.keyword: a
    for a in (
        Answer("ran", "`ran <evidence>`"),
        Answer("dev", "`dev <deviation>`"),
        Answer("fail", "`fail <what>`"),
        Answer("na", "`na <reason>`"),
        Answer("owed", "`owed <why>`"),
        Answer("retry", "`retry`", takes_argument=False),
        Answer("stop", "`stop`", takes_argument=False),
    )
}

_KEYWORD = re.compile(
    r"^\s*(" + "|".join(sorted([*ANSWERS, "n/a"])) + r")(?=$|\s|:|-\s)\s*(?:(?::|-(?=\s))\s*)?"
    r"(.*?)\s*$",
    re.I | re.S,
)


class TooManyMisses(Exception):  # noqa: N818 — a walker's stop, not a fault
    """Three answers in a row did not match; `str()` is the last echo."""


def parse_answer(answer: str, allowed: Sequence[str]) -> tuple[str, str] | None:
    """`(keyword, argument)` when *answer* is `<keyword>[:|-] <argument>` for an allowed
    keyword (the no-argument ones take none, the others need one), else None."""
    m = _KEYWORD.match(answer)
    if m is None:
        return None
    how = "na" if m.group(1).lower() == "n/a" else m.group(1).lower()
    arg = m.group(2).strip()
    if how in allowed and bool(arg) == ANSWERS[how].takes_argument:
        return how, arg
    return None


def ask_answer(ask: Callable[[str], str], text: str, allowed: Sequence[str]) -> tuple[str, str]:
    """Ask until the answer parses for an allowed keyword. A miss is echoed with the
    grammar and re-asked; the third in a row raises `TooManyMisses` with that same echo."""
    expected = ", ".join(ANSWERS[k].grammar for k in allowed)
    shown = text
    for attempt in range(MAX_ANSWERS):
        answer = ask(shown) or ""
        parsed = parse_answer(answer, allowed)
        if parsed is not None:
            return parsed
        echo = f"Not understood: {answer!r}. Expected {expected}."
        if attempt == MAX_ANSWERS - 1:
            raise TooManyMisses(f"{echo} Three answers in a row did not match.")
        shown = f"{echo}\n{text}"
    raise AssertionError("unreachable")  # pragma: no cover
