"""What a fix check's checker returns (spec 2026-12-batch-review-convergence R3, R4): the
round it answers, the ```fix-check block, and what in that block voids the review or makes
it no answer; a checker's "unrelated" in any form (spec 2026-12-batch-review-unrelated R1,
R2, R4). Pure text in, text out: no I/O, no session.

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Final

from fr.run.model import Transition
from fr.run.review_return import is_none

FENCE: Final = "fix-check"
_OPENING: Final = re.compile(rf"^[ \t]*```{FENCE}(?![\w-])", re.MULTILINE)
_FENCE_LINE: Final = re.compile(r"^[ \t]*```([^`\n]*)$", re.MULTILINE)
_COMMIT_PREFIX: Final = 7
_NAMED_COMMIT: Final = re.compile(rf"(?<![0-9a-f])[0-9a-f]{{{_COMMIT_PREFIX},}}(?![0-9a-f])")
_RANGE_END: Final = re.compile(
    rf"(?<![\w/])[0-9a-f]{{{_COMMIT_PREFIX},}}(?=[~^\d]*\.{{2,3}}\w)"
    rf"|(?<=\.\.)[0-9a-f]{{{_COMMIT_PREFIX},}}(?![\w/-])"
)
"""A commit at either end of a range (`a..b`, `main...b`)."""
_PLAIN_PATH: Final = re.compile(r"(?=.*(?:/|\.\w))[\w./@+-]+")
"""A path that cannot be read as words of a sentence: whoever names the files under review
could else call one `is unrelated`."""
_COMMIT_KEY: Final = re.compile(r"\W*(?:from|to|commits?|range)\W*:", re.IGNORECASE)
"""How a line begins whose value is commits."""
WORD: Final = "unrelated"
_WORD: Final = re.compile(WORD, re.IGNORECASE)
_MARKS: Final = " \t`*_-"
"""What may stand around a key: spaces, backticks, a list dash, emphasis."""
ONLY_ON_ITS_LINE: Final = (
    f'The word "{WORD}" belongs only on the `{WORD}:` line: anywhere else in the block it '
    "holds the round."
)
"""Said by the checker's brief and by the refusal of a round it holds (R6)."""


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
        return has_check(text) and Answer.of(text).about(self)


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

    def apart(self, *unrelated: str) -> list[str]:
        """The paths the values of `unrelated:` name, each with or without a reason after it,
        less fr's own; what is no changed path comes as it is written. One that looks like
        `none` names the changed file it spells, if there is one, and else nothing."""
        known = (*self.code, *self.own)
        found: list[str] = []
        for value in unrelated:
            if _plain(value):
                found += [path for path in known if _spells(value, path)]
            else:
                found += paths_in(value, known, reasons=True)
        return [p for p in dict.fromkeys(found) if p not in self.own]

    def stray(self, *unrelated: str) -> list[str]:
        """The changed paths values of `unrelated:` name: each voids the review."""
        return sorted(set(self.apart(*unrelated)) & set(self.code))


@dataclass(frozen=True)
class CheckBlock:
    start: str
    end: str
    lines: tuple[tuple[str, str, str], ...]
    """`(finding, fixed|open, files as written)` in the order given: only the changed paths
    say where one file name ends and the next begins (`paths_in`)."""
    unrelated: tuple[str, ...]
    """Each value as written, less the word `none` itself: whether another spelling of it
    names a file only the changed paths say (`Changed.apart`)."""
    text: str = ""
    """The block's text (`block_text`)."""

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
        return lines, frozenset(changed.apart(*self.unrelated))


@dataclass(frozen=True)
class Answer:
    """One ```fix-check block a checker returned: its text, and the block when fr can parse
    it, else why not."""

    text: str
    block: CheckBlock | None
    error: str = ""

    @classmethod
    def of(cls, answer: str) -> Answer:
        """The last block of `answer`, which holds one (`has_check`)."""
        text, closed = block_text(answer) or ("", False)
        try:
            return cls(text, _parsed(text, closed))
        except FixCheckBlockError as e:
            return cls(text, None, str(e))

    def about(self, round_: Round) -> bool:
        """It names both commits of `round_`; or fr cannot parse it and it holds the last."""
        if self.block is not None:
            return self.block.names(round_.start, round_.end)
        return any(_same_commit(c, round_.end) for c in _NAMED_COMMIT.findall(self.text))

    def alone(self, round_: Round) -> bool:
        """Whether it names no commit, in seven or more hex characters, but those of `round_`:
        it may be about that round though it names it badly (R2). A commit counts where it is
        given as one: on a `from:`, `to:` or `commits:` line, or in a range. A number, a date
        or a path elsewhere is none, or a warning that holds one would be lost."""
        named = (
            commit
            for line in self.text.split("\n")
            for commit in (_NAMED_COMMIT if _COMMIT_KEY.match(line) else _RANGE_END).findall(line)
        )
        return all(_same_commit(c, round_.start) or _same_commit(c, round_.end) for c in named)

    def elsewhere(self, round_: Round) -> str:
        """What it says it is about, when that is not `round_`."""
        if self.block is None:
            return f"its block names none of {round_.commits()}, and {self.error}"
        return f"{self.block.start[:12]}..{self.block.end[:12]}, not {round_.commits()}"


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
    """`path` on a line of its own, in a spelling `paths_in` reads, and in quotes when a line
    that names it could be read as calling something unrelated, or its name as `none`."""
    plain = path.isprintable() and path == path.strip() and path[:1] not in ("-", '"', "`")
    plain = plain and (WORD not in path.lower() or _PLAIN_PATH.fullmatch(path) is not None)
    plain = plain and not _plain(path)
    return path if plain else _git_quoted(path, ascii_only=False)


def _spellings(path: str) -> tuple[str, ...]:
    """How a checker may write `path`, beside backticks around it and `./` before it."""
    return (
        path.strip(),
        f'"{path}"',
        _git_quoted(path, ascii_only=True),
        _git_quoted(path, ascii_only=False),
    )


def paths_in(text: str, known: Collection[str], *, reasons: bool = False) -> list[str]:
    """The comma-separated paths of `text`; none for `none`, in any case. The `known` changed
    paths are matched first, the longest one, so a path that holds a comma is one path; it may
    also stand in double quotes, in backticks, after `./` or as git prints it. With `reasons`,
    a space and any text may follow a known path. What matches none is taken up to the next
    comma."""
    spelled = {path: path for path in known}
    for path in known:
        for spelling in _spellings(path):
            spelled.setdefault(spelling, path)
    if is_none(text) and spelled.keys().isdisjoint((text.strip(), text.strip(" \t`"))):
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


_AROUND_NONE: Final = " \t`*_."


def _plain(value: str) -> bool:
    """An `unrelated:` value that names nothing, unless a changed file is called that: empty or
    `none`, in any case, whatever marks stand around it. Marks alone are neither: `*` may
    stand for every file."""
    return not value.strip() or value.strip(_AROUND_NONE).casefold() == "none"


def _spells(value: str, path: str) -> bool:
    """Whether a value that looks like `none` is the changed file `path`, with or without marks
    around it. The bare word is `none` and not a file of that name, which the brief lists in
    quotes (`printed`); in backticks it is the file."""
    if path == "none" and "`none`" not in value:
        return False
    return path in value and path.strip(_AROUND_NONE) == value.strip(_AROUND_NONE)


@dataclass(frozen=True)
class _Entry:
    """One entry of a block: a line, and under an `unrelated:` line that names nothing the
    lines that are its value (R1)."""

    line: str
    key: str
    """`from`, `to` or `unrelated`, whatever marks stand around it; empty for any other line."""
    value: str
    """What follows the key on the line, as it is written."""
    items: tuple[str, ...] = ()
    listed: tuple[str, ...] = ()
    """The lines of `items`, as they are written."""


def _entries(text: str) -> Iterator[_Entry]:
    """The entries of a block's `text`, for the parser and for the word test alike. After an
    empty `unrelated:` each line is an item, after `unrelated: none` only a list item; a line
    with a key of its own or a `|` ends the list."""
    lines = [line for raw in text.split("\n") if (line := raw.strip())]
    keyed = []
    for line in lines:
        head, sep, value = line.partition(":")
        key = head.strip(_MARKS).lower() if sep else ""
        if key not in ("from", "to", WORD):
            keyed.append((line, "", ""))
            continue
        # `**unrelated:** x`: the marks that close the key, right after its colon, are no part
        # of its value. A list bullet before the key opens nothing.
        head = head[2:] if head[:2] in ("- ", "* ") else head
        opened = head[: len(head) - len(head.lstrip(_MARKS))]
        if opened and head[-1] not in _MARKS:
            value = value.removeprefix(opened[::-1])
        keyed.append((line, key, value.strip()))
    at = 0
    while at < len(keyed):
        line, key, value = keyed[at]
        at += 1
        listed: list[str] = []
        items: list[str] = []
        if key == WORD and _plain(value):
            empty = not value
            while at < len(keyed) and not keyed[at][1] and "|" not in keyed[at][0]:
                under = keyed[at][0]
                bullet = under[:2] in ("- ", "* ")
                if not bullet and not empty:
                    break
                listed.append(under)
                items.append(under[2:].strip() if bullet else under)
                at += 1
        yield _Entry(line, key, value, tuple(items), tuple(listed))


def called_unrelated(text: str, changed: Changed) -> list[str]:
    """The lines of a block's `text` that say the word "unrelated", in any case (R2, R4): no
    plain none; an `unrelated:` line, with the lines that are its value (R1), when that names
    more than fr's own files; any other line once the changed paths and fr's own that hold the
    word are taken out of it, those that cannot be read as prose or stand in quotes. A line
    with a `|` right under an `unrelated:` that names nothing is no value (it may be a
    finding's), yet it says the word when it begins with a changed path."""
    known = (*changed.code, *changed.own)
    hiding = sorted(
        {
            spelling
            for path in known
            if WORD in path.lower()
            for spelling in _spellings(path)
            if spelling.startswith('"') or _PLAIN_PATH.fullmatch(spelling)
        },
        key=len,
        reverse=True,
    )
    found: list[str] = []
    above: _Entry | None = None
    """The `unrelated:` entry right above that named nothing."""
    for entry in _entries(text):
        over, above = above, None
        if entry.key == WORD:
            given = (entry.value, *entry.items)
            named = [
                path
                for value in given
                if not _plain(value)
                for path in paths_in(value.strip(" \t*_") or value, known)
            ]
            if changed.stray(*given) or any(path not in changed.own for path in named):
                found.append(" ".join((entry.line, *entry.listed)))
            else:
                above = entry
            continue
        line = entry.line
        if over is not None and "|" in line:
            first = line.removeprefix("- ").removeprefix("* ").strip("| \t").partition("|")[0]
            if changed.stray(first) or changed.stray(first.replace("*", "").strip(" \t_")):
                found.append(f"{over.line} {line}")
                continue
        for path in hiding:
            line = re.sub(rf"(?<![\w/-])(?:\./)?{re.escape(path)}(?![\w/-]|\.\w)", " ", line)
        if _WORD.search(line):
            found.append(entry.line)
    return found


def _calls(words: list[str]) -> str:
    return f"it calls this {WORD} in that block: {'; '.join(words)}"


def amounts_to(
    answer: Answer, round_: Round, changed: Changed
) -> tuple[list[str], list[str], list[str]]:
    """`(void, unclear, malformed)`: what one answer to `round_` amounts to, a block fr can
    parse or not. One about another commit is malformed here; one that says the word and
    names no commit but the round's own holds the round (R2). Void only in a block that
    parses and names both commits (`return_problems`)."""
    if answer.block is not None and answer.about(round_):
        return return_problems(answer.block, round_, changed)
    about = answer.about(round_)
    wrong = answer.error if about else answer.elsewhere(round_)
    judged = about or answer.alone(round_)
    words = called_unrelated(answer.text, changed) if judged else []
    return [], [_calls(words)] if words else [], [wrong]


def block_text(text: str) -> tuple[str, bool] | None:
    """The text of the LAST ```fix-check block of `text`, and whether its fence closes; None
    when there is none. It ends at the next line that opens or closes any fence, so a block
    that never closes holds no fence after it; three backticks inside a line end nothing. What
    stands beside its fences, where nothing belongs, is part of the text of a block that is
    then not closed, so that no warning is lost there."""
    openings = list(_OPENING.finditer(text))
    if not openings:
        return None
    opening, _, rest = text[openings[-1].end() :].partition("\n")
    end = _FENCE_LINE.search(rest)
    after = end[1].strip() if end else ""
    body = rest[: end.start()] if end else rest
    if end is not None and not after and not opening.strip():
        return body, True
    # One word after a fence is the name of the next block.
    beside = f"{opening}\n" if opening.strip() else ""
    return beside + body + (after if " " in after else ""), False


def parse_fix_check(text: str) -> CheckBlock | None:
    """The LAST ```fix-check block of `text`, or None when it carries none. Raises
    `FixCheckBlockError` naming the first thing it cannot read."""
    found = block_text(text)
    return None if found is None else _parsed(*found)


def _parsed(body: str, closed: bool) -> CheckBlock:
    if not closed:
        raise FixCheckBlockError(f"{FENCE} block is not a closed ```{FENCE} fence")
    start = end = None
    unrelated: tuple[str, ...] | None = None
    lines: list[tuple[str, str, str]] = []
    for entry in _entries(body):
        line = entry.line
        if entry.key and line.partition(":")[0].strip() == entry.key:
            commit = entry.value.strip("`").strip()
            if entry.key == "from":
                start = commit
            elif entry.key == "to":
                end = commit
            else:
                values = (v for v in (entry.value, *entry.items) if v not in ("", "none"))
                unrelated = (*(unrelated or ()), *values)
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
    return CheckBlock(start, end, tuple(lines), unrelated, body)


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
    apart = set(changed.apart(*block.unrelated))
    if unchanged := sorted(given - code):
        malformed.append(f"files that did not change in {round_.commits()}: {', '.join(unchanged)}")
    unclear: list[str] = []
    if unknown := sorted(apart - code):
        what = f"which is no path that changed in {round_.commits()}"
        unclear.append(f"it calls this unrelated, {what}: {', '.join(unknown)}")
    if stray := changed.stray(*block.unrelated):
        return [f"the checker calls changes unrelated: {', '.join(stray)}"], unclear, malformed
    if nobody := sorted(code - given):
        why = f"changed paths given to no finding: {', '.join(nobody)}"
        if not malformed and not unclear:
            return [why], [], []
        malformed.append(why)
    if malformed and not unclear and (words := called_unrelated(block.text, changed)):
        unclear.append(_calls(words))
    return [], unclear, malformed
