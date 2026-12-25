"""Text, Markdown and recoverable figures for a `DebtReport` (R2, R11).

The Markdown body carries two comments: the idempotence marker and the figures
as base64 JSON. Base64 holds no `-->`, so free text in a row note cannot end
the comment early; and the figures are counts, never free text.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from typing import Any

from fr._hosts import without_url_creds
from fr.debt.model import AcceptanceDebt, DebtReport, DebtRow, SourceStatus
from fr.inert import inert_cell
from fr.settings import DISABLED

MARKER = "<!-- fr-technical-debt -->"
BOT_LOGINS = frozenset({"github-actions[bot]", "app/github-actions"})
"""The workflow's own bot: the one author besides the viewer whose digest is trusted. Both
entries ask for a bot (`fr.triage.logins.matches`), so GraphQL's bare `github-actions` counts
only on a record that says the account is a bot, never a user who took that name."""
FIGURES_PREFIX = "<!-- fr-debt-figures:"
ROW_LIMIT = 50
BODY_LIMIT = 60000
CELL_LIMIT = 200
_FIGURES_RE = re.compile(r"<!-- fr-debt-figures:([A-Za-z0-9+/=]*) -->")


_CSI = r"\x1b\[[0-?]*[ -/]*[@-~]"
"""A whole terminal sequence such as `ESC[0;31m`: inside a masked value its `;` ends nothing."""
_ESCAPE = re.compile(rf"{_CSI}|\x1b[ -/]*[0-Z\\^-~]")
_EDGE = "\ue000"
"""Put after a terminal sequence while the masks run: its last letter (`ESC[31m`) would else
join the token behind it into one word, and no mask would match."""
_TOKENS = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{10,})"
)
_HOME = re.compile(r"(?:/Users|/home)/[^/\s]+")
# An Authorization header in any spelling: a shell `-H "..."`, JSON, a dict repr, `key=value`.
# The name, its separator and an optional opening quote. A KNOWN scheme (`_AUTH_SCHEMES`)
# followed by spaces or tabs keeps its name and masks one credential word. Anything else -
# Digest, an unknown first word, or no scheme - is masked to the matching closing quote
# (`\\"` escapes skipped), else to the end of the line (Digest) or the next quote: a
# credential is never kept as a "scheme" (p1-r1, l-security-r1), at the cost of masking
# prose that follows an unknown value.
_AUTH_SCHEMES = "bearer|basic|token|negotiate|ntlm|privatetoken|gitlab-ci-token"
"""Schemes whose credential is one word: the scheme is kept and that word masked."""
_AUTH_PARAM_SCHEMES = "digest|aws4-hmac-sha256|hoba|mutual|vapid|scram-sha-1|scram-sha-256"
"""Schemes whose credential is a parameter list (`Credential=..., Signature=...`): the
scheme is kept and everything after it masked, to the closing quote or the end of the line."""
_AUTH_HEADER = re.compile(
    r"(?i)(?P<head>\bauthorization[\"']?[ \t]*[:=][ \t]*(?P<q>[\"'])?)"
    rf"(?:(?P<scheme>{_AUTH_SCHEMES})[ \t]+(?:{_CSI}|[^\s,;'\"])+"
    rf"|(?P<digest>(?:{_AUTH_PARAM_SCHEMES})[ \t]+)(?(q)(?:\\.|(?!(?P=q))[^\\\n])*|[^\n]*)"
    r"|(?(q)(?:\\.|(?!(?P=q))[^\\\n])*|[^\n\"']*))"
)
# A token parameter: `access_token=`, `private_token=`, YAML `token: ...`, JSON `"token": "..."`.
# Spaces and tabs around the separator; the value may sit on the next line only when that
# line is indented (a YAML continuation), so an unrelated next line is left alone (p1-r3).
# A bare `token` after `/` is a URL path segment, not a parameter; a longer word that ends in
# `token` (`access_token`, `refreshToken`, `authtoken`, in any case) never is (super-fr#1852).
_TOKEN_NAME = re.compile(
    r"(?i)(?:(?<![/\w])token|\b\w+token)[\"']?[ \t]*[:=][ \t]*(?:\r?\n[ \t]+)?[\"']?"
)
# What such a name's value is. One with a known scheme (`apiToken: Bearer abc`) is masked whole,
# whatever punctuation or colour code stands before the scheme (`[token abc]`): the scheme word
# alone would leave the credential behind it. A terminal sequence is never also read as
# punctuation: two readings of each would double the time per sequence.
_TOKEN_WORDS = rf"(?:{_CSI}|[^\s&'\",;])+"
_TOKEN_SCHEME = (
    rf"(?:{_CSI}|(?!{_CSI})[^\w\s&'\",;])*(?:{_AUTH_SCHEMES})(?:{_CSI})*[ \t]+{_TOKEN_WORDS}"
)
_TOKEN_VALUE = re.compile(rf"(?i)(?:{_TOKEN_SCHEME}|{_TOKEN_WORDS})")
_TOKEN_SCHEME_VALUE = re.compile(rf"(?i){_TOKEN_SCHEME}")
# Gitea's `token <40 hex>` scheme outside a header; a bare SHA or `commit <sha>` stays.
_TOKEN_WORD = re.compile(r"(?i)\btoken[ \t]+[0-9a-f]{40}\b")


def _mask_auth(m: re.Match[str]) -> str:
    head = m.group("head")
    if m.group("scheme"):
        return f"{head}{m.group('scheme')} ***"
    if m.group("digest"):  # Digest: every parameter after the scheme word is credential material
        return f"{head}{m.group('digest').strip()} ***"
    return f"{head}***"


def _mask_params(text: str) -> str:
    """*text* with the value of every `*token` parameter masked. The names are found first, in
    the text as it stands, and a value may hold the next name (`InvalidToken: token: abc`): each
    name masks what follows it, so no value can hide another."""
    out: list[str] = []
    at = 0  # the end of what is masked or copied
    for name in _TOKEN_NAME.finditer(text):
        start = name.end()
        # Inside a masked value the rest of that word is masked already; only a scheme here
        # reaches past it. Reading the word again for each name would take quadratic time.
        value = (_TOKEN_SCHEME_VALUE if start < at else _TOKEN_VALUE).match(text, start)
        if value is None or value.end() <= at:
            continue
        if start >= at:
            out += (text[at:start], "***")
        at = value.end()
    return "".join((*out, text[at:]))


def redact(text: str) -> str:
    """*text* with URL credentials, token-shaped strings, Authorization header values,
    `*token` parameters, Gitea `token <hex>` credentials and home paths removed.
    Applied to everything fr echoes from a forge or a subprocess, and to every
    cell published in a body."""
    # The parameters last: a value may hold the word another mask knows a credential by
    # (`giteaToken: token <hex>`), and masking that word would leave the credential.
    for mask in (_mask_known, _mask_params):
        # As it stands first: an ESC with no sequence of its own would take a secret's first
        # letter for its end. Then with the edges, for a secret right after a real sequence.
        text = mask(text)
        text = mask(_ESCAPE.sub(lambda m: m[0] + _EDGE, text)).replace(_EDGE, "")
    return _HOME.sub("~", text)


def _mask_known(text: str) -> str:
    """*text* with every credential masked that is known by more than a parameter's name."""
    text = without_url_creds(text)  # first: `x-access-token:SECRET@host` is no token parameter
    text = _AUTH_HEADER.sub(_mask_auth, text)
    text = _TOKEN_WORD.sub("token ***", text)
    return _TOKENS.sub("***", text)


# `fr.ghclient.UnsupportedForgeOperation`'s fixed message, as `compute` records it
# (`<ExceptionName>: <message>`); a test builds the `why` from the real exception, so a
# change to that message fails there and not here.
_UNSUPPORTED = re.compile(
    r"UnsupportedForgeOperation: `[^`]+` is not supported on the (?P<backend>.+?) backend yet "
    r"\(tracked in (?P<issue>[^)]+)\)",
    re.DOTALL,  # a token carrying a newline still matches, and is then refused as not fixed-shape
)
_BACKEND = re.compile(r"[a-z]+")
_TRACKER = re.compile(r"gh#[0-9]+|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+")  # ASCII only


def source_category(name: str, st: SourceStatus) -> str:
    """The fixed, publishable category of a source's state. The detailed reason
    stays in `fr debt`'s terminal output (`fr debt issue` prints it on stderr, so
    the CI log has it), never in a body."""
    why = st.why.lower()
    if DISABLED in why:
        return DISABLED
    if st.state == "unavailable":
        unsupported = _UNSUPPORTED.fullmatch(st.why) if name == "forge" else None
        if unsupported:  # the backend and issue reach a body only as fixed-shape tokens
            backend, issue = unsupported["backend"], unsupported["issue"]
            if _BACKEND.fullmatch(backend) and _TRACKER.fullmatch(issue):
                return f"not supported on {backend} ({issue})"
            return "not supported by this forge"
        if "offline" in why:
            return "offline"
        if "tracking" in why:
            return "tracking none"
        if name == "matrix":
            return "matrix unreadable"
        return "forge error" if name == "forge" else f"{name} unavailable"
    if "fetch failed" in why:
        return "fetch failed"
    if "partial" in why:
        return "partial: listing cap reached"
    if "unreadable" in why:
        return "unreadable, skipped"
    return "see `fr debt`"


def figures(report: DebtReport) -> dict[str, Any]:
    """The counts a forge-only reader recovers without a checkout."""
    return {
        "schema": 1,
        "acceptance": dict(sorted(report.acceptance.by_status.items())),
        "acceptance_available": report.acceptance.available,
        "acceptance_local_debt": report.acceptance.local_debt,
        "plans": {
            "archivable": len(report.plans.archivable),
            "stale": len(report.plans.stale),
            "manual_open": len(report.plans.manual_open),
        },
        "owed": report.owed_counted(),
        "owed_items": len(report.owed),
        "total": report.debt_total(),
        "generated_at": report.generated_at,
    }


BODY_READ_LIMIT = 64 * 1024
"""A body longer than this is never searched for figures: the renderer's own bodies stop at
`BODY_LIMIT`, so anything larger was not written by it."""
PAYLOAD_LIMIT = 8 * 1024
"""The base64 payload of a figures block, before it is decoded."""
_SHORT = 200


def _scalar(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int)) or (isinstance(v, str) and len(v) <= _SHORT)


def _flat(data: dict[str, Any]) -> bool:
    """Whether *data* is a flat dict of ints and short strings, or one level of such
    dicts (the `acceptance` and `plans` counts): nothing deeper, no lists."""
    for k, v in data.items():
        if not isinstance(k, str) or len(k) > _SHORT:
            return False
        if isinstance(v, dict):
            if not all(
                isinstance(k2, str) and len(k2) <= _SHORT and _scalar(v2) for k2, v2 in v.items()
            ):
                return False
        elif not _scalar(v):
            return False
    return True


def parse_figures(body: str) -> dict[str, Any] | None:
    """The figures embedded in an issue body, or None (absent, unreadable or out of
    bounds). The input is bounded BEFORE it is decoded, because a body is forge text."""
    if not body or len(body) > BODY_READ_LIMIT:
        return None
    # The LAST block: the renderer appends it after every free-text section.
    found = _FIGURES_RE.findall(body)
    if not found:
        return None
    m_group = found[-1]
    if len(m_group) > PAYLOAD_LIMIT:
        return None
    try:
        data = json.loads(base64.b64decode(m_group, validate=True))
    except binascii.Error, ValueError:
        return None
    return data if isinstance(data, dict) and _flat(data) else None


def _encode(report: DebtReport) -> str:
    raw = json.dumps(figures(report), sort_keys=True).encode()
    return f"{FIGURES_PREFIX}{base64.b64encode(raw).decode()} -->"


def _cell(s: str) -> str:
    """One published table cell: redacted, cut to `CELL_LIMIT`, then one code span
    (`fr.inert`): a row, a journal entry and a plan name are read from the unreviewed
    `fr` branch under quiet, so no mention, link, image or HTML in them may render
    (l-security-r1). Under every placement, so the issue reads the same everywhere. A
    `<!--` is broken apart first: the marker and the figures block are found in the raw
    body, where a code span does not hide one."""
    flat = redact(" ".join((s or "").split())).replace("<!--", "< !--")
    return inert_cell(flat, limit=CELL_LIMIT)


def _term(s: str) -> str:
    """A cell's text for the terminal: redacted and cut, no Markdown."""
    s = redact(" ".join((s or "").split()))
    return s if len(s) <= CELL_LIMIT else s[: CELL_LIMIT - 1] + "…"


def _walked(walked_at: str | None) -> str:
    return f"walked {walked_at[:10]}" if walked_at else "walked, undated"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows[:ROW_LIMIT]]
    if len(rows) > ROW_LIMIT:
        out.append(f"\n… {len(rows) - ROW_LIMIT} more — run `fr debt`")
    return out


def _counts_line(by_status: dict[str, int]) -> str:
    return ", ".join(f"{s} {n}" for s, n in sorted(by_status.items())) or "no rows"


def _acceptance_off(report: DebtReport) -> bool:
    matrix = report.sources.get("matrix")
    return matrix is not None and DISABLED in matrix.why


def _status(r: DebtRow) -> str:
    """A row's status, with `contested` beside it when a stale amendment merged on it
    (and `retired` before that when the row has left the matrix)."""
    return status_tag(r.status, retired=r.retired, contested=r.contested, local=r.local_debt)


def status_tag(
    status: str, *, retired: bool = False, contested: bool = False, local: str | None = None
) -> str:
    """`<status>[, retired][, contested][, <local reason>]`: the one rendering `fr debt`,
    the digest and `fr acceptance status` share (`local, stale: <path>`, spec
    2026-11-14-acceptance-local-status R5)."""
    return ", ".join(
        [
            status,
            *(["retired"] if retired else []),
            *(["contested"] if contested else []),
            *([local] if local else []),
        ]
    )


def acceptance_section(acc: AcceptanceDebt, *, off: bool = False) -> str:
    """`## Acceptance debt`: the section `fr acceptance digest` re-renders."""
    lines = ["## Acceptance debt", ""]
    if off:
        lines.append(f"Acceptance is {DISABLED}.")
        return "\n".join(lines)
    if not acc.available:
        lines.append("Acceptance debt is unavailable: the matrix could not be read.")
        return "\n".join(lines)
    lines += [f"Counts: {_counts_line(acc.by_status)}.", ""]
    debt = [r for r in acc.rows if r.is_debt]
    if not debt:
        lines.append("No open acceptance debt.")
    else:
        lines += _table(
            ["id", "status", "acceptance", "notes"],
            [[r.id, _status(r), r.acceptance, r.notes] for r in debt],
        )
    return "\n".join(lines)


def _plans_section(report: DebtReport) -> list[str]:
    p = report.plans
    lines = ["## Plans", ""]
    if not (p.archivable or p.stale or p.manual_open):
        return [*lines, "No plan debt."]
    if p.archivable:
        lines += ["### Merged complete, not archived", ""]
        lines += _table(
            ["plan", "merged", "command"],
            [
                [
                    a.name,
                    f"{a.age_days} days ago" if a.age_days is not None else "unknown",
                    a.command,
                ]
                for a in p.archivable
            ],
        )
        lines.append("")
    if p.stale:
        lines += [f"### In progress and stale (>{report.stale_days} days)", ""]
        lines += _table(
            ["plan", "idle", "basis"],
            [
                [s.name, f"{s.idle_days} days" if s.idle_days is not None else "unknown", s.basis]
                for s in p.stale
            ],
        )
        lines.append("")
    if p.manual_open:
        lines += ["### Merged, manual phases open", ""]
        lines += _table(
            ["plan", "open phases"],
            [[m.name, ", ".join(str(n) for n in m.phases)] for m in p.manual_open],
        )
    return lines


def _owed_section(report: DebtReport) -> list[str]:
    lines = ["## Owed", ""]
    if not report.owed:
        return [*lines, "Nothing owed."]
    return lines + _table(
        ["key", "source", "what", "how"],
        [[o.key, o.source, o.title, o.how] for o in report.owed],
    )


def markdown(report: DebtReport) -> str:
    """The `<repo>: Technical debt` issue body (R9, R11); under 60,000 chars."""
    lines = [f"# Technical debt ({report.generated_at[:10]})", ""]
    unavailable = [
        f"{k}: {source_category(k, v)}"
        for k, v in report.sources.items()
        if v.state == "unavailable"
    ]
    if unavailable:
        lines += ["Unavailable sources: " + "; ".join(unavailable), ""]
    partial = [
        f"{k}: {source_category(k, v)}"
        for k, v in report.sources.items()
        if v.state == "read" and v.why
    ]
    if partial:
        lines += ["Notes: " + "; ".join(partial), ""]
    if (
        report.debt_total() == 0
        and not unavailable
        and (report.acceptance.available or _acceptance_off(report))
    ):
        lines += ["No technical debt.", ""]
    lines += [
        acceptance_section(report.acceptance, off=_acceptance_off(report)),
        "",
        *_plans_section(report),
        "",
    ]
    lines += _owed_section(report)
    tail = f"\n\n{MARKER}\n{_encode(report)}\n\n_generated by `fr debt`_"
    body = "\n".join(lines)
    if len(body) + len(tail) < BODY_LIMIT:
        return body + tail
    room = BODY_LIMIT - len(tail) - 100
    return body[:room] + "\n\n… truncated — run `fr debt`" + tail


def text(report: DebtReport) -> str:
    """The terminal rendering of `fr debt`."""
    acc = report.acceptance
    out = [f"Technical debt — {report.debt_total()} item(s), generated {report.generated_at}", ""]
    for name, st in report.sources.items():
        if st.state == "unavailable":
            out.append(f"! {name} unavailable: {redact(st.why)}")
    out.append("Acceptance:")
    if _acceptance_off(report):
        out.append(f"  {DISABLED}")
    elif not acc.available:
        out.append("  unavailable (the matrix could not be read)")
    else:
        out.append(f"  {_counts_line(acc.by_status)}")
        out += [f"  {r.id} [{_status(r)}] {_term(r.acceptance)}" for r in acc.rows if r.is_debt]
        out += [f"  {r.id} [{_walked(r.walked_at)}]" for r in acc.rows if r.status == "walked"]
        out += [
            f"  {r.id} [local {r.local_at[:10] if r.local_at else 'undated'}]"
            for r in acc.rows
            if r.status == "local" and not r.is_debt
        ]
    out.append("Plans:")
    p = report.plans
    out += [
        f"  archivable {a.name}"
        + (f" (merged {a.age_days} days ago)" if a.age_days is not None else "")
        + f": {a.command}"
        for a in p.archivable
    ]
    out += [
        f"  stale {s.name}"
        + (f" ({s.idle_days} days idle, {s.basis})" if s.idle_days is not None else "")
        for s in p.stale
    ]
    out += [
        f"  manual-open {m.name}: phases {', '.join(str(n) for n in m.phases)}"
        for m in p.manual_open
    ]
    if not (p.archivable or p.stale or p.manual_open):
        out.append("  none")
    out.append("Owed:")
    out += [
        f"  {o.key} ({o.source}) {o.title}" + (f" — {o.how}" if o.how else "") for o in report.owed
    ]
    if not report.owed:
        out.append("  none")
    return "\n".join(out)
