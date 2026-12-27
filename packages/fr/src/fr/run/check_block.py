"""What a fix check's checker returns (spec 2026-12-batch-review-convergence R3, R4): the
round it answers, the ```fix-check block, and what in that block voids the review or makes
it no answer. Pure text in, text out: no I/O, no session.

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from fr.run.model import Transition
from fr.run.review_return import is_none

FENCE: Final = "fix-check"
_OPENING: Final = re.compile(rf"^[ \t]*```{FENCE}(?![\w-])", re.MULTILINE)
_COMMIT_PREFIX: Final = 7
_NAMED_COMMIT: Final = re.compile(rf"(?<![0-9a-f])[0-9a-f]{{{_COMMIT_PREFIX},}}(?![0-9a-f])")


@dataclass(frozen=True)
class Round:
    """One `fix-check` transition, read."""

    number: int
    start: str
    end: str
    tree: str
    findings: tuple[str, ...]
    opened: str
    session: str
    raised: tuple[tuple[str, str], ...] = ()
    """The findings its checkers raised, `(id, scope)`, as the cursor keeps them once the
    round is closed."""
    checker: str = ""
    """Who answered it, once it is closed."""

    @classmethod
    def of(cls, change: Transition) -> Round:
        r = change.results
        return cls(
            number=int(r["round"]),
            start=r["from"],
            end=r["to"],
            tree=r["tree"],
            findings=tuple(f for f in r["findings"].split(",") if f),
            opened=r["opened"],
            session=r.get("session", ""),
        )

    def results(self) -> dict[str, str]:
        return {
            "round": str(self.number),
            "from": self.start,
            "to": self.end,
            "tree": self.tree,
            "findings": ",".join(self.findings),
            "opened": self.opened,
            "session": self.session,
        }

    @property
    def opened_at(self) -> _dt.datetime:
        from fr.run.telemetry import parse_timestamp

        at = parse_timestamp(self.opened)
        assert at is not None, self.opened
        return at

    def commits(self) -> str:
        return f"{self.start[:12]}..{self.end[:12]}"

    def answered_by(self, text: str) -> bool:
        """Whether the last ```fix-check block of `text` is about this round: it names both
        commits, or fr cannot read it and it holds the round's last commit. A fence quoted
        by an agent nobody asked to check this round names neither."""
        try:
            block = parse_fix_check(text)
        except FixCheckBlockError:
            quoted = text[list(_OPENING.finditer(text))[-1].start() :]
            return any(_same_commit(c, self.end) for c in _NAMED_COMMIT.findall(quoted))
        return block is not None and block.names(self.start, self.end)


class FixCheckBlockError(ValueError):
    """A ```fix-check block fr cannot read."""


@dataclass(frozen=True)
class Changed:
    """What changed between a round's two commits."""

    code: tuple[str, ...]
    """The paths a checker gives to a finding, and the brief lists."""
    own: tuple[str, ...] = ()
    """fr's own files (`fr.run.code_tree`): naming one in a block says nothing."""

    def named(self, text: str) -> list[str]:
        """The paths `text` names, less fr's own."""
        return [p for p in paths_in(text, (*self.code, *self.own)) if p not in self.own]

    def apart(self, unrelated: str) -> list[str]:
        """The paths an `unrelated:` line names, each with or without a reason after it, less
        fr's own; what is no changed path comes as it is written."""
        found = paths_in(unrelated, (*self.code, *self.own), reasons=True)
        return [p for p in found if p not in self.own]


@dataclass(frozen=True)
class CheckBlock:
    start: str
    end: str
    lines: tuple[tuple[str, str, str], ...]
    """`(finding, fixed|open, files as written)` in the order given: only the changed paths
    say where one file name ends and the next begins (`paths_in`)."""
    unrelated: str
    """The files as written; empty for `none`."""

    def names(self, commit_from: str, commit_to: str) -> bool:
        return _same_commit(self.start, commit_from) and _same_commit(self.end, commit_to)

    def answers(self) -> str:
        return ",".join(f"{fid}={state}" for fid, state, _files in self.lines)

    def said(
        self, changed: Changed
    ) -> tuple[frozenset[tuple[str, str, frozenset[str]]], frozenset[str]]:
        """What it says, whatever order it lists findings and files in."""
        lines = frozenset(
            (fid, state, frozenset(changed.named(files))) for fid, state, files in self.lines
        )
        return lines, frozenset(changed.apart(self.unrelated))


def _same_commit(given: str, full: str) -> bool:
    return len(given) >= _COMMIT_PREFIX and full.startswith(given)


def _git_quoted(path: str, *, ascii_only: bool) -> str:
    """`path` as git prints an unusual one (`core.quotePath`): in double quotes, escaped."""
    named = {7: "a", 8: "b", 9: "t", 10: "n", 11: "v", 12: "f", 13: "r", 34: '"', 92: "\\"}
    out = ""
    for char in path:
        code = ord(char)
        if code in named:
            out += "\\" + named[code]
        elif code < 32 or code == 127 or (code > 127 and ascii_only):
            out += "".join(f"\\{b:03o}" for b in char.encode("utf-8", "surrogateescape"))
        else:
            out += char
    return f'"{out}"'


def printed(path: str) -> str:
    """`path` on a line of its own, in a spelling `paths_in` reads."""
    plain = path.isprintable() and path == path.strip() and path[:1] not in ("-", '"', "`")
    return path if plain else _git_quoted(path, ascii_only=False)


def paths_in(text: str, known: Collection[str], *, reasons: bool = False) -> list[str]:
    """The comma-separated paths of `text`; none for `none`, in any case. The `known` changed
    paths are matched first, the longest one, so a path that holds a comma is one path; it may
    also stand in double quotes, in backticks, after `./` or as git prints it. With `reasons`,
    a space and any text may follow a known path. What matches none is taken up to the next
    comma."""
    spelled = {path: path for path in known}
    for path in known:
        for spelling in (
            path.strip(),
            f'"{path}"',
            _git_quoted(path, ascii_only=True),
            _git_quoted(path, ascii_only=False),
        ):
            spelled.setdefault(spelling, path)
    if is_none(text) and text.strip() not in spelled:
        return []

    def named(given: str) -> str | None:
        bare = given.strip("`").strip()
        spellings = (given, bare, bare.removeprefix("./"))
        return next((spelled[s] for s in spellings if s in spelled), None)

    def with_reason(given: str) -> str | None:
        """The longest known path `given` starts with; none that ends before its last comma,
        for the words after that may be another path."""
        ends = [m.start() for m in re.finditer(r"\s", given) if m.start() > given.rfind(",")]
        return next((hit for end in reversed(ends) if (hit := named(given[:end]))), None)

    widest = max((s.count(",") for s in spelled), default=0) + 1
    parts = text.split(",")
    found: list[str] = []
    at = 0
    while at < len(parts):
        for width in range(min(widest, len(parts) - at), 0, -1):
            given = ",".join(parts[at : at + width]).strip()
            hit = named(given) or (with_reason(given) if reasons else None)
            if hit is not None:
                found.append(hit)
                at += width
                break
        else:
            if rest := parts[at].strip():
                found.append(rest)
            at += 1
    return found


def has_check(text: str) -> bool:
    """`text` answers a fix check, whether or not fr can read its block."""
    return _OPENING.search(text) is not None


def called_unrelated(text: str) -> list[str]:
    """What the last ```fix-check block of `text`, one fr cannot parse, calls unrelated: what
    follows each `unrelated:` but `none`, and each line one of whose fields says it."""
    openings = list(_OPENING.finditer(text))
    block = text[openings[-1].end() :].partition("```")[0] if openings else ""
    found: list[str] = []
    for line in block.splitlines():
        head, _, value = line.partition(":")
        if head.strip(" \t`*-").lower() == "unrelated":
            if not is_none(value):
                found.append(value.strip())
        elif "unrelated" in (field.strip(" \t`*-").lower() for field in line.split("|")[1:]):
            found.append(line.strip())
    return found


def parse_fix_check(text: str) -> CheckBlock | None:
    """The LAST ```fix-check block of `text`, or None when it carries none. Raises
    `FixCheckBlockError` naming the first thing it cannot read."""
    from fr.run.review_return import fence_re

    openings = list(_OPENING.finditer(text))
    if not openings:
        return None
    found = next(
        (b for b in fence_re(FENCE).finditer(text) if b.start() == openings[-1].start()), None
    )
    if found is None:
        raise FixCheckBlockError(f"{FENCE} block is not a closed ```{FENCE} fence")
    start = end = None
    unrelated: str | None = None
    lines: list[tuple[str, str, str]] = []
    for raw in found.group(1).split("\n"):
        line = raw.strip()
        if not line:
            continue
        head, sep, rest = line.partition(":")
        if sep and head.strip() in ("from", "to", "unrelated") and "|" not in head:
            value = rest.strip()
            commit = value.strip("`").strip()
            if head.strip() == "from":
                start = commit
            elif head.strip() == "to":
                end = commit
            else:
                said = "" if value == "none" else value
                unrelated = ", ".join(filter(None, (unrelated, said)))
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        parts[0] = parts[0].strip("`").strip()
        if len(parts) < 2 or parts[1] not in ("fixed", "open") or not parts[0]:
            raise FixCheckBlockError(
                f"{FENCE} block line {line!r} is not `<finding> | fixed|open | <files>`"
            )
        if any(parts[0] == seen for seen, _s, _f in lines):
            raise FixCheckBlockError(
                f"{FENCE} block lists {parts[0]!r} more than once — one line per finding"
            )
        lines.append((parts[0], parts[1], parts[2] if len(parts) == 3 else ""))
    if not start or not end:
        raise FixCheckBlockError(f"{FENCE} block names no `from:` and `to:` commit")
    if unrelated is None:
        raise FixCheckBlockError(f"{FENCE} block has no `unrelated:` line (`none`, or the files)")
    return CheckBlock(start, end, tuple(lines), unrelated)


def return_problems(
    block: CheckBlock, round_: Round, changed: Changed
) -> tuple[list[str], list[str], list[str]]:
    """`(void, unclear, malformed)`: what in a checker's block voids the review (R4), what it
    calls unrelated that fr can match to no changed path, and what else makes it no answer to
    this round. Only two things void: a path that changed and that the checker calls
    unrelated, and, in a block that is whole and names nothing fr does not know, a changed
    path given to no finding."""
    malformed: list[str] = []
    named = {fid for fid, _s, _f in block.lines}
    missing = [f for f in round_.findings if f not in named]
    if missing:
        malformed.append(f"no line for {', '.join(missing)}")
    extra = sorted(named - set(round_.findings))
    if extra:
        malformed.append(f"lines for {', '.join(extra)}, which the round did not name")
    code = set(changed.code)
    given = {path for _fid, _s, files in block.lines for path in changed.named(files)}
    apart = set(changed.apart(block.unrelated))
    if unchanged := sorted(given - code):
        malformed.append(f"files that did not change in {round_.commits()}: {', '.join(unchanged)}")
    unclear: list[str] = []
    if unknown := sorted(apart - code):
        what = f"which is no path that changed in {round_.commits()}"
        unclear.append(f"it calls this unrelated, {what}: {', '.join(unknown)}")
    if stray := sorted(apart & code):
        return [f"the checker calls changes unrelated: {', '.join(stray)}"], unclear, malformed
    if nobody := sorted(code - given):
        why = f"changed paths given to no finding: {', '.join(nobody)}"
        if not malformed and not unclear:
            return [why], [], []
        malformed.append(why)
    return [], unclear, malformed
