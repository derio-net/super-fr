"""Where a spec is, by its slug (spec 2026-12-03-metadata-off-product-branch R20).

Under `repo` a spec is a file in the checkout; under quiet and stealth it is `spec.md` in the
feature's directory on the artifact branch: in the workspace's own checkout of it when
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
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.placement.view import PlacementView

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


def _live(root: Path, slug: str) -> tuple[str, Path] | None:
    """(feature id, path) of the spec in the placement's own checkout, written there and
    perhaps not yet pushed. None when it holds none, or is not on this host (a forge's
    detached checkout is read from the fetched ref alone); it is never made here."""
    layout = layout_for(root, read_only=True)  # the path shown is one a person or a skill opens
    if paths.is_snapshot(paths.ArtifactSpace(layout.placement, layout.root, None)):
        return None
    for name in _names(slug):
        if (found := layout.find("spec", _stem(name))) is not None:
            home = layout.home_of(found[1])
            return (home.feature if home is not None else ""), found[1]
    return None


def _off_branch(root: Path, slug: str) -> tuple[list[SpecLocation], str]:
    """Quiet and stealth: the live checkout first (a spec written there and not yet pushed
    is the spec, review p7-r4), then the fetched artifact branch. A spec on both is one hit; it
    gets a forge link only when the branch holds it."""
    from fr._hosts import blob_url
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.view import placement_view

    view = placement_view(root)
    where = view.ref or "the default ref"
    old = _in_old_layout(root, slug, view)
    if old is not None:
        return old, where
    live = _live(root, slug)
    try:
        sha = view.tip()
        pushed = view.find("spec", *(_stem(n) for n in _names(slug)))
    except ViewUnreachable as e:
        if live is None:
            raise
        return [SpecLocation(live[1], None, "spec", live[0], " ".join(str(e).split()))], where
    if pushed is None:
        return ([SpecLocation(live[1], None, "spec", live[0])] if live is not None else []), where
    fid, name = pushed
    rel = view.place("spec", name, feature=fid)
    hits = [SpecLocation(view.checkout_root() / rel, blob_url(view.repo, sha, rel), "spec", fid)]
    if live is not None and live[0] != fid:
        hits.append(SpecLocation(live[1], None, "spec", live[0]))
    elif live is not None:
        hits = [SpecLocation(live[1], hits[0].url, "spec", fid)]
    return hits, where


def _in_old_layout(root: Path, slug: str, view: PlacementView) -> list[SpecLocation] | None:
    """The hits on a branch that nobody converted: the file a person opens is where the old
    layout has it, not in the conversion a reader makes. None when the branch is converted, or
    cannot be read here (the caller says so)."""
    from fr._hosts import blob_url
    from fr.artifacts.view import ViewUnreachable, _ls
    from fr.placement.forms import OLD, forms_of
    from fr.placement.old_layout import OldLayout, OldNames

    try:
        sha = view.tip()
        names = _ls(view.repo, sha, view.prefix)
    except ViewUnreachable:
        return None
    base = f"{view.prefix}/" if view.prefix else ""
    if forms_of(n.removeprefix(base) for n in names).form != OLD:
        return None
    top, held = view.checkout_root(), OldNames(view.prefix).features
    old, pushed = OldLayout(top / view.prefix), set(names)
    there = {n.split("/", held.count("/") + 2)[held.count("/") + 1] for n in names
             if n.startswith(f"{held}/")}  # fmt: skip
    hits = []
    for fid in sorted(there | {f.id for f in old.features()}):
        for kind in SPEC_KINDS:
            for name in _names(slug):
                path = old.path(kind, _stem(name), feature=fid)
                rel = path.relative_to(top).as_posix()
                if rel in pushed or path.is_file():
                    url = blob_url(view.repo, sha, rel) if rel in pushed else None
                    hits.append(SpecLocation(path, url, kind, fid))
    return hits


def locate_spec(root: Path, slug: str) -> SpecLocation:
    """The one spec named *slug*, in the placement of the checkout at *root*: under `repo` its
    file is `<slug>-design.md` or `<slug>.md`, live or archived; under quiet and stealth *slug*
    is the feature's id, also with a slash after the month, or a slug the spec had before."""
    from fr.artifacts.clean_names import normalise_id

    root = Path(root)
    placement = paths.outside_repo(root) or paths.REPO
    if placement != paths.REPO:
        slug = normalise_id(slug)
    if not slug or "/" in slug or slug.startswith("."):
        raise SpecLookupError(f"{slug!r} is not a spec slug (the file name without `-design.md`)")
    if placement == paths.REPO:
        hits, read = _repo(root, slug), "the checkout's specs and implemented/specs"
    else:
        try:
            hits, read = _off_branch(root, slug)
        except paths.AmbiguousArtifactError as e:
            raise SpecLookupError(str(e)) from e
    if not hits:
        raise SpecLookupError(
            f"placement {placement}: no spec {slug!r}, live or archived, in {read}"
        )
    if len(hits) > 1:
        raise _refuse_two(slug, hits)
    return hits[0]
