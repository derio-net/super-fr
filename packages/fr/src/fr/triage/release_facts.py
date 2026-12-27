"""What a train's release is decided from, read once per train (spec 2026-12-09-gates-and-queue
R35a, R56): the tags, the PRs merged since the last final with their labels, the PRs of the
train, the `fr` commit their fragments are read at, and the repo's environments.

The driver reads; the repo's release program decides, with no forge credential. Every read
that can fail, miss or be cut holds: a tag or fragment read that fails raises (no slot is
built), and a label read that fails makes the gate state unknown (`ReleaseInputs.unknown`),
which R35a turns into a candidate, never a final. Under quiet a PR that cannot be read at all
builds no slot either: its change fragment is found by its head.

The PRs merged since the last final are the ones the forge says brought each commit of the
default branch's first-parent line after that tag (#2085): a squash whose message lost its
`(#N)` and a rebase's replayed commits name no PR, so a subject is asked only when the forge
names none (`Merge pull request #N` or `(#N)`: a pushed landing it left closed unmerged). A
commit with neither is a direct push, or a release commit, and holds nothing.
`scripts/release_forge.py`'s `landed_prs` is the same rule for the check before the tag.

Under quiet each merged PR's record also says where `fr` stood for it, by the forge's push log
(`fr.release_fragments.place`, spec 2026-12-batch-release-fragment-pin): `frCommit`, the
commit its fragment is read at, and `frPrevious`, where `fr` stood at the previous merge from
its head. The check before the tag places them with the same code from the same inputs. A PR
dated by its landing commit, for the forge has no merge time for it, says so (`landingDated`).
A slot's own PRs are read at the `fr` tip. A PR that cannot be placed builds no slot.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fr.gates import FinalEnvs
from fr.ghclient import RELEASE_PAGE_CAP
from fr.hostclient import FORGE_ERRORS
from fr.reason_text import safe_reason
from fr.release_fragments import PlaceError, PlaceGitError, RepoGit, place
from fr.release_status import last_final_tag
from fr.triage.approved_fragment import FragmentReader, NoFragments, Unread
from fr.triage.baseline import push_log
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError, git
from fr.triage.ops_pre_pass import Follows, lifecycle_waits, ops_pre_verified, vouched_passes
from fr.triage.queue_exec import EntryInput, ReleaseRun
from fr.triage.queue_release import ReleaseInputs, ReleaseMovedError, ReleaseProgramError
from fr.triage.runview import view_of
from fr.triage.wave_queue import QueueConfig

HEAD_LIMIT = 100
_ERRORS: tuple[type[BaseException], ...] = (*FORGE_ERRORS, TriageError)
_PR_SUBJECT = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")


def final_since(checkout: Checkout) -> str | None:
    """The commit time of origin's last final tag (`last_final_tag`, as `fr release status`
    names it), fetched now; None when there is none (review t8-b1: the waiting list's
    window). Raises `GitError` when git cannot say."""
    return _final_of(checkout, read_tags(checkout))


def final_since_held(checkout: Checkout) -> tuple[str | None, str | None]:
    """`final_since`, else, when origin's tags cannot be fetched, the commit time of the last
    final tag the clone already holds, with why the fetch failed (review p2-r1). An older final
    only makes a reader judge more. Raises `GitError` when git cannot read the clone's tags."""
    try:
        return final_since(checkout), None
    except GitError as exc:
        return _final_of(checkout, read_tags(checkout, fetch=False)), safe_reason(exc)


def _final_of(checkout: Checkout, tags: Mapping[str, str]) -> str | None:
    last = last_final_tag(tags)
    return checkout.committed_at(tags[last]) if last else None


def read_tags(checkout: Checkout, *, fetch: bool = True) -> dict[str, str]:
    """Every `v*` tag of origin by the commit it names (peeled): fetched now, or with *fetch*
    false the ones the clone holds."""
    if fetch:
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


@dataclass(frozen=True)
class Landing:
    """One commit of the default branch's first-parent line: when it was committed, and the
    PR its subject names (None: it names none)."""

    sha: str
    date: str
    named: int | None


def landings(checkout: Checkout, since_sha: str | None, default: str) -> list[Landing]:
    """Every first-parent commit of `origin/<default>` after *since_sha* (all: None), newest
    first. None is dropped by its author or subject (security review p9)."""
    span = f"{since_sha}..origin/{default}" if since_sha else f"origin/{default}"
    out = git(["log", "--first-parent", span, "--format=%H%x00%cI%x00%s"], checkout.path)
    found: list[Landing] = []
    for line in out.splitlines():
        sha, date, subject = line.split("\x00", 2)
        m = _PR_SUBJECT.search(subject)
        found.append(Landing(sha, date, int(m.group(1) or m.group(2)) if m else None))
    return found


def _record(view: Mapping[str, Any], number: int, repo: str) -> dict[str, Any]:
    labels = view.get("labels")
    head_repo = str(view.get("head_repo") or "")
    return {
        "number": number,
        "labels": None if labels is None else [str(x) for x in labels],
        "headRefName": str(view.get("head_ref") or ""),
        "isCrossRepository": head_repo.lower() != repo.lower(),
    }


def _typed_waits(
    client: Any, repo: str, number: int, head: str, follows: Follows, record: dict[str, Any]
) -> str | None:
    """Put what PR *number*'s runs published and still owe at *head* on *record*
    (`lifecycleWaits`, as the check before the tag reads it); why it could not be read, or None."""
    try:
        record["lifecycleWaits"] = list(lifecycle_waits(client, repo, number, head,
                                                        follows=follows))  # fmt: skip
    except _ERRORS as exc:
        return f"PR #{number}'s typed obligations could not be read ({safe_reason(exc)})"
    return None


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
    the release cannot do without fails, under quiet also one of which PR a commit is or of a
    PR's head, whose change fragment would be left out; a label read that fails only makes the
    gate state unknown."""
    if placement not in ("quiet", "repo"):
        raise ReleaseProgramError(
            f"the train's release reads its change fragments under `repo` or quiet only; this "
            f"repo's placement reads {placement!r}"
        )
    tags = read_tags(checkout)
    last = last_final_tag(tags)
    since = checkout.committed_at(tags[last]) if last else None
    checkout.refresh_remote_branch(default)
    fr_sha = None
    if placement == "quiet":  # after the default branch: its tip holds every merge listed
        checkout.refresh_remote_branch("fr")
        fr_sha = checkout.rev_parse("refs/remotes/origin/fr")
    unknown: str | None = None
    merged: list[dict[str, Any]] = []
    dates: dict[int, tuple[str, str]] = {}  # newest first: a PR of several commits keeps its last
    for commit in landings(checkout, tags.get(last) if last else None, default):
        try:
            merges = [p for p in client.prs_for_commit(repo, commit.sha) if p.get("merged")]
            if any(not p.get("base") for p in merges):
                raise TriageError("the forge named no base branch for its PR")
            brought = [int(p["number"]) for p in merges if p["base"] == default]
        except _ERRORS as exc:
            why = f"the PR of commit {commit.sha[:12]} could not be read ({safe_reason(exc)})"
            if commit.named is None:
                _need_its_fragment(fr_sha, why, exc)
            unknown = unknown or why
            brought = []
        for number in brought or ([] if commit.named is None else [commit.named]):
            dates.setdefault(number, (commit.date, commit.sha))
    for number, (date, landing) in sorted(dates.items()):
        try:
            view = client.pr_view(repo, number)
        except FORGE_ERRORS as exc:
            _need_its_fragment(fr_sha, why := f"PR #{number} could not be read ({exc})", exc)
            unknown = unknown or why
            continue
        record = {**_record(view, number, repo), "mergedAt": date, "landing": landing}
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
            try:  # R7: a post-merge pass counts only with its adder and fr's comment
                record["passesVouched"] = list(vouched_passes(client, repo, number,
                                                              record["labels"]))  # fmt: skip
            except _ERRORS as exc:
                unknown = unknown or safe_reason(exc)
        unread = _typed_waits(client, repo, number, str(view.get("head_oid") or ""),
                              checkout.landed_succession, record)  # fmt: skip
        unknown = unknown or unread
        merged.append(record)
    slot: dict[int, dict[str, Any]] = {}
    for entry in entries:  # not landed yet, so a merge in it is judged against main as it is
        try:
            slot[entry.pr] = _record(client.pr_view(repo, entry.pr), entry.pr, repo)
        except FORGE_ERRORS as exc:
            _need_its_fragment(fr_sha, why := f"PR #{entry.pr} could not be read ({exc})", exc)
            unknown = unknown or why
            continue
        unread = _typed_waits(client, repo, entry.pr, entry.head,
                              lambda a, b: checkout.clean_succession(a, b,
                                                                     base=checkout.default_ref),
                              slot[entry.pr])  # fmt: skip
        unknown = unknown or unread
    if fr_sha is not None:
        merged, slot = _placed(checkout, client, repo, default, fr_sha, merged, slot)
        approved_fragments(fragment_reader(checkout), fr_sha, entries)
    return ReleaseInputs(
        tags=tags, last_final=last, since=since, merged=merged, fr_sha=fr_sha, envs=envs,
        envs_missing=envs_missing, unknown=unknown, slot_prs=slot,
    )  # fmt: skip


def _need_its_fragment(fr_sha: str | None, why: str, exc: BaseException) -> None:
    """Under quiet (*fr_sha*) a PR that was not read, because of *why*, has a change fragment no
    release can find: refuse. Under `repo` the fragment is in the tree."""
    if fr_sha is not None:
        raise ReleaseProgramError(
            f"{why}, so neither can its change fragment, and no slot is built"
        ) from exc


def fragment_reader(checkout: Checkout) -> FragmentReader:
    """The change-fragment reader of *checkout*'s placement, for a slot's PRs (R11)."""
    try:
        return FragmentReader(view_of(checkout))
    except TriageError as exc:
        return NoFragments(f"the placement cannot be read: {exc}")


def approved_fragments(reader: FragmentReader, fr_sha: str, entries: Sequence[EntryInput]) -> None:
    """Raise `ReleaseProgramError`, naming the PR, when a slot's PR has another change fragment
    at the release's `fr` commit than its approval recorded, one that cannot be read, or an
    approval that holds no digest yet (spec 2026-12-batch-release-fragment-pin R11;
    `ReleaseMovedError` for another fragment, which was read): the
    release reads it there, and only the approved one may be read."""
    for entry in entries:
        if entry.fragment is None:
            raise ReleaseProgramError(
                f"PR #{entry.pr}'s approval holds no digest of its change fragment yet, so no "
                "slot is built; the driver's next pass records it"
            )
        got = reader.at_commit((entry.head_ref, entry.fork), fr_sha)
        if isinstance(got, Unread):
            raise ReleaseProgramError(
                f"PR #{entry.pr}'s change fragment at fr {fr_sha[:12]} cannot be read, so no "
                f"slot is built: {got.why}"
            )
        if got != entry.fragment:
            raise ReleaseMovedError(
                f"PR #{entry.pr}'s change fragment at fr {fr_sha[:12]} is not the one approved, "
                "so no slot is built; the driver's next pass voids its approval"
            )


def _placed(
    checkout: Checkout,
    client: Any,
    repo: str,
    default: str,
    fr_sha: str,
    merged: list[dict[str, Any]],
    slot: dict[int, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """*merged* and *slot*'s records with where `fr` stood for each (`place`): the PRs merged
    from each head before, read once, and one push log of `fr` for the release. A slot's PRs
    are read at *fr_sha*. Raises `ReleaseProgramError` naming the PR that cannot be placed."""
    earlier: dict[str, list[dict[str, Any]]] = {}  # p5-r2: a reused head inherits nothing
    heads = {str(p["headRefName"]) for p in [*merged, *slot.values()] if p["headRefName"]}
    for head in sorted(heads):
        prs = client.list_prs_by_head(repo, head)
        if len(prs) >= HEAD_LIMIT:
            raise ReleaseProgramError(f"the PRs merged from {head!r} reached the read's limit")
        # as the check before the tag: a merge into another branch released nothing
        earlier[head] = [p for p in prs if p.get("mergedAt")
                         and p.get("baseRefName") in (None, default)]  # fmt: skip
    by_number = {int(p["number"]): p for prs in earlier.values() for p in prs}
    for record in merged:  # the forge's merge time, where it has one
        if (known := by_number.get(int(record["number"]))) is None:
            record["landingDated"] = True
        else:
            record["mergedAt"] = known["mergedAt"]
            # A fork's fragment is filed under its owner, named only when this read lists
            # the fork's PRs: a REST one does not, and an earlier PR's fragment would then
            # count as this one's.
            record["headRepositoryOwner"] = known.get("headRepositoryOwner")
    log = push_log(lambda: client.branch_moves(repo, "fr", RELEASE_PAGE_CAP))
    git_reads = RepoGit(checkout.path, f"refs/remotes/origin/{default}")
    try:
        # in one call, as the check places them: a merged PR the forge closed unmerged is in
        # no `earlier`, and may be the previous one of a slot's
        placed = place([*merged, *slot.values()], earlier, fr_sha, log, git_reads,
                       unlanded=set(slot))  # fmt: skip
    except (PlaceError, PlaceGitError) as exc:
        raise ReleaseProgramError(
            f"where fr stood for a merged PR cannot be told, so no slot is built: {exc}"
        ) from exc
    return placed[: len(merged)], {int(r["number"]): r for r in placed[len(merged) :]}


def release_run(
    config: QueueConfig,
    checkout: Checkout,
    client: Any,
    repo: str,
    default: str,
    *,
    placement: Callable[[], str],
    envs: Callable[[], tuple[FinalEnvs, str | None]],
    say: Callable[[str], None],
) -> ReleaseRun | None:
    """The queue's `ReleaseRun` for a repo under `queue.release: train` (None otherwise): its
    program, and its inputs read through *checkout* and *client* when a train is built. *say*
    is given the program's notes."""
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

    return ReleaseRun(program=config.release_program, inputs=inputs, say=say)
