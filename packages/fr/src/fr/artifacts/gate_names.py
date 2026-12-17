"""The old gate name `devops` becomes `ops-post` in every live carrier (spec
2026-12-09-gates-and-queue R29b, R57).

- `spec` 3 -> 4: a `gate:` line of `## Verification` and a Test Plan step's leading tag;
  a spec whose `environments:` names one longer than `ENV_MAX` is refused by name and
  left byte-identical (R29a).
- `journal` 5 -> 6: a header's `gate=` token and the `exit-baseline` decision's
  `run_gate` and `row_gates` values.
- `verification-config` (stamped by its location, so a `Repair`): a strategy manifest's
  top-level `gate:` line.

Each rewrite is text-only and inside the file, so it also runs in memory over a merged
feature's frozen root (`fr.artifacts.runner.migrate_text`), which keeps its `devops`
lines on disk for good: `fr.gates.read_old_gate` stays their reader. Every other byte is
kept; a body already in the new form is recognised (nothing to rewrite) and only stamped.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.runner import IN_MEMORY, MIGRATIONS, Repair, SchemaMigration
from fr.gates import ENV_LIMIT, ENV_MAX, OLD_GATE_NAMES, read_old_gate

SPEC_VERSION = 4
"""The first spec stamp that may not carry an old gate name."""
JOURNAL_VERSION = 6
"""The first journal stamp that may not carry an old gate name."""

_OLD = "|".join(re.escape(name) for name in OLD_GATE_NAMES)
OLD_NAMES = " or ".join(f"`{name}`" for name in OLD_GATE_NAMES)
"""The old gate names as a message names them: built from `OLD_GATE_NAMES`, so no literal
here spells one (`tests/unit/test_gate_vocabulary.py`'s tripwire)."""
_FENCE = re.compile(r"^\s*(```|~~~)")
_JOURNAL_HEADER = "<!-- fr:journal "
_JOURNAL_TOKEN = re.compile(rf"(?P<head>\sgate=)(?P<gate>{_OLD})(?=\s)")
_BASELINE_HEADER = re.compile(r"\sid=exit-baseline(?=\s)")
_BASELINE_VALUE = re.compile(
    rf"^(?P<head>(?:run_gate|  [^\s:][^:]*):\s+)(?P<gate>{_OLD})(?P<tail>(?:@\S*)?\s*)$"
)
_STRATEGY_GATE = re.compile(
    rf"^(?P<head>gate:\s*)(?P<q>['\"]?)(?P<gate>{_OLD})(?P=q)(?P<tail>\s*(?:#.*)?)$"
)


def _new(m: re.Match[str]) -> str:
    """The match with its `gate` group read through `read_old_gate`, every other byte kept."""
    s = m.string
    return s[m.start() : m.start("gate")] + read_old_gate(m["gate"]) + s[m.end("gate") : m.end()]


def _replace(raw: str, m: re.Match[str]) -> str:
    """Line *raw* (matched without its ending) with *m* rewritten."""
    body, end = _line(raw)
    return body[: m.start()] + _new(m) + body[m.end() :] + end


def _line(raw: str) -> tuple[str, str]:
    """*raw* split into its text and its line ending, so a rewrite keeps the ending."""
    body = raw.rstrip("\r\n")
    return body, raw[len(body) :]


# --- spec ------------------------------------------------------------------------------


Span = tuple[int, int]
"""Where, in a line's text, an old gate name (or instance) sits: what the rewrite replaces."""


def _verification_sites(text: str) -> dict[int, Span]:
    """Each `gate:` line of `## Verification` naming an old gate, read as
    `fr.verification.spec_section` reads it: its section span (fenced code skipped, ended
    only by a `##` heading) and its `_GATE_LINE` over the stripped line."""
    from fr.verification.spec_section import _GATE_LINE, _section_span

    span = _section_span(text)
    sites: dict[int, Span] = {}
    for n, raw in span[1] if span is not None else ():
        stripped = raw.strip()
        if not stripped.startswith("gate:") or (m := _GATE_LINE.match(stripped)) is None:
            continue
        if m["gate"].partition("@")[0] in OLD_GATE_NAMES:
            indent = len(raw) - len(raw.lstrip())
            sites[n - 1] = (indent + m.start("gate"), indent + m.end("gate"))
    return sites


def _test_plan_sites(text: str, lines: list[str]) -> dict[int, Span]:
    """Each Test Plan step whose leading tag names an old gate, read as `fr.spec` reads it
    (`test_plan_steps`, then `_TAG_RE` over the item's text): a tag with no whitespace and
    text after it is prose, and stays. A Test Plan the reader refuses has none."""
    from fr.spec import _ITEM_RE, _TAG_RE, TestPlanHeadingError, test_plan_steps

    try:
        steps = test_plan_steps(text)
    except TestPlanHeadingError, ValueError:
        return {}
    sites: dict[int, Span] = {}
    for step in steps:
        if step.line is None:
            continue
        body, _ = _line(lines[step.line])
        item = _ITEM_RE.match(body)
        tag = _TAG_RE.match(item.group(1)) if item is not None else None
        if item is None or tag is None or tag[1].partition("@")[0] not in OLD_GATE_NAMES:
            continue
        at = item.start(1)
        sites[step.line] = (at + tag.start(1), at + tag.end(1))
    return sites


def _spec_sites(text: str) -> dict[int, Span]:
    lines = text.splitlines(keepends=True)
    return {**_verification_sites(text), **_test_plan_sites(text, lines)}


def _long_environments(text: str) -> list[str]:
    """The environment names longer than `ENV_MAX` on `## Verification`'s `environments:`
    lines, stripped as `spec_section._envs` strips them."""
    from fr.verification.spec_section import _section_span

    span = _section_span(text)
    out: list[str] = []
    for _, raw in span[1] if span is not None else ():
        line = raw.strip()
        if line.startswith("environments:"):
            names = (n.strip() for n in line.removeprefix("environments:").split(","))
            out.extend(n for n in names if len(n) > ENV_MAX)
    return out


def rewrite_spec(text: str) -> str:
    """*text* with every old gate name of a `gate:` line and a Test Plan tag rewritten."""
    lines = text.splitlines(keepends=True)
    for i, (start, end) in _spec_sites(text).items():
        body, ending = _line(lines[i])
        lines[i] = body[:start] + read_old_gate(body[start:end]) + body[end:] + ending
    return "".join(lines)


def old_spec_gates(text: str) -> list[str]:
    """`line <n>: <line>` for each old gate name a spec still writes (the validator)."""
    lines = text.splitlines(keepends=True)
    return [f"line {i + 1}: {_line(lines[i])[0].strip()!r}" for i in sorted(_spec_sites(text))]


def _migrate_spec(path: Path) -> None:
    """The 3 -> 4 hop. On disk it refuses a spec naming an environment over `ENV_MAX`
    (R29a); in memory (`runner.IN_MEMORY`: a merged root read across features) it does
    not, since that file is never written and fr reads such a name (`ENV_READ_MAX`)."""
    text = path.read_text(encoding="utf-8")
    if not IN_MEMORY.get() and (long := _long_environments(text)):
        raise ValueError(
            f"{path.name}: environment(s) {', '.join(repr(n) for n in long)} in "
            f"`environments:` — an environment name has {ENV_LIMIT}; rename it and run "
            "`fr migrate artifacts --yes` again (left as it is)"
        )
    new = rewrite_spec(text)
    if new != text:
        write_text_atomic(path, new)


# --- journal ---------------------------------------------------------------------------


def _journal_sites(lines: list[str]) -> dict[int, tuple[re.Match[str], str]]:
    """Line index -> (match, entry id) for each old name in a header's `gate=` token and
    in the `exit-baseline` decision's `run_gate`/`row_gates` values."""
    sites: dict[int, tuple[re.Match[str], str]] = {}
    entry = ""
    baseline = False
    fenced = False
    in_rows = False
    for i, raw in enumerate(lines):
        text, _ = _line(raw)
        if text.startswith(_JOURNAL_HEADER):
            id_match = re.search(r"\sid=(\S+)", text)
            entry = id_match.group(1) if id_match else ""
            baseline = _BASELINE_HEADER.search(text) is not None
            fenced = in_rows = False
            if (m := _JOURNAL_TOKEN.search(text)) is not None:
                sites[i] = (m, entry)
            continue
        if not baseline:
            continue
        if _FENCE.match(text):
            fenced = not fenced
            in_rows = False
            continue
        if not fenced:
            continue
        if not text.startswith(" "):
            in_rows = text.startswith("row_gates:")
        m = _BASELINE_VALUE.match(text)
        if m is not None and (text.startswith("run_gate:") or in_rows):
            sites[i] = (m, entry)
    return sites


def rewrite_journal(text: str) -> str:
    """*text* with every old gate name of a `gate=` token and the exit baseline rewritten."""
    lines = text.splitlines(keepends=True)
    for i, (m, _) in _journal_sites(lines).items():
        lines[i] = _replace(lines[i], m)
    return "".join(lines)


def old_journal_gates(text: str) -> list[str]:
    """The ids of the entries that still write an old gate name (the validator)."""
    seen: list[str] = []
    for _, entry in _journal_sites(text.splitlines(keepends=True)).values():
        if entry not in seen:
            seen.append(entry)
    return seen


def _rewriting(rewrite: Callable[[str], str]) -> Callable[[Path], None]:
    def fn(path: Path) -> None:
        text = path.read_text(encoding="utf-8")
        new = rewrite(text)
        if new != text:
            write_text_atomic(path, new)

    return fn


# --- verification-config ---------------------------------------------------------------


def _strategy_sites(text: str) -> dict[int, re.Match[str]]:
    lines = text.splitlines(keepends=True)
    return {
        i: m
        for i, raw in enumerate(lines)
        if (m := _STRATEGY_GATE.match(_line(raw)[0])) is not None
    }


def strategy_has_old_gate(path: Path) -> bool:
    """The repair's predicate: a top-level `gate: devops` line."""
    return bool(_strategy_sites(path.read_text(encoding="utf-8")))


def rewrite_strategy(text: str) -> str:
    lines = text.splitlines(keepends=True)
    for i, m in _strategy_sites(text).items():
        lines[i] = _replace(lines[i], m)
    return "".join(lines)


MIGRATIONS.register(
    SchemaMigration(
        kind="spec",
        from_version=SPEC_VERSION - 1,
        to_version=SPEC_VERSION,
        fn=_migrate_spec,
        description=f"spec 3 -> 4: the gate {OLD_NAMES} is `ops-post` (gates-and-queue R29b)",
    )
)
MIGRATIONS.register(
    SchemaMigration(
        kind="journal",
        from_version=JOURNAL_VERSION - 1,
        to_version=JOURNAL_VERSION,
        fn=_rewriting(rewrite_journal),
        description=f"journal 5 -> 6: the gate {OLD_NAMES} is `ops-post` (gates-and-queue R29b)",
    )
)
MIGRATIONS.register(
    Repair(
        kind="verification-config",
        name="gate-names",
        applies=strategy_has_old_gate,
        fn=_rewriting(rewrite_strategy),
        description=f"strategy manifest: the gate {OLD_NAMES} is `ops-post` (gates-and-queue R29b)",
    )
)
