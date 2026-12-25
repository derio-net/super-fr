"""Name the usual reason a forge CLI printed a page where JSON belongs.

A forward-auth or SSO proxy in front of a forge answers `tea api` and `glab api`
with its login page. The CLI follows the redirect, so fr sees HTML on stdout
and a JSON decode error. This module is the one place that says so."""

from __future__ import annotations

import unicodedata

_REASON = (
    "an HTML body, not the forge's JSON: an SSO or forward-auth login page, "
    "most likely; exempt the instance's /api/ paths or use an internal URL"
)


def not_json_reason(out: str, stderr: str = "") -> str | None:
    """The named cause when *out* is an HTML page, else None."""
    if (out or "").lstrip().startswith("<") or "text/html" in (stderr or "").lower():
        return _REASON
    return None


def names_login_page(message: str) -> bool:
    """True when *message* already carries `not_json_reason`'s named cause."""
    return _REASON in message


# What can hide or rewrite what a terminal shows is decided by category, never by a list of
# code points (p1-sec-admit-escapes): controls (Cc: C0, C1, DEL, so ANSI sequences), format
# characters (Cf: bidi embeddings, overrides and isolates, zero-width characters, the word
# joiner, tag characters), private use (Co), unassigned (Cn) and the line and paragraph
# separators (Zl, Zp); plus the variation selectors and the Hangul fillers, which render as
# nothing. Callers name what they keep.
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cn", "Zl", "Zp"})
_HIDDEN_EXTRA = frozenset({0x115F, 0x1160, 0x3164, 0xFFA0})


def hidden(ch: str, keep: frozenset[str] = frozenset()) -> bool:
    """True when *ch* could hide or rewrite what a terminal shows and is not in *keep*."""
    if ch in keep:
        return False
    code = ord(ch)
    return (
        unicodedata.category(ch) in _HIDDEN_CATEGORIES
        or 0xFE00 <= code <= 0xFE0F
        or 0xE0100 <= code <= 0xE01EF
        or code in _HIDDEN_EXTRA
    )


def escape_hidden(text: str, keep: frozenset[str] = frozenset()) -> str:
    """*text* with every `hidden` character shown as its escape: text from a file or a probe
    never moves the cursor, colours the terminal or reorders what it says."""
    return "".join(ch.encode("unicode_escape").decode() if hidden(ch, keep) else ch for ch in text)


def replace_hidden(text: str, repl: str, keep: frozenset[str] = frozenset()) -> str:
    """*text* with every `hidden` character replaced by *repl*."""
    return "".join(repl if hidden(ch, keep) else ch for ch in text)


_READ_FAILURE_LIMIT = 300


NO_STATE = "the forge returned no state (an error the adapter does not name, or no such PR)"
"""The reason for a `pr_status_by_url` that answered `None`: most adapters fail soft
on an ordinary error, so that answer is itself an unread state (lens l-errors-r1)."""


def read_failure(url: str, exc: BaseException | str) -> str:
    """The one warning line for a PR whose state could not be read (adopt and push).

    The reason is the error's own first line, redacted and with control and bidi
    characters replaced, at most 300 characters, so a login-page error is named
    and nothing a forge echoed can hide text or carry a credential. `fr.debt` is
    imported here, not at module level: this module is a leaf the adapters import."""
    from fr.debt.render import redact

    def clean(text: str) -> str:
        return replace_hidden(redact(text), "?")[:_READ_FAILURE_LIMIT]

    lines = str(exc).splitlines()
    fallback = exc if isinstance(exc, str) else type(exc).__name__
    reason = clean(lines[0] if lines else fallback)
    # The url comes from the run cursor (forge-returned text): same treatment.
    shown = clean(url.splitlines()[0] if url else "")
    return f"warning: could not read the state of PR {shown}: {reason}"
