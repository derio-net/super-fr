"""Where a spec is, by its slug (spec 2026-12-03-metadata-off-product-branch R20).

Under `repo` a spec is a file in the checkout; under quiet and stealth it sits below
`features/<feature-id>/` on the artifact branch, which `fr.artifacts.view` reads at its ref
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


def _names(slug: str) -> tuple[str, str]:
    return (f"{slug}-design.md", f"{slug}.md")


def _refuse_two(slug: str, hits: list[SpecLocation]) -> SpecLookupError:
    where = ", ".join(f"{h.path} ({h.kind})" for h in hits)
    return SpecLookupError(f"the spec {slug!r} is held by more than one place: {where}")


def _repo(root: Path, slug: str) -> list[SpecLocation]:
    from fr._hosts import blob_url

    space = paths.space_for(root)
    head = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "--quiet", "HEAD"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    hits: list[SpecLocation] = []
    for kind in SPEC_KINDS:
        for name in _names(slug):
            path = paths.kind_dir(kind, space) / name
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


def _off_branch(root: Path, slug: str, placement: str) -> tuple[list[SpecLocation], str]:
    from fr._hosts import blob_url
    from fr.artifacts.view import view_for

    view = view_for(root)
    sha = view.tip()
    if placement == paths.QUIET:
        from fr.placement.quiet import worktree_path

        base = worktree_path(root) / paths.FEATURES_DIR
    else:
        base = view.repo / view.prefix
    hits: list[SpecLocation] = []
    for kind in SPEC_KINDS:
        for fid, files in view.every(kind).items():
            for name in _names(slug):
                if name in files:
                    rel = f"{view.prefix}/{fid}/{paths.KIND_DIRS[kind]}/{name}"
                    hits.append(
                        SpecLocation(
                            base / fid / paths.KIND_DIRS[kind] / name,
                            blob_url(view.repo, sha, rel),
                            kind,
                            fid,
                        )
                    )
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
