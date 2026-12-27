"""Walk-verification of a row, and which issues a walk frees (spec
2026-10-06-verification-strategies §E, R14/R16).

A row is walk-verified once it has a passing walk on every harness it names,
or on any one harness when it names none. A walk that makes a row
walk-verified frees each issue that row cites which no other row still holds
open — "holds open" meaning that row is post-merge and not yet walk-verified.
fr only prints the commands that close such an issue; it never closes one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from fr.acceptance.model import Matrix, Row, Walk
from fr.artifacts.layout import repo_rel
from fr.labels import FR_AWAITING_LIVE

if TYPE_CHECKING:
    from fr.placement.view import PlacementView

__all__ = [
    "AWAITING_LIVE_LABEL",
    "close_commands",
    "holds_open",
    "issues_now_closable",
    "fragment_walks",
    "head_free_walks",
    "owed_harnesses",
    "row_walked",
    "view_walks",
    "walk_verified",
]

AWAITING_LIVE_LABEL = FR_AWAITING_LIVE.name
"""The label an issue carries while a post-merge row citing it waits for its
walk (R17)."""

_SPECS = (f"{repo_rel('spec')}/", f"{repo_rel('spec-archived')}/")


def walk_verified(row: Row) -> bool:
    passing = {w.harness for w in row.walks if w.outcome == "pass"}
    if row.harnesses:
        return all(h in passing for h in row.harnesses)
    return bool(passing)


def owed_harnesses(row: Row, walks: Sequence[Walk] | None = None) -> list[str]:
    """The harnesses *row* names whose latest walk in *walks* (default: the row's own)
    did not pass, or that have none, in the row's order (ops-gate-truth R9, R10, R12)."""
    pool = list(row.walks if walks is None else walks)
    owed = []
    for h in row.harnesses:
        on = [w for w in pool if w.harness == h]
        if not on or latest_walk(on).outcome != "pass":
            owed.append(h)
    return owed


def latest_walk(walks: Sequence[Walk]) -> Walk:
    """The latest walk by `at`; a tie goes to the later one in the list (p2-r9)."""
    return max(enumerate(walks), key=lambda iw: (iw[1].at, iw[0]))[1]


def row_walked(row: Row, exclude_walks: Collection[Walk] | None = None) -> bool:
    """The one rule for a walked row (spec 2026-11-27-ops-gate-truth R10): its status
    is `walked` and its latest walk (by `at`, ties to the later one) passed.

    With *exclude_walks* (R12, the DevOps stage's head-free judgement: the walks the
    pinned PR head carries) the status never counts, since the head may have written it:
    the row is walked only when every harness it owes has a latest passing walk among the
    walks that remain (any one harness when it names none)."""
    if exclude_walks is None:
        return (
            row.status == "walked"
            and bool(row.walks)
            and latest_walk(list(row.walks)).outcome == "pass"
        )
    walks = [w for w in row.walks if w not in exclude_walks]
    if not walks:
        return False
    if not row.harnesses:
        return latest_walk(walks).outcome == "pass"
    return not owed_harnesses(row, walks)


def head_free_walks(row: Row, exclude_walks: Collection[Walk]) -> list[Walk]:
    """*row*'s walks with *exclude_walks* (the PR head's) taken out (R12)."""
    return [w for w in row.walks if w not in exclude_walks]


def fragment_walks(texts: Iterable[tuple[str, str]]) -> dict[str, set[Walk]]:
    """Row id -> every walk the fragments in *texts* (`(path, text)`) carry, on their rows
    and in their set-status amendments: what the DevOps stage excludes as PR-carried
    (R12). An unreadable fragment raises `AcceptanceError` naming its path."""
    from fr.acceptance.fragment import SetStatus, parse_fragment

    out: dict[str, set[Walk]] = {}
    for rel, text in texts:
        fragment = parse_fragment(text, source=rel)
        for r in fragment.rows:
            out.setdefault(r.id, set()).update(r.walks)
        for a in fragment.amendments:
            if isinstance(a, SetStatus) and a.walk is not None:
                out.setdefault(a.row, set()).add(a.walk)
    return out


def view_walks(view: PlacementView) -> dict[str, set[Walk]]:
    """Row id -> the walks every feature's acceptance fragments carry at *view*'s ref, in its
    own root and in its `after-merge/` directory: a row citing a spec may live in another
    feature's fragment, and a walk recorded after a merge lives in an `after-merge/` fragment.
    One of those that does not parse is left out, as the fold leaves it out
    (`fr.acceptance.ledger_fold.read_ledgers`): no walk in it counts. Any other fragment that
    does not parse raises `AcceptanceError` naming its path."""
    from fr.acceptance.fragment import parse_fragment
    from fr.acceptance.model import AcceptanceError

    texts: list[tuple[str, str]] = []
    for path, text, after in view.fragments():
        if after:
            try:
                parse_fragment(text, source=path)
            except AcceptanceError:
                continue
        texts.append((path, text))
    return fragment_walks(texts)


def _spec_of(row: Row, repo_root: Path) -> str | None:
    """The first spec the row's `origin` names (repo-relative), or `None`; a
    logical `spec:<slug>` origin resolves in *repo_root* (spec 2026-11-04 R18)."""
    from fr.acceptance.logical import origin_spec_path

    for origin in row.origin:
        path = origin_spec_path(origin, repo_root)
        if path is not None and path.startswith(_SPECS):
            return path
    return None


def holds_open(row: Row, repo_root: Path) -> bool:
    """Whether `row` still holds its issues open: its effective strategy is
    post-merge and it is not yet walk-verified. The strategy is resolved
    against the spec its `origin` names; outside a run no shape is known, so
    the shape default does not apply. A strategy or section fr cannot read
    holds the issue open — printing a premature close is the worse error."""
    from fr.verification.model import StrategyError
    from fr.verification.rows import spec_verification
    from fr.verification.spec_section import SectionError

    if walk_verified(row):
        return False
    spec = _spec_of(row, repo_root)
    try:
        return spec_verification(repo_root, spec).is_post_merge(row)
    except StrategyError, SectionError, OSError:
        return True


def issues_now_closable(matrix: Matrix, before: Row, after: Row, repo_root: Path) -> list[str]:
    """The issues `after` cites that its new walk freed (R16): empty unless
    the walk moved the row from not walk-verified to walk-verified; then each
    cited issue no OTHER row in `matrix` still holds open."""
    if walk_verified(before) or not walk_verified(after):
        return []
    return [
        issue
        for issue in after.issues
        if not any(
            r.id != after.id and issue in r.issues and holds_open(r, repo_root) for r in matrix.rows
        )
    ]


def close_commands(root: Path, before: Row) -> list[str]:
    """The lines naming each issue the latest walk on *before*'s row freed (R16), with
    the forge's close and unlabel commands; empty when forge issues are off
    (`forge.issues: off` or `tracking: none`). Reads the effective matrix in *root*
    after the write. fr never closes the issues (ops-gate-truth R9: one printer for
    `set-status --walk` and `closeout outcome`)."""
    from fr.acceptance.fold import load_effective
    from fr.ghclient import require_closable
    from fr.hostclient import client_for, issue_command
    from fr.issue_relations import QualifiedIssue
    from fr.settings import forge_allows

    matrix = load_effective(root)
    after = next((r for r in matrix.rows if r.id == before.id), None)
    if after is None or not after.walks:
        return []
    freed = issues_now_closable(matrix, before, after, root)
    if not freed or not forge_allows(root, "issues", lenient=True):
        return []
    w = after.walks[-1]
    comment = f"Walk-verified ({w.strategy}, {w.harness}, {w.model}): {w.evidence}"
    lines: list[str] = []
    client = client_for(root)
    for ref in freed:
        try:
            issue = QualifiedIssue.parse(ref)
            require_closable(client, issue.repo, issue.number)
        except Exception as exc:  # noqa: BLE001 — the walk is recorded; withhold both commands
            lines.append(f"{ref}: not closing — {exc}")
            continue
        lines.append(f"{ref}: every row citing it is walk-verified — close it:")
        lines.append("  " + issue_command(root, "issue-close", ref=ref, comment=comment))
        lines.append(
            "  " + issue_command(root, "issue-unlabel", ref=ref, label=AWAITING_LIVE_LABEL)
        )
    return lines
