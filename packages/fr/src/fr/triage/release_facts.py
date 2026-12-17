"""What a train's release is decided from, read once per train (spec 2026-12-09-gates-and-queue
R35a, R56): the tags, the PRs merged since the last final with their labels, the PRs of the
train, the `fr` commit their fragments are read at, and the repo's environments.

The driver reads; the repo's release program decides, with no forge credential. Every read
that can fail, miss or be cut holds: a tag or fragment read that fails raises (no slot is
built), and a label read that fails makes the gate state unknown (`ReleaseInputs.unknown`),
which R35a turns into a candidate, never a final.

The PRs merged since the last final are the ones the default branch's first-parent log names
since that tag (a merge commit's `Merge pull request #N`, a squash's `(#N)`): what the queue
and the forge land, read from git, so no forge list can be cut short.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from fr.gates import FinalEnvs
from fr.hostclient import FORGE_ERRORS
from fr.reason_text import safe_reason
from fr.release_status import last_final_tag
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError, git
from fr.triage.ops_pre_pass import ops_pre_verified, vouched_passes
from fr.triage.queue_exec import EntryInput, ReleaseRun
from fr.triage.queue_release import ReleaseInputs, ReleaseProgramError
from fr.triage.wave_queue import QueueConfig

HEAD_LIMIT = 100
_ERRORS: tuple[type[BaseException], ...] = (*FORGE_ERRORS, TriageError)
_PR_SUBJECT = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")


def final_since(checkout: Checkout) -> str | None:
    """The commit time of origin's last final tag (`last_final_tag`, as `fr release status`
    names it), fetched now; None when there is none (review t8-b1: the waiting list's
    window). Raises `GitError` when git cannot say."""
    tags = read_tags(checkout)
    last = last_final_tag(tags)
    return checkout.committed_at(tags[last]) if last else None


def read_tags(checkout: Checkout) -> dict[str, str]:
    """Every `v*` tag of origin, fetched now, by the commit it names (peeled)."""
    git(["fetch", "--quiet", "--force", "--tags", "origin"], checkout.path)
    out = git(
        ["for-each-ref", "--format=%(refname:strip=2)%09%(objectname)%09%(*objectname)",
         "refs/tags/v*"],
        checkout.path,
    )  # fmt: skip
    tags: dict[str, str] = {}
    for line in out.splitlines():
        name, _, rest = line.partition("\t")
        obj, _, peeled = rest.partition("\t")
        if name:
            tags[name] = peeled or obj
    return tags


def logged_prs(checkout: Checkout, since_sha: str | None, default: str) -> dict[int, str]:
    """PR number -> the committer date of the commit that landed it, for every PR the
    first-parent log of `origin/<default>` names after *since_sha* (every one: None)."""
    span = f"{since_sha}..origin/{default}" if since_sha else f"origin/{default}"
    out = git(["log", "--first-parent", span, "--format=%cI%x00%s"], checkout.path)
    dates: dict[int, str] = {}
    for line in out.splitlines():
        # never dropped by its author or subject (security review p9): a commit named like the
        # release bot, or titled like a release, that names a PR is that PR's landing, and a
        # release commit names no PR, so it counts for nothing anyway
        date, _, subject = line.partition("\x00")
        if m := _PR_SUBJECT.search(subject):
            dates.setdefault(int(m.group(1) or m.group(2)), date)
    return dates


def _record(view: Mapping[str, Any], number: int, repo: str) -> dict[str, Any]:
    labels = view.get("labels")
    head_repo = str(view.get("head_repo") or "")
    return {
        "number": number,
        "labels": None if labels is None else [str(x) for x in labels],
        "headRefName": str(view.get("head_ref") or ""),
        "isCrossRepository": head_repo.lower() != repo.lower(),
    }


def release_inputs(
    checkout: Checkout,
    client: Any,
    repo: str,
    default: str,
    entries: Sequence[EntryInput],
    *,
    placement: str,
    envs: FinalEnvs,
    envs_missing: str | None,
) -> ReleaseInputs:
    """The inputs of one train's releases. Raises `TriageError` (or a forge error) when a read
    the release cannot do without fails; a label read that fails only makes the gate state
    unknown."""
    if placement not in ("quiet", "repo"):
        raise ReleaseProgramError(
            f"the train's release reads its change fragments under `repo` or quiet only; this "
            f"repo's placement reads {placement!r}"
        )
    tags = read_tags(checkout)
    last = last_final_tag(tags)
    since = checkout.committed_at(tags[last]) if last else None
    checkout.refresh_remote_branch(default)
    fr_sha = checkout.rev_parse("refs/remotes/origin/fr") if placement == "quiet" else None
    unknown: str | None = None
    merged: list[dict[str, Any]] = []
    for number, date in sorted(logged_prs(checkout, tags.get(last) if last else None,
                                          default).items()):  # fmt: skip
        try:
            view = client.pr_view(repo, number)
        except FORGE_ERRORS as exc:
            unknown = unknown or f"PR #{number} could not be read ({exc})"
            continue
        record = {**_record(view, number, repo), "mergedAt": date}
        if record["labels"] is None:
            unknown = unknown or f"the labels of PR #{number} were not read"
            record["labels"] = []
        else:
            try:  # l-security-r2: at the merged head; l-errors-r1: a failed read is unknown
                if ops_pre_verified(client, repo, number, record["labels"],
                                    merged_head=str(view.get("head_oid") or ""),
                                    follows=checkout.landed_succession):  # fmt: skip
                    record["opsPrePass"] = "verified"
            except _ERRORS as exc:
                unknown = unknown or (
                    f"PR #{number}'s ops-pre pass could not be verified ({safe_reason(exc)})"
                )
            try:  # t8-a2: a post-merge pass counts only from a write-access, non-bot adder
                record["passesVouched"] = list(vouched_passes(client, repo, number,
                                                              record["labels"]))  # fmt: skip
            except _ERRORS as exc:
                unknown = unknown or safe_reason(exc)
        merged.append(record)
    slot: dict[int, dict[str, Any]] = {}
    for entry in entries:
        try:
            slot[entry.pr] = _record(client.pr_view(repo, entry.pr), entry.pr, repo)
        except FORGE_ERRORS as exc:
            unknown = unknown or f"PR #{entry.pr} could not be read ({exc})"
    earlier: dict[str, list[dict[str, Any]]] = {}
    if fr_sha is not None:  # p5-r2: a reused head does not inherit the last PR's fragment
        heads = {str(p["headRefName"]) for p in [*merged, *slot.values()] if p["headRefName"]}
        for head in sorted(heads):
            prs = client.list_prs_by_head(repo, head)
            if len(prs) >= HEAD_LIMIT:
                raise ReleaseProgramError(f"the PRs merged from {head!r} reached the read's limit")
            earlier[head] = [p for p in prs if p.get("mergedAt")]
        by_number = {int(p["number"]): p for prs in earlier.values() for p in prs}
        for record in merged:  # the forge's merge time, where it has one
            if (known := by_number.get(int(record["number"]))) is not None:
                record["mergedAt"] = known["mergedAt"]
    return ReleaseInputs(
        tags=tags, last_final=last, since=since, merged=merged, earlier=earlier, fr_sha=fr_sha,
        envs=envs, envs_missing=envs_missing, unknown=unknown, slot_prs=slot,
    )  # fmt: skip


def release_run(
    config: QueueConfig,
    checkout: Checkout,
    client: Any,
    repo: str,
    default: str,
    *,
    placement: Callable[[], str],
    envs: Callable[[], tuple[FinalEnvs, str | None]],
) -> ReleaseRun | None:
    """The queue's `ReleaseRun` for a repo under `queue.release: train` (None otherwise): its
    program, and its inputs read through *checkout* and *client* when a train is built."""
    if config.release != "train" or not config.release_program:
        return None

    def inputs(entries: Sequence[EntryInput]) -> ReleaseInputs:
        found, missing = envs()
        try:
            return release_inputs(checkout, client, repo, default, entries,
                                  placement=placement(), envs=found,
                                  envs_missing=missing)  # fmt: skip
        except GitError as exc:
            raise ReleaseProgramError(f"git could not read the release's inputs: {exc}") from exc

    return ReleaseRun(program=config.release_program, inputs=inputs)
