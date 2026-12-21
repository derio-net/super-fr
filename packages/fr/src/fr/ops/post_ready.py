"""Whether a planless run's post-merge ops may run now (review p5-r2; spec
2026-12-batch-workflow-solo §D, R12; gates-and-queue R29d, R29f).

`fr ops gate` serves a debug run with no plan only its pre unit, so its post-merge ops run
through `fr ops apply --run` (and close through `attest`/`prove --run`). Before any of them
runs, these hold them to the post unit's own checks, read from the forge, never from another
host: the PR merged; the obligations it published are the declaration the run pinned; when
they owe `ops-pre`, the run's latest release is for that declaration and names the merged
head or a head the merged head follows by a clean succession (an unpassed ops-pre never
lets its post-merge ops run); and no PR that landed earlier still holds an `ops-post`
instance that orders against these ops' instances (R29d). Any read failing raises: unknown is
never "ready".
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Protocol

from fr.gates import POST_MERGE_OPS_GATE

if TYPE_CHECKING:
    from fr.ops.load import LoadedOp
    from fr.ops.source import OpsSource


class ReadyForge(Protocol):
    def pr_view(self, repo: str, number: int) -> dict[str, Any]: ...
    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]: ...
    def repo_permission(self, repo: str, login: str) -> str: ...
    def list_label_names(self, repo: str, prefix: str) -> list[str]: ...
    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int
    ) -> list[dict[str, Any]]: ...


def post_instances(ops: Sequence[LoadedOp]) -> list[str]:
    """The `ops-post` instances the post-merge ops among *ops* belong to, sorted."""
    return sorted(
        {
            f"{POST_MERGE_OPS_GATE}@{lo.op.env}" if lo.op.env else POST_MERGE_OPS_GATE
            for lo in ops
            if lo.op.phase == "post-merge"
        }
    )


def refusal(
    source: OpsSource,
    ops: Sequence[LoadedOp],
    *,
    connect: Callable[[], tuple[ReadyForge, str]],
    subjects: Callable[[], Sequence[str]],
    follows: Callable[[str, str], bool],
) -> str | None:
    """Why the post-merge ops among *ops* of the planless run *source* names may not run, or
    None (also for a plan's source and for no post-merge op). *connect*: the forge and the
    PR's `OWNER/REPO`, asked only once a PR is recorded; *subjects*: the default branch's
    first-parent subjects, newest first; *follows(verified, merged)*: a clean succession."""
    from fr.ops.gate import pr_number
    from fr.ops.order import earlier_open
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader

    instances = post_instances(ops)
    state = source.run
    if source.plan_dir is not None or state is None or not instances:
        return None
    run = state.run
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    pr = pr_number(emitted.get("pr"))
    if pr is None:
        return f"run {run} recorded no PR: its post-merge ops run only once it merged; nothing ran"
    forge, repo = connect()
    view = forge.pr_view(repo, pr)
    if str(view.get("state") or "") != "MERGED":
        return f"PR #{pr} is not merged: run {run}'s post-merge ops run only after it; nothing ran"
    merged = str(view.get("head_oid") or "")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", merged):
        return f"PR #{pr}'s merged head was not read; nothing ran"
    life = read_lifecycle_markers(
        forge.list_issue_comments(repo, pr), marker_writer(TrustReader(forge, repo))
    )
    published = life.owed.get(run)
    if published is None or published.digest != source.digest:
        return (
            f"run {run}'s pinned declaration is not the one its delivery published on PR #{pr}: "
            "nothing can pass its ops; nothing ran"
        )
    if published.pre:
        latest = next((r for r in reversed(life.releases) if r.run == run), None)
        if (
            latest is None
            or latest.digest != published.digest
            or (latest.head != merged and not follows(latest.head, merged))
        ):
            return (
                f"PR #{pr} merged at {merged[:12]} without an ops-pre pass of run {run}'s "
                "declaration at that head: its post-merge ops do not run; nothing ran"
            )
    for instance in instances:
        earlier = earlier_open(repo, pr, instance, forge=forge, git=subjects)
        if earlier:
            named = "; ".join(f"PR #{n} ({', '.join(i)})" for n, i in earlier)
            return (
                f"{instance} waits for the post-merge ops of PRs that landed earlier: {named}; "
                "nothing ran"
            )
    return None
