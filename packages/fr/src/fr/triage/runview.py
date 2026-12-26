"""How the wave driver reaches a feature's artifacts (spec 2026-12-03-metadata-off-product-branch
R4): through `fr.artifacts.view`, never a path built here.

Under `repo` the artifacts sit on the product ref the caller names, so a read passes that
ref as `commit=`; under quiet and stealth they sit at the placement's own ref, which the view
reads at its tip (a product ref names nothing there). A view that cannot read its ref is a
`TriageError` naming the placement and the ref, never an empty answer.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Protocol

from fr.artifacts import paths
from fr.artifacts.view import ArtifactView
from fr.settings import SettingsError
from fr.triage.errors import TriageError

ViewLookup = Callable[[str], ArtifactView | None]
"""A repo's view of its features' artifacts, or None when there is no clone to read it from."""


class HasView(Protocol):
    def view(self) -> ArtifactView: ...


def view_of(checkout: HasView, view: ArtifactView | None = None) -> ArtifactView:
    """*view* when given, else the view of *checkout*'s clone (`Checkout.view`)."""
    if view is not None:
        return view
    try:
        return checkout.view()
    except SettingsError as exc:
        raise TriageError(f"the artifacts of the clone cannot be located: {exc}") from exc


def commit_for(view: ArtifactView, ref: str, landed: str | None = None) -> str | None:
    """The `commit=` of a read the caller asked at the product *ref*: that ref under
    `repo`; elsewhere *landed*, the placement's commit a merged PR landed with (spec
    2026-12-batch-landing-evidence R1), else None (the placement's own tip)."""
    return ref if view.placement == paths.REPO else landed


def placement_tip(checkout: HasView) -> str:
    """The commit fr's artifacts are read at when the placement keeps them off the product
    branch, else "": what a memo of such a read is keyed on beside the product's tip."""
    view = view_of(checkout)
    if view.placement == paths.REPO:
        return ""
    with triage_errors():
        return view.tip()


@contextmanager
def triage_errors() -> Iterator[None]:
    """A view's refusal, or an unsafe branch for a feature root, is a `TriageError`."""
    try:
        yield
    except SettingsError as exc:
        raise TriageError(str(exc)) from exc


def intent_anchor(view: ArtifactView, branch: str) -> tuple[str, str, str] | None:
    """`(kind, repo path, text)` of the intent file a feature on *branch* anchors an open PR
    on, read from the view when the PR's diff names none (a quiet or stealth feature's spec
    is never in it): its spec, else its spec journal, else its plan's `_meta.yaml` (kind
    `spec-meta`), else its debug journal (kind `debug`; the same priority as the diff's).
    None when the feature holds none. A refusal of the view is a `SettingsError`."""
    from fr.artifacts.layout import file_rel

    for kind, anchor, suffix in (
        ("spec", "spec", ".md"),
        ("journal-specs", "spec", ".md"),
        ("plan", "spec-meta", "/_meta.yaml"),
        ("journal-debug", "debug", ".md"),
    ):
        files = view.files(kind, branch=branch)
        name = next((n for n in sorted(files) if n.endswith(suffix)), None)
        if name is not None:
            return anchor, file_rel(kind, name), files[name]
    return None
