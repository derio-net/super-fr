"""The queue's release writes beyond a slot's own (spec 2026-12-09-gates-and-queue R52, R53a).

`build_release_train` makes a release-only train: the release commit on `main` alone, pushed to
a slot and recorded (`release_train`) when the repo's release program says one is owed, or asked
for (`fr triage queue release --version`). `land_release` lands it: one atomic push of that one
commit onto the `main` it was made on. `release_changed` computes a landing slot's release again
just before its push, from the tags, labels and fragments as they then stand, and says how it
differs from the tested one (R53a).

Every program run goes through `fr.triage.queue_exec._release_commit`, so these share its
sandbox: the copy of the program at `main`'s tip, a throwaway repository, no credential.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Collection, Sequence
from datetime import datetime
from pathlib import Path

from fr.queue_slot import RELEASE_SUBJECT, TRAILER
from fr.release_status import FINAL_TAG_RE, last_final_tag
from fr.triage.batch_merge import MergeStopError
from fr.triage.gitseam import Checkout, GitError, LeaseLostError
from fr.triage.model import QueueLandEvent, QueueReleaseTrainEvent, QueueSlotRelease
from fr.triage.queue_exec import (
    _FACT_ERRORS,
    EntryInput,
    LandResult,
    LeaseCheck,
    ReleaseRun,
    ReleaseUnreadError,
    SlotLostError,
    _release_commit,
    export_program,
    push_landing,
    slot_ref,
)
from fr.triage.queue_release import ReleaseInputs, ReleaseMovedError

NOTES_TRAILERS = ("fr-commit:", TRAILER)
"""The release commit's lines that record where its inputs were read, not what it releases: a
move of the `fr` branch alone does not change a release (R53a compares kind, number, notes).
`landed:` is compared: the same slot says the same."""


class ReleaseTamperedError(MergeStopError):
    """The recorded release commit is not the one the program makes now from the same inputs
    (security review, phase 10): its tree differs, so the queue record that named it cannot
    be trusted. The queue halts and lands nothing."""


def notes_of(message: str) -> str:
    """A release commit message without the trailers that only say where it was read."""
    return "\n".join(
        line for line in message.splitlines() if not line.startswith(NOTES_TRAILERS)
    ).strip()


def _candidate_owed(inputs: ReleaseInputs) -> bool:
    """Whether a candidate newer than the last final exists, so its final may be owed."""
    bases = [name.partition("-rc.")[0] for name in inputs.tags if "-rc." in name]
    final = inputs.last_final
    return last_final_tag([*bases, *([final] if final else [])]) != final


def _inputs(run: ReleaseRun, upto: Sequence[EntryInput]) -> ReleaseInputs:
    """What the release of *upto* is made from, read now. Raises `MergeStopError` when a PR's
    fragment is not the one approved, its `ReleaseUnreadError` when a read failed."""
    try:
        return run.inputs(list(upto))
    except ReleaseMovedError as exc:
        raise MergeStopError(str(exc)) from None
    except _FACT_ERRORS as exc:
        raise ReleaseUnreadError(f"the release facts could not be read: {exc}") from None


def _program_release(
    checkout: Checkout,
    *,
    scratch: Path,
    scope: str,
    run: ReleaseRun,
    main: str,
    on: str,
    upto: Sequence[EntryInput],
    avoid: set[str],
    at: datetime,
    version: str | None,
) -> tuple[QueueSlotRelease | None, str]:
    """The release of the slot holding *upto* on *on*, made by the program at *main*, and its
    commit message ("" for none). Raises `MergeStopError` when it cannot be told, its
    `ReleaseUnreadError` when what it is made from could not be read."""
    inputs = _inputs(run, upto)
    program = export_program(checkout, scratch, scope, main)
    where = scratch / f"release-{scope}"
    wt = checkout.add_worktree(where, on)
    try:
        release = _release_commit(checkout, wt, program, run, inputs, upto, on, avoid, at,
                                  version=version)  # fmt: skip
    finally:
        checkout.remove_worktree(where)
        shutil.rmtree(program, ignore_errors=True)
    if release is None and inputs.unknown and not upto and _candidate_owed(inputs):
        # review d-r5: a candidate's final waits on the gates alone, so unknown is not "none"
        raise MergeStopError(f"whether a release is owed is unknown: {inputs.unknown}")
    return release, checkout.message(release.sha) if release is not None else ""


_WALK = 500  # first-parent commits looked at back to a tag; beyond it, owed is the program's


def waits_for_tag(checkout: Checkout, base: str) -> str:
    """Review p10-r7: why no release can be owed for *base* now, "" when one may be. A release
    commit on *base*'s first-parent line newer than every tag waits for the release workflow
    to tag it, so the program would only make it again; and *base* itself tagged as a final
    has nothing to release. Tagged as a candidate it may owe its final (#2175): the program
    says, from the gates that still wait. Read before the program runs, so an idle pass runs
    it only when a release may be owed."""
    from fr.triage.release_facts import read_tags

    tags = read_tags(checkout)
    if any(sha == base and FINAL_TAG_RE.match(name) for name, sha in tags.items()):
        return f"{base[:12]} is tagged: nothing to release"
    if found := untagged_release(checkout, base, tags.values()):
        return f"release {found[0]} at {found[1][:12]} waits for its tag"
    return ""


def untagged_release(
    checkout: Checkout, sha: str, tagged: Collection[str]
) -> tuple[str, str] | None:
    """The version and commit of the newest release on *sha*'s first-parent line that is newer
    than every commit of *tagged*: the release workflow tags it later, or refused it."""
    from fr.triage.gitseam import git

    line = git(["rev-list", "--first-parent", f"--max-count={_WALK}", sha], checkout.path)
    for one in line.split():
        if one in tagged:
            return None
        subject = checkout.message(one).split("\n", 1)[0].strip()
        if m := RELEASE_SUBJECT.fullmatch(subject):
            return m.group(1), one
    return None


def build_release_train(
    checkout: Checkout,
    base: str,
    *,
    scope: str,
    scratch: Path,
    run: ReleaseRun,
    slot: int,
    lease: str | None,
    now: Callable[[], datetime],
    record: Callable[[QueueReleaseTrainEvent], None],
    version: str | None = None,
) -> QueueSlotRelease | None:
    """R52: the release commit owed for *base* (`main` as it stands), recorded and pushed to
    *slot* (leased on *lease*), or None when the program says none is owed. Raises
    `MergeStopError` (nothing recorded) or `SlotLostError` (recorded, not pushed)."""
    ref = slot_ref(scope, slot)
    avoid = {s for s in (lease, checkout.remote_sha(ref)) if s}
    release, _ = _program_release(checkout, scratch=scratch, scope=scope, run=run, main=base,
                                  on=base, upto=(), avoid=avoid, at=now(),
                                  version=version)  # fmt: skip
    if release is None:
        return None
    record(QueueReleaseTrainEvent(kind="release_train", at=now(), base=base, slot=slot,
                                  release=release))  # fmt: skip
    try:
        checkout.push_leased([(release.sha, ref)], {ref: lease}, atomic=False)
    except LeaseLostError as exc:
        raise SlotLostError(str(exc), slot=slot, sha=release.sha, built=[]) from exc
    return release


def release_changed(
    checkout: Checkout,
    *,
    scratch: Path,
    scope: str,
    run: ReleaseRun,
    main: str,
    combo_sha: str,
    tested: QueueSlotRelease | None,
    upto: Sequence[EntryInput],
    at: datetime,
    version: str | None = None,
    left_out: bool = False,
) -> str:
    """R53a: how the release of the slot holding *upto* on *combo_sha* differs now from the
    *tested* one ("" when kind, number and notes are the same; None: the slot carries none, and
    one that is owed now is a difference). Making it reads `fr` again and holds each PR's change
    fragment to its approval, so a slot with no release is asked too: the fragment a writer
    pushed since the pass fetched `fr` would go into the next release. *left_out*: the train
    carries no release on purpose (R53), so only the fragments are asked. One the program does
    not make again from inputs that were read is a difference: the train is built again, never
    landed unchecked. Inputs or git that could not be read say nothing of it: `ReleaseUnreadError`.

    *tested* is read from the queue record, which whoever can push the state branch can write
    (security review, phase 10): the same kind, number and notes with another tree, or a
    recorded commit that is not one commit on *combo_sha*, raises `ReleaseTamperedError`, so
    only the tree main's program makes now is ever landed."""
    try:
        if left_out:
            _inputs(run, upto)
            return ""
        now, message = _program_release(
            checkout, scratch=scratch, scope=scope, run=run, main=main, on=combo_sha,
            upto=upto, avoid={tested.sha} if tested else set(), at=at, version=version,
        )  # fmt: skip
    except ReleaseUnreadError:
        raise
    except (GitError, OSError) as exc:
        raise ReleaseUnreadError(str(exc)) from exc
    except MergeStopError as exc:
        return f"it could not be computed again ({exc})"
    if tested is None:
        return "" if now is None else f"a release is owed now ({now.version}), and it tested none"
    if now is None:
        return f"no release is owed now (the train tested {tested.version})"
    if (now.kind, now.version) != (tested.kind, tested.version):
        return f"it is now {now.kind} {now.version}, not the tested {tested.kind} {tested.version}"
    if notes_of(message) != notes_of(checkout.message(tested.sha)):
        return f"the notes of {tested.version} changed since it was tested"
    if checkout.parents(tested.sha) != (combo_sha,):
        raise ReleaseTamperedError(
            f"the recorded release commit {tested.sha[:12]} of "
            f"{tested.version} is not one commit on {combo_sha[:12]}"
        )
    if checkout.tree_of(tested.sha) != checkout.tree_of(now.sha):
        raise ReleaseTamperedError(
            f"the recorded release commit {tested.sha[:12]} of {tested.version} has another "
            "tree than the one the release program makes from the same inputs; the queue "
            "record that names it is not trusted"
        )
    return ""


def land_release(
    checkout: Checkout,
    *,
    default: str,
    base: str,
    release: str,
    lease: LeaseCheck | None,
    record: Callable[[QueueLandEvent], None],
    now: Callable[[], datetime],
) -> LandResult:
    """R52: a release-only train lands its release commit alone, one commit on *base*, in one
    atomic push leased on *base*; any other shape is held with no push."""
    if checkout.parents(release) != (base,):
        return LandResult(
            "held",
            detail=f"the release commit {release[:12]} is not one commit "
            f"on {default}'s {base[:12]}; the queue never lands it by push",
        )
    main_ref = f"refs/heads/{default}"
    refused = push_landing(checkout, [(release, main_ref)], {main_ref: base}, tip=release,
                           default=default, lease=lease)  # fmt: skip
    if refused is not None:
        return refused
    record(QueueLandEvent(kind="queue_land", at=now(), main=release, entries=[]))
    return LandResult("landed", main=release)
