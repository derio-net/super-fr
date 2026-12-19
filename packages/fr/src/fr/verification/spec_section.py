"""A spec's `## Verification` section — spec 2026-10-06 §B (R6).

One section in a fixed grammar, read by `fr plan self-review`, the walk and the
PR body (never compared as strings by those consumers — they call
`fr.verification.effective`):

    ## Verification

    strategy: candidate
    gate: <gate>                 (optional, run-level; spec 2026-10-14 R5)
    gate: <row-id>=<gate>        (optional, one row each)
    environments: <env>[, <env>…] (optional, once; spec 2026-11-29-tester-gate-walker R1)
    - <row-id>: <strategy|none> — <reason>
    settle.<conflicts|ci>: <off|report|fix> — <reason>
                                 (optional, one per key; spec 2026-11-23-pr-readiness-wait R6)

The `strategy:` line is optional (the shape's default stands in). The reason
after the em dash is optional HERE: whether one is owed depends on the
strategy's manifest (post-merge or `none`), which is `plan self-review`'s check,
not the grammar's. Any other line — prose, blank lines — is ignored, so the
section can explain itself; a line that LOOKS like the grammar (a bullet or a
`strategy:` line) but breaks it is an error naming the line.

A section with NO grammar line at all — no `strategy:` line, no bullet the row
grammar accepts — is not this section (review p3-r6): specs older than the
grammar used `## Verification` for prose bullets, and an in-flight run whose
spec is one of them must deliver unchanged, not fail closed.

A `settle.` line overrides one key of the repo's `git.settle` for this feature's PR. Its
reason is required, and any line that starts with `settle.` and breaks the grammar is an
error: an override is never ignored.

An `environments:` line declares the spec's environments, in order. A post-merge gate on
a `gate:` line may then name an instance, `<gate>@<env>`; an environment the line does not
declare, or one on a gate that is not post-merge, is an error naming the line (spec
2026-11-29-tester-gate-walker R2). Settle lines are not strategy grammar (review p2-r6):
a section holding only them (and prose) is still no `## Verification` section to
`parse_section`, so no strategy, gate or walk changes; `settle_overrides` reads them.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field

from fr.gates import (
    GATES,
    PRE_MERGE_GATE,
    PRE_MERGE_NOT_WRITTEN,
    GateInstance,
    parse_envs,
    read_old_gate,
)

_HEADING = re.compile(r"^##\s+Verification\s*$")
_ANY_H2 = re.compile(r"^##\s")
_FENCE = re.compile(r"^\s*(```|~~~)")
_NAME = r"[a-z][a-z0-9-]*"
_STRATEGY_LINE = re.compile(rf"^strategy:\s*(?P<name>{_NAME})\s*$")
_ROW_LINE = re.compile(
    rf"^-\s+(?P<row>[A-Za-z0-9][A-Za-z0-9._-]*):\s+(?P<strategy>{_NAME})"
    r"(?:\s+—\s+(?P<reason>\S.*?))?\s*$"
)
_GATE_LINE = re.compile(
    r"^gate:\s*(?:(?P<row>[A-Za-z0-9][A-Za-z0-9._-]*)=)?(?P<gate>[a-z][a-z0-9-]*(?:@[^\s=]*)?)\s*$"
)
_SETTLE_LINE = re.compile(
    r"^settle\.(?P<key>[a-z][a-z0-9_-]*):\s+(?P<mode>[a-z]+)\s+—\s+(?P<reason>\S.*?)\s*$"
)
SETTLE_KEYS = frozenset({"conflicts", "ci"})
SETTLE_OVERRIDE_MODES = frozenset({"off", "report", "fix"})
"""`fr.settings.model.SETTLE_MODES`, restated so the spec grammar reads no settings model
(`tests/unit/test_spec_section_settle.py` pins the two equal)."""
GATE_NAMES = (GATES - {PRE_MERGE_GATE}) | {"none"}
"""What a `gate:` line may name: the closed vocabulary, or `none` (no gate). Never
`ops-pre`: it comes from the plan's pre-merge ops alone (spec 2026-12-09-gates-and-queue
R29b)."""


class SectionError(ValueError):
    """A line of the `## Verification` section that breaks the grammar."""


@dataclass(frozen=True)
class RowLine:
    strategy: str
    reason: str | None


@dataclass(frozen=True)
class SettleOverride:
    mode: str
    reason: str


@dataclass(frozen=True)
class Section:
    strategy: str | None = None
    rows: dict[str, RowLine] = field(default_factory=dict)
    gate: str | None = None
    row_gates: dict[str, str] = field(default_factory=dict)
    settle: dict[str, SettleOverride] = field(default_factory=dict)
    envs: tuple[str, ...] = ()


def unlisted_envs(envs: tuple[str, ...], listed: Collection[str] | None) -> str | None:
    """Spec 2026-12-09-gates-and-queue R36b: the refusal of a spec whose `environments:`
    line names one the repo does not list, naming the setting and the fix; None when every
    one is listed. fr has no default: with no list (*listed* None) every named environment
    is unlisted."""
    missing = [e for e in envs if listed is None or e not in listed]
    if not missing:
        return None
    if listed is None:
        where = "lists none (add `environments:` at settings schema 4: on `fr-config` under "
        where += "quiet, or with `fr settings init --repo` at a terminal under repo)"
    else:
        where = f"lists {', '.join(listed) or 'none'}: add it there, or name a listed one"
    return (
        f"the spec's `environments:` line names {', '.join(missing)}, which the repo does not "
        f"list (`environments:` in .fr/settings.yaml {where})"
    )


def _section_span(text: str) -> tuple[int, list[tuple[int, str]]] | None:
    """`(heading line number, [(line number, line)])` of the section, or `None`
    without a section.

    Fenced code is skipped, so a spec that QUOTES the grammar in a code block
    (as the design spec does) is not mistaken for carrying the section.
    """
    heading = 0
    body: list[tuple[int, str]] | None = None
    fenced = False
    for n, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        if body is None:
            if _HEADING.match(line):
                heading, body = n, []
        elif _ANY_H2.match(line):
            break
        else:
            body.append((n, line))
    return None if body is None else (heading, body)


def _section_lines(text: str) -> list[tuple[int, str]] | None:
    """`(line number, line)` of the section body, or `None` without a section."""
    span = _section_span(text)
    return None if span is None else span[1]


def _is_grammar(line: str) -> bool:
    """Does `line` belong to the strategy grammar: any `strategy:` or `gate:` line, or a
    bullet the row grammar accepts? A `settle.` line does not (`settle_overrides`)."""
    return (
        line.startswith(("strategy:", "gate:", "environments:"))
        or _ROW_LINE.match(line) is not None
    )


def _settle_line(n: int, raw: str, settle: dict[str, SettleOverride]) -> None:
    m = _SETTLE_LINE.match(raw.strip())
    if m is None or m["key"] not in SETTLE_KEYS or m["mode"] not in SETTLE_OVERRIDE_MODES:
        raise SectionError(
            f"line {n}: malformed `settle.` line: {raw.strip()!r} — expected "
            f"`settle.<{'|'.join(sorted(SETTLE_KEYS))}>: "
            f"<{'|'.join(sorted(SETTLE_OVERRIDE_MODES))}> — <reason>`, the reason required"
        )
    if m["key"] in settle:
        raise SectionError(f"line {n}: a second `settle.{m['key']}:` line")
    settle[m["key"]] = SettleOverride(m["mode"], m["reason"])


def _envs(lines: list[tuple[int, str]]) -> tuple[str, ...]:
    """The section's declared environments; a second line or a bad name is an error."""
    envs: tuple[str, ...] | None = None
    for n, raw in lines:
        line = raw.strip()
        if not line.startswith("environments:"):
            continue
        if envs is not None:
            raise SectionError(f"line {n}: a second `environments:` line (already {envs!r})")
        try:
            envs = parse_envs(line.removeprefix("environments:"))
        except ValueError as e:
            raise SectionError(
                f"line {n}: malformed `environments:` line: {raw!r} — {e}; expected "
                "`environments: <env>[, <env>…]`"
            ) from e
    return envs or ()


def _gate_value(n: int, raw: str, gate: str, envs: tuple[str, ...]) -> str:
    """A `gate:` line's gate, checked: a gate name, or a post-merge gate instance whose
    environment the section declares (R2). An old name reads as its new one (R29b)."""
    gate = read_old_gate(gate)
    if gate.partition("@")[0] == PRE_MERGE_GATE:
        raise SectionError(f"line {n}: `gate:` line {raw!r} names {PRE_MERGE_NOT_WRITTEN}")
    if "@" not in gate:
        if gate not in GATE_NAMES:
            raise SectionError(
                f"line {n}: malformed `gate:` line: {raw!r} — expected `gate: <gate>` or "
                f"`gate: <row-id>=<gate>` with a gate of {sorted(GATE_NAMES)}"
            )
        return gate
    try:
        instance = GateInstance.parse(gate)
    except ValueError as e:
        raise SectionError(
            f"line {n}: malformed `gate:` line: {raw!r} — {gate!r} names an environment, "
            f"which only a post-merge gate takes: {e}"
        ) from e
    if instance.env not in envs:
        raise SectionError(
            f"line {n}: `gate:` line {raw!r} names environment {instance.env!r}, which is "
            f"not declared (environments: {', '.join(envs) or 'none'})"
        )
    return gate


def parse_section(text: str) -> Section | None:
    """The spec's `## Verification` section, or `None` when it has none (or
    only a pre-grammar prose one)."""
    lines = _section_lines(text)
    if lines is None or not any(_is_grammar(raw.strip()) for _, raw in lines):
        return None

    strategy: str | None = None
    gate: str | None = None
    row_gates: dict[str, str] = {}
    rows: dict[str, RowLine] = {}
    settle: dict[str, SettleOverride] = {}
    envs = _envs(lines)
    for n, raw in lines:
        line = raw.strip()
        if line.startswith("settle."):
            _settle_line(n, raw, settle)
        elif line.startswith("gate:"):
            m = _GATE_LINE.match(line)
            if m is None:
                raise SectionError(
                    f"line {n}: malformed `gate:` line: {raw!r} — expected `gate: <gate>` or "
                    f"`gate: <row-id>=<gate>` with a gate of {sorted(GATE_NAMES)}"
                )
            value = _gate_value(n, raw, m["gate"], envs)
            if m["row"] is None:
                if gate is not None:
                    raise SectionError(f"line {n}: a second `gate:` line (already {gate!r})")
                gate = value
            else:
                if m["row"] in row_gates:
                    raise SectionError(f"line {n}: row {m['row']!r} has more than one `gate:` line")
                row_gates[m["row"]] = value
        elif line.startswith("strategy:"):
            m = _STRATEGY_LINE.match(line)
            if m is None:
                raise SectionError(
                    f"line {n}: malformed `strategy:` line: {raw!r} — it holds only the name "
                    "(`strategy: <name>`); put reasons on the per-row lines "
                    "(`- <row-id>: <strategy|none> — <reason>`)"
                )
            if strategy is not None:
                raise SectionError(f"line {n}: a second `strategy:` line (already {strategy!r})")
            strategy = m["name"]
        elif line.startswith("- "):
            m = _ROW_LINE.match(line)
            if m is None:
                raise SectionError(
                    f"line {n}: malformed row line {raw!r} "
                    "(expected `- <row-id>: <strategy|none> — <reason>`)"
                )
            if m["row"] in rows:
                raise SectionError(f"line {n}: row {m['row']!r} appears more than once")
            rows[m["row"]] = RowLine(m["strategy"], m["reason"])
    return Section(
        strategy=strategy, rows=rows, gate=gate, row_gates=row_gates, settle=settle, envs=envs
    )


def settle_overrides(text: str) -> dict[str, SettleOverride]:
    """The section's `settle.` lines, whether or not it holds strategy grammar; empty
    without a section. A malformed one raises `SectionError` naming the line."""
    settle: dict[str, SettleOverride] = {}
    for n, raw in _section_lines(text) or []:
        if raw.strip().startswith("settle."):
            _settle_line(n, raw, settle)
    return settle


_NO_SECTION = (
    "the spec has no `## Verification` section: add one — a `## Verification` heading, "
    "then `strategy: <name>` (and `- <row-id>: <strategy|none> — <reason>` lines, or "
    "`gate: <gate>`) — and run this again"
)


def _eol(line: str) -> str:
    return "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""


def _replace(lines: list[str], n: int, content: str) -> None:
    lines[n - 1] = content + _eol(lines[n - 1])


def _insert(lines: list[str], at: int, content: str, eol: str) -> None:
    """Put `content` as the line at index `at`, giving a last line that lacked a
    line ending one first."""
    if at > 0 and not _eol(lines[at - 1]):
        lines[at - 1] += eol
        lines.insert(at, content)
    else:
        lines.insert(at, content + eol)


def _set_line(text: str, kind: str, row: str | None, content: str) -> str:
    """Rewrite the section's one `kind` line (`strategy` | `gate` | `bullet`, for
    `row` where it has one) to `content`, or insert it beside its kind."""
    span = _section_span(text)
    if span is None:
        raise SectionError(_NO_SECTION)
    heading, body = span
    lines = text.splitlines(keepends=True)
    eol = _eol(lines[heading - 1]) or "\n"
    stripped = [(n, raw.strip()) for n, raw in body]

    def gate_row(line: str) -> str | None:
        m = _GATE_LINE.match(line) if line.startswith("gate:") else None
        return m["row"] if m is not None else None

    def is_gate(line: str) -> bool:
        return line.startswith("gate:") and _GATE_LINE.match(line) is not None

    def bullet_row(line: str) -> str | None:
        m = _ROW_LINE.match(line)
        return m["row"] if m is not None else None

    if kind == "strategy":
        hit = next((n for n, ln in stripped if ln.startswith("strategy:")), None)
    elif kind == "gate":
        hit = next(
            (n for n, ln in stripped if is_gate(ln) and gate_row(ln) == row),
            None,
        )
    else:
        hit = next((n for n, ln in stripped if bullet_row(ln) == row), None)
    if hit is not None:
        if kind == "bullet":
            # An existing bullet keeps its rationale; only a new one carries `reason`.
            old = _ROW_LINE.match(dict(stripped)[hit])
            if old is not None and old["reason"]:
                content = content.split(" — ", 1)[0] + f" — {old['reason']}"
            else:
                content = content.split(" — ", 1)[0]
        _replace(lines, hit, content)
        return "".join(lines)

    def last(pred: object) -> int | None:
        found = [n for n, ln in stripped if pred(ln)]  # type: ignore[operator]
        return found[-1] if found else None

    first_grammar = next((n for n, ln in stripped if _is_grammar(ln)), None)
    after: int | None  # insert after this line number; None = before the first grammar line
    if kind == "strategy":
        after = None
    elif kind == "gate" and row is None:
        after = last(lambda ln: ln.startswith("strategy:"))
    elif kind == "gate":
        after = last(is_gate) or last(lambda ln: ln.startswith("strategy:"))
    else:
        after = last(lambda ln: bullet_row(ln) is not None) or last(_is_grammar)
    if after is not None:
        _insert(lines, after, content, eol)
    elif first_grammar is not None:
        _insert(lines, first_grammar - 1, content, eol)
    else:
        at = heading  # after the heading and the blank lines that follow it
        while at < len(lines) and not lines[at].strip():
            at += 1
        nxt_is_h2 = at < len(lines) and _ANY_H2.match(lines[at]) is not None
        _insert(lines, at, content, eol)
        if at + 1 < len(lines) and lines[at + 1].strip() and not nxt_is_h2:
            lines.insert(at + 1, eol)  # keep the prose a paragraph apart
    return "".join(lines)


def _checked_instance(text: str, gate: str) -> None:
    """`fr verification set --gate <gate>@<env>`: a post-merge gate instance whose
    environment the section already declares (R2), else `SectionError`."""
    try:
        instance = GateInstance.parse(gate)
    except ValueError as e:
        raise SectionError(str(e)) from e
    lines = _section_lines(text)
    envs = _envs(lines) if lines is not None else ()
    if instance.env not in envs:
        raise SectionError(
            f"gate {gate!r} names environment {instance.env!r}, which the section does not "
            f"declare (environments: {', '.join(envs) or 'none'})"
        )


def rewrite_section(
    text: str,
    *,
    strategy: str | None = None,
    row: str | None = None,
    gate: str | None = None,
    reason: str | None = None,
) -> str:
    """`text` with the section's matching grammar line inserted or rewritten and
    every other byte kept (`fr verification set`, spec 2026-10-14 R8).

    Without `row`: `strategy` sets the `strategy:` line and `gate` the run-level
    `gate:` line. With `row`: `strategy` sets that row's bullet (`reason` after
    the em dash) and `gate` its `gate: <row>=` line. `SectionError` for no
    section, a name outside the grammar, or a reason that is not one line."""
    if strategy is not None and re.fullmatch(_NAME, strategy) is None:
        raise SectionError(f"strategy {strategy!r} is not a strategy name (lowercase, dashes)")
    if gate is not None and "@" in gate:
        _checked_instance(text, gate)
    elif gate is not None and gate not in GATE_NAMES:
        raise SectionError(f"gate {gate!r} is not one of {sorted(GATE_NAMES)}")
    if row is not None and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", row) is None:
        raise SectionError(f"{row!r} is not a row id")
    if reason is not None and (not reason.strip() or "\n" in reason or "\r" in reason):
        raise SectionError("the reason must be one non-empty line")
    out = text
    if strategy is not None:
        if row is None:
            out = _set_line(out, "strategy", None, f"strategy: {strategy}")
        else:
            tail = f" — {reason.strip()}" if reason else ""
            out = _set_line(out, "bullet", row, f"- {row}: {strategy}{tail}")
    if gate is not None:
        content = f"gate: {gate}" if row is None else f"gate: {row}={gate}"
        out = _set_line(out, "gate", row, content)
    if out == text and _section_span(text) is None:
        raise SectionError(_NO_SECTION)
    return out
