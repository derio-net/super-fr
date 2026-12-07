"""How the wave driver reaches a feature's artifacts (spec 2026-12-03-metadata-off-product-branch
R4): through `fr.artifacts.view`, never a path built here.

Under `repo` the artifacts sit on the product ref the caller names, so a read passes that
ref as `commit=`; under quiet and stealth they sit at the placement's own ref, which the view
reads at its tip (a product ref names nothing there). A view that cannot read its ref is a
`TriageError` naming the placement and the ref, never an empty answer.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from fr.artifacts import paths
from fr.artifacts.view import ArtifactView, view_for
from fr.settings import SettingsError
from fr.triage.errors import TriageError


class HasPath(Protocol):
    path: object


def view_of(checkout: object, view: ArtifactView | None = None) -> ArtifactView:
    """*view* when given, else the view of *checkout*'s clone."""
    if view is not None:
        return view
    try:
        return view_for(checkout.path)  # type: ignore[attr-defined]
    except SettingsError as exc:
        raise TriageError(f"the artifacts of {checkout.path} cannot be located: {exc}") from exc  # type: ignore[attr-defined]


def commit_for(view: ArtifactView, ref: str) -> str | None:
    """The `commit=` of a read the caller asked at the product *ref*: that ref under
    `repo`, None (the placement's own tip) elsewhere."""
    return ref if view.placement == paths.REPO else None


@contextmanager
def triage_errors() -> Iterator[None]:
    """A view's refusal, or an unsafe branch for a feature root, is a `TriageError`."""
    try:
        yield
    except SettingsError as exc:
        raise TriageError(str(exc)) from exc
