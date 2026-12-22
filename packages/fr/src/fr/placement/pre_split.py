"""What a branch from before the acceptance split still carries, as `fr placement migrate-branch`
puts it on the placement branch (gh#2178).

A branch cut before spec `2026-11-04-repo-feature-settings-design.md` R19 holds
`docs/acceptance/matrix.yaml`, one file with every row of the repository, and the reports
rendered from it. Neither kind exists any more, so the join has no place for them, and
`fr migrate artifacts` cannot run in a workspace whose placement drifted.

The matrix is read as its own migration reads it (`fr.artifacts.matrix_fragments`), and each row
is judged three ways: as the branch has it, as the branch got it (*base*), and as the merged
features on the placement branch have it.

- One the branch did not change is not its work, and stays as the placement branch has it.
- One it added goes to the branch's own fragment, unless a feature that has not merged yet has it
  there already: the branch was cut from that one's.
- One it changed becomes amendments there, and only when they make exactly the branch's row.
- Any other, above all one that changed on both sides, is refused by its id: nothing is written.

The reports are derived from the rows (R20), so they are left behind and named.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.artifacts.layout import id_of_rel, repo_rel
from fr.placement import forms
from fr.placement.move_git import File, MoveError

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.fragment import Amendment, Fragment
    from fr.acceptance.model import Row

MATRIX: Final = f"{repo_rel('acceptance')}/matrix.yaml"
KIND: Final = "acceptance-fragment"
_REFUSED: Final = "fr placement migrate-branch: refused:"
_WHY: Final = "changed in matrix.yaml before the split; carried by fr placement migrate-branch"
_EMPTY_LIST: Final = re.compile(r"^(?:rows|amendments):[ \t]*(?:\[\s*\]|null|~)[ \t]*\n?", re.M)
_NO_ROWS: Final = re.compile(r"^rows:[ \t]*\n?", re.M)
type Rows = dict[str, Row]


@dataclass(frozen=True)
class Settled:
    """A branch's files with no retired form among them."""

    files: dict[str, File]
    fragment: str | None = None
    """What the fragment of the branch's feature on the placement branch is to say, when the
    branch has one there, or is to have one, and something is to be added."""
    told: tuple[str, ...] = ()


def is_report(rel: str) -> bool:
    from fr.acceptance.report import REPORT_PATHS

    return rel in REPORT_PATHS


def is_fragment(rel: str) -> bool:
    return (id_of_rel(rel) or ("",))[0] == KIND


def settle(
    files: Mapping[str, File],
    *,
    product: Path,
    before: bytes | None,
    known: Effective | None,
    own: Sequence[str],
    newer: Callable[[str], bool],
    feature: str,
    where: str | None,
    held: Mapping[str, str],
) -> Settled:
    """*files* with the rows of its matrix in the branch's own fragment, and without its reports.

    *before*: the matrix the branch started from. *known*: the merged rows. *own*: the fragments
    in *files* that are the branch's to write. *held*: every fragment on the placement branch,
    path -> text; the branch's feature has its own at *where* there, None when the branch has no
    feature yet. What is there may be newer than the branch's file, so the file is added to it,
    row by row. It goes over it only when *newer* says that the branch wrote it on top of that
    very text, and then only when it drops nothing of it."""
    from fr.acceptance.model import AcceptanceError

    rest = {rel: file for rel, file in files.items() if not is_report(rel)}
    told = [
        f"{forms.plain(rel)}: a report is derived from the rows, so it is left behind "
        "(`fr acceptance report` writes one)"
        for rel in sorted(files.keys() - rest.keys())
    ]
    matrix = rest.pop(MATRIX, None)
    texts = {rel: _text(rest[rel][1], rel) for rel in own}
    at = where or (own[0] if own else repo_rel(KIND, feature))
    text = held.get(at) if where is not None else texts.get(at)
    try:
        if where is not None:
            for rel in own:
                del rest[rel]
                replaces = text is None or (newer(rel) and _covers(texts[rel], text, at))
                text = texts[rel] if replaces or text is None else _added(text, at, texts[rel])
        if matrix is not None:
            others = _parsed({rel: one for rel, one in held.items() if rel != where})
            mine = [_parsed({at: text})[at]] if text is not None else []
            mine += _parsed(
                {rel: texts[rel] for rel in own if where is None and rel != at}
            ).values()
            new, changed, repo = _of_matrix(matrix[1], product, before, known, mine, others, told)
            if new or changed:
                text = _written(text, at, feature, repo, new, changed)
                told.append(
                    f"{MATRIX}: {len(new)} row(s) this branch added and "
                    f"{len({a.row for a in changed})} it changed are in its own fragment now"
                )
    except AcceptanceError as e:
        raise MoveError(
            f"{_REFUSED} rows of this branch cannot be added to {forms.plain(at)}: "
            f"{forms.plain(str(e))}. Put that file right, commit, and run this command again; "
            "nothing was written"
        ) from e
    if where is not None:
        return Settled(rest, text, tuple(told))
    if text is not None:
        rest[at] = rest[at][0] if at in rest else "100644", text.encode()
    return Settled(rest, told=tuple(told))


def _covers(text: str, there: str, at: str) -> bool:
    """Whether the branch's fragment *text* drops no row, walk or amendment of *there*."""
    mine, held = _parsed({at: text})[at], _parsed({at: there})[at]
    rows = {row.id: row for row in mine.rows}
    return mine.amendments[: len(held.amendments)] == held.amendments and all(
        row.id in rows and rows[row.id].walks[: len(row.walks)] == row.walks for row in held.rows
    )


def _added(there: str, at: str, text: str) -> str:
    """The fragment *there*, on the placement branch, with what only the branch's *text* has."""
    held, mine = _parsed({at: there})[at], _parsed({at: text})[at]
    rows = {row.id: row for row in held.rows}
    differ = [row.id for row in mine.rows if row.id in rows and not _same(row, rows[row.id])]
    more: list[Amendment] = []
    for rid in dict.fromkeys(a.row for a in mine.amendments):
        had = [a for a in held.amendments if a.row == rid]
        has = [a for a in mine.amendments if a.row == rid]
        n = min(len(had), len(has))
        if had[:n] != has[:n]:
            differ.append(rid)
        more += has[n:]
    if differ:
        raise MoveError(
            f"{_REFUSED} this branch's acceptance fragment and {forms.plain(at)} on the placement "
            f"branch say other things of {forms.plain(', '.join(dict.fromkeys(differ)))}, and fr "
            "will not choose. Take those rows, and what amends them, out of this branch's file, "
            "commit, run this command again, then record what this branch says of them with "
            "`fr acceptance set-status` or `fr acceptance amend`; nothing was written"
        )
    new = [row for row in mine.rows if row.id not in rows]
    return _written(there, at, held.feature, held.repo, new, more) if new or more else there


def _of_matrix(
    data: bytes,
    product: Path,
    before: bytes | None,
    known: Effective | None,
    own: Sequence[Fragment],
    others: Mapping[str, Fragment],
    told: list[str],
) -> tuple[list[Row], list[Amendment], str]:
    """(the rows the branch's matrix adds, the amendments it makes, its repository)."""
    try:
        repo, rows = _rows(data, product)
    except ValueError as e:
        raise MoveError(
            f"{_REFUSED} {MATRIX} cannot be split into rows: {e}. Correct the file in this branch, "
            "commit, and run this command again; nothing was written"
        ) from e
    was: Rows = {}
    if before is not None:
        try:
            was = _rows(before, product)[1]
        except ValueError as e:
            told.append(
                f"{MATRIX}: what this branch started from cannot be read ({e}), so every row that "
                "is not on the placement branch counts as this branch's"
            )
    names = {frag.repo for frag in (*others.values(), *own)} - {repo}
    if names:
        raise MoveError(
            f"{_REFUSED} {MATRIX} is of the repository {forms.plain(repo)}, and the acceptance "
            f"rows on the placement branch are of {forms.plain(', '.join(sorted(names)))}. Name "
            "that one in its `org:`, its `repo:` and its refs, commit, and run this command "
            "again; nothing was written"
        )
    new, changed, said = _judge(rows, was, known, own, others)
    told += said
    return new, changed, repo


def _text(data: bytes, what: str) -> str:
    try:
        return data.decode()
    except UnicodeDecodeError as e:
        raise MoveError(f"{_REFUSED} {forms.plain(what)} is not UTF-8; nothing was written") from e


def _rows(data: bytes, product: Path) -> tuple[str, Rows]:
    """(the repository the matrix names, its rows by id) as a fragment holds them; `ValueError`
    saying why not. The migration's own words name a scratch file and a command that refuses in
    a workspace whose placement drifted, so both are put right."""
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.matrix_fragments import converted_rows, v5_text
    from fr.artifacts.registry import ArtifactError

    try:
        repo, rows = converted_rows(v5_text(data.decode(), product), product)
    except (ArtifactError, AcceptanceError, ValueError) as e:
        said = re.sub(rf"\S*/{re.escape(MATRIX)}(: )?", "", str(e))
        raise ValueError(
            said.replace("fr migrate artifacts --yes", "fr placement migrate-branch")
        ) from e
    return repo, {row.id: row for row in rows}


def _parsed(texts: Mapping[str, str]) -> dict[str, Fragment]:
    from fr.acceptance.fragment import parse_fragment
    from fr.acceptance.model import AcceptanceError

    try:
        return {at: parse_fragment(text, source=at) for at, text in texts.items()}
    except AcceptanceError as e:
        raise MoveError(
            f"{_REFUSED} {forms.plain(str(e))}. fr cannot tell which rows it holds: put that file "
            "right, then run this command again; nothing was written"
        ) from e


def _same(one: Row, other: Row) -> bool:
    """Whether two rows say the same; the order of a level's refs says nothing."""

    def said(row: Row) -> dict[str, object]:
        levels = {level: sorted(refs) for level, refs in row.levels.items()}
        return {**row.model_dump(), "levels": levels}

    return said(one) == said(other)


def _judge(
    rows: Rows,
    was: Rows,
    known: Effective | None,
    own: Sequence[Fragment],
    others: Mapping[str, Fragment],
) -> tuple[list[Row], list[Amendment], list[str]]:
    """(the rows the branch added, the amendments for those it changed, what to tell). *own*: the
    branch's fragments; *others*: every other one on the placement branch, merged or not."""
    from fr.acceptance.fold import apply_amendment

    live = {r.id: r for r in known.matrix.rows} if known else {}
    retired = {r.id: r for r in known.retired} if known else {}
    elsewhere = {r.id: (at, r) for at, frag in others.items() for r in frag.rows}
    mine = {r.id: r for frag in own for r in frag.rows}
    for step in (a for frag in own for a in frag.amendments):
        if (now := mine.get(step.row) or live.get(step.row)) is not None:
            mine[step.row] = apply_amendment(now, step)
    new: list[Row] = []
    changed: list[Amendment] = []
    clash: list[str] = []
    absent: list[str] = []
    theirs: list[str] = []
    foreign: list[str] = []
    for rid, row in rows.items():
        start = was.get(rid)
        at, defined = elsewhere.get(rid, ("", None))
        there = mine.get(rid) or live.get(rid) or retired.get(rid)
        untouched = start is not None and _same(row, start)
        if there is None and defined is None:
            if untouched:
                absent.append(rid)
            else:
                new.append(row)
        elif there is None:
            assert defined is not None  # noqa: S101
            if untouched or _same(row, defined):
                theirs.append(f"{rid} ({at})")
            else:
                foreign.append(f"{rid} ({at})")
        elif untouched or _same(row, there):
            continue
        elif (
            known is not None and rid in live and rid not in mine
            and rid not in known.awaiting  # its walk counts once a gate passes: a status undoes it
            and start is not None and _same(start, there)
            and (steps := _amendments(there, row, known.revisions.get(rid, 0))) is not None
        ):  # fmt: skip
            changed += steps
        else:
            clash.append(rid)
    if foreign:
        raise MoveError(
            f"{_REFUSED} {MATRIX} changes rows that another feature on the placement branch "
            f"defines and that do not count as merged: {forms.plain(', '.join(foreign))}. Take "
            f"those rows out of {MATRIX}, commit, and run this command again. Record the change "
            "in the workspace of that feature, or here once it has merged; nothing was written"
        )
    if clash:
        raise MoveError(
            f"{_REFUSED} {MATRIX} and the placement branch disagree on {len(clash)} row(s), and "
            f"fr will not choose: {forms.plain(', '.join(clash))}. Take those rows out of "
            f"{MATRIX} and commit, run this command again, then record what this branch says of "
            "them with `fr acceptance set-status` or `fr acceptance amend`; nothing was written"
        )
    told = []
    for ids, what in (
        (absent, "this branch did not change them and the placement branch has none of them, so "
                 "they are left behind"),
        (sorted(was.keys() - rows.keys()), "this branch took them out of the matrix, and they "
         "stay on the placement branch (`fr acceptance amend` retires one)"),
        (theirs, "another feature that has not merged has them on the placement branch, and they "
         "stay its own"),
    ):  # fmt: skip
        if ids:
            told.append(f"{MATRIX}: {forms.plain(', '.join(ids))}: {what}")
    return new, changed, told


def _amendments(old: Row, new: Row, revision: int) -> list[Amendment] | None:
    """What makes the merged row *old* the row *new*, applied in order from *revision* on; None
    when no amendments do: a merged row keeps its origin, its visual and its past walks."""
    from fr.acceptance.fold import apply_amendment
    from fr.acceptance.fragment import AddLevel, DropLevel, Reword, SetStatus

    out: list[Amendment] = []

    def at() -> dict[str, object]:
        return {"row": new.id, "base": revision + len(out), "why": _WHY}

    if (old.acceptance, old.capability) != (new.acceptance, new.capability):
        out.append(
            Reword.model_validate(
                {**at(), "op": "reword", "acceptance": new.acceptance, "capability": new.capability}
            )
        )
    for level, refs in new.levels.items():
        had = old.levels.get(level, ())
        for ref in had:
            if ref not in refs:
                gone = {**at(), "op": "drop-level", "level": level, "ref": ref}
                out.append(DropLevel.model_validate(gone))
        for ref in refs:
            if ref not in had:
                added = {**at(), "op": "add-level", "level": level, "ref": ref}
                out.append(AddLevel.model_validate(added))
    recorded = ("status", "notes", "walks", "issues", "verify", "scenario")
    if any(getattr(old, name) != getattr(new, name) for name in recorded):
        for walk in new.walks[len(old.walks) :] or (None,):
            says = {
                "status": new.status, "notes": new.notes, "issues": new.issues,
                "verify": new.verify, "scenario": new.scenario,
                "walk": walk.model_dump() if walk is not None else None,
            }  # fmt: skip
            out.append(SetStatus.model_validate({**at(), "op": "set-status", **says}))
    made = old
    for step in out:
        made = apply_amendment(made, step)
    return out if _same(made, new) else None


def _written(
    text: str | None,
    at: str,
    feature: str,
    repo: str,
    new: Sequence[Row],
    changed: Sequence[Amendment],
) -> str:
    """The fragment *at*, now *text* (None: a new one), with what is to be added, read back."""
    from fr.acceptance.edit import (
        append_amendment,
        insert_row,
        render_fragment,
        render_row_block,
    )
    from fr.acceptance.fragment import parse_fragment

    had = parse_fragment(text, source=at) if text is not None else None
    if text is None:
        text = render_fragment(feature, repo, new)
    else:
        text = _EMPTY_LIST.sub("", text)  # `rows: []`: a list to add to starts on a line of its own
        if new and had is not None and not had.rows:
            text = _NO_ROWS.sub("", text)
            top, amendments, rest = text.partition("\namendments:")
            blocks = "".join(render_row_block(row) for row in new)
            text = f"{top.rstrip()}\nrows:\n{blocks}{amendments.lstrip()}{rest}"
        else:
            for row in new:
                text = insert_row(text, row)
    for step in changed:
        text = append_amendment(text, step)
    made = parse_fragment(text, source=at)
    rows = {row.id: row for row in made.rows}
    wanted = [*(had.rows if had else ()), *new]
    if (
        len(rows) != len(wanted)
        or any(rows.get(row.id) != row for row in wanted)
        or made.amendments != (*(had.amendments if had else ()), *changed)
    ):
        raise MoveError(
            f"{_REFUSED} a row of {MATRIX} does not read back as it was. This is a defect of fr: "
            "report it with this text; nothing was written"
        )
    return text


__all__ = ["MATRIX", "Settled", "is_fragment", "is_report", "settle"]
