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

from fr.triage.batch import batch_branch, batch_workflow, last_dispatch, recorded_branch
from fr.triage.batch_drive import closeout_brief, closeout_item_id, collected_item_id
from fr.triage.model import Batch, Launch


def _cursors(root: Path) -> list[object]:
    """The parsed run cursors of the fast-forwarded checkout; an unreadable one is
    skipped (it cannot name the batch branch for certain). The checkout's own tree, as
    fast-forwarded: `below`, no placement read."""
    from fr.artifacts.paths import below

    out: list[object] = []
    for path in sorted(below(root, "run").glob("*.yaml")):
        try:
            out.append(yaml.safe_load(path.read_text(encoding="utf-8")))
        except OSError, yaml.YAMLError:
            continue
    return out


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
