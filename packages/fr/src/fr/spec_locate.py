"""Where a spec is, by its slug (spec 2026-12-03-metadata-off-product-branch R20).

Under `repo` a spec is a file in the checkout; under quiet and stealth it sits below
`features/<feature-id>/` on the artifact branch: in the workspace's own checkout of it when
that is here (a spec not yet pushed counts), else as `fr.artifacts.view` reads it at its ref
with no worktree. `locate_spec` answers with the absolute path the spec has (or would have)
in the placement's checkout and its forge link, so a skill or a person names a spec by slug
and never builds the path by hand. It refuses an unknown slug (naming the placement and the
ref it read) and a slug two features hold, instead of picking one.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_as_written, layout_for
from fr.settings import SettingsError

SPEC_KINDS = ("spec", "spec-archived")


class SpecLookupError(SettingsError):
    """No spec by that slug, or more than one."""


@dataclass(frozen=True)
class SpecLocation:
    path: Path
    url: str | None
    kind: str  # spec | spec-archived
    feature: str  # the feature id; "" under repo
    unread: str | None = None
    """Why the fetched artifact branch was not read, when the spec was found in the live
    checkout alone (l-errors-r13): no link, and no check that no other feature holds it."""


def _names(slug: str) -> tuple[str, str]:
    return (f"{slug}-design.md", f"{slug}.md")


def _stem(name: str) -> str:
    """The artifact name of a spec file name (`<slug>-design.md` -> `<slug>-design`)."""
    return name.removesuffix(".md")


def _refuse_two(slug: str, hits: list[SpecLocation]) -> SpecLookupError:
    where = ", ".join(f"{h.path} ({h.kind})" for h in hits)
    return SpecLookupError(f"the spec {slug!r} is held by more than one place: {where}")


def _repo(root: Path, slug: str) -> list[SpecLocation]:
    from fr._hosts import blob_url

    layout = layout_for(root)
    head = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "--quiet", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    hits: list[SpecLocation] = []
    for kind in SPEC_KINDS:
        for name in _names(slug):
            path = layout.path(kind, _stem(name))
            if not path.is_file():
                continue
            rel = path.resolve().relative_to(Path(root).resolve()).as_posix()
            committed = (
                head
                and subprocess.run(
                    ["git", "-C", str(root), "cat-file", "-e", f"HEAD:{rel}"],
                    capture_output=True, check=False,
                ).returncode == 0
            )  # fmt: skip
            hits.append(
                SpecLocation(path, blob_url(root, head, rel) if committed else None, kind, "")
            )
    return hits


def _live(root: Path, slug: str) -> dict[tuple[str, str], Path]:
    """The specs the placement's own checkout holds right now, written there and perhaps
    not yet pushed: (feature id, kind) -> path. Empty when the checkout is not on this host
    (a forge's detached checkout is read from the fetched ref alone) and never made here."""
    layout = layout_as_written(root)  # the path shown is one a person or a skill opens
    if paths.is_snapshot(layout.space):
        return {}
    found: dict[tuple[str, str], Path] = {}
    for feature in layout.features():
        for kind in SPEC_KINDS:
            for name in _names(slug):
                path = layout.path(kind, _stem(name), feature=feature.id)
                if path.is_file():
                    found[(feature.id, kind)] = path
    return found


def _off_branch(root: Path, slug: str, placement: str) -> tuple[list[SpecLocation], str]:
    """Quiet and stealth: the live checkout first (a spec written there and not yet pushed
    is the spec, review p7-r4), then the fetched artifact branch for the rest. A spec on
    both is one hit; it gets a forge link only when the branch holds it."""
    from fr._hosts import blob_url
    from fr.artifacts.view import FileProblem, ViewUnreachable, say_skipped, view_for

    live = _live(root, slug)
    view = view_for(root)
    unread: str | None
    try:
        sha = view.tip()
        pushed: dict[tuple[str, str], str] = {}
        for kind in SPEC_KINDS:
            problems: list[FileProblem] = []
            held = {fid: set(f) for fid, f in view.every(kind, problems=problems).items()}
            for p in problems:  # a spec it cannot read is still where it is: a hit
                held.setdefault(p.feature, set()).add(p.key)
            say_skipped(problems)
            pushed |= {
                (fid, kind): name
                for fid, files in held.items()
                for name in _names(slug)
                if name in files
            }
    except ViewUnreachable as e:
        if not live:
            raise
        sha, pushed, unread = "", {}, " ".join(str(e).split())
    else:
        unread = None
    checkout = view.checkout(root)
    hits: list[SpecLocation] = []
    for fid, kind in sorted({*live, *pushed}):
        path = live.get((fid, kind)) or checkout.path(kind, _stem(pushed[(fid, kind)]), feature=fid)
        rel = view.tree_name(checkout.name_of(checkout.path(kind, _stem(path.name), feature=fid)))
        url = blob_url(view.repo, sha, rel) if (fid, kind) in pushed else None
        hits.append(SpecLocation(path, url, kind, fid, unread))
    return hits, view.ref or "the default ref"


def locate_spec(root: Path, slug: str) -> SpecLocation:
    """The one spec named *slug* (its file is `<slug>-design.md` or `<slug>.md`), live or
    archived, in the placement of the checkout at *root*."""
    root = Path(root)
    if not slug or "/" in slug or slug.startswith("."):
        raise SpecLookupError(f"{slug!r} is not a spec slug (the file name without `-design.md`)")
    placement = paths.outside_repo(root) or paths.REPO
    if placement == paths.REPO:
        hits, read = _repo(root, slug), "the checkout's specs and implemented/specs"
    else:
        hits, read = _off_branch(root, slug, placement)
    if not hits:
        raise SpecLookupError(
            f"placement {placement}: no spec {slug!r}, live or archived, in {read}"
        )
    if len(hits) > 1:
        raise _refuse_two(slug, hits)
    return hits[0]
