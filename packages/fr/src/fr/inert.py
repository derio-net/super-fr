"""Text fr re-posts to a forge as Markdown, made inert (l-security-r1).

Under quiet and stealth, acceptance rows, journal entries and plan names are read from a
branch no pull request reviews, and fr's own bot re-posts them in issues, comments and
reports. A code span is the one Markdown construct inside which nothing renders: no
mention, link, image, HTML tag, autolink, emphasis or reference. Each function here makes
such text one code span, the same rule `fr.change.model.inert_summary` applies to a
release note (p5-r3..r5). fr applies it under every placement, so one rendering holds.
"""

from __future__ import annotations

import re
import urllib.parse

_BREAKS = re.compile(r"[\x00-\x1f\x7f\x85  ]")
_PIPE = re.compile(r"(\\*)\|")
_URL_SAFE = "/:#?=&%~!$'()*+,;@.-_"


def _flat(text: str) -> str:
    return " ".join(_BREAKS.sub(" ", text or "").split())


def inert_span(text: str) -> str:
    """*text* as ONE code span: line breaks and controls become spaces; the fence is one
    backtick longer than any run inside, padded by a space. Empty text stays empty."""
    flat = _flat(text)
    if not flat:
        return ""
    longest = max((len(run) for run in re.findall(r"`+", flat)), default=0)
    fence = "`" * (longest + 1)
    return f"{fence} {flat} {fence}"


def inert_cell(text: str, limit: int | None = None) -> str:
    """*text* as one code span that is safe in a GFM table cell, cut to *limit* characters
    first. GitHub splits a row at every `|` no backslash escapes, before it reads the code
    span; so each pipe is escaped, and a run of backslashes before it doubled, or `\\|`
    in the text would end the cell and leave the rest of it outside the span."""
    flat = _flat(text)
    if limit is not None and len(flat) > limit:
        flat = flat[: limit - 1] + "…"
    return _PIPE.sub(lambda m: m.group(1) * 2 + "\\|", inert_span(flat))


def inert_url(url: str) -> str:
    """*url* with every character that could end a `<...>` link destination or a table
    cell (`<`, `>`, `|`, a space, a backslash, a backtick, a control) percent-encoded."""
    return urllib.parse.quote(url, safe=_URL_SAFE)
