"""The wave driver's run-cursor read (spec 2026-11-28-arch-triage-ports R5).

The close-out work items it once built went with the collected close-out (gates-and-queue
R30, review p5-r5): the engine serves only a repo off the product branch, whose close-out is
one in-process write (`fr.triage.batch_closeout.quiet_closeout`).
"""

from __future__ import annotations

import yaml

from fr.artifacts.view import ArtifactView
from fr.triage.errors import TriageError


def _cursors(view: ArtifactView) -> list[object]:
    """The parsed run cursors of every feature *view* holds (`Checkout.view` of the clone,
    spec 2026-12-03-metadata-off-product-branch R4): the default ref's tip, which the
    fast-forwarded checkout is at, under `repo`; the placement's own ref under quiet and
    stealth. An unreadable cursor is skipped (it cannot name the batch branch for certain);
    a view that cannot read its ref is a `TriageError`, never "no cursors"."""
    from fr.settings import SettingsError

    out: list[object] = []
    try:
        found = view.readable("run")  # a bad file of any feature: named, skipped
    except SettingsError as exc:
        raise TriageError(str(exc)) from exc
    for files in found.values():
        for name, text in sorted(files.items()):
            if not name.endswith(".yaml"):
                continue
            try:
                out.append(yaml.safe_load(text))
            except yaml.YAMLError:
                continue
    return out
