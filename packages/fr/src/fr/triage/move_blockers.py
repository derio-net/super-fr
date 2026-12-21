"""What a `fr placement move` waits for in the triage state (spec 2026-12-09-quiet-cutover
R44; plan 2026-12-07-cutover phase 4, task 3).

`busy(repo)` is the queue port `fr.placement.move.blockers` reads, filled by
`fr placement move` (`fr.commands.placement_cmd`): one line per queue entry of *repo* that is
building, testing or green (`wave_queue.queue_view`'s states) and per batch of *repo* whose
close-out is under way (`batch.closeout_state`), and per collected close-out whose start
marker has not ended (`batch_drive.collected_under_way`). It reads every scope's `judgements.yaml`
in this host's triage cache (`~/.cache/fr/triage/<scope>/`, spec 2026-11-19 R17) and every
durable state branch `fr-triage/<scope-id>` on the product's origin and on each state repo
a scope names (review p4-r3: another host's driver), with no sync and no write to the
cache: what cannot be read is a line of its own, since fr cannot tell that nothing of the
repo is in flight there.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path

import yaml

from fr.triage import gitseam
from fr.triage.batch import closeout_state
from fr.triage.batch_drive import collected_under_way
from fr.triage.errors import TriageError
from fr.triage.model import (
    Judgements,
    QueueBuiltEvent,
    QueueLandEvent,
    QueueReleaseTrainEvent,
    QueueSlotLostEvent,
    QueueTrainEndEvent,
    QueueTrainOpenEvent,
    Scope,
    legacy_state_dir,
    load_judgements,
    parse_judgements,
)
from fr.triage.reconcile_closeout import settled_starts
from fr.triage.scope_config import load_durable
from fr.triage.state_ref import REF_PREFIX
from fr.triage.wave_queue import QueuePlan, queue_view, replay, state_kind

IN_FLIGHT = frozenset({"ready", "in train"})
"""The entry states of R25 that mean the queue is building or landing (R44)."""


def cache_dirs(repo: str) -> list[Path]:
    """Every scope directory of this host's triage cache, sorted."""
    top = legacy_state_dir(Scope(kind="repo", target=repo)).parent
    return sorted(p for p in top.iterdir() if p.is_dir()) if top.is_dir() else []


def judged(judgements: Judgements, repo: str) -> list[str]:
    """*judgements*' lines for *repo* (`owner/repo`, case-insensitive). A batch is matched
    by its repo's name (`<repo-name>#<n>` keys, spec 2026-09-25 §3.D)."""
    want = repo.lower()
    name = want.rpartition("/")[2]  # a batch's keys name the repo, not its owner
    out: list[str] = []
    records = [r for r in judgements.queues if r.repo.lower() == want]
    if records:
        record = records[-1]
        rep = replay(record)
        entries = tuple(k for k in rep.order if k not in rep.landed and k not in rep.ejected)
        plan = QueuePlan(repo, (), entries=entries)
        for key, state in queue_view(plan, record).entries:
            if state_kind(state) in IN_FLIGHT:
                out.append(f"queue entry {key} of {repo} is {state}")
    settled = settled_starts(judgements, repo)
    for batch in judgements.batches:
        if (
            batch.repo_name == name
            and closeout_state(batch) == "started"
            and batch.id not in settled
        ):
            out.append(f"batch {batch.id}'s close-out is under way")
    for marker in judgements.closeouts:  # a collected close-out (review p4-r4)
        if marker.repo.lower() == want and collected_under_way(marker.repo, [marker]):
            out.append(
                f"collected close-out {marker.branch} of {repo} is under way; "
                f"in its scope preview fr triage reconcile-closeout --item {marker.item} "
                "with --repo or --org"
            )
    return out


SLOT_BRANCH = re.compile(r"fr-queue/(s-[0-9a-f]{8})/slot-([1-9][0-9]{0,3})")
"""A queue slot branch as `fr.triage.queue_exec.slot_ref` names it, without `refs/heads/`."""
_SHA = re.compile(r"[0-9a-f]{40}")


def superseded_slots(
    judgements: Judgements, repo: str, scope: str, slots: Mapping[str, str]
) -> dict[str, dict[str, str]]:
    """The queue's own claim (gh#2158) about each slot branch of *slots* (branch -> tip) that
    a completed train left behind: the slot's tip is the provisional release commit of a
    combination that landed, and the next slot was built on that combination, not on its
    release. Only a claim: whoever can push the state branch can write it, so the caller
    corroborates every field on the forge before it stops holding the slot.

    For each branch of *scope* (`fr-queue/<scope>/slot-<k>`) whose evidence holds in the
    latest queue record of *repo* in *scope*, the answer names `combo` (the combination the
    release sits on), `version` (the recorded release's), `landed` (the release commit the
    train landed) and `landed_combo` (the combination under it). The evidence: no train is
    open and nothing was built outside a train; the slot's last use is a `queue_built`
    whose release is the tip; nothing lost or reused the slot since; a `queue_land` before
    that train's `train_end` names the build's entry and lands the release of a build of the
    same train. Any other shape, and any later use of the same slot, is no claim."""
    want = repo.lower()
    mine = [r for r in judgements.queues if r.repo.lower() == want and r.scope == scope]
    if not mine:
        return {}
    events = mine[-1].events
    trains = [
        i
        for i, e in enumerate(events)
        if isinstance(e, QueueTrainOpenEvent | QueueReleaseTrainEvent | QueueTrainEndEvent)
    ]
    if not trains or not isinstance(events[trains[-1]], QueueTrainEndEvent):
        return {}  # a train is open, or none ever closed: the queue is active or unknown
    if any(isinstance(e, QueueBuiltEvent) for e in events[trains[-1] + 1 :]):
        return {}  # a build outside any train: uncertain queue work
    out: dict[str, dict[str, str]] = {}
    for branch, tip in slots.items():
        m = SLOT_BRANCH.fullmatch(branch)
        if m is None or m[1] != scope or not _SHA.fullmatch(tip):
            continue
        slot = int(m[2])
        uses = [
            i
            for i, e in enumerate(events)
            if isinstance(e, QueueBuiltEvent | QueueReleaseTrainEvent | QueueSlotLostEvent)
            and e.slot == slot
        ]
        if not uses:
            continue
        at = uses[-1]
        built = events[at]
        if (
            not isinstance(built, QueueBuiltEvent)
            or built.release is None
            or built.release.sha != tip
            or built.sha == tip
        ):
            continue
        end = next(j for j in trains if j > at)  # the last train event is an end
        if not isinstance(events[end], QueueTrainEndEvent):
            continue  # its train was closed again before it ended
        start = max((j for j in trains if j < at), default=-1)
        if start < 0 or not isinstance(events[start], QueueTrainOpenEvent):
            continue  # built outside a train
        lands = [
            e
            for e in events[at + 1 : end]
            if isinstance(e, QueueLandEvent) and built.entry in e.entries
        ]
        if len(lands) != 1:
            continue
        under = [
            e.sha
            for e in events[start + 1 : end]
            if isinstance(e, QueueBuiltEvent)
            and e.release is not None
            and e.release.sha == lands[0].main
        ]
        if len(under) != 1 or not all(_SHA.fullmatch(s) for s in (built.sha, lands[0].main)):
            continue
        out[branch] = {
            "combo": built.sha,
            "version": built.release.version,
            "landed": lands[0].main,
            "landed_combo": under[0],
        }
    return out


FETCHED: str = "refs/fr/move-blockers/"
"""Where the state branches are fetched for one read, in the product clone; deleted after."""


def cached_state_repos(dirs: list[Path]) -> tuple[list[str], list[str]]:
    """Each cached scope's recorded state repo, and what could not be read."""
    found: list[str] = []
    unread: list[str] = []
    for scope_dir in dirs:
        try:
            recorded = load_durable(scope_dir).state_repo
        except TriageError as e:
            unread.append(f"the triage scope {scope_dir} could not be read ({e})")
        else:
            found += [recorded] if recorded else []
    return found, unread


def _state_repos(product: Path, dirs: list[Path]) -> tuple[list[str], list[str]]:
    """The state repos (`owner/repo`) a scope covering the product may keep its state in:
    the product's declared `triage.state_repo` and each cached scope's recorded one. Its
    second item names what could not be read."""
    from fr.settings import SettingsError
    from fr.settings.load import load_settings

    found: list[str] = []
    unread: list[str] = []
    try:
        declared = load_settings(product).settings.triage.state_repo
    except SettingsError as e:
        unread.append(f"the product's settings could not be read ({e})")
    else:
        found += [declared] if declared else []
    cached, unreadable = cached_state_repos(dirs)
    return sorted({*found, *cached}), [*unread, *unreadable]


def _branch_lines(product: Path, remote: str, label: str, repo: str) -> list[str]:
    """*repo*'s lines in every state branch (`fr-triage/<scope-id>`, any host's) on
    *remote*, fetched into the product clone and read there; a remote that cannot be read
    is a line of its own (review p4-r3: fr cannot tell then that nothing is in flight)."""
    cannot = (
        "fr will not move while it cannot tell whether a queue entry or close-out of "
        f"{repo} is in flight there"
    )
    try:
        listed = gitseam.git(["ls-remote", remote, f"{REF_PREFIX}*"], product)
        refs = [line.split("\t", 1)[1] for line in listed.splitlines() if "\t" in line]
        if refs:
            gitseam.git(
                ["fetch", "--quiet", "--no-tags", remote,
                 *(f"+{r}:{FETCHED}{r.removeprefix(REF_PREFIX)}" for r in refs)],
                product,
            )  # fmt: skip
    except gitseam.GitError as e:
        return [f"the triage state branches on {label} could not be read ({e}); {cannot}"]
    out: list[str] = []
    try:
        for ref in refs:
            local = f"{FETCHED}{ref.removeprefix(REF_PREFIX)}"
            data = gitseam.show_bytes(product, local, "judgements.yaml")
            if data is None:
                continue
            where = Path(f"{label}:{ref}:judgements.yaml")
            try:
                out += judged(parse_judgements(yaml.safe_load(data), where), repo)
            except (TriageError, yaml.YAMLError, ValueError) as e:
                out.append(f"the triage state {where} could not be read ({e}); {cannot}")
    finally:
        for ref in refs:
            gitseam.git_ok(
                ["update-ref", "-d", f"{FETCHED}{ref.removeprefix(REF_PREFIX)}"], product
            )
    return out


def busy(
    repo: str,
    *,
    product: Path | None = None,
    state_remote: Callable[[str], str] | None = None,
) -> list[str]:
    """Every line for *repo*: each cached scope's, and, given the *product* clone and the
    *state_remote* factory (`owner/repo` -> git remote), every scope's durable state branch
    on the product's origin and on each state repo a scope may name (review p4-r3), so a
    driver on another host is seen too. Fails closed: whatever cannot be read is a line."""
    out: list[str] = []
    dirs = cache_dirs(repo)
    for scope_dir in dirs:
        path = scope_dir / "judgements.yaml"
        if not path.is_file():
            continue
        try:
            out += judged(load_judgements(path), repo)
        except TriageError as e:
            out.append(f"the triage state {path} could not be read ({e})")
    if product is not None and state_remote is not None:
        repos, unread = _state_repos(product, dirs)
        out += unread
        out += _branch_lines(product, "origin", f"origin ({repo})", repo)
        for state_repo in repos:
            if state_repo.lower() != repo.lower():  # the product's own is origin, read above
                out += _branch_lines(product, state_remote(state_repo), state_repo, repo)
    return list(dict.fromkeys(out))
