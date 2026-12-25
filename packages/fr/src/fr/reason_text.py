"""Reason text fr stores in facts or shows on a page, made safe (security scan of lens
l-errors-r1, r3, r6, r7).

A reason can carry text fr did not write: a git or forge error (a path, a remote URL with
its credentials), a program's stderr, a name read from a PR's branch. Before it is stored
or shown it loses its control characters (an ESC or OSC sequence, a bidirectional
override, a line break), every credential `fr.debt.render.redact` knows (URL userinfo,
token-shaped strings, Authorization values, home paths), and everything past `LIMIT`
characters.
"""

from __future__ import annotations

LIMIT = 200


def safe_reason(text: object, limit: int = LIMIT) -> str:
    """*text* on one line, with no control character, no credential, at most *limit*
    characters."""
    from fr.debt.render import redact
    from fr.ops.mask import strip_control

    # Masked before and after: an ESC marks where a token starts, and a control character
    # inside one hides it.
    flat = " ".join(redact(strip_control(redact(str(text)))).split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def exc_reason(exc: BaseException, limit: int = LIMIT) -> str:
    """*exc* as its class and its `safe_reason` message."""
    body = safe_reason(exc, limit)
    return f"{type(exc).__name__}: {body}" if body else type(exc).__name__


__all__ = ["LIMIT", "exc_reason", "safe_reason"]
