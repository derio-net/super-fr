"""The one hc (herdr-core) subprocess seam, beside `_herdr` for classic herdr.

`_run_hc` runs `hc <args> --json` and parses its JSON; hc's own error envelope
`{error: {kind, message, hint}}` (stderr, non-zero exit) becomes `HcError(kind=..., hint=...)`;
output that is not a JSON object is `HcError(kind="unreadable")`, never an empty answer.
Tests replace `_run_hc`; its answers are the captures under `tests/fixtures/hc/`.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any


class HcError(Exception):
    """An hc call failed: *kind* is the envelope's `error.kind` (`not_found`, `finished`,
    `blocked`, `status_mismatch`, ...) when hc printed one, `unreadable` when fr could not read
    hc's answer, and *hint* the envelope's `hint`
    (what hc says to do next), which the message also ends with."""

    def __init__(self, message: str, kind: str | None = None, hint: str | None = None) -> None:
        super().__init__(f"{message} (hint: {hint})" if hint else message)
        self.kind = kind
        self.hint = hint


def cause(exc: BaseException) -> str:
    """Why an hc call failed, in words that hold nothing a terminal shows: hc's own message,
    and another error's, may quote one (spec 2026-12-batch-operator-wait-alerts R17)."""
    if not isinstance(exc, HcError):
        return (exc.strerror if isinstance(exc, OSError) else None) or type(exc).__name__
    if exc.kind:
        return f"hc error {exc.kind}"
    under = exc.__cause__
    if isinstance(under, FileNotFoundError):
        return "hc is not on PATH"
    if isinstance(under, subprocess.TimeoutExpired):
        return "no answer in time"
    if isinstance(under, subprocess.CalledProcessError):
        return f"hc exited {under.returncode}"
    return "hc gave no reason"


def _envelope(detail: str) -> tuple[str | None, str | None, str | None]:
    """The envelope's kind, message and hint; each None when hc did not print it."""
    try:
        parsed = json.loads(detail)
    except ValueError:
        return None, None, None
    error = parsed.get("error") if isinstance(parsed, dict) else None
    if not isinstance(error, dict):
        return None, None, None
    kind, message, hint = error.get("kind"), error.get("message"), error.get("hint")
    return (
        (str(kind) if kind else None),
        (str(message) if message else None),
        (str(hint) if hint else None),
    )


def _run_hc(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
    """Run `hc <args> --json` and return its parsed JSON (`{}` for empty output).

    `--json` goes before a `--` separator when *args* has one (`hc keys <t> -- <chars>`):
    after it hc reads `--json` as one more key to press."""
    cut = args.index("--") if "--" in args else len(args)
    argv = ["hc", *args[:cut], "--json", *args[cut:]]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise HcError("hc is not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise HcError(f"hc {' '.join(args[:2])} timed out; inspect before retry") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip() or f"exit {exc.returncode}"
        kind, message, hint = _envelope(detail)
        raise HcError(f"hc {' '.join(args[:2])} failed: {message or detail}", kind, hint) from exc
    out = done.stdout.strip()
    if not out:
        return {}
    try:
        parsed = json.loads(out)
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        # Never an empty answer: a caller would read it as "no terminal" (review t8-r2).
        raise HcError(
            f"hc {' '.join(args[:2])} printed output that is not a JSON object: {out[:200]!r}",
            "unreadable",
        )
    return parsed


def terminals(reply: dict[str, Any]) -> list[dict[str, Any]]:
    """The `terminals` list of an `hc ls` answer. An answer without one is unreadable, never an
    empty listing (review t8-r2); an entry that is not an object is skipped."""
    listed = reply.get("terminals")
    if not isinstance(listed, list):
        raise HcError(f"hc ls answered no terminals list: {str(reply)[:200]!r}", "unreadable")
    return [e for e in listed if isinstance(e, dict)]
