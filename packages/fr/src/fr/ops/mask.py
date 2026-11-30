"""Masking identity values out of a reason line (spec 2026-10-22-fr-ops R5).

A check's reason is its last stdout line, which a careless probe can fill with the
credential it ran as. Every identity value is masked whole, line by line and token by
token (tokens of 6+ characters), each in its raw, base64 and URL-encoded forms; and a
base64-looking run in the line is decoded and masked when it carries any of those
pieces, so a truncated or re-wrapped encoding of a secret is caught too.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from urllib.parse import quote, quote_plus

MASK = "***"
MIN_TOKEN = 6
REASON_MAX = 200
_B64_RUN = re.compile(r"[A-Za-z0-9+/_-]{16,}={0,2}")


def _pieces(value: str) -> set[str]:
    lines = {line.strip() for line in value.splitlines()}
    tokens = {t for t in value.split() if len(t) >= MIN_TOKEN}
    return {p for p in ({value.strip()} | lines | tokens) if p}


def _forms(piece: str) -> set[str]:
    raw = piece.encode()
    encoded = {base64.b64encode(raw).decode(), base64.urlsafe_b64encode(raw).decode()}
    forms = {piece, quote(piece, safe=""), quote_plus(piece)}
    forms |= encoded | {e.rstrip("=") for e in encoded}
    return {f for f in forms if f == piece or len(f) >= MIN_TOKEN}


def _decodes_to_a_piece(run: str, pieces: set[str]) -> bool:
    body = run.rstrip("=")
    padded = body + "=" * (-len(body) % 4)
    for altchars in (None, b"-_"):
        try:
            decoded = base64.b64decode(padded, altchars=altchars, validate=False)
        except binascii.Error, ValueError:
            continue
        if any(p.encode() in decoded for p in pieces if len(p) >= MIN_TOKEN):
            return True
    return False


def mask(line: str, secrets: Iterable[str]) -> str:
    """`line` with every form of every secret replaced by `***`."""
    pieces: set[str] = set()
    for secret in secrets:
        if secret:
            pieces |= _pieces(secret)
    if not pieces:
        return line
    for form in sorted({f for p in pieces for f in _forms(p)}, key=len, reverse=True):
        line = line.replace(form, MASK)
    return _B64_RUN.sub(
        lambda m: MASK if _decodes_to_a_piece(m.group(0), pieces) else m.group(0), line
    )


def looks_like_a_body(line: str, limit: int = 200) -> bool:
    """A reason line that is a response body rather than a status: JSON-shaped, or long."""
    stripped = line.strip()
    return stripped.startswith(("{", "[")) or len(stripped) > limit


def passthrough_values(names: Sequence[str], environ: Mapping[str, str] | None = None) -> list[str]:
    """The values `env_passthrough` hands a probe, as secrets to mask. A value under
    `MIN_TOKEN` characters (`DEBUG=1`) is not one: masking it would mask every `1`."""
    env = os.environ if environ is None else environ
    return [v for n in names if len(v := env.get(n, "").strip()) >= MIN_TOKEN]


def sanitise_reason(line: str, secrets: Iterable[str], *, typed: bool = False) -> str:
    """THE one sanitiser for an op reason that is printed or recorded (R5, R7): every
    secret (identity and `env_passthrough` values) masked, whitespace collapsed to one
    line, and `""` for a line that looks like a response body, whoever the probe ran
    as; the caller then reports only the exit code. A `typed` reason (an operator's
    attest note, not a probe's output) is judged by its length alone (p3-r8)."""
    line = " ".join(mask(line, secrets).split())
    if typed:
        return "" if len(line) > REASON_MAX else line
    return "" if looks_like_a_body(line, REASON_MAX) else line


OUTPUT_LINES = 40
OUTPUT_LINE_MAX = 200
EVIDENCE_LINES = 3
EVIDENCE_MAX = 300


def last_line(out: str) -> str:
    """The last non-blank line of a probe's stdout, stripped: the line a reason used."""
    lines = [line for line in out.splitlines() if line.strip()]
    return lines[-1].strip() if lines else ""


CONTROL_PATTERN = r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]"
"""C0 and C1 control characters except tab and newline (ESC and CR included), and the
bidirectional overrides and isolates (U+202A-U+202E, U+2066-U+2069)."""
_CONTROL = re.compile(CONTROL_PATTERN)


def strip_control(text: str) -> str:
    """*text* without `CONTROL_PATTERN`'s characters, so a probe or a PR-authored line
    cannot overwrite a line, colour it, emit an OSC sequence or reorder its text to forge
    what the operator reads."""
    return _CONTROL.sub("", text)


def clip_output(out: str, secrets: Iterable[str]) -> str:
    """A checked probe's output for the screen: control characters stripped, the last
    `OUTPUT_LINES` lines, secrets masked, each line clipped to `OUTPUT_LINE_MAX`
    characters."""
    lines = mask(strip_control(out).rstrip(), secrets).splitlines()[-OUTPUT_LINES:]
    return "\n".join(line.rstrip()[:OUTPUT_LINE_MAX] for line in lines).strip("\n")


def evidence_lines(out: str, secrets: Iterable[str]) -> str:
    """The recordable evidence: the last `EVIDENCE_LINES` status lines of `out`, each
    through the reason sanitiser's own rules (secrets masked, whitespace collapsed, a
    body-shaped or over-`OUTPUT_LINE_MAX` line dropped — review p2-r1, p2-r2), joined
    with `; ` and clipped to `EVIDENCE_MAX` characters. The only part of a probe's
    output ever committed, so a JSON body or a token a server printed never is; `""`
    when no status line is left (the caller then records "no output")."""
    secrets = list(secrets)
    kept = [" ".join(mask(line, secrets).split()) for line in _status_lines(mask(out, secrets))]
    kept = [line for line in kept if line and not looks_like_a_body(line, OUTPUT_LINE_MAX)]
    return "; ".join(kept[-EVIDENCE_LINES:])[:EVIDENCE_MAX]


_STATUS_LINE = re.compile(r"^[A-Za-z0-9 ,.;()/%+#_*-]*$")
"""A recordable status line, by a narrow POSITIVE grammar (security review, third pass):
letters, digits, spaces and `, . ; ( ) / % + # _ * -`, nothing else. No colon, quote,
bracket, `=`, backtick or angle bracket, so no JSON, YAML, env assignment, URL or XML
fragment qualifies, and no quoting can hide anything because nothing is parsed. `***`
(a masked secret) is allowed. Three more rules (review p3-r8) drop what the grammar
lets through: a list item (`- ` or `* ` first), a word of `LONG_WORD` characters or
more, and a token-shaped word (`TOKEN_WORD` or more, letters AND digits)."""

LONG_WORD = 20
TOKEN_WORD = 12
_LIST_ITEM = re.compile(r"^[-*]\s")


def _token_shaped(word: str) -> bool:
    if len(word) >= LONG_WORD:
        return True
    return (
        len(word) >= TOKEN_WORD
        and any(c.isalpha() for c in word)
        and any(c.isdigit() for c in word)
    )


def _is_status(line: str) -> bool:
    stripped = line.strip()
    return (
        _STATUS_LINE.match(stripped) is not None
        and _LIST_ITEM.match(stripped) is None
        and not any(_token_shaped(w) for w in stripped.split())
    )


_STRUCTURE = re.compile(r"[{}\[\]]")
"""Any bracket anywhere in a probe's output: the output carries structured data."""


def _status_lines(out: str) -> list[str]:
    """*out*'s recordable lines, failing closed. Output with a bracket ANYWHERE records
    none of its lines: a body's lines cannot be told apart from status by shape, so none
    is trusted. Otherwise only lines passing `_is_status` are kept. "converged 3 of 3" passes;
    anything shaped like data does not, and evidence comes back "no output", never a body."""
    if _STRUCTURE.search(out):
        return []
    return [line for line in out.splitlines() if _is_status(line)]
