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
- One it added goes to the branch's own fragment.
- One it changed becomes amendments there, and only when they make exactly the branch's row.
- Any other, above all one that changed on both sides, is refused by its id: nothing is written.

The reports are derived from the rows (R20), so they are left behind and named.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.artifacts.layout import id_of_rel, repo_rel
from fr.placement import forms
from fr.placement.move_git import File, MoveError

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.fragment import Amendment
    from fr.acceptance.model import Row

MATRIX: Final = f"{repo_rel('acceptance')}/matrix.yaml"
KIND: Final = "acceptance-fragment"
_REFUSED: Final = "fr placement migrate-branch: refused:"
_WHY: Final = "changed in matrix.yaml before the split; carried by fr placement migrate-branch"
type Rows = dict[str, Row]


@dataclass(frozen=True)
class Settled:
    """A branch's files with no retired form among them."""

    files: dict[str, File]
    fragment: str | None = None
    """The text of the branch's fragment, when no file of *files* is to hold it."""
    told: tuple[str, ...] = ()


def is_report(rel: str) -> bool:
    from fr.acceptance.report import REPORT_PATHS

    return rel in REPORT_PATHS


def holds_old_form(files: Mapping[str, File]) -> bool:
    return MATRIX in files or any(is_report(rel) for rel in files)


def settle(
    files: Mapping[str, File],
    *,
    product: Path,
    before: bytes | None,
    known: Effective | None,
    mine: Callable[[str], bool],
    feature: str,
    where: str | None,
    held: str | None,
) -> Settled:
    """*files* with the rows of its matrix in the branch's own fragment, and without its reports.

    *before*: the matrix the branch started from. *known*: the merged rows. *mine*: whether a
    fragment's path is the branch's to write. The rows go to the fragment that *files* has,
    else to the one of the feature the branch has on the placement branch already, at *where*
    there with the text *held* (None for one it has not yet), else to a new one, for *feature*."""
    rest = {rel: file for rel, file in files.items() if not is_report(rel)}
    told = [
        f"{forms.plain(rel)}: a report is derived from the rows, so it is left behind "
        "(`fr acceptance report` writes one)"
        for rel in sorted(files.keys() - rest.keys())
    ]
    if MATRIX not in rest:
        return Settled(rest, told=tuple(told))
    repo, rows = _rows(rest.pop(MATRIX)[1], product, "this branch's")
    was = _rows(before, product, "the default branch's")[1] if before is not None else {}
    own = sorted(rel for rel in rest if (id_of_rel(rel) or ("",))[0] == KIND and mine(rel))
    texts = {rel: _text(rest[rel][1], rel) for rel in own}
    at = own[0] if own else where or repo_rel(KIND, feature)
    if not own and held is not None:
        texts[at] = held
    new, changed, said = _judge(rows, was, known, _own_rows(texts))
    told += said
    if not new and not changed:
        return Settled(rest, told=tuple(told))
    text = _written(texts.get(at), at, feature, repo, new, changed)
    told.append(
        f"{MATRIX}: {len(new)} row(s) this branch added and {len({a.row for a in changed})} it "
        "changed are in its own fragment now"
    )
    if at == where:
        return Settled(rest, text, tuple(told))
    rest[at] = rest[at][0] if own else "100644", text.encode()
    return Settled(rest, told=tuple(told))


def _text(data: bytes, what: str) -> str:
    try:
        return data.decode()
    except UnicodeDecodeError as e:
        raise MoveError(f"{_REFUSED} {forms.plain(what)} is not UTF-8; nothing was written") from e


def _rows(data: bytes, product: Path, whose: str) -> tuple[str, Rows]:
    """(the repository the matrix names, its rows by id) as a fragment holds them."""
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.matrix_fragments import converted_rows, v5_text
    from fr.artifacts.registry import ArtifactError

    try:
        repo, rows = converted_rows(v5_text(_text(data, MATRIX)), product)
    except (ArtifactError, AcceptanceError, ValueError) as e:
        raise MoveError(
            f"{_REFUSED} {whose} {MATRIX} cannot be split into rows: {e}. Nothing was written"
        ) from e
    return repo, {row.id: row for row in rows}


def _own_rows(texts: Mapping[str, str]) -> tuple[Rows, frozenset[str]]:
    """The rows the branch's own fragments define already, and the ids they amend."""
    from fr.acceptance.fragment import parse_fragment
    from fr.acceptance.model import AcceptanceError

    try:
        found = [parse_fragment(text, source=at) for at, text in texts.items()]
    except AcceptanceError as e:
        raise MoveError(f"{_REFUSED} {e}; nothing was written") from e
    return (
        {row.id: row for frag in found for row in frag.rows},
        frozenset(a.row for frag in found for a in frag.amendments),
    )


def _same(one: Row, other: Row) -> bool:
    """Whether two rows say the same; the order of a level's refs says nothing."""

    def said(row: Row) -> dict[str, object]:
        levels = {level: sorted(refs) for level, refs in row.levels.items()}
        return {**row.model_dump(), "levels": levels}

    return said(one) == said(other)


def _judge(
    rows: Rows, was: Rows, known: Effective | None, own: tuple[Rows, frozenset[str]]
) -> tuple[list[Row], list[Amendment], list[str]]:
    """(the rows the branch added, the amendments for those it changed, what to tell)."""
    live = {r.id: r for r in known.matrix.rows} if known else {}
    retired = {r.id: r for r in known.retired} if known else {}
    revisions = known.revisions if known else {}
    defined, amended = own
    new: list[Row] = []
    changed: list[Amendment] = []
    clash: list[str] = []
    absent: list[str] = []
    for rid, row in rows.items():
        start = was.get(rid)
        there = defined.get(rid) or live.get(rid) or retired.get(rid)
        if there is None:
            if start is not None and _same(row, start):
                absent.append(rid)
            else:
                new.append(row)
        elif _same(row, there) or (start is not None and _same(row, start)):
            continue
        elif rid in live and rid not in defined and rid not in amended and (
            start is not None and _same(start, there)
            and (steps := _amendments(there, row, revisions.get(rid, 0))) is not None
        ):  # fmt: skip
            changed += steps
        else:
            clash.append(rid)
    if clash:
        raise MoveError(
            f"{_REFUSED} {MATRIX} and the placement branch disagree on {len(clash)} row(s), and "
            f"fr will not choose: {forms.plain(', '.join(clash))}. Take those rows out of "
            f"{MATRIX} and commit, run this command again, then record what this branch says of "
            "them with `fr acceptance set-status` or `fr acceptance amend`; nothing was written"
        )
    if known is not None and known.dropped and (new or absent):
        unknown = [*(row.id for row in new), *absent]
        raise MoveError(
            f"{_REFUSED} fr cannot tell whether {forms.plain(', '.join(unknown))} of {MATRIX} "
            "merged already: the acceptance rows of these merged features cannot be read: "
            f"{forms.plain(', '.join(known.dropped))}. `fr acceptance check` says why; nothing "
            "was written"
        )
    told = []
    for ids, what in (
        (absent, "this branch did not change them and the placement branch has none of them, so "
                 "they are left behind"),
        (sorted(was.keys() - rows.keys()), "this branch took them out of the matrix, and they "
         "stay on the placement branch (`fr acceptance amend` retires one)"),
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
    from fr.acceptance.edit import append_amendment, insert_row, render_fragment
    from fr.acceptance.fragment import parse_fragment

    if text is None:
        text = render_fragment(feature, repo, new)
    else:
        for row in new:
            text = insert_row(text, row)
    for step in changed:
        text = append_amendment(text, step)
    made = parse_fragment(text, source=at)
    rows = {row.id: row for row in made.rows}
    if any(rows.get(row.id) != row for row in new) or (
        changed and made.amendments[-len(changed) :] != tuple(changed)
    ):
        raise MoveError(
            f"{_REFUSED} a row of {MATRIX} does not read back as it was. This is a defect of fr: "
            "report it with this text; nothing was written"
        )
    return text


__all__ = ["MATRIX", "Settled", "holds_old_form", "is_report", "settle"]
