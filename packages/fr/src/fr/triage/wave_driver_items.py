"""The wave driver's run-cursor read (spec 2026-11-28-arch-triage-ports R5), and the batch's
run among them by its branch's feature (#2055).

The close-out work items it once built went with the collected close-out (gates-and-queue
R30, review p5-r5): the engine serves only a repo off the product branch, whose close-out is
one in-process write (`fr.triage.batch_closeout.quiet_closeout`).
"""

from __future__ import annotations

from collections.abc import Callable

import yaml

from fr.artifacts.view import ArtifactView
from fr.triage.batch import batch_branch, last_dispatch
from fr.triage.errors import TriageError
from fr.triage.model import Batch


def _cursors(view: ArtifactView) -> list[tuple[str, object]]:
    """The parsed run cursors of every feature *view* holds (`Checkout.view` of the clone,
    spec 2026-12-03-metadata-off-product-branch R4): the default ref's tip, which the
    fast-forwarded checkout is at, under `repo`; the placement's own ref under quiet and
    stealth. An unreadable cursor is skipped (it cannot name the batch branch for certain);
    a view that cannot read its ref is a `TriageError`, never "no cursors". Each is `(its
    feature, its parsed document)`, the document's `run` its checked id
    (`fr.run.cursors.check_cursor_run`, #2052): a cursor that names another run is never read
    as that run."""
    from fr.run.cursors import check_cursor_run
    from fr.settings import SettingsError

    out: list[tuple[str, object]] = []
    try:
        found = view.readable("run")  # a bad file of any feature: named, skipped
    except SettingsError as exc:
        raise TriageError(str(exc)) from exc
    for fid, files in found.items():
        for name, text in sorted(files.items()):
            if not name.endswith(".yaml"):
                continue
            try:
                doc = yaml.safe_load(text)
            except yaml.YAMLError:
                continue
            if isinstance(doc, dict):
                check_cursor_run(view, fid, name, doc, commit=None)
            out.append((fid, doc))
    return out


def _branch_feature(view: ArtifactView, branch: str) -> str | None:
    """*branch*'s feature in *view*, by the layout's own rule (`feature_of_branch`: the unmerged
    feature first, then the newest; #2055), so a merged feature that once named the branch is
    never read beside the batch's. A `TriageError` naming the fix when the rule cannot tell."""
    from fr.settings import SettingsError

    try:
        return view.feature_of(branch)
    except SettingsError as exc:
        raise TriageError(
            f"{exc}: fix that feature.yaml on the placement branch (`fr validate artifacts` "
            "names what is wrong), then the driver reads the batch's run again"
        ) from exc


def _of_feature(cursors: list[tuple[str, object]], fid: str | None) -> list[object]:
    """The documents of *cursors* that the feature *fid* holds; none when *fid* is None (no
    feature has the branch, so no run is the batch's)."""
    return [doc for owner, doc in cursors if fid is not None and owner == fid]


def _run_found(
    get_view: Callable[[], ArtifactView | None], branch: str
) -> tuple[tuple[str, str | None] | None, str | None]:
    """`(find_run over the cursors of the view *get_view* gives, None)`, `(None, None)` with
    no clone to read, or `(None, why)` when the view cannot be made or cannot read."""
    from fr.settings import SettingsError
    from fr.triage.batch_drive import find_run

    try:
        view = get_view()
        return (
            (None, None)
            if view is None
            else (
                find_run(_of_feature(_cursors(view), _branch_feature(view, branch)), branch),
                None,
            )
        )
    except (TriageError, SettingsError) as exc:
        return None, str(exc)


def _batch_run(
    get_view: Callable[[], ArtifactView | None], batch: Batch
) -> tuple[tuple[str, str | None] | None, str | None]:
    """`_run_found` for *batch*'s branch."""
    last = last_dispatch(batch)
    return _run_found(get_view, last.branch if last else batch_branch(batch))

