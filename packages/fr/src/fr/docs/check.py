"""The pure docs-currency check (spec 2026-11-11-docs-currency R3, R4, R5), with review
stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R2, R5, R6).

No git and no filesystem: pages, tracked files, changed paths and the stamp review
(`fr.docs.stamps.review`) come in, findings go out. `changed=None` runs only the
structural checks (R4, R5).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from fr.docs.globs import match
from fr.docs.model import Page, PageError
from fr.docs.stamps import Review, latest, shown


@dataclass(frozen=True)
class Finding:
    """One thing wrong: `kind` is stale | dead-glob | bad-page | uncovered | bad-stamp |
    mixed-stamps | placement (a page that gives the `repo` layout unqualified in a quiet or
    stealth repo, `fr.docs.placement`; `message` starts with `<page>:<line>:`). `page` and
    `paths` are names as git gives them; `message` is ready to print (`shown`). A stale
    page's `notes` say why a stamp this change wrote for it does not count."""

    kind: str
    page: str
    paths: tuple[str, ...]
    message: str
    notes: tuple[str, ...] = ()


OLD = (
    "its latest stamp, of {date} in {file}, was already there at the merge base: "
    "a stamp counts only when this change adds it"
)
MIXED = (
    "this change deletes or renames stamp files that were there at the merge base ({gone}) "
    "and adds others ({added}): delete old stamps in a pull request of their own, since two "
    "pull requests that each do both can conflict. A revert of a merged pull request deletes "
    "that one's stamp: restore the deleted file and add a stamp of the revert's own, or edit "
    "the page"
)


def check(
    pages: Sequence[Page],
    page_errors: Sequence[PageError],
    tracked: Sequence[str],
    changed: Sequence[str] | None,
    must_cover: Sequence[str],
    *,
    stamps: Review = Review(),  # noqa: B008 - frozen, so one shared empty review is safe
    one_change: bool = False,
) -> list[Finding]:
    """Findings for `pages` against the tracked tree, the changed paths and the stamps.
    `one_change`: the run judges one pull request's diff, so a mix of deleted and added
    stamp files and a new stamp for no page are findings (R5, R6); a merge queue's
    combination is not judged so."""
    out: list[Finding] = [
        Finding("bad-page", e.path, (), f"{shown(e.path)}: {shown(e.message)}") for e in page_errors
    ]
    out += [Finding("bad-stamp", e.path, (), f"{e.path}: {e.message}") for e in stamps.errors]
    for page in pages:
        for glob in page.covers:
            if not any(match(glob, t) for t in tracked):
                out.append(
                    Finding(
                        "dead-glob",
                        page.path,
                        (glob,),
                        f"{shown(page.path)}: `covers` glob {glob!r} matches no tracked file",
                    )
                )
    for pattern in must_cover:
        for path in (t for t in tracked if match(pattern, t)):
            if not any(match(g, path) for p in pages for g in p.covers):
                out.append(
                    Finding(
                        "uncovered",
                        "",
                        (path,),
                        f"{shown(path)} matches must_cover {pattern!r} but no page covers it",
                    )
                )
    out = _dedupe_uncovered(out)
    if changed is None:
        return out
    current = set(changed) | {s.page for s in stamps.new}
    for page in pages:
        if page.path in current:
            continue
        hit = tuple(c for c in changed if c != page.path and any(match(g, c) for g in page.covers))
        if hit:
            out.append(
                Finding(
                    "stale",
                    page.path,
                    hit,
                    f"{shown(page.path)} covers changed paths but was not changed: "
                    + ", ".join(map(shown, hit)),
                    _why_not(page, stamps),
                )
            )
    if one_change:
        known = {p.path for p in pages} | {e.path for e in page_errors}
        out += [
            Finding(
                "bad-stamp", s.file, (s.page,), f"{s.file}: `{s.page}` is no page of the config"
            )
            for s in stamps.new
            if s.page not in known
        ]
        if stamps.mixed is not None:
            gone, added = stamps.mixed
            message = MIXED.format(
                gone=", ".join(map(shown, gone)), added=", ".join(map(shown, added))
            )
            out.append(Finding("mixed-stamps", "", gone + added, message))
    return out


def _why_not(page: Page, stamps: Review) -> tuple[str, ...]:
    """Why no stamp makes `page` current: each stamp this change wrote for it that does not
    count, else the latest old one, else nothing."""
    void = tuple(why for s, why in stamps.void if s.page == page.path)
    if void:
        return void
    old = latest([replace(page, reviewed=None)], stamps.stamps)[page.path]
    return () if old is None else (OLD.format(date=old.date, file=old.file),)


def _dedupe_uncovered(findings: list[Finding]) -> list[Finding]:
    """One `uncovered` finding per file, however many `must_cover` globs match it."""
    seen: set[str] = set()
    kept: list[Finding] = []
    for f in findings:
        if f.kind == "uncovered":
            if f.paths[0] in seen:
                continue
            seen.add(f.paths[0])
        kept.append(f)
    return kept
