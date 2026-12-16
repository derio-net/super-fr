"""The wave driver's run-cursor read and close-out work items (spec
2026-11-28-arch-triage-ports R5).

The close-out item builders take the `work_item` port, so no `fr_dispatch` import is needed here.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.view import ArtifactView
from fr.triage.batch import batch_branch, batch_workflow, last_dispatch, recorded_branch
from fr.triage.batch_drive import closeout_brief, closeout_item_id, collected_item_id
from fr.triage.errors import TriageError
from fr.triage.model import Batch, Launch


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


def _closeout_item(
    work_item: Callable[..., Any],
    repo: str,
    batch: Batch,
    launch: Launch,
    *,
    run: str | None,
    checkout: Path,
    group: str | None = None,
    base: str | None = None,
) -> Any:
    """The close-out work item (§C), built by *work_item* (the port, R5): unit `run`,
    `payload.kind: closeout`, model from
    `resolve_launch`, checkout from the `--checkout` map. `base` is the repo's default
    branch, where a runner that starts a session on a branch starts it: the batch
    branch was deleted when its PR merged (gh#1099)."""
    last = last_dispatch(batch)
    payload: dict[str, Any] = {
        "kind": "closeout",
        "brief": closeout_brief(batch, run=run, checkout=checkout),
        "harness": launch.harness,
        "model": launch.model,
        "branch": last.branch if last else batch_branch(batch),
        "issues": list(batch.ids),
        "checkout": str(checkout),
    }
    if base:
        payload["base"] = base
    if group:
        payload["group"] = group
    return work_item(
        id=closeout_item_id(repo, batch.id),
        unit="run",
        workflow=batch_workflow(batch),
        repo=repo,
        parent=None,
        inputs=(),
        payload=payload,
        tracking=None,
    )


def collected_brief(
    repo: str, ids: Sequence[str], *, branch: str, checkout: Path, scope_args: Sequence[str]
) -> str:
    """The collected close-out's brief (R15): run the verb once; fix a hand-back (R27)."""
    verb = shlex.join(
        ["fr", "triage", "batch", "closeout", *ids, "--branch", branch, "--yes", *scope_args]
    )
    return (
        f"Close out batches {', '.join(ids)} of {repo}: their PRs have merged.\n"
        f"In {checkout}, run `{verb}` once and report what it prints. It opens ONE PR "
        f"on {branch}; the driver merges it once it is green.\n"
        f"If the driver hands that PR back (a conflict or failing checks), fix it on "
        f"{branch} and push; it hands back once."
    )


def _collected_item(
    work_item: Callable[..., Any],
    repo: str,
    members: Sequence[Batch],
    launch: Launch,
    *,
    name: str,
    branch: str,
    checkout: Path,
    group: str | None,
    base: str,
    scope_args: Sequence[str],
) -> Any:
    """The collected close-out's work item (§E), built by *work_item* (R5): unit `run`,
    id `closeout-<date>-<n>`."""
    ids = [b.id for b in members]
    payload: dict[str, Any] = {
        "kind": "closeout",
        "brief": collected_brief(
            repo, ids, branch=branch, checkout=checkout, scope_args=scope_args
        ),  # fmt: skip
        "harness": launch.harness,
        "model": launch.model,
        "branch": recorded_branch(members[0]),  # the first member's: as a per-batch item's
        "issues": [k for b in members for k in b.ids],
        "checkout": str(checkout),
        "base": base,
    }
    if group:
        payload["group"] = group
    return work_item(
        id=collected_item_id(repo, name), unit="run", workflow=batch_workflow(members[0]),
        repo=repo, parent=None, inputs=(), payload=payload, tracking=None,
    )  # fmt: skip
