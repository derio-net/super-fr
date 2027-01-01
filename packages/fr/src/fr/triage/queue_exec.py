"""The wave merge queue's executor (spec 2026-11-19-wave-merge-queue §C, §D).

`fr.triage.wave_queue` decides; this module does. It builds each combination in a
scratch worktree and pushes it to an fr-owned slot branch (R4–R6), lands the longest
green prefix by ONE atomic leased push (R10) or through the forge's merge API (R11),
reads every landed PR back (R35), tells a repo it cannot drive apart from one it can
(R7, R22, R34, R35), reads each combination's checks (R7, R20) and decides when the
repo's `post_merge` runs and when it pauses landings (R33). A landing that is held or
stopped is recorded (`queue_halt`), so the planner lands nothing more until the operator
acts; a slot push whose lease another writer's push failed is recorded too
(`queue_slot_lost`), never overwritten by a re-push. A restarted driver resumes from the
queue's events, the remote and the forge (`resume`, R24).

Every git operation goes through the `fr.triage.gitseam` classes and every forge one
through the `GhClient` adapter, both passed in, so this module starts no process itself
(`tests/unit/test_forge_adapter_batch_ops.py` pins that).
"""

from __future__ import annotations

import fnmatch
import json
import shutil
import tempfile
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

import yaml

from fr.checkstate import Verdict, is_superseded, verdict_of
from fr.ghclient import UnsupportedBatchOps, UnsupportedForgeOperation, no_such_commit
from fr.hostclient import FORGE_ERRORS
from fr.queue_enforcement import Enforcement
from fr.queue_slot import PREFIX, Candidate, Release, marked, merge_subject
from fr.reason_text import safe_reason
from fr.triage.batch_merge import MergeConflictError, MergeStopError, unresolvable
from fr.triage.batch_version import bump_version, is_lockfile, read_source
from fr.triage.errors import TriageError
from fr.triage.gitseam import (
    AtomicUnsupportedError,
    Checkout,
    GitError,
    LeaseLostError,
    PushRefusedError,
    TransientPushError,
    Worktree,
)
from fr.triage.model import (
    Batch,
    Bump,
    PostMergeEvent,
    QueueBlock,
    QueueBuiltEvent,
    QueueConflictEvent,
    QueueEjectEvent,
    QueueEntryRef,
    QueueEvent,
    QueueHaltEvent,
    QueueLandEvent,
    QueueMergedEvent,
    QueueRecord,
    QueueReleaseBlockedEvent,
    QueueReleaseTrainEvent,
    QueueSlotLostEvent,
    QueueSlotRelease,
    QueueTimeoutEvent,
    QueueTrainEndEvent,
    QueueTrainOpenEvent,
    QueueTrialEvent,
    QueueTrustedEvent,
    QueueWaitEvent,
    TriageConfig,
    VersionBlock,
)
from fr.triage.queue_facts import (
    PROOF,
    PROVEN,
    PUSHED,
    READ,
    RERUN,
    UNREAD,
    check_waits,
    late_pushes,
    read_back_done,
    tried,
)
from fr.triage.queue_release import (
    ReleaseInputs,
    ReleaseProgramError,
    ReleaseRefusedError,
    parse_answer,
    slot_facts,
)
from fr.triage.queue_timeout import act as timeout_act
from fr.triage.queue_trial import TrialFailed
from fr.triage.recovery_tests import PolicyUnreadError, held_handback
from fr.triage.regen import IRREGULAR, classify_conflicts, outside_generated
from fr.triage.timestamps import parse_aware
from fr.triage.wave_queue import (
    Combo,
    QueueAction,
    QueueConfig,
    QueuePlan,
    RefusedBuild,
    SlotCheck,
    entry_key,
    is_check_pending,
    replay,
    slot_leases,
)

if TYPE_CHECKING:  # queue_trust reads `slot_check` from this module
    from fr.triage.batch_drive_types import RerunVerdict
    from fr.triage.ci_timeout import Timeout
    from fr.triage.queue_trust import Proof

Method = Literal["merge", "squash", "rebase"]

SLOT_PREFIX = PREFIX.rstrip("/")
FORGE_PARITY = "gh#611"
PROTECTION_CODES = ("GH006:", "GH013:")
"""GitHub's words for a push its protection refused: classic protection (`GH006`) and a
ruleset (`GH013`), with the colon it prints, which no ref's name can hold. R34's held reason
names its two remedies for either."""


def slot_ref(scope: str, slot: int) -> str:
    """Slot *slot*'s branch, `refs/heads/fr-queue/<scope-id>/slot-<k>` (R4)."""
    return f"{SLOT_PREFIX}/{scope}/slot-{slot}"


@dataclass(frozen=True)
class EntryInput:
    """One entry as the executor builds it: its key and ref, its PR, the head the
    combination is built from, and the batch's bump (None: no version slot, R6)."""

    key: str
    ref: QueueEntryRef
    pr: int
    title: str
    head: str
    head_ref: str
    bump: Bump | None = None
    # Admission requires a known same-repository head (batch.distrust).
    fork: str | None = None
    # The change fragment digest its live approval holds (spec 2026-12-batch-release-fragment-pin
    # R11): the release's slot is built only while the fragment at its `fr` commit is this one.
    fragment: str | None = None


@dataclass(frozen=True)
class Built:
    """Slot *slot* now holds combination *sha* (tree *tree*): *entry* on *parent*, the
    queue started from *base*."""

    slot: int
    sha: str
    tree: str
    entry: EntryInput
    parent: str
    base: str
    patch_id: str
    # gates-and-queue R35a: the release commit on *sha* the slot holds (None: none)
    release: QueueSlotRelease | None = None

    @property
    def tip(self) -> str:
        """What was pushed to the slot: the release commit, else the combination."""
        return self.release.sha if self.release is not None else self.sha


# ------------------------------------------------------------------ building (§C)


def _subject(entry: EntryInput, method: Method) -> str:
    """R5: the subject the forge itself would write."""
    if method == "merge":
        return merge_subject(entry.pr, entry.head_ref)
    return f"{entry.title} (#{entry.pr})"


def _slot_version(wt: Worktree, version: VersionBlock | None, entry: EntryInput) -> str | None:
    """The version the entry's commit carries: the commit it is built on, bumped by the
    batch's level (R6, `fr.triage.batch_version.slot_versions` one step at a time)."""
    if version is None or entry.bump is None:
        return None
    text = wt.show("HEAD", version.source.file)
    if text is None:
        raise MergeStopError(f"{version.source.file} does not exist at the combination")
    return bump_version(read_source(text, version.source), entry.bump)


MIRROR_TIMEOUT_SECONDS = 600.0
"""How long one `mirrors:` command may run while a combination is built (2026-11-24-ci-economy
R11): one that runs longer hands the entry back, as a failed one does."""


@dataclass(frozen=True)
class Regen:
    """What a repo declares for its generated files (spec 2026-11-24-ci-economy R8, R11): the
    `mirrors:` argument lists that regenerate them, the `generated:` globs of the files they
    write in whole, and the per-command *timeout*. The default declares neither."""

    mirrors: tuple[tuple[str, ...], ...] = ()
    generated: tuple[str, ...] = ()
    timeout: float = MIRROR_TIMEOUT_SECONDS


class MirrorFailedError(MergeConflictError):
    """A conflict the mirrors could not settle (R11): a command failed or ran out of time,
    a file kept conflict markers, or the commands changed a path they may not. Its words are
    the hand-back's reason, since they name the command."""


def _conflict(entry: EntryInput, paths: Sequence[str], where: Path) -> MergeConflictError:
    return MergeConflictError(
        f"PR #{entry.pr} ({entry.key}) conflicts with the combination ahead of it in a "
        f"change the queue will not resolve: {', '.join(paths)} (only a version file whose "
        "PR change is the version alone, a generated file and a `reviewed:` stamp are "
        "resolved)",
        batch=entry.key, head=entry.head, paths=paths,
    )  # fmt: skip


def _conflicted_text(wt: Worktree, path: str) -> str | None:
    try:
        return wt.read(path)
    except OSError, UnicodeDecodeError:
        return None  # no text there: a real conflict


def _mirror_failed(entry: EntryInput, paths: Sequence[str], words: str) -> MirrorFailedError:
    return MirrorFailedError(
        f"PR #{entry.pr} ({entry.key}): the queue could not regenerate "
        f"{', '.join(paths)}: {words}",
        batch=entry.key, head=entry.head, paths=paths,
    )  # fmt: skip


def _unsafe_path(rel: str) -> bool:
    """A path no mirror may hand back: absolute, or with a `.git` or `..` component."""
    parts = rel.replace("\\", "/").split("/")
    return rel.startswith(("/", "\\")) or any(p in (".git", "..") for p in parts)


def _contained(
    wt: Worktree,
    entry: EntryInput,
    paths: Sequence[str],
    abort: Callable[[], None],
    *,
    run: Callable[[Path], None],
    stray_of: Callable[[dict[str, str], dict[str, str]], list[str]],
    fail: Callable[[EntryInput, Sequence[str], str], MirrorFailedError],
    who: str,
    marked_in: Sequence[str] = (),
) -> list[str]:
    """The one body of `_regenerate` and `_run_version`, by a structural rule: a declared
    command never sees a git directory. The worktree's tracked files are exported to a fresh
    directory with no `.git`; *run* runs the commands there (`gitseam.run_mirror` and
    `run_contained`: a named environment, an empty HOME, the process group killed when it
    ends). The entry is handed back (*abort*, then *fail*) when a command failed, a file of
    *marked_in* keeps conflict markers, a changed path is git metadata, *stray_of* names a
    change outside the bounds, or a changed path is not a regular file; otherwise only the
    changed paths are copied back, and returned."""
    with tempfile.TemporaryDirectory(prefix="fr-mirror-") as where:
        export = Path(where)
        try:
            tracked = wt.export_tracked(export)
            before = wt.snapshot_export(export, tracked)
            run(export)
            after = wt.snapshot_export(export, tracked)
        except (GitError, OSError) as exc:  # an unreadable or vanished file hands back too
            abort()
            raise fail(entry, paths, str(exc)) from exc
        marked = [p for p in marked_in if "\n<<<<<<< " in "\n" + (after.get(p) or "")]
        if marked:
            abort()
            raise fail(entry, marked, f"conflict markers are left after {who} ran")
        changed = sorted(p for p in {*before, *after} if before.get(p) != after.get(p))
        unsafe = [p for p in changed if _unsafe_path(p)]
        if unsafe:  # whatever the globs say: fnmatch's `*` spans `/` (review #1647)
            abort()
            raise fail(entry, unsafe, f"{who} wrote a git metadata path")
        stray = stray_of(dict(before), dict(after))
        if stray:
            abort()
            raise fail(entry, stray, f"{who} changed it outside the files it may change")
        odd = [p for p in changed if (after.get(p) or "").startswith(IRREGULAR)]
        if odd:
            abort()
            raise fail(entry, odd, f"{who} left it as something other than a file")
        try:
            wt.take_generated(export, changed)
        except (GitError, OSError) as exc:
            abort()
            raise fail(entry, changed, str(exc)) from exc
    return changed


def _regenerate(
    wt: Worktree, regen: Regen, entry: EntryInput, paths: Sequence[str], abort: Callable[[], None]
) -> None:
    """R11: the mirrors run in the git-less export (`_contained`); a change outside the
    `generated:` files and blocks hands the entry back; the changed paths are staged."""

    def run(export: Path) -> None:
        for argv in regen.mirrors:
            wt.run_mirror(argv, export, regen.timeout)

    _contained(
        wt, entry, paths, abort, run=run, fail=_mirror_failed, who="the mirrors",
        stray_of=lambda before, after: outside_generated(before, after, regen.generated),
        marked_in=paths,
    )  # fmt: skip
    wt.stage_all()


VERSION_TIMEOUT_SECONDS = 600.0
"""How long one `version.set` or `version.relock` command may run while a combination is
built (spec 2026-11-29-release-app-hardening-2 R4): one that runs longer hands the entry
back, as a failed one does."""


class VersionFailedError(MirrorFailedError):
    """A version command the queue could not run to a safe result (R4, R5): it failed, ran out
    of time, or changed a path that is neither a declared version file nor a lockfile. Its
    words are the hand-back's reason."""


def _version_failed(entry: EntryInput, paths: Sequence[str], words: str) -> VersionFailedError:
    return VersionFailedError(
        f"PR #{entry.pr} ({entry.key}): the queue could not run the version commands "
        f"({', '.join(paths)}): {words}",
        batch=entry.key, head=entry.head, paths=paths,
    )  # fmt: skip


def _run_version(
    wt: Worktree,
    block: VersionBlock,
    entry: EntryInput,
    command: str,
    abort: Callable[[], None],
    **fields: str,
) -> None:
    """R4, R5: one declared version command, contained as a mirror is (`_contained`). Only
    the declared version files (`block.files`) and lockfiles may change; they are copied
    back and staged, exactly."""

    def inside(path: str) -> bool:
        return is_lockfile(path) or any(fnmatch.fnmatch(path, g) for g in block.files)

    changed = _contained(
        wt, entry, [block.source.file], abort,
        run=lambda export: wt.run_contained(command, export, VERSION_TIMEOUT_SECONDS, **fields),
        stray_of=lambda before, after: sorted(
            p for p in {*before, *after} if before.get(p) != after.get(p) and not inside(p)
        ),
        fail=_version_failed, who="the version command",
    )  # fmt: skip
    wt.stage_paths(changed)


def _apply_slot(
    wt: Worktree,
    version: VersionBlock | None,
    slot: str | None,
    relock: bool,
    entry: EntryInput,
    abort: Callable[[], None],
) -> None:
    if version is None:
        return
    if slot is not None:
        text = wt.read(version.source.file)
        if text is None or read_source(text, version.source) != slot:
            _run_version(wt, version, entry, version.set_, abort, version=slot)
            relock = True
    if relock and version.relock:
        _run_version(wt, version, entry, version.relock, abort)


def _resolve(
    wt: Worktree,
    version: VersionBlock | None,
    entry: EntryInput,
    conflicted: list[str],
    base: str,
    abort: Callable[[], None],
    regen: Regen,
) -> bool:
    """R6: take the combination's side of the version files the PR changed the version
    alone in (and of a lockfile with a relock). 2026-11-24-ci-economy R9-R11: resolve each
    `reviewed:` stamp and generated-block hunk, take the combination's side of each whole
    generated path, and regenerate with the mirrors. Anything else is a
    `MergeConflictError` naming only the real paths. Whether a lockfile was taken (so a
    relock is owed)."""
    refused = unresolvable(version, wt.show, base, entry.head, conflicted)
    held = wt.unmerged_stages()
    kinds = classify_conflicts(
        refused, regen.generated, lambda p: _conflicted_text(wt, p), lambda p: held.get(p, {})
    )
    owed = [*kinds.whole, *kinds.regenerate]
    real = [*kinds.real, *([] if regen.mirrors else owed)]
    if real:
        abort()
        raise _conflict(entry, real, wt.path)
    versioned = [p for p in conflicted if p not in refused]
    if versioned or kinds.whole:
        wt.take_ours([*versioned, *kinds.whole])
    for path, text in kinds.hunks.items():
        wt.write_resolved(path, text)
    if owed:
        _regenerate(wt, regen, entry, owed, abort)
    return any(is_lockfile(p) for p in versioned)


def _combine(
    checkout: Checkout,
    wt: Worktree,
    prev: str,
    entry: EntryInput,
    method: Method,
    version: VersionBlock | None,
    regen: Regen,
) -> tuple[str, str]:
    """The tree of *entry* on *prev*, staged in *wt*, and the parents its commit takes;
    for `rebase` the replayed tip itself is returned as the only "parent" (its tree and
    commit are made already)."""
    files = version.files if version else []
    base = checkout.merge_base(prev, entry.head)
    slot = _slot_version(wt, version, entry)
    if method == "rebase":
        for sha in checkout.replayed(base, entry.head):
            conflicted = wt.cherry_pick(sha)
            if conflicted:
                relock = _resolve(wt, version, entry, conflicted, base, wt.abort_pick, regen)
                if relock and version and version.relock:
                    _run_version(wt, version, entry, version.relock, wt.abort_pick)
                wt.continue_pick()
        _apply_slot(wt, version, slot, False, entry, lambda: wt.reset_hard(prev))
        tip = wt.amend(files) if version and slot else wt.head()
        if checkout.has_merges(base, entry.head):
            _keeps_merge_content(checkout, wt, prev, entry, version, slot, base, tip, regen)
        return "", tip
    return _merged_tree(wt, entry, version, slot, base, regen), ""


def _merged_tree(
    wt: Worktree,
    entry: EntryInput,
    version: VersionBlock | None,
    slot: str | None,
    base: str,
    regen: Regen,
) -> str:
    """The tree of a plain merge of *entry* on the worktree's HEAD, R6's conflicts resolved
    and the slot version applied: what `merge` and `squash` build."""
    conflicted = wt.merge(entry.head)
    relock = (
        _resolve(wt, version, entry, conflicted, base, wt.abort_merge, regen)
        if conflicted
        else False
    )
    _apply_slot(wt, version, slot, relock, entry, wt.abort_merge)
    wt.stage(version.files if version else [])
    return wt.write_tree()


def _keeps_merge_content(
    checkout: Checkout,
    wt: Worktree,
    prev: str,
    entry: EntryInput,
    version: VersionBlock | None,
    slot: str | None,
    base: str,
    tip: str,
    regen: Regen,
) -> None:
    """p3-r9: `rebase` replays the branch's non-merge commits only, so what a merge commit
    of the branch adds (an evil merge, a conflict resolution) would be dropped without a
    word. The replayed tip's tree must equal a plain merge's of the PR head on *prev*;
    when it does not, the entry leaves the queue, naming the paths."""
    wt.reset_hard(prev)
    merged = _merged_tree(wt, entry, version, slot, base, regen)
    dropped = checkout.diff_paths(checkout.tree_of(tip), merged)
    wt.reset_hard(tip)
    if dropped:
        raise MergeConflictError(
            f"PR #{entry.pr} ({entry.key}): rebase would drop content from its merge commits "
            f"({', '.join(dropped)}); land by squash or merge, or rebase the branch",
            batch=entry.key, head=entry.head, paths=dropped,
        )  # fmt: skip


class SlotLostError(LeaseLostError):  # noqa: N818 - a LeaseLostError, named for its slot
    """The push of combination *sha* to slot *slot* lost its lease: another writer moved
    the slot (R4). The combinations ahead of it were built and pushed (*built*)."""

    def __init__(self, words: str, *, slot: int, sha: str, built: Sequence[Built]) -> None:
        super().__init__(words)
        self.slot, self.sha, self.built = slot, sha, tuple(built)


def _fresh_commit(
    wt: Worktree,
    tree: str,
    parents: Sequence[str],
    message: str,
    avoid: set[str],
    *,
    github_actions_bot: bool = False,
) -> str:
    """A commit of *tree* on *parents* whose sha is none of *avoid* (R13: a rebuild of the
    same tree is a new commit, so CI runs on it again), by a later committer time."""
    date = None
    while True:
        sha = wt.commit_tree(
            tree, parents, message, date=date, github_actions_bot=github_actions_bot
        )
        if sha not in avoid:
            return sha
        date = f"@{wt.commit_date(sha) + 1} +0000"


class ReleaseUnreadError(MergeStopError):
    """What a slot's release is made from could not be read, so nothing is known of it: a build
    makes no slot, and a landing waits with its train kept."""


class ReleaseAnswerError(MergeStopError):
    """The release program's own answer: it does not make the release. It ends an ask for a
    number (R52); any other failure says nothing of that number, so the ask stands. So does a
    refusal while a gate could not be read (`ReleaseInputs.unknown`)."""


_FACT_ERRORS: tuple[type[BaseException], ...] = (TriageError, *FORGE_ERRORS)

RELEASE_TIMEOUT_SECONDS = 600.0
"""How long the release program may run for one slot (R56): past it the slot is not built."""


@dataclass(frozen=True)
class ReleaseRun:
    """Under `queue.release: train` (spec 2026-12-09-gates-and-queue R35a, R56): the repo's
    release *program* (an argument list) and *inputs*, what the driver reads once per train
    for the entries about to be built (tags, merged PRs, labels, the `fr` commit). *say* is
    given each of the program's notes, every time it runs."""

    program: tuple[str, ...]
    inputs: Callable[[Sequence[EntryInput]], ReleaseInputs]
    timeout: float = RELEASE_TIMEOUT_SECONDS
    say: Callable[[str], None] = lambda note: None


def _release_commit(
    checkout: Checkout,
    wt: Worktree,
    program: Path,
    run: ReleaseRun,
    inputs: ReleaseInputs,
    upto: Sequence[EntryInput],
    sha: str,
    avoid: set[str],
    at: datetime,
    version: str | None = None,
) -> QueueSlotRelease | None:
    """R35a, R56: the release commit of the slot holding *upto* on combination *sha* (checked
    out in *wt*), or None when the program says no release is due. Anything else stops the
    build: no slot is tested without the release it should carry.

    The program never touches the driver's clone (security review p9). It runs from
    *program*, a git-less copy of the tip of `main`, against a throwaway repository of its own
    (`gitseam.seed_sandbox`: *sha* checked out, the tags and the `fr` commit as refs), with
    `mirror_env` as its whole environment. fr then reads only the files it left there, never
    running git in it again, copies the changed ones into *wt* (`take_generated`, no symlink
    followed) and makes the release commit itself, on *sha*, with the program's message."""
    with tempfile.TemporaryDirectory(prefix="fr-release-") as where:
        tree, facts_file = Path(where) / "tree", Path(where) / "facts.json"
        refs = {f"refs/tags/{name}": commit for name, commit in inputs.tags.items()}
        if inputs.fr_sha:
            refs["refs/fr-release/fr"] = inputs.fr_sha
        argv = [*run.program, "--tree", str(tree), "--facts", str(facts_file)]
        try:
            tracked, links = checkout.seed_sandbox(tree, sha, refs)
            before = wt.snapshot_export(tree, tracked, own_git=True)
            facts_file.write_text(json.dumps(slot_facts(inputs, [e.pr for e in upto], at,
                                                        version=version)))  # fmt: skip
            code, out, tail = checkout.run_release_program(argv, program, run.timeout)
            tail = safe_reason(tail, 300)  # it reaches a queue halt on the board (security scan)
            after = wt.snapshot_export(tree, tracked, own_git=True)
            if code not in (0, 1):
                raise ReleaseProgramError(f"the release program failed (exit {code}): {tail}")
            try:
                answer = parse_answer(out)
            except ReleaseRefusedError:
                raise
            except ReleaseProgramError as exc:  # l-errors-r3: no answer of its own: say stderr
                if code == 0:
                    raise
                raise ReleaseProgramError(f"{exc} (exit {code}): {tail}") from None
        except ReleaseRefusedError as exc:
            if inputs.unknown:  # a gate that was not read: the next pass may read it
                raise MergeStopError(f"not built: {exc}; {inputs.unknown}") from None
            raise ReleaseAnswerError(f"not built: {exc}") from None
        except (GitError, OSError, ReleaseProgramError) as exc:
            raise MergeStopError(f"not built: {exc}") from None
        for note in answer.notes:
            run.say(safe_reason(note, 300))
        changed = sorted(p for p in {*before, *after} if before.get(p) != after.get(p))
        if answer.kind == "none" or answer.version is None or answer.message is None:
            if changed:
                raise MergeStopError("not built: the release program moved the tree for no release")
            if version:  # R52: an asked number is made, or nothing is built
                raise ReleaseAnswerError(
                    f"not built: the release program made no release {version} "
                    f"({answer.why or 'none is due'})"
                )
            return None
        if version and answer.version != version:
            raise ReleaseAnswerError(f"not built: the release program answered {answer.version}, "
                                     f"not the asked {version}")  # fmt: skip
        linked = [p for p in changed if p in links]
        if linked:  # review p9-r2: never written through, in the sandbox or here
            raise MergeStopError(
                f"not built: the release program changed {', '.join(linked)}, a symlink in the "
                "slot's tree"
            )
        bad = [p for p in changed
               if _unsafe_path(p) or (after.get(p) or "").startswith(IRREGULAR)]  # fmt: skip
        if bad:
            raise MergeStopError(
                f"not built: the release program left {', '.join(bad)} as no regular file"
            )
        try:
            if not changed:  # only a landed, untagged release of this number left none to change
                from fr.triage.queue_release_exec import untagged_release

                left = untagged_release(checkout, sha, inputs.tags.values())
                if left is None or left[0] != answer.version:
                    raise MergeStopError("not built: the release program changed no file")
            else:
                wt.take_generated(tree, changed)
                wt.stage_paths(changed)
            released = wt.write_tree()
        except (GitError, OSError) as exc:
            wt.reset_hard(sha)
            raise MergeStopError(f"not built: the release could not be taken: {exc}") from None
    try:
        message = marked(answer.message, Release(previous=sha, only=not upto), root=wt.path)
    except ValueError as exc:
        raise MergeStopError(f"not built: invalid release identity: {exc}") from None
    head = _fresh_commit(
        wt, released, (sha,), message, avoid, github_actions_bot=answer.github_actions_bot
    )
    wt.reset_hard(head)
    kind: Literal["final", "rc"] = "rc" if answer.kind == "rc" else "final"
    return QueueSlotRelease(sha=head, kind=kind, version=answer.version)


def export_program(checkout: Checkout, scratch: Path, scope: str, main: str) -> Path:
    """A git-less copy of *main*'s tracked files in a new temporary directory, the release
    program's only source (R56): the caller removes it."""
    program = Path(tempfile.mkdtemp(prefix="fr-release-program-"))
    source = checkout.add_worktree(scratch / f"program-{scope}", main)
    try:
        source.export_tracked(program)
    finally:
        checkout.remove_worktree(scratch / f"program-{scope}")
    return program


def build(
    checkout: Checkout,
    base: str,
    entries: Sequence[EntryInput],
    method: Method,
    version: VersionBlock | None,
    *,
    scope: str,
    slots: Sequence[int],
    scratch: Path,
    queue_base: str | None = None,
    record: Callable[[QueueBuiltEvent], None] | None = None,
    leases: Mapping[int, str | None] | None = None,
    now: Callable[[], datetime] | None = None,
    regen: Regen | None = None,
    release: ReleaseRun | None = None,
    ahead: Sequence[EntryInput] = (),
) -> list[Built]:
    """Build *entries* in order on *base* (the queue's base, or the combination ahead),
    entry i into slot *slots*[i], in *method* (R4, R5, R6): each commit on the one before
    it, so slot k holds base + 1..k. Each is recorded (*record*, a `queue_built`) and
    then pushed to its slot, leased on the sha the queue last recorded for it (*leases*:
    `fr.triage.wave_queue.slot_leases`; without them, what origin reads now, for a caller
    with no record). A slot lease that fails raises `SlotLostError`; a real conflict raises
    `MergeConflictError` after the entries ahead of it were built and pushed.

    *queue_base* is the queue's `main` (default: *base*); *regen* the repo's generated
    files and mirrors (2026-11-24-ci-economy R9-R11; default: none). No PR branch is
    touched.

    *release* (gates-and-queue R35a, R56): each slot ends with the release commit for the
    entries up to it, made by the copy of the repo's program at *queue_base* (the tip of
    `main`, never a slot's copy); the slot branch, and so CI, gets that commit, and the next
    entry is built on the combination without it. *ahead* are the entries *base* already holds
    (the chain of the combination it is, in order; none on the queue's base): a slot's release
    facts count them too, whichever build call made the slot (review p9-r1)."""
    if len(slots) < len(entries):
        raise MergeStopError(f"{len(entries)} entries to build into {len(slots)} slot(s)")
    queue_base = queue_base or base
    clock = now or _utcnow
    held = dict(leases) if leases is not None else {
        s: checkout.remote_sha(slot_ref(scope, s)) for s in slots[: len(entries)]
    }  # fmt: skip
    inputs = program = None
    if release is not None:
        try:
            inputs = release.inputs([*ahead, *entries])
        except _FACT_ERRORS as exc:
            raise MergeStopError(f"not built: the release facts could not be read: {exc}") from None
    where = scratch / f"build-{scope}"
    if release is not None:  # a git-less copy of `main`'s tip: no slot's copy is run (R56)
        program = export_program(checkout, scratch, scope, queue_base)
    wt = checkout.add_worktree(where, base)
    out: list[Built] = []
    prev = base
    try:
        for entry, slot in zip(entries, slots, strict=False):
            wt.reset_hard(prev)
            try:
                tree, tip = _combine(checkout, wt, prev, entry, method, version, regen or Regen())
            except MergeConflictError as exc:
                exc.onto = prev  # wave-queue-gaps §A: what it was built on
                raise
            ref = slot_ref(scope, slot)
            # R13: never the sha the slot holds on the remote either. A rebuild in the
            # same second as a build the leases do not name would otherwise be that very
            # commit, its push a no-op that checks no lease and starts no CI.
            remote_now = checkout.remote_sha(ref)
            avoid = {s for s in (*held.values(), remote_now) if s}
            try:
                identity = Candidate(
                    method=method, previous=prev, pr=entry.pr, head=entry.head,
                    branch=entry.head_ref, fork=entry.fork,
                )  # fmt: skip
                message = marked(
                    checkout.message(tip) if tip else _subject(entry, method),
                    identity,
                    root=wt.path,
                )
            except ValueError as exc:
                raise MergeStopError(
                    f"not built: PR #{entry.pr} has no safe identity: {exc}"
                ) from None
            if tip:  # amend only the last replay, preserving its author and all parents
                if tip == prev:
                    raise MergeStopError(f"not built: PR #{entry.pr} has no commits to replay")
                sha = wt.mark_replay(message, avoid)
            else:
                parents = (prev, entry.head) if method == "merge" else (prev,)
                sha = _fresh_commit(wt, tree, parents, message, avoid)
            wt.reset_hard(sha)
            slot_release = None
            if release is not None and inputs is not None and program is not None:
                slot_release = _release_commit(
                    checkout, wt, program, release, inputs,
                    [*ahead, *entries[: len(out) + 1]], sha,
                    avoid, clock(),
                )  # fmt: skip
            built = Built(
                slot=slot, sha=sha, tree=checkout.tree_of(sha), entry=entry, parent=prev,
                base=queue_base, patch_id=_patch_id(checkout, entry.head, queue_base),
                release=slot_release,
            )  # fmt: skip
            if record is not None:  # recorded BEFORE the push: `resume` re-pushes it
                record(built_event(built, clock()))
            try:
                checkout.push_leased([(built.tip, ref)], {ref: held.get(slot)}, atomic=False)
            except LeaseLostError as exc:
                raise SlotLostError(str(exc), slot=slot, sha=built.tip, built=out) from exc
            held[slot] = built.tip
            out.append(built)
            prev = sha
    finally:
        checkout.remove_worktree(where)
        if program is not None:
            shutil.rmtree(program, ignore_errors=True)
    return out


def _patch_id(checkout: Checkout, head: str, base: str) -> str:
    try:
        return checkout.patch_id(head, base)
    except GitError:
        return ""


def _utcnow() -> datetime:
    from datetime import UTC

    return datetime.now(UTC)


def built_event(built: Built, at: datetime) -> QueueBuiltEvent:
    """The `queue_built` event of *built* (R24), with the commit it was built on."""
    return QueueBuiltEvent(
        kind="queue_built", at=at, slot=built.slot, sha=built.sha, entry=built.entry.ref,
        head=built.entry.head, patch_id=built.patch_id, base=built.base, parent=built.parent,
        release=built.release,
    )  # fmt: skip


# ------------------------------------------------------------------ landing (§D)


@dataclass(frozen=True)
class Landing:
    """One entry of a landing: its PR's head ref, the head its combination was built from
    and the entry's own commit in the combination (R10)."""

    key: str
    ref: QueueEntryRef
    pr: int
    head_ref: str
    head: str
    commit: str
    parent: str = ""  # the commit this entry's combination was built on ("": unknown)


@dataclass(frozen=True)
class LandResult:
    """What a landing did: `landed` (main is *main*), `lease` (a lease failed, nothing
    moved: rebuilt next pass), `held` (the repo cannot land this way, R22, R34) or
    `stopped` (a forge merge refused or left an untested tree, R11) or `transient` (the push
    failed in transport and the remote holds none of it: a skipped pass, no halt) or `wait`
    (the default branch refused it only because a check it requires has not reported on the
    pushed commit yet, gh#1905, or its tree could not be proven, super-fr#2081: tried again
    each pass, held after `queue.check_wait_minutes`)."""

    outcome: Literal["landed", "lease", "held", "stopped", "transient", "wait"]
    main: str = ""
    detail: str = ""
    # gates-and-queue R35d: `held` because the remote refused the push for a reason that is
    # not a stale tip (a rule, a permission, no atomic push); a stale tip is `lease`
    refused: bool = False


def landings_of(built: Sequence[Built]) -> list[Landing]:
    """The landing of the combinations *built*, front first."""
    return [Landing(b.entry.key, b.entry.ref, b.entry.pr, b.entry.head_ref, b.entry.head, b.sha,
                    b.parent) for b in built]  # fmt: skip


class PrOf(Protocol):
    def __call__(self, key: str) -> tuple[int, str] | None: ...


def landings_from(record: QueueRecord, tip: str, pr_of: PrOf) -> list[Landing]:
    """The landing of combination *tip* as *record*'s events rebuild it (R24): each
    combination from the queue's base to *tip*, by their parents, with each entry's PR
    number and head ref from *pr_of* (None: unknown, so nothing lands)."""
    rep = replay(record)
    by_sha = {c.sha: c for c in rep.combos.values()}
    chain = []
    at = by_sha.get(tip)
    while at is not None:
        chain.append(at)
        at = by_sha.get(at.parent)
    chain.reverse()
    out: list[Landing] = []
    refs = _refs(record)
    for combo in chain:
        key = combo.chain[-1]
        known = pr_of(key)
        if known is None:
            return []
        out.append(Landing(key, refs[key], known[0], known[1], combo.heads[-1], combo.sha,
                           combo.parent))  # fmt: skip
    return out


def _lease_before(records: Sequence[QueueRecord], combo: Any) -> str | None:
    """The sha *combo*'s slot held, as *records* tell it, just before *combo* was built
    into it: what a re-push of it is leased on (R4, R24)."""
    held: dict[int, str | None] = {}
    for record in records:
        for event in record.events:
            if isinstance(event, QueueBuiltEvent):
                if event.slot == combo.slot and event.sha == combo.sha:
                    return held.get(event.slot)
                held[event.slot] = event.release.sha if event.release else event.sha
            elif isinstance(event, QueueReleaseTrainEvent):  # R52
                if event.slot == combo.slot and event.release.sha == combo.tip:
                    return held.get(event.slot)
                held[event.slot] = event.release.sha
            elif isinstance(event, QueueSlotLostEvent):
                held[event.slot] = event.found
    return held.get(combo.slot)


def ref_of(key: str, record: QueueRecord | None) -> QueueEntryRef:
    """The entry *key* names: as *record* recorded it, else a batch id, or `<kind>#<pr>` for
    another PR (`entry_key`'s inverse), for an entry no event of the record named yet."""
    known = _refs(record).get(key) if record is not None else None
    if known is not None:
        return known
    kind, hash_, n = key.rpartition("#")
    if hash_ and n.isdigit():
        return QueueEntryRef.model_validate({"pr": int(n), "kind": kind})
    return QueueEntryRef(batch=key)


def _refs(record: QueueRecord) -> dict[str, QueueEntryRef]:
    out: dict[str, QueueEntryRef] = {}
    for event in record.events:
        ref = getattr(event, "entry", None)
        if isinstance(ref, QueueEntryRef):
            out[entry_key(ref)] = ref
    return out


def land_event(landings: Sequence[Landing], main: str, at: datetime) -> QueueLandEvent:
    return QueueLandEvent(kind="queue_land", at=at, main=main,
                          entries=[x.ref for x in landings])  # fmt: skip


def protection_reason(words: str) -> str:
    """R34's held reason for a push the default branch's protection refused."""
    return (
        f"the default branch refused the queue's push ({words.strip()}). Under `queue.land: "
        "push` it must accept the driver's direct push: a ruleset with no \"require a pull "
        "request\" rule (a tested combination's required checks already passed), or a bypass "
        "identity dedicated to the driver; fr never makes your own credential a bypass actor. "
        "Or set `queue.land: merge` in .fr/triage.yaml to land through the forge's merge API"
    )


def refusal_reason(exc: PushRefusedError | AtomicUnsupportedError) -> str:
    """Why a landing push the remote refused holds the queue (R22, R34)."""
    words = str(exc)
    if isinstance(exc, AtomicUnsupportedError):
        return (
            "the remote refuses `git push --atomic`, and the queue never lands by a partial "
            "push (R22): a PR branch would hold another PR's change. Land through the forge "
            "with `queue.land: merge` in .fr/triage.yaml"
        )
    if any(code in exc.output for code in PROTECTION_CODES):
        return protection_reason(words)
    return f"the remote refused the queue's landing push: {words}"


LeaseCheck = Callable[[], None]
"""The drive lease read again just before a landing (gates-and-queue R34a): returns while this
runner holds it, raises `fr.triage.lease.LeaseLost` when another holder took it, and another
`TriageError` when it cannot be read."""


def _lease_hold(lease: LeaseCheck | None) -> LandResult | None:
    """None when the landing may go on. A lease that cannot be read lands nothing this pass
    (a transient result); `LeaseLost` is not caught: the runner stops and pushes nothing."""
    from fr.triage.errors import TriageError
    from fr.triage.lease import LeaseLost

    if lease is None:
        return None
    try:
        lease()
    except LeaseLost:
        raise
    except TriageError as exc:
        return LandResult(
            "transient", detail=f"the drive lease could not be read again ({exc}): nothing landed"
        )
    return None


def land_push(
    checkout: Checkout,
    *,
    default: str,
    base: str,
    landings: Sequence[Landing],
    method: Method,
    record: Callable[[QueueLandEvent], None] | None = None,
    now: Callable[[], datetime] | None = None,
    lease: LeaseCheck | None = None,
    release: str | None = None,
) -> LandResult:
    """R10: ONE `git push --atomic` that moves *default* by fast-forward to the last
    entry's commit, leased on *base*, and every landed PR's head ref, leased on the head
    its combination was built from, pushed unchanged (so a session push since the build
    still fails the lease). Only a merge commit lands (R2, gh#1705): any other *method*, or
    a commit that is not a merge of the PR's head, is held with no push. Nothing moves
    unless everything does. *record* gets the
    `queue_land` after a successful landing. *lease* is read just before the push
    (gates-and-queue R34a). *release* (R35a) is the train's release commit on the last entry's
    commit: `main` moves to it, and it must be exactly one commit whose only parent is that
    commit; any other shape is held with no push. The parents checked here say nothing of a
    commit's tree: the caller proves it first (`QueueExecutor._trees_unproven`)."""
    if not landings:
        return LandResult("stopped", detail="nothing to land")
    tip = landings[-1].commit
    if method != "merge":
        # R2, gh#1705: a squash or rebase commit leaves the pushed PR closed unmerged.
        return LandResult(
            "held",
            detail=landing_refusal("push", method, source="the landing's method", allowed={"merge"})
            or "",
        )
    prev = landings[0].parent or base
    for x in landings:
        if checkout.parents(x.commit) != (prev, x.head):
            return LandResult(
                "held",
                detail=f"{x.key}'s combination commit {x.commit[:12]} is not a merge commit "
                f"whose second parent is PR #{x.pr}'s head, so GitHub would close the PR "
                "unmerged; the queue never lands it by push",
            )
        prev = x.commit
    if release:
        if checkout.parents(release) != (tip,):
            return LandResult(
                "held",
                detail=f"the release commit {release[:12]} is not one commit on the last "
                f"entry's combination {tip[:12]}; the queue never lands it by push",
            )  # fmt: skip
        tip = release
    if (landings[0].parent and landings[0].parent != base) or not checkout.is_ancestor(base, tip):
        # p3-r7: a lease on *base* checks the remote, not the tip, and a leased push may
        # move a ref by any amount: only a tip built on *base* is a fast-forward of it.
        return LandResult(
            "held",
            detail=f"combination {tip[:12]} is not built on the queue's base {base[:12]}, so "
            f"landing it would not fast-forward {default}; the queue never rewrites it",
        )  # fmt: skip
    main_ref = f"refs/heads/{default}"
    refspecs = [(tip, main_ref)]
    leases: dict[str, str | None] = {main_ref: base}
    for x in landings:
        ref = f"refs/heads/{x.head_ref}"
        refspecs.append((x.head, ref))
        leases[ref] = x.head
    if (refused := push_landing(checkout, refspecs, leases, tip=tip, default=default,
                                lease=lease)) is not None:  # fmt: skip
        return refused
    if record is not None:
        record(land_event(landings, tip, (now or _utcnow)()))
    return LandResult("landed", main=tip)


def push_landing(
    checkout: Checkout,
    refspecs: Sequence[tuple[str, str]],
    leases: Mapping[str, str | None],
    *,
    tip: str,
    default: str,
    lease: LeaseCheck | None,
) -> LandResult | None:
    """The one atomic landing push (R10, R34a, R35d): None when it moved everything, else
    what it did instead."""
    if (held := _lease_hold(lease)) is not None:
        return held
    try:
        checkout.push_leased(list(refspecs), dict(leases), atomic=True)
    except LeaseLostError as exc:
        return LandResult("lease", detail=f"a lease failed, nothing landed: {exc}")
    except TransientPushError as exc:
        return LandResult("transient", detail=f"the landing push did not complete: {exc}")
    except (AtomicUnsupportedError, PushRefusedError) as exc:
        if isinstance(exc, PushRefusedError) and is_check_pending(exc.output):
            # gh#1905: the rule wants a check on this very commit, and that check has not
            # reported yet. It clears by itself, so it is a wait, never a halt.
            return LandResult(
                "wait",
                detail=f"{default} requires a check that has not reported on {tip[:12]} yet",
            )
        return LandResult("held", detail=refusal_reason(exc), refused=True)
    return None


class MergingForge(Protocol):
    def pr_merge(self, repo: str, number: int, *, head_sha: str, method: str) -> None: ...


def land_merge(
    client: MergingForge,
    checkout: Checkout,
    repo: str,
    *,
    default: str,
    tip: str,
    landings: Sequence[Landing],
    method: Method,
    record: Callable[[QueueLandEvent], None] | None = None,
    now: Callable[[], datetime] | None = None,
    lease: LeaseCheck | None = None,
) -> LandResult:
    """R11: merge each landed PR through the forge's merge API at its pinned head, in
    queue order, with *method*; then `main`'s tree must equal the tested combination's
    (*tip*). A refusal stops at that PR; a mismatch stops the queue. Neither is ever
    retried in a way that lands an untested tree. What did merge is recorded (*record*)
    as landed, at the `main` the forge left. *lease* is read before the first merge
    (gates-and-queue R34a)."""
    if (held := _lease_hold(lease)) is not None:
        return held
    done: list[Landing] = []
    stop = ""
    for x in landings:
        try:
            client.pr_merge(repo, x.pr, head_sha=x.head, method=method)
        except FORGE_ERRORS as exc:
            stop = f"the forge refused to merge PR #{x.pr} ({x.key}): {exc}"
            break
        done.append(x)
    main = ""
    if done:
        checkout.refresh_remote_branch(default)
        main = checkout.rev_parse(f"origin/{default}")
        if record is not None:
            record(land_event(done, main, (now or _utcnow)()))
    if stop:
        return LandResult("stopped", main=main, detail=f"{stop}; the queue stops here")
    if checkout.tree_of(main) != checkout.tree_of(tip):
        return LandResult(
            "stopped", main=main,
            detail=f"{default}'s tree after the forge merges ({main[:12]}) is not the tested "
            f"combination's ({tip[:12]}); the queue stops and lands nothing more",
        )  # fmt: skip
    return LandResult("landed", main=main)


class ViewingForge(Protocol):
    def pr_view(self, repo: str, number: int) -> dict[str, Any]: ...


def read_back_split(
    client: ViewingForge, repo: str, prs: Iterable[int]
) -> tuple[tuple[int, ...], dict[int, str]]:
    """R35: of the landed PRs, those the forge reads and does not mark `MERGED`, and, apart,
    those it could not be read for at all (number -> why): an unreadable PR is not an
    unmerged one (l-errors-r7), and the first has no forge-side remedy to advise."""
    unmerged: list[int] = []
    unread: dict[int, str] = {}
    for number in prs:
        try:
            state = client.pr_view(repo, number).get("state")
        except FORGE_ERRORS as exc:
            unread[number] = str(exc)
            continue
        if state != "MERGED":
            unmerged.append(number)
    return tuple(unmerged), unread


def read_back_pause(seconds: float) -> None:
    """The real pause between a landing's read-backs (R4); a module name so a test can
    replace it before a driver builds its ports."""
    time.sleep(seconds)


def settled_read_back(
    client: ViewingForge,
    repo: str,
    prs: Iterable[int],
    *,
    sleep: Callable[[float], None] = time.sleep,
    reads: int = 3,
    gap: float = 2.0,
) -> tuple[tuple[int, ...], dict[int, str]]:
    """`read_back_split`, read again for a forge that marks a merge a moment late (spec
    2026-11-30-queue-followups-2 R4): up to *reads* reads in all, *gap* seconds apart, each
    after the first for the PRs still unmerged only. A PR unread on any read stays unread."""
    unmerged, unread = read_back_split(client, repo, prs)
    for _ in range(reads - 1):
        if not unmerged:
            break
        sleep(gap)
        unmerged, more = read_back_split(client, repo, unmerged)
        unread = {**unread, **more}
    return unmerged, unread


def read_back(client: ViewingForge, repo: str, prs: Iterable[int]) -> tuple[int, ...]:
    """R35: the landed PRs the forge does not read `MERGED` yet (an unreadable one
    included: unknown is not merged)."""
    unmerged, unread = read_back_split(client, repo, prs)
    return tuple(sorted({*unmerged, *unread}))


def forge_refusal(client: object) -> str | None:
    """R35: the forges whose client implements what the queue needs are the GitHub ones;
    a glab or tea client is held, naming gh#611."""
    if isinstance(client, UnsupportedBatchOps):
        return (
            f"the merge queue needs commit checks, PR views, merges, label and comment edits, "
            f"which the {client.backend} client does not implement ({FORGE_PARITY}); this "
            "repo's merges are held"
        )
    return None


# ------------------------------------------------------------------ config and refusals (R7)


def queue_config(block: QueueBlock, repo: TriageConfig | None = None) -> QueueConfig:
    """`.fr/triage.yaml`'s `queue:` block as the planner reads it; with the whole *repo*
    config, its `generated:` globs and `version.files` too, which the order ignores
    (queue-overlap-authority R3)."""
    version = repo.version if repo is not None else None
    return QueueConfig(
        generated=tuple(repo.generated) if repo is not None else (),
        versioned=tuple(version.files) if version is not None else (),
        ci=block.ci, depth=block.depth, land=block.land,
        check_wait_minutes=block.check_wait_minutes,
        release=block.release or "none",
        release_stated=block.release is not None,
        release_program=tuple(block.release_program or ()),
        release_owed_hours=block.release_owed_hours,
        stall_hours=block.stall_hours, trust_merge_ref=block.trust_merge_ref,
    )  # fmt: skip


def queue_refusal(block: QueueBlock, *, ci_none: bool, versioned: bool = False) -> str | None:
    """R7, R11, R20: why the driver refuses to run *block*'s queue, None when it may.
    *ci_none*: the repo's services say `ci none` on its default branch; *versioned*: its
    `.fr/triage.yaml` declares a `version:` block."""
    from fr.triage.model import queue_release_refusal

    if why := queue_release_refusal(block.release):
        return why
    if block.ci is None:
        return (
            "the merge queue needs `queue.ci` in .fr/triage.yaml: add `ci: push` under "
            "`queue:` once every workflow that reports a required check runs on pushes to "
            "fr-queue/**, or `ci: none` in a repo whose services report `ci none`"
        )
    if block.ci == "none" and not ci_none:
        return (
            "`queue.ci: none` in .fr/triage.yaml, but this repo's services do not report "
            "`ci none`: its required checks must run on the combinations. Set `ci: push` and "
            "run them on pushes to fr-queue/**"
        )
    if block.release == "train":
        if block.land != "push":
            return (
                "`queue.release: train` needs `queue.land: push` in .fr/triage.yaml: a train's "
                "last commit is its release commit, which only the queue's own push lands "
                "(spec 2026-12-09-gates-and-queue R35a)"
            )
        if not block.release_program:
            return (
                "`queue.release: train` needs `queue.release_program` in .fr/triage.yaml, the "
                "repo's release program as an argument list (for example `[python3, "
                "scripts/release_program.py]`): it makes each slot's release commit (R56)"
            )
        if versioned:
            return (
                "`queue.release: train` cannot be used with a `version:` block in "
                ".fr/triage.yaml: under a train the slot's version comes from its release "
                "commit alone (R35a). Drop the `version:` block"
            )
    if block.land == "merge" and versioned:
        # p3-r2: the forge merges each PR's own head, which never carries the reserved
        # version slot the tested combination does (R4, R6): the tree check would fail.
        return (
            "`queue.land: merge` cannot land a repo with a `version:` block in "
            ".fr/triage.yaml: the forge merges each PR's own head, which never carries the "
            "version slot the tested combination does, so main's tree would never be the "
            "tested one. Use `queue.land: push`, or drop the `version:` block"
        )
    return None


REBASE_WARNING = (
    "a rebase landing puts the branch's commit subjects on the default branch's first-parent "
    "line, so a release that attributes PRs by first-parent `(#N)` or `Merge pull request #N` "
    "cannot see them: use `merge` or `squash`"
)


def merge_read_hold(exc: Exception, *, transient: bool) -> str:
    """The hold text when `merge_ctx` raised: a transient read is read again later, any
    other failure (main's `.fr/triage.yaml` moved under the pass) promises no retry."""
    if transient:
        return f"the merge methods could not be read: {exc}; read again later"
    return f"the merge context could not be built: {exc}"


def landing_refusal(land: str, method: str, *, source: str, allowed: Collection[str]) -> str | None:
    """Why *method* cannot land by push, None when it may (spec 2026-11-26-landing-method
    R2, gh#1705): only a merge commit, whose second parent is the PR's head, makes GitHub
    mark a PR merged by a push; a squash or rebase commit leaves it closed unmerged.
    *source* says where the method came from; *allowed* is what the repo allows."""
    if land != "push" or method == "merge":
        return None
    head = (
        f"`queue.land: push` cannot land with the {method} method ({source}): GitHub closes "
        f"a PR landed that way unmerged, and only a merge commit reads as merged. "
    )
    if "merge" in allowed:
        return head + (
            "Set `merge_method: merge` in .fr/triage.yaml (or give `--method merge`), or set "
            "`queue.land: merge` to land through the forge's merge API"
        )
    return head + (
        "This repo does not allow merge commits: allow them in the repository's settings, "
        "or set `queue.land: merge` to land through the forge's merge API"
    )


def held_plan(plan: QueuePlan, reason: str) -> QueuePlan:
    """*plan* replaced by one `queue-held` that says *reason* (R7, R22, R34, R35)."""
    action = QueueAction("queue-held", plan.repo, f"{plan.repo}'s merge queue is held: {reason}")
    asked = any(a.kind == "queue-release-train" for a in plan.actions)
    return replace(plan, actions=(action,), release_held=plan.releasing or asked)


def pause_landings(plan: QueuePlan, reason: str | None) -> QueuePlan:
    """*plan* with no landing, and a Need saying *reason* (R33, R35): the queue still builds
    and tests, but lands nothing until *reason* clears. *plan* itself when *reason* is None."""
    if reason is None:
        return plan
    # gates-and-queue R35b: a train ends only with its landing
    kept = tuple(a for a in plan.actions if a.kind not in ("queue-land", "queue-train-end"))
    need = QueueAction(
        "queue-need", plan.repo, f"{plan.repo}'s queue lands nothing until this clears: {reason}"
    )
    return replace(plan, actions=(*kept, need), release_held=plan.releasing)


# ------------------------------------------------------------------ checks (R7)


def gate_checks_of(text: str | None) -> list[str] | None:
    """The gate-check names `.fr/ci.yaml`'s *text* declares, None when it declares none
    (or is not that file's shape): the base's required checks then decide."""
    if text is None:
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    names = data.get("gate_checks") if isinstance(data, dict) else None
    if not isinstance(names, list) or not names:
        return None
    out = [n.strip() for n in names if isinstance(n, str) and n.strip()]
    return out or None


def _state(check: Mapping[str, Any]) -> Verdict:
    """A combination's check as `fr.checkstate` reads it: a cancelled one is pending."""
    if check.get("status") != "completed":
        return "pending"
    return verdict_of(str(check.get("conclusion") or ""))


def _cancelled(check: Mapping[str, Any]) -> bool:
    return check.get("status") == "completed" and is_superseded(str(check.get("conclusion") or ""))


def _unreplaced(checks: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """*checks* without each cancelled run another run of its workflow and name replaces
    (R4): `commit_checks` keeps the latest run per (workflow, name), so a same-named check
    of another workflow replaces nothing (p1-r4)."""

    def key(c: Mapping[str, Any]) -> tuple[str, str]:
        return str(c.get("workflow") or ""), str(c.get("name"))

    live = {key(c) for c in checks if not _cancelled(c)}
    return [c for c in checks if not (_cancelled(c) and key(c) in live)]


def slot_check(
    checks: Sequence[Mapping[str, Any]],
    required: Sequence[str],
    *,
    built_at: datetime,
    now: datetime,
    wait_minutes: int,
) -> tuple[SlotCheck, tuple[str, ...]]:
    """R7: a combination's verdict from `commit_checks` on its own sha, under the same
    required-checks rule as a PR (`checks_verdict`): the *required* names when the repo has
    any, else every check; nothing reported is pending, never green. With it, the checks
    that have not reported `wait_minutes` after *built_at*, the build or a later push of it
    (`late_pushes`): each a Need. A cancelled check no
    newer run replaces is pending and, after the wait, late like one that never reported
    (spec 2026-11-24-ci-economy R4)."""
    checks = _unreplaced(checks)
    overdue = now - built_at >= timedelta(minutes=wait_minutes)
    if required:
        by_name: dict[str, list[Mapping[str, Any]]] = {}
        for c in checks:
            by_name.setdefault(str(c.get("name")), []).append(c)
        failing = tuple(
            sorted(n for n in required if any(_state(c) == "fail" for c in by_name.get(n, [])))
        )
        missing = tuple(sorted(n for n in required if n not in by_name))
        pending = [n for n in required
                   if n in by_name and any(_state(c) == "pending" for c in by_name[n])]  # fmt: skip
        cancelled = [n for n in required if n in by_name and any(map(_cancelled, by_name[n]))]
        late = tuple(sorted({*missing, *cancelled})) if overdue else ()
        if failing:
            return SlotCheck("failing", failing), late
        if missing or pending:
            return SlotCheck("pending"), late
        return SlotCheck("green"), ()
    states = [_state(c) for c in checks]
    late = tuple(sorted({str(c.get("name")) for c in checks if _cancelled(c)})) if overdue else ()
    if "fail" in states:
        names = tuple(sorted(str(c.get("name")) for c in checks if _state(c) == "fail"))
        return SlotCheck("failing", names), late
    if not states or "pending" in states:
        return SlotCheck("pending"), late
    return SlotCheck("green"), ()


class ChecksForge(Protocol):
    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]: ...
    def required_check_names(self, repo: str, base: str) -> list[str]: ...


def required_names(client: ChecksForge, checkout: Checkout, repo: str, default: str) -> list[str]:
    """The checks that gate *default* (R7): `.fr/ci.yaml`'s `gate_checks` at
    `origin/<default>`, else the base's `required_check_names`. Under quiet and stealth
    `ci.yaml` is the configuration branch's (`fr.config.space.at_default`); a space that
    cannot be read raises `TriageError`, never falls back to the base's checks."""
    from fr.config.protection import read_checked
    from fr.config.space import config_space, rel
    from fr.settings import SettingsError
    from fr.triage.errors import TriageError

    try:
        space = config_space(checkout.path)
        if space.ref is None:
            text = checkout.show(f"origin/{default}", rel("ci"))
        else:  # R7: gate_checks decide merges, so the configuration branch must be protected
            # and read at its freshly fetched tip (review p3-r2)
            space.at_default("ci")  # a missing configuration space refuses first
            what = f"gate the merge queue on {rel('ci')}'s gate_checks"
            # protected, and its freshly fetched tip (review p3-r2)
            text = read_checked(space, client, "ci", what, guard_absence=True)
    except SettingsError as exc:
        raise TriageError(f"{repo}: its {rel('ci')} cannot be read: {exc}") from exc
    declared = gate_checks_of(text)
    return declared if declared is not None else list(client.required_check_names(repo, default))


def read_enforcement(
    client: ChecksForge, checkout: Checkout, repo: str, config: TriageConfig
) -> Enforcement:
    """R1's facts for *repo*'s default branch as the driver and the board read them (spec
    2026-12-batch-queue-delivery-evidence R7), from the facts' collected *config* and
    `required_names`: `proven`, `lapsed` with the fact (a forge that cannot answer is one), or
    `unread` with the cause of a read that failed for now (git, a protection read or a fetch
    of the tip behind the gate set, a forge read). A failed read is never a disproved fact."""
    from fr.queue_enforcement import MALFORMED_RULES, config_lapse, failed_for_now, unenforced

    if (lapsed := config_lapse(config)) is not None:  # no clone, no forge read
        return lapsed
    try:
        default = checkout.default_branch()
    except (GitError, TriageError) as exc:
        return Enforcement("unread", f"its default branch could not be read: {exc}")
    block, versioned = config.queue, config.version is not None
    try:
        gates = required_names(client, checkout, repo, default)
        why = unenforced(client, repo, default, block, versioned, gates, default)
    except UnsupportedForgeOperation as exc:
        return Enforcement("lapsed", str(exc))
    except TriageError as exc:
        return Enforcement("unread" if failed_for_now(exc) else "lapsed", str(exc))
    except FORGE_ERRORS as exc:
        return Enforcement("unread", f"a forge read failed: {exc}")
    except ValueError:  # the gate checks' reply is not JSON
        return Enforcement("lapsed", MALFORMED_RULES)
    return Enforcement("proven", "") if why is None else Enforcement("lapsed", why)


def safe_answer(answer: Enforcement) -> Enforcement:
    """*answer* with its reason cleaned (`safe_reason`): a card, a queue line, a held action
    and a Need all repeat it, and it can carry a git or forge error's own text."""
    return replace(answer, why=safe_reason(answer.why, 1000))


RerunRead = Callable[[str], "RerunVerdict | None"]
"""`fr.triage.ci_rerun.read_verdict` for a combination's commit: what its failing CI asks."""

TimeoutRead = Callable[[str, Sequence[Mapping[str, Any]], frozenset[int]], "Timeout"]
"""A combination's tip, its checks and the runs its record holds a timeout retry for -> what
`fr.triage.ci_timeout.judge` reads of them (ci-reliability)."""


def read_slots(
    client: ChecksForge,
    repo: str,
    record: QueueRecord,
    required: Sequence[str],
    *,
    now: datetime,
    wait_minutes: int,
    prove: Callable[[Combo], Proof | None] | None = None,
    rerun: RerunRead | None = None,
    timeout: TimeoutRead | None = None,
    waits: list[QueueWaitEvent] | None = None,
) -> tuple[dict[str, SlotCheck], list[str], dict[str, Proof]]:
    """Each standing combination of *record* (sha -> its verdict), and a Need per required
    check that never reported on one of them in time, naming it (R7), and one per check
    cancelled there that no newer run replaced in time (spec 2026-11-24-ci-economy R4).

    A combination whose own verdict is pending is green when *prove* proves it, this pass
    (spec 2026-11-30-queue-followups-2 R9): a `queue_trusted` event in *record* never makes a
    slot green by itself (the state branch is unprotected, so an event may be planted;
    l-security-r2), it only marks a proof already recorded. The proofs not yet recorded come
    back beside the verdicts, keyed by sha, for the caller to record once. Its own checks
    failing still read failing; *prove* returning None, or no *prove*, leaves it pending. A
    slot read green that way does not wait on its own checks, so it raises no late-check Need
    (review p3-r5).

    A failing combination is asked of *rerun* (super-fr#1816), by the commit CI tested: when
    its gate failed only on cancelled jobs it is pending, with the runs to start again, or
    with none while a re-run is under way. Any other answer leaves it failing, and so does a
    run still to be started *wait_minutes* after the queue first asked for it, as *record*
    says: a driver that runs one process per pass keeps no memory of a re-run the forge
    refused, and would ask for it without end (review d-r1, d-r7).

    Before that, a failing combination is asked of *timeout* (spec 2026-12-batch-ci-reliability
    R10, R17): a confirmed timeout stays failing and carries what timed out, for the planner to
    retry or hold; one whose evidence could not be read is pending, carrying why and since when
    *record* says it has been unread (R17: a driver may run one process per pass); one whose
    timeout retry is running (`going`, decided from the checks already read) is pending with
    nothing more read (l-errors-r1); only one that is no timeout goes on to *rerun*. The
    `queue_wait` events that clock needs (an unread
    spell begun at *now*, `UNREAD`, or one ended, `READ`) are appended to *waits*, for the
    caller to record under `--yes` only; with no *waits* nothing is owed."""
    built_at = {e.sha: e.at for e in record.events if isinstance(e, QueueBuiltEvent)}
    built_at |= {e.release.sha: e.at for e in record.events
                 if isinstance(e, QueueReleaseTrainEvent)}  # fmt: skip
    pushed = late_pushes(record)
    recorded = {e.sha for e in record.events if isinstance(e, QueueTrustedEvent)}
    out: dict[str, SlotCheck] = {}
    needs: list[str] = []
    proofs: dict[str, Proof] = {}
    rep = replay(record)
    standing = [*rep.combos.values(), *([rep.release_train] if rep.release_train else [])]
    spells = check_waits([record])  # R17: when each tip's timeout evidence was first unread
    retried = frozenset(r.run for e in record.events if isinstance(e, QueueTimeoutEvent)
                        and not e.held for r in e.runs)  # fmt: skip
    for combo in standing:
        absent = False
        try:
            checks = client.commit_checks(repo, combo.tip)  # R35a: CI tests the release commit
        except FORGE_ERRORS as exc:
            if not no_such_commit(exc):
                raise
            checks, absent = [], True  # its push did not go through (`resume` tries it again)
        tested = combo.sha if combo.chain else combo.tip  # R52: a release train's tip
        since = pushed.get(combo.tip) or built_at.get(tested, now)  # when CI could first run
        verdict, late = slot_check(
            checks, required, built_at=since, now=now, wait_minutes=wait_minutes
        )
        judged = (timeout(combo.tip, checks, retried)
                  if verdict.verdict == "failing" and timeout else None)  # fmt: skip
        began = spells.get(UNREAD + combo.tip)
        unread = judged is not None and judged.kind == "unread"
        if waits is not None and (began is None) == unread:  # a spell begins, or ends
            waits.append(QueueWaitEvent(kind="queue_wait", at=now,
                                        sha=(UNREAD if unread else READ) + combo.tip))  # fmt: skip
        if judged is not None and judged.kind == "timed-out":
            verdict = replace(verdict, timeout=judged)
        elif judged is not None and unread:
            judged = replace(judged, since=began or now)
            verdict, late = SlotCheck("pending", timeout=judged), ()
        elif judged is not None and judged.kind == "going":  # its retry is running
            verdict, late = SlotCheck("pending"), ()
        elif verdict.verdict == "failing" and rerun is not None:
            asked = rerun(combo.tip)
            first = check_waits([record]).get(RERUN + combo.tip, now)
            overdue = now - first >= timedelta(minutes=wait_minutes)
            if asked is not None and (asked.kind == "wait" or
                                      (asked.kind == "rerun" and not overdue)):  # fmt: skip
                verdict, late = SlotCheck("pending", rerun=asked.runs), ()
        # R35a: the merge-ref trust proves only a slot that carries no release commit. A
        # confirmed timeout keeps that proof, as its cancelled-only re-run had it (ci-reliability
        # R18); one whose evidence is unread is proven by nothing until it is read (R17).
        provable = verdict.verdict == "pending" and not unread or (
            judged is not None and judged.kind == "timed-out")  # fmt: skip
        if provable and prove is not None and not combo.release:
            if (proof := prove(combo)) is not None:
                verdict, late = SlotCheck("green"), ()
                if combo.sha not in recorded:  # the audit event is written once (R10)
                    proofs[combo.sha] = proof
        out[tested] = verdict
        waited = now - since
        if absent:  # no workflow could run: the push is what is missing, not a check
            if verdict.verdict == "pending" and waited >= timedelta(minutes=wait_minutes):
                needs.append(
                    f"{repo}: slot {combo.slot}'s combination {tested[:12]} is not on the forge "
                    f"{wait_minutes} min after it was built: its push did not go through; the "
                    f'driver\'s line "slot {combo.slot} was not re-pushed" says why'
                )
            continue
        reported = {str(c.get("name")) for c in checks}
        missing = [n for n in late if n not in reported]
        cancelled = [n for n in late if n in reported]
        if not (combo.chain or required or checks) and waited > timedelta(minutes=wait_minutes):
            # review d-r12: with no required check named, nothing above is ever late
            needs.append(f"{repo}: no check reported on the release {tested[:12]} within "
                         f"{wait_minutes} min: run a workflow on pushes to fr-queue/**, one "
                         "that changes only version files included")  # fmt: skip
        if missing:
            needs.append(
                f"{repo}: required check{'s' if len(missing) > 1 else ''} {', '.join(missing)} "
                f"did not report on combination {tested[:12]} within {wait_minutes} min: "
                "the workflow that reports it does not run on pushes to fr-queue/**; add "
                "`push: branches: ['fr-queue/**']` to it"
            )
        if cancelled:
            many = len(cancelled) > 1
            needs.append(
                f"{repo}: check{'s' if many else ''} {', '.join(cancelled)} "
                f"{'were' if many else 'was'} cancelled on combination {tested[:12]} and no "
                f"run replaced {'them' if many else 'it'} within {wait_minutes} min: re-run "
                f"the cancelled workflow on {tested[:12]}"
            )
    return out, needs, proofs


class ProvingForge(ChecksForge, Protocol):
    def pr_view(self, repo: str, number: int) -> dict[str, Any]: ...

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]: ...


_PEER_CAP = 100
"""`gh pr list --limit`: a peer list this long may be cut short, so it proves nothing."""


def head_peers(records: object, *, cap: int = _PEER_CAP) -> list[int] | None:
    """The numbers of the PRs in *records* (`list_prs_by_head`) whose head is in this
    repository (a fork's PR is no peer: GitHub never matches its run to this repo's head),
    sorted; None when the list cannot be trusted whole (not a list, a record without an int
    number, or as long as the read's cap)."""
    if not isinstance(records, list) or len(records) >= cap:
        return None
    out: set[int] = set()
    for r in records:
        number = r.get("number") if isinstance(r, dict) else None
        if not isinstance(number, int) or isinstance(number, bool):
            return None
        if not r.get("isCrossRepository"):
            out.add(number)
    return sorted(out)


def merge_ref_prover(
    client: ProvingForge,
    checkout: Checkout,
    repo: str,
    record: QueueRecord,
    required: Sequence[str],
    *,
    default_now: str,
    default_branch: str,
    pr_of: PrOf,
    report: Callable[[str, str], Any] | None = None,
) -> Callable[[Combo], Proof | None]:
    """`read_slots`' *prove* for *repo* (spec 2026-11-30-queue-followups-2 R8): reads what
    `queue_trust.merge_ref_proof` judges, for a combination that is its queue's lone entry
    on *default_now* (`origin/<default>` fetched now) with a T in *record*, and nothing
    otherwise. The PR's head (`pr_view`), its merge ref (`refs/pull/<n>/merge`, fetched now:
    parents, tree and committer date: a run created before GitHub wrote that commit may have
    checked out a stale merge), the combination's tree, the checks on the entry head and
    every PR with the entry PR's head branch (`list_prs_by_head`, any state; l-security-r1).
    A read that fails proves nothing (fail closed): the slot waits for its own checks, and
    the cause goes to *report(key, line)* under a key of the repo and cause, so a driver that
    says each key once says a failure that repeats every pass once (l-errors-r4)."""
    from fr.triage.errors import TriageError
    from fr.triage.queue_trust import merge_ref_proof, trust_since

    failures: tuple[type[Exception], ...] = (
        GitError, TriageError, UnsupportedForgeOperation, *FORGE_ERRORS,
    )  # fmt: skip

    def prove(combo: Combo) -> Proof | None:
        if len(combo.chain) != 1 or combo.parent != combo.base or combo.parent != default_now:
            return None
        since = trust_since(record, combo.parent)
        if since is None:
            return None
        try:
            known = pr_of(combo.chain[0])
            if known is None:
                return None
            view = client.pr_view(repo, known[0])
            head = str(view.get("head_oid") or "")
            branch = str(view.get("head_ref") or "")
            peers = head_peers(client.list_prs_by_head(repo, branch)) if branch else None
            source = checkout.fetch_remote_ref(f"refs/pull/{known[0]}/merge")
            ref = None if source is None else (
                source, checkout.parents(source), checkout.tree_of(source),
                parse_aware(checkout.committed_at(source)),
            )  # fmt: skip
            tree = checkout.tree_of(combo.sha)
            checks = client.commit_checks(repo, combo.heads[0])
        except failures as exc:
            if report is not None:
                cause = " ".join(str(exc).split()) or type(exc).__name__
                report(
                    f"merge-ref\0{repo}\0{cause}",
                    f"{repo}: the merge-ref witness could not read what it needs ({cause}); "
                    "its slot waits for its own checks",
                )
            return None
        return merge_ref_proof(combo, known[0], head, default_now, since, ref, tree, checks,
                               required, default_branch, peers)  # fmt: skip

    return prove


def trust_events(
    record: QueueRecord, proofs: Mapping[str, Proof], at: datetime
) -> list[QueueTrustedEvent]:
    """The `queue_trusted` event of each combination of *record* proven in *proofs* (R10)."""
    combos = {c.sha: c for c in replay(record).combos.values()}
    return [
        QueueTrustedEvent(
            kind="queue_trusted",
            at=at,
            slot=c.slot,
            sha=c.sha,
            tree=p.tree,
            source=p.source,
            head=c.heads[-1],
            base=c.parent,
            since=p.since,
            checks=list(p.checks),
        )  # fmt: skip
        for sha, p in sorted(proofs.items())
        if (c := combos.get(sha)) is not None
    ]


def trust_line(repo: str, event: QueueTrustedEvent, *, recorded: bool) -> str:
    """The one line a proven combination is said with (R10)."""
    what = "recorded queue_trusted" if recorded else "not recorded without --yes"
    return (
        f"{repo}: slot {event.slot} combination {event.sha[:12]} (tree {event.tree[:12]}) is "
        f"proven by merge ref {event.source[:12]}, its PR's pull_request CI since "
        f"{event.since.isoformat()}: it lands without waiting for its own CI ({what})"
    )


_RULE_FAILURES: tuple[type[Exception], ...] = (
    UnsupportedForgeOperation,
    *FORGE_ERRORS,
    ValueError,  # a reply that is not JSON
)


def merge_ref_trust_allowed(
    client: Any,
    repo: str,
    default: str,
    land: str,
    report: Callable[[str, str], Any] | None = None,
    unread: Callable[[str, str], Any] | None = None,
) -> bool:
    """Whether `queue.trust_merge_ref` may skip a lone combination's own checks. Two rules of
    the default branch decide, said once through *report*. A read of either that fails turns the
    shortcut off (fail closed), said through *unread* (default *report*):

    - gh#1905: under `queue.land: push` the branch's rules judge the pushed commit itself: when
      they require any check (`required_check_names`: classic protection and rulesets), a
      combination proven only by its PR's merge ref is refused until its own run of that check
      reports, so the slot waits for its own checks. Under `queue.land: merge` the forge judges
      the PR's head.
    - super-fr#1861: the witness assumes the branch only moves forward
      (`fr.triage.queue_trust`), so a ruleset must block force-pushes."""
    unread = unread or report
    if land == "push" and _requires_a_check(client, repo, default, report, unread):
        return False
    return _only_moves_forward(client, repo, default, report, unread)


def _only_moves_forward(
    client: Any,
    repo: str,
    default: str,
    report: Callable[[str, str], Any] | None,
    unread: Callable[[str, str], Any] | None,
) -> bool:
    """Whether a ruleset blocks force-pushes to *default*; False when unread."""
    from fr.config.protection import blocks_force_push

    try:
        why = "" if blocks_force_push(client.branch_rules(repo, default)) else (
            f"no ruleset blocks force-pushes to {default}, and the witness holds only while "
            f"{default} never moves back"
        )  # fmt: skip
    except _RULE_FAILURES as exc:
        cause = " ".join(str(exc).split()) or type(exc).__name__
        why = f"{default}'s force-push rule could not be read ({cause})"
        report = unread
    if why and report is not None:
        report(
            f"merge-ref-force-push\0{repo}\0{why}",
            f"{repo}: merge-ref trust is off: {why}; each slot waits for its own checks",
        )
    return not why


def _requires_a_check(
    client: Any,
    repo: str,
    default: str,
    report: Callable[[str, str], Any] | None,
    unread: Callable[[str, str], Any] | None,
) -> bool:
    """Whether *default* requires a check on the commit pushed to it; True when unread."""
    try:
        names = client.required_check_names(repo, default)
    except _RULE_FAILURES as exc:
        cause = " ".join(str(exc).split()) or type(exc).__name__
        if unread is not None:
            unread(
                f"merge-ref-rules\0{repo}\0{cause}",
                f"{repo}: merge-ref trust is off this pass: {default}'s required checks could "
                f"not be read ({cause}); each slot waits for its own checks",
            )
        return True
    if names and report is not None:
        report(
            f"merge-ref-required\0{repo}",
            f"{repo}: merge-ref trust is off: {default} requires {', '.join(sorted(names))} on "
            "the pushed commit under `queue.land: push`, so each slot waits for its own checks",
        )
    return bool(names)


def read_proven_slots(
    client: ProvingForge,
    checkout: Checkout,
    repo: str,
    record: QueueRecord,
    required: Sequence[str],
    *,
    default_now: str,
    default_branch: str,
    pr_of: PrOf,
    now: datetime,
    wait_minutes: int,
    trust_merge_ref: bool,
    report: Callable[[str, str], Any] | None = None,
    rerun: RerunRead | None = None,
    timeout: TimeoutRead | None = None,
    waits: list[QueueWaitEvent] | None = None,
) -> tuple[dict[str, SlotCheck], list[str], list[QueueTrustedEvent]]:
    """`read_slots` of *record* with *rerun*, *timeout* and *waits*, and with
    `merge_ref_prover` as its *prove* (R8, R9) when the repo's `queue.trust_merge_ref` is on
    (R8e), with no *prove* otherwise: the verdicts, the Needs, and the `queue_trusted` event of
    each new proof (R10), at *now*."""
    prove = merge_ref_prover(client, checkout, repo, record, required,
                             default_now=default_now, default_branch=default_branch,
                             pr_of=pr_of, report=report) if trust_merge_ref else None  # fmt: skip
    read, needs, proofs = read_slots(client, repo, record, required, now=now,
                                     wait_minutes=wait_minutes, prove=prove,
                                     rerun=rerun, timeout=timeout, waits=waits)  # fmt: skip
    return read, needs, trust_events(record, proofs, now)


def record_trusted(
    trusted: Iterable[tuple[str, QueueTrustedEvent]],
    *,
    yes: bool,
    writer_of: Callable[[str], Callable[[QueueTrustedEvent], Any]],
    say: Callable[[str], Any],
) -> None:
    """Record each `(repo, queue_trusted event)` through *writer_of(repo)* under *yes* only,
    then say its line either way (R10): the driver's step after the snapshot read."""
    for repo, event in trusted:
        if yes:
            writer_of(repo)(event)
        say(trust_line(repo, event, recorded=yes))


# ------------------------------------------------------------------ post_merge (R33)


def last_landing(record: QueueRecord) -> QueueLandEvent | None:
    return next((e for e in reversed(record.events) if isinstance(e, QueueLandEvent)), None)


def post_merge_owed(record: QueueRecord, batches: Iterable[Batch]) -> tuple[str, ...]:
    """R33: the batches of *record*'s last landing with no `post_merge` recorded since it;
    while any is, `post_merge` runs (once, for the whole landing) and nothing more lands."""
    land = last_landing(record)
    if land is None:
        return ()
    by_id = {b.id: b for b in batches}
    owed: list[str] = []
    for ref in land.entries:
        batch = by_id.get(ref.batch or "")
        if batch is None:
            continue
        if not any(isinstance(e, PostMergeEvent) and e.at >= land.at for e in batch.events):
            owed.append(batch.id)
    return tuple(owed)


# ------------------------------------------------------------------ the executor (§A)


class QueueWriter(Protocol):
    """Appends *event* to this scope's current queue record of the repo, through the one
    judgements writer; with no current record, an event given a *base* starts one there
    (gates-and-queue R28; R24)."""

    def __call__(self, event: QueueEvent, *, base: str = "") -> None: ...


@dataclass
class QueuePorts:
    """What the executor acts through: the repo's clone and forge client, its merge method
    and version block, the queue's config, a scratch directory under the state directory,
    the one writer, each entry as it is built now (*entry_of*) and its PR (*pr_of*:
    number and head ref), the repo's `post_merge` for a landing (None: none; it returns
    the failure, None on success, and records `post_merge` on every batch), and the
    hand-back of an ejected entry (its line)."""

    checkout: Checkout
    client: Any
    repo: str
    scope: str
    default: str
    method: Method
    version: VersionBlock | None
    config: QueueConfig
    scratch: Path
    record: QueueWriter
    entry_of: Callable[[str], EntryInput | None]
    pr_of: PrOf
    post_merge: Callable[[tuple[str, ...]], str | None] | None = None
    hand_back: Callable[[QueueAction], str] | None = None
    # Called with a conflict or red eject whose decision is not `skip`, BEFORE `queue_eject`
    # is recorded: the command writes `handback_owed`, so a hand-back that fails is retried
    # each pass (spec 2026-11-30-batch-driver-truth R8).
    owe: Callable[[QueueAction], None] | None = None
    # Called with each landing that succeeded, before the read-back (R32): the command
    # records what a landed non-batch entry owes (an archive PR's `archived`), since a PR
    # attributed by its files alone is not found again once it is no open PR.
    landed: Callable[[Sequence[Landing]], None] | None = None
    now: Callable[[], datetime] = _utcnow
    # The repo's `mirrors:` and `generated:` (spec 2026-11-24-ci-economy R8-R11): a
    # combination's generated-file conflicts are regenerated rather than handed back.
    mirrors: tuple[tuple[str, ...], ...] = ()
    generated: tuple[str, ...] = ()
    # gates-and-queue R34a: the drive lease read again just before each landing (`LeaseCheck`);
    # None only where no driver runs (a test of the executor alone)
    lease: LeaseCheck | None = None
    # Pauses between a landing's read-backs (R4); tests pass a recorder, or replace
    # `read_back_pause` for a driver they cannot reach.
    sleep: Callable[[float], None] = field(default_factory=lambda: read_back_pause)
    # queue-overlap-authority R5, R8: a `queue-trial`'s merge of its head onto its target in a
    # scratch worktree (`fr.triage.queue_trial`): the paths left conflicted, a `TrialFailed`
    # naming the cause when git failed. None (no port): no trial runs.
    trial: Callable[[QueueAction], tuple[str, ...] | TrialFailed] | None = None
    # The (entry, head) pairs whose failed trial was said already: a warning, kept by the
    # driver across passes (it moves no decision, so it is no queue fact).
    warned: set[tuple[str, str]] = field(default_factory=set)
    # gates-and-queue R35a, R56: under `queue.release: train`, how each slot gets its release
    # commit; None: the queue makes no release
    release: ReleaseRun | None = None
    # super-fr#1816: starts a `queue-rerun`'s failed jobs again; whether any started. What it
    # keeps across passes is the driver's `RerunMemo`, as for a batch PR's re-run
    rerun: Callable[[QueueAction], bool] | None = None
    # repo -> the build it is refused, kept by the driver across passes: it moves no decision,
    # and asks for the operator once it lasted (`fr.triage.wave_queue.RefusedBuild`)
    refused: dict[str, RefusedBuild] = field(default_factory=dict)


class QueueExecutor:
    """Executes one repo's `QueuePlan` (§A). It keeps nothing a later decision reads (spec
    2026-12-09-gates-and-queue R34): a conflict met building an entry, a trial's result, when
    a landing began to wait on a check, a landing read back merged and each slot's lease are
    events of the queue record, written before the executor acts on them and folded back from
    the records (`fr.triage.queue_facts`, `slot_leases`). A driver that builds a new executor
    each pass decides as one that keeps it."""

    def __init__(self, ports: QueuePorts) -> None:
        from fr.triage.config_trust import queue_guard

        self.ports = ports
        self._owner_config = queue_guard(ports.repo)
        # review p2-r3: the lines of this `execute` that moved nothing (a trial's): they never
        # make a pass count as having acted
        self.quiet: set[str] = set()
        # #2181: what this `execute` left of a release-only train, which the plan, made before
        # the release program was asked, could not count: one in CI, or one that may be owed
        # and could not be built
        self.release_left: Literal["", "built", "unbuilt"] = ""
        # review d-r8: this `execute` stopped at a landing it could not prove, so what the plan
        # says of the entries behind it (an eject, say) did not happen
        self.cut_short = False
        # rebuilt from the records at the start of each `execute`, kept current as it writes
        self._leases: dict[int, str | None] = {}
        self._tried: set[tuple[str, str]] = set()
        self._waits: dict[str, datetime] = {}
        self.build_tried = False  # whether this `execute` tried to build a slot

    # ---------------------------------------------------------- resumption (R24)

    def _authorize(self) -> None:
        if self._owner_config is not None:
            from fr.triage.config_trust import recheck_queue

            recheck_queue(self._owner_config, self.ports.checkout.path)

    def _before_landing(self) -> None:
        self._authorize()
        if self.ports.lease is not None:
            self.ports.lease()

    def main_now(self) -> str:
        return self.ports.checkout.remote_sha(f"refs/heads/{self.ports.default}") or ""

    def resume(self, record: QueueRecord | None, history: Sequence[QueueRecord] = ()) -> list[str]:
        """R24: finish what a driver killed mid-pass left, from the events and the forge.
        A landing made but not recorded is recorded, never made again: under `land: push`
        a recorded combination that is an ancestor of `main` (a foreign move since it
        included), under `land: merge` the front entries whose PRs the forge reads
        `MERGED`. Otherwise a combination recorded but not pushed to its slot is pushed
        now, leased on what the slot held before it (*history*: this scope's records of
        the repo, oldest first; default *record* alone); a lost lease is recorded, never
        overwritten."""
        if record is None or not record.events:
            return []
        try:
            self._authorize()
        except TriageError as exc:
            return [f"queue-held {self.ports.repo}: {exc}"]
        lines = self._resume_landing(record)
        if lines:
            return lines
        p, rep = self.ports, replay(record)
        records = list(history) or [record]
        for c in [*rep.combos.values(), *([rep.release_train] if rep.release_train else [])]:
            ref = slot_ref(p.scope, c.slot)
            try:
                held = p.checkout.remote_sha(ref)
            except GitError as exc:  # said for this slot: what the others got is kept
                lines.append(f"queue-build {p.repo}: slot {c.slot} could not be read: {exc}")
                continue
            if held == c.tip:
                continue
            if not p.checkout.has_commit(c.tip):
                # l-errors-r9: a combination this clone never had (another host built it):
                # fetch the slot; still missing, it is built again, with no check read on it
                try:
                    p.checkout.fetch_remote_ref(ref)
                except GitError:
                    pass
                if not p.checkout.has_commit(c.tip):
                    p.record(QueueSlotLostEvent(kind="queue_slot_lost", at=p.now(), slot=c.slot,
                                                sha=c.tip, found=held))  # fmt: skip
                    lines.append(
                        f"queue-build {p.repo}: slot {c.slot}'s recorded combination "
                        f"{c.sha[:12]} is not in this clone or on the remote: the slot is "
                        "built again"
                    )
                    continue
            try:
                p.checkout.push_leased([(c.tip, ref)], {ref: _lease_before(records, c)},
                                       atomic=False)  # fmt: skip
            except LeaseLostError:
                lines.append(self._slot_lost(c.slot, c.tip, "before the driver re-pushed it"))
                continue
            except GitError as exc:
                lines.append(f"queue-build {p.repo}: slot {c.slot} was not re-pushed: {exc}")
                continue
            p.record(QueueWaitEvent(kind="queue_wait", at=p.now(), sha=PUSHED + c.tip))
            lines.append(f"queue-build {p.repo}: slot {c.slot} re-pushed at {c.tip[:12]} "
                         "(recorded, but its push had not gone through)")  # fmt: skip
        return lines

    def _resume_landing(self, record: QueueRecord) -> list[str]:
        """The landing a killed driver made and never recorded, recorded now (R24)."""
        p, rep = self.ports, replay(record)
        main = self.main_now()
        if main and main != rep.base and rep.release_train is not None and p.config.land == "push":
            return self._resume_release(rep.release_train.tip)
        if not main or main == rep.base or not rep.combos:
            return []
        if p.config.land == "merge":
            return self._resume_merged(record, rep.combos.values())
        p.checkout.refresh_remote_branch(p.default)
        at = f"origin/{p.default}"
        landed = [
            c for c in rep.combos.values()
            if p.checkout.has_commit(c.sha) and p.checkout.is_ancestor(c.sha, at)
            and not (p.checkout.has_commit(rep.base) and p.checkout.is_ancestor(c.sha, rep.base))
        ]  # fmt: skip
        if not landed:
            return []
        combo = max(landed, key=lambda c: len(c.chain))
        # R35a: a train lands its release commit; the combination alone when it did not
        at_sha = combo.tip if p.checkout.has_commit(combo.tip) and p.checkout.is_ancestor(
            combo.tip, at) else combo.sha  # fmt: skip
        self._record_landing(record, combo.chain, at_sha)
        moved = "" if at_sha == main else f"; {p.default} has moved on to {main[:12]} since"
        return [f"queue-land {p.repo}: {', '.join(combo.chain)} had landed at {at_sha[:12]} "
                f"before the driver stopped: recorded, not pushed again{moved}"]  # fmt: skip

    def _resume_release(self, tip: str) -> list[str]:
        """R52, R24: a release-only train's landing made and never recorded, recorded now."""
        p = self.ports
        p.checkout.refresh_remote_branch(p.default)
        if not (p.checkout.has_commit(tip) and p.checkout.is_ancestor(tip, f"origin/{p.default}")):
            return []
        p.record(QueueLandEvent(kind="queue_land", at=p.now(), main=tip, entries=[]))
        return [f"queue-land {p.repo}: the release commit {tip[:12]} had landed before the "
                "driver stopped: recorded, not pushed again"]  # fmt: skip

    def _resume_merged(self, record: QueueRecord, combos: Iterable[Any]) -> list[str]:
        """`land: merge` (R11): the front entries of the deepest combination whose PRs the
        forge reads `MERGED` landed before the driver stopped. Recorded at the `main` the
        forge left; a tree that is not the tested one for that prefix stops the queue."""
        p = self.ports
        deepest = max(combos, key=lambda c: len(c.chain))
        merged: list[str] = []
        refs = _refs(record)
        for key in deepest.chain:
            ref = refs.get(key)
            number = (ref.pr if ref else None) or (p.pr_of(key) or (None, ""))[0]
            try:
                state = p.client.pr_view(p.repo, number).get("state") if number else None
            except FORGE_ERRORS as exc:
                # l-errors-r8: unread is no "not merged": nothing is recorded on a shorter
                # prefix; resume stops this pass and reads again
                return [f"queue-land {p.repo}: could not read whether {key} merged ({exc}); "
                        "resume waits for a later pass"]  # fmt: skip
            if state != "MERGED":
                break
            merged.append(key)
        if not merged:
            return []
        p.checkout.refresh_remote_branch(p.default)
        main = p.checkout.rev_parse(f"origin/{p.default}")
        self._record_landing(record, tuple(merged), main)
        lines = [f"queue-land {p.repo}: {', '.join(merged)} had merged through the forge "
                 f"before the driver stopped: recorded at {main[:12]}"]  # fmt: skip
        tested = next((c for c in combos if c.chain == tuple(merged)), None)
        if tested is None or p.checkout.tree_of(main) != p.checkout.tree_of(tested.sha):
            detail = (
                f"{p.default}'s tree after the forge merges ({main[:12]}) is not the tested "
                "combination's for what merged before the driver stopped; the queue stops "
                "and lands nothing more"
            )
            self._halt("stopped", detail, main)
            lines.append(f"queue-land {p.repo}: stopped: {detail}")
        return lines

    def _record_landing(self, record: QueueRecord, chain: Sequence[str], main: str) -> None:
        refs = _refs(record)
        entries = [refs.get(k) or QueueEntryRef(batch=k) for k in chain]
        self.ports.record(
            QueueLandEvent(kind="queue_land", at=self.ports.now(), main=main, entries=entries)
        )

    def _halt(
        self, state: Literal["held", "stopped"], detail: str, main: str = "", *,
        refused: bool = False,
    ) -> None:  # fmt: skip
        """R11, R22, R34: the queue lands nothing more until the operator acts
        (`fr.triage.wave_queue.live_halt` reads it back). A *refused* push holds until the
        operator's retry, whatever `main` does (gates-and-queue R35d)."""
        p = self.ports
        try:
            at = main or self.main_now() or None
        except GitError:  # l-errors-r3: the halt is recorded all the same, without a main
            at = None
        p.record(QueueHaltEvent(kind="queue_halt", at=p.now(), state=state, detail=detail,
                                land=p.config.land, main=at, refused=refused))  # fmt: skip

    def _slot_lost(self, slot: int, sha: str, when: str) -> str:
        """R4: another writer moved slot *slot*: recorded with what it holds now, so the
        combination is built again leased on it and never re-pushed over it."""
        p = self.ports
        unread = False
        try:
            found = p.checkout.remote_sha(slot_ref(p.scope, slot))
        except GitError:  # l-errors-r3: recorded all the same; the lease is not guessed
            found, unread = None, True
        p.record(QueueSlotLostEvent(kind="queue_slot_lost", at=p.now(), slot=slot, sha=sha,
                                    found=found))  # fmt: skip
        if not unread:
            self._leases[slot] = found
        return (
            f"queue-build {p.repo}: slot {slot} was moved by another writer {when} (it holds "
            f"{(found or 'nothing')[:12]}, not {sha[:12]}): not overwritten; its combination "
            "is built again"
        )

    # ---------------------------------------------------------- gating (R33, R35)

    def gate(
        self, plan: QueuePlan, record: QueueRecord | None, batches: Iterable[Batch]
    ) -> QueuePlan:
        """Before any landing: the last landing's `post_merge`, run once if it is owed
        (R33), and its PRs read back from the forge (R35). Either one unfinished pauses
        the landings with a Need. The read-back runs every pass, whether anything lands or
        not, until the landing's PRs all read merged (l-errors-r3): with nothing landing,
        a PR still unmerged is a Need that names the forge-side remedy without pausing
        anything."""
        if record is None:
            return plan
        p = self.ports
        lands = any(a.kind == "queue-land" for a in plan.actions)
        owed = post_merge_owed(record, batches) if p.post_merge is not None else ()
        if owed and p.post_merge is not None:
            failed = p.post_merge(owed)
            if failed is not None:
                return pause_landings(
                    plan,
                    f"post_merge failed after the landing of "
                    f"{', '.join(owed)}: {failed}; it runs again on a later pass",
                )
        land = last_landing(record)
        if land is None or read_back_done(record, land):
            return plan
        found = [ref.pr or (p.pr_of(entry_key(ref)) or (0, ""))[0] for ref in land.entries]
        numbers = [n for n in found if n]
        unmerged, unread = read_back_split(p.client, p.repo, numbers)
        reason: str | None = None
        if unread:  # l-errors-r7: a failed read is no verdict on the merge
            why = "; ".join(f"#{n}: {w}" for n, w in sorted(unread.items()))
            reason = (f"cannot read whether the queue's last landing merged ({why}); read "
                      "again on a later pass")  # fmt: skip
        elif unmerged:
            prs = ", ".join(f"#{n}" for n in unmerged)
            reason = (f"the forge did not mark {prs} merged after the queue landed it; check "
                      "the PR (on Gitea, enable \"autodetect manual merge\")")  # fmt: skip
        else:  # R34: recorded, so no later pass reads it back again
            p.record(QueueMergedEvent(kind="queue_merged", at=p.now(), main=land.main))
            return plan
        if lands:
            return pause_landings(plan, reason)
        need = QueueAction("queue-need", plan.repo, f"{plan.repo}: {reason}")
        return replace(plan, actions=(*plan.actions, need))

    # ---------------------------------------------------------- executing (§C, §D)

    def execute(
        self, plan: QueuePlan, record: QueueRecord | None, history: Sequence[QueueRecord] = ()
    ) -> list[str]:
        """Run *plan*'s writes in order, one line each. *history* is this scope's records of
        the repo, oldest first (default *record* alone): each slot push is leased on the sha
        they last record for it (R4)."""
        records = list(history) or ([record] if record else [])
        self._leases = slot_leases(records)
        self._tried, self._waits = tried(records), check_waits(records)
        self.quiet = set()
        self.release_left = ""
        self.cut_short = False
        self.build_tried = False
        lines: list[str] = []
        landed: str | None = None
        failed_tip: str | None = None
        opened: str | None = None  # the base of a train this pass closed (R35b)
        rebuilt = False  # R53a: the landing slot's release changed, so its train ended
        for action in plan.actions:
            line = f"{action.kind} {action.repo}: {action.detail}"
            if action.kind in ("queue-held", "queue-need", "queue-warn"):
                continue
            try:
                self._authorize()
            except TriageError as exc:
                held = f"queue-held {action.repo}: {exc}"
                self.quiet.add(held)
                lines.append(held)
                if any(a.kind == "queue-release-train" for a in plan.actions):
                    self.release_left = "unbuilt"
                break
            if action.kind == "queue-train":  # gates-and-queue R35b: the train is the queue's
                members = [ref_of(k, record) for k in action.entries]
                event = QueueTrainOpenEvent(kind="train_open", at=self.ports.now(),
                                            base=action.base, members=members)  # fmt: skip
                self.ports.record(event, base=action.base)
                opened = action.base
                lines.append(f"{line}: closed")
            elif action.kind == "queue-train-end":
                if rebuilt:  # R53a: ended already, to be built again
                    continue
                if failed_tip is not None:  # its landing did not land: the train goes on
                    lines.append(f"{line}: not ended, its landing did not land")
                    continue
                self.ports.record(QueueTrainEndEvent(
                    kind="train_end", at=self.ports.now(), detail=action.detail,
                    release_fault=action.release_fault, checks=list(action.checks)))  # fmt: skip
                lines.append(f"{line}: ended")
            elif action.kind == "queue-release-block":  # R53
                self.ports.record(QueueReleaseBlockedEvent(
                    kind="release_blocked", at=self.ports.now(), version=action.version,
                    checks=list(action.checks)))  # fmt: skip
                lines.append(f"{line}: blocked until `fr triage queue release --retry`")
            elif action.kind == "queue-release-train":  # R52
                said = self._build_said(self._release_train(action, record))
                lines.append(f"{line}: {said}")
                if said.startswith("no release"):
                    self.quiet.add(lines[-1])
                else:
                    self.release_left = "built" if said.startswith("built") else "unbuilt"
            elif action.kind in ("queue-build", "queue-rebuild"):
                if failed_tip is not None and action.base == failed_tip:
                    lines.append(f"{line}: not built, the landing it builds on did not land")
                    continue
                # gates-and-queue R28: with no current record, the first build starts one on
                # the base it builds on (the default branch as the planner read it)
                queue_base = action.base if action.kind == "queue-rebuild" or record is None \
                    else (opened or landed or replay(record).base)  # fmt: skip
                lines.append(f"{line}: {self._build_said(self._build(action, queue_base, record))}")
            elif action.kind == "queue-land" and record is not None:
                unproven = changed = ""
                try:
                    if why := self._trees_unproven(action, record):
                        unproven = ("the combination could not be made again to check its tree "
                                    f"({why})")  # fmt: skip
                    else:
                        changed = self._release_changed(action, record)
                except ReleaseUnreadError as exc:
                    unproven = f"its release could not be made again to check it ({exc})"
                except MergeStopError as exc:  # a planted commit: halt, land nothing
                    # The train ends too, and first: a retry that kept its commits would halt
                    # on them again. The rest of the plan judged slots built on them (d-r5).
                    self.ports.record(QueueTrainEndEvent(
                        kind="train_end", at=self.ports.now(),
                        detail=f"not landed: {exc}"))  # fmt: skip
                    self._halt("held", f"not landed: {exc}", replay(record).base)
                    lines.append(f"{line}: held: {exc}")
                    self.cut_short = True
                    break
                if unproven:  # nor is anything behind it judged until this one is
                    result = LandResult("wait", detail=unproven)
                    said = self._landed_said(action, result, [], wait=PROOF + action.sha)
                    lines.append(f"{line}: {said}")
                    if said.startswith("waiting"):
                        self.quiet.add(lines[-1])
                    self.cut_short = True
                    break
                if self._waits.pop(PROOF + action.sha, None) is not None:  # proven after all
                    self.ports.record(QueueWaitEvent(kind="queue_wait", at=self.ports.now(),
                                                     sha=PROVEN + action.sha))  # fmt: skip
                if changed:  # R53a
                    self.ports.record(QueueTrainEndEvent(
                        kind="train_end", at=self.ports.now(),
                        detail=f"not landed: the release changed: {changed}"))  # fmt: skip
                    failed_tip, rebuilt = action.sha, True
                    lines.append(f"{line}: not landed, the release changed ({changed}): the "
                                 "train is built again")  # fmt: skip
                    continue
                outcome, said = self._land(action, record)
                if outcome.outcome == "landed":
                    landed = outcome.main
                else:
                    failed_tip = action.sha
                lines.append(f"{line}: {said}")
            elif action.kind == "queue-eject":
                lines.append(f"{line}: {self._eject(action, record)}")
            elif action.kind == "queue-rerun":  # super-fr#1816
                if (asked := RERUN + action.sha) not in self._waits:  # bounds it (`read_slots`)
                    self._waits[asked] = self.ports.now()
                    self.ports.record(QueueWaitEvent(kind="queue_wait", at=self._waits[asked],
                                                     sha=asked))  # fmt: skip
                started = self.ports.rerun is not None and self.ports.rerun(action)
                lines.append(f"{line}: {'re-ran' if started else 'not re-run'}")
                if not started:
                    self.quiet.add(lines[-1])
            elif action.kind in ("queue-timeout-retry", "queue-timeout-hold"):  # ci-reliability
                if failed_tip is not None:  # the landing ahead of it did not land: next pass
                    lines.append(f"{line}: not done, the landing ahead did not land")
                    continue
                said, moved = timeout_act(self.ports, action, record)
                lines.append(f"{line}: {said}")
                if not moved:
                    self.quiet.add(lines[-1])
            elif action.kind == "queue-trial":  # queue-overlap-authority R5, R8
                if said := self._trial(action):
                    lines.append(f"{line}: {said}")
                    self.quiet.add(lines[-1])
            elif action.kind in ("queue-reissue", "queue-carry"):  # wave-queue-gaps R2, R4
                try:
                    said = self.ports.hand_back(action) if self.ports.hand_back else "no hand-back"
                except PolicyUnreadError as exc:  # handback-test-policy R6: planned again
                    cause = (action.batch, f"policy\0{action.head}\0{exc.cause}")
                    if cause not in self.ports.warned:  # said once per head and reason
                        self.ports.warned.add(cause)
                        lines.append(f"{line}: {held_handback(exc)}")
                        self.quiet.add(lines[-1])  # nothing sent or recorded: no act
                    continue
                lines.append(f"{line}: {said}")
        return lines

    def _build_said(self, said: str) -> str:
        """*said*, what trying a build came to. Why it was refused is kept, dated by the first
        refusal since the last build that was not, whatever the causes between."""
        self.build_tried = True
        refused, repo = self.ports.refused, self.ports.repo
        if not said.startswith("not built: "):
            refused.pop(repo, None)
            return said
        why = said.removeprefix("not built: ").removeprefix("not built: ")
        since = refused[repo].since if repo in refused else self.ports.now()
        refused[repo] = RefusedBuild(safe_reason(why, 1000), since)
        return said

    def _trial(self, action: QueueAction) -> str:
        """R5, R8: run *action*'s trial once per (head, target) and keep its result. A trial
        git could not run keeps nothing and holds nothing: said once per (entry, head)."""
        p = self.ports
        if p.trial is None or (action.head, action.base) in self._tried:
            return ""
        paths = p.trial(action)
        if not isinstance(paths, TrialFailed):  # a failed one is tried again (review p2-r4)
            # R34: the result is the queue's, read back by the next pass's planner
            event = QueueTrialEvent(
                kind="queue_trial",
                at=p.now(),
                entry=ref_of(action.batch, None),
                head=action.head,
                target=action.base,
                paths=list(paths),
            )
            p.record(event, base=action.base)
            self._tried.add((action.head, action.base))
            return (f"conflicts in {', '.join(paths)}: judged on the next pass while its head "
                    "and target hold" if paths
                    else "clean: it waits for its build")  # fmt: skip
        if (action.batch, action.head) in p.warned:  # a warning, said once per driver
            return ""
        p.warned.add((action.batch, action.head))
        return (f"the trial could not run ({paths.reason}): {action.batch} "
                "waits as if it were clean")  # fmt: skip

    def _build(self, action: QueueAction, queue_base: str, record: QueueRecord | None) -> str:
        p = self.ports
        inputs = [p.entry_of(k) for k in action.entries]
        if any(i is None for i in inputs):
            return "not built: an entry's PR is not readable now"
        ahead: list[EntryInput] = []
        release = None if action.no_release else p.release  # R53: blocked, or a retest

        def record_built(event: QueueBuiltEvent) -> None:
            if action.retest_of is not None and entry_key(event.entry) == action.fresh_entry:
                event = event.model_copy(update={"retest_of": action.retest_of,
                                                 "retest_checks": list(action.checks)})  # fmt: skip
            p.record(event, base=queue_base)

        if release is not None and action.base != queue_base:
            # review p9-r1: a slot built on a standing combination (the partial build, R13's
            # rebuild of a red slot) releases for the whole chain, read from the records
            combo = next((c for c in replay(record).combos.values() if c.sha == action.base),
                         None) if record is not None else None  # fmt: skip
            chain = [p.entry_of(k) for k in combo.chain] if combo is not None else [None]
            if any(i is None for i in chain):
                return "not built: the entries its base combination holds cannot be told"
            ahead = [i for i in chain if i is not None]
        try:
            built = build(
                p.checkout, action.base, [i for i in inputs if i is not None], p.method,
                p.version, scope=p.scope, slots=action.slots, scratch=p.scratch,
                queue_base=queue_base, record=record_built, now=p.now,
                leases=dict(self._leases),
                regen=Regen(mirrors=p.mirrors, generated=p.generated), release=release,
                ahead=ahead,
            )  # fmt: skip
        except MergeConflictError as exc:
            dropped = "rebase would drop" in str(exc) or isinstance(exc, MirrorFailedError)
            # R34: recorded, so the next pass's planner ejects it (R6) whichever process runs it
            p.record(QueueConflictEvent(kind="queue_conflict", at=p.now(),
                                        entry=ref_of(exc.batch, None), head=exc.head,
                                        paths=list(exc.paths), onto=exc.onto or "",
                                        detail=str(exc) if dropped else ""),
                     base=queue_base)  # fmt: skip
            if dropped:
                return f"{exc}: it leaves the queue"
            return f"{exc.batch} conflicts in {', '.join(exc.paths)}: it leaves the queue"
        except SlotLostError as exc:
            self._leases.update({b.slot: b.tip for b in exc.built})
            return self._slot_lost(exc.slot, exc.sha, "since the queue last pushed it")
        except (MergeStopError, GitError) as exc:
            return f"not built: {exc}"
        for b in built:
            self._leases[b.slot] = b.tip
        return "built " + ", ".join(
            f"slot-{b.slot} {b.sha[:12]}"
            + (f" + release {b.release.version} {b.release.sha[:12]}" if b.release else "")
            for b in built
        )

    def _land(self, action: QueueAction, record: QueueRecord) -> tuple[LandResult, str]:
        p = self.ports
        lease = self._before_landing if self._owner_config is not None else p.lease
        if action.reason == "release":  # R52: a release-only train
            from fr.triage.queue_release_exec import land_release

            result = land_release(p.checkout, default=p.default, base=replay(record).base,
                                  release=action.sha, lease=lease,
                                  record=p.record, now=p.now)  # fmt: skip
            return result, self._landed_said(action, result, [])
        landings = landings_from(record, action.sha, p.pr_of)
        if not landings:
            return LandResult("stopped"), "not landed: an entry's PR is not readable now"
        if p.config.land == "merge":
            result = land_merge(
                p.client,
                p.checkout,
                p.repo,
                default=p.default,
                tip=action.sha,
                landings=landings,
                method=p.method,
                record=p.record,
                now=p.now,
                lease=lease,
            )
        else:
            rep = replay(record)
            combo = next((c for c in rep.combos.values() if c.sha == action.sha), None)
            result = land_push(
                p.checkout,
                default=p.default,
                base=rep.base,
                landings=landings,
                method=p.method,
                record=p.record,
                now=p.now,
                lease=lease,
                release=combo.release if combo is not None else None,
            )
        return result, self._landed_said(action, result, landings)

    def _landed_said(
        self, action: QueueAction, result: LandResult, landings: Sequence[Landing], *,
        wait: str = "",
    ) -> str:  # fmt: skip
        """What a landing did, its waits and halts recorded (R34), its read-back done. *wait*
        names the clock a `wait` runs on (`check_waits`; default: the push of *action*'s sha)."""
        p, wait = self.ports, wait or action.sha
        if result.outcome == "lease":
            return "a lease failed: nothing landed, a later pass rebuilds the queue"
        if result.outcome == "transient":  # l-errors-r1: no halt, the next pass tries again
            return f"warning: {result.detail}; nothing recorded, tried again on a later pass"
        if result.outcome == "wait":  # gh#1905: no halt, the next pass tries again
            since = self._waits.get(wait)
            if since is None:  # R34: when it began to wait is the queue's, not this process's
                since = self._waits[wait] = p.now()
                p.record(QueueWaitEvent(kind="queue_wait", at=since, sha=wait))
            limit = p.config.check_wait_minutes
            if p.now() - since < timedelta(minutes=limit):
                return f"waiting: {result.detail}; tried again on a later pass"
            # review d-r2: a check that never reports on the pushed commit is the operator's
            self._waits.clear()
            detail = f"{result.detail}, after {limit} minutes of tries (`queue.check_wait_minutes`)"
            self._halt("held", detail)
            return f"held: {detail}"
        if result.outcome in ("landed", "held", "stopped"):
            self._waits.clear()  # a landing or a halt ends every wait (`check_waits`)
        if result.outcome == "held" or result.outcome == "stopped":
            # R11, R22, R34: recorded, so the next pass lands nothing and says so as a Need
            self._halt(result.outcome, result.detail, result.main, refused=result.refused)
            return f"{result.outcome}: {result.detail}"
        said = f"landed at {result.main[:12]}"
        if not landings:  # R52: a release commit alone lands no PR
            return said
        if p.landed is not None:
            p.landed(landings)
        keys = tuple(x.key for x in landings if x.ref.batch is not None)
        if p.post_merge is not None and keys:  # R33: once per landing, right after it
            failed = p.post_merge(keys)
            said += "; post_merge ran" if failed is None else f"; post_merge failed: {failed}"
        unmerged, unread = settled_read_back(
            p.client, p.repo, [x.pr for x in landings], sleep=p.sleep
        )
        if unmerged:
            said += (
                "; " + ", ".join(f"#{n}" for n in unmerged)
                + " not yet marked merged (read again on a later pass)"
            )  # fmt: skip
        if unread:
            said += (
                "; could not read " + ", ".join(f"#{n}" for n in sorted(unread)) + " (read "
                "again on a later pass)"
            )
        return said

    def _release_train(self, action: QueueAction, record: QueueRecord | None) -> str:
        """R52: a release-only train on *action*'s base, when the program says one is owed (or
        the operator asked for its number); slot 1 holds it."""
        from fr.triage import queue_release_exec as qre

        p = self.ports
        if p.release is None:
            return "no release: the queue makes none (`queue.release` is not `train`)"
        if not action.version:  # p10-r7: a landed release waiting for its tag is not owed
            try:
                pending = qre.waits_for_tag(p.checkout, action.base)
            except GitError as exc:
                return f"not built: {exc}"
            if pending:
                return f"no release is owed: {pending}"
        try:
            release = qre.build_release_train(
                p.checkout, action.base, scope=p.scope, scratch=p.scratch, run=p.release,
                slot=1, lease=self._leases.get(1), now=p.now,
                record=lambda e: p.record(e, base=action.base), version=action.version or None,
            )  # fmt: skip
        except SlotLostError as exc:
            return self._slot_lost(exc.slot, exc.sha, "before the release train was pushed")
        except (MergeStopError, GitError) as exc:
            if action.version and isinstance(exc, ReleaseAnswerError):
                # p10-r1: a refused ask is durable, so PR trains go on
                return self._ask_refused(action, str(exc))
            return f"not built: {exc}"  # an ask stands, and the next pass tries again
        if release is None:
            if action.version:
                return self._ask_refused(action, "the release program made no release")
            return "no release is owed for main as it stands"
        self._leases[1] = release.sha
        return f"built slot-1 release {release.version} {release.sha[:12]}"

    def _ask_refused(self, action: QueueAction, reason: str) -> str:
        """p10-r1: record that the asked release *action.version* was refused, and why."""
        from fr.triage.model import QueueReleaseRefusedEvent

        p = self.ports
        p.record(QueueReleaseRefusedEvent(kind="release_refused", at=p.now(),
                                          version=action.version, reason=reason),
                 base=action.base)  # fmt: skip
        return f"refused: the asked release {action.version}: {reason}"

    def _trees_unproven(self, action: QueueAction, record: QueueRecord) -> str:
        """super-fr#2081: "" once every combination *action* would push has the tree that
        merging its entries makes now (`fr.triage.queue_tree_proof`), or why that could not be
        told this pass. A combination with another tree raises `CombinationTamperedError`.
        Asked only of a merge landed by push: `land_push` refuses any other method, the forge's
        merges are compared with the tested tree after them (R11), and a release-only train
        lands no combination."""
        from fr.triage.queue_tree_proof import ProofUnreadError, prove_trees

        p = self.ports
        if p.config.land != "push" or p.method != "merge" or action.reason == "release":
            return ""
        landings = landings_from(record, action.sha, p.pr_of)
        found = [p.entry_of(x.key) for x in landings]
        entries = [replace(e, head=x.head) for e, x in zip(found, landings, strict=True) if e]
        if not landings or len(entries) < len(landings):
            return "an entry's PR is not readable now"
        try:
            prove_trees(
                p.checkout, replay(record).base, landings, entries, p.version,
                Regen(mirrors=p.mirrors, generated=p.generated),
            )  # fmt: skip
        except (GitError, OSError, ProofUnreadError) as exc:
            return str(exc)
        return ""

    def _release_changed(self, action: QueueAction, record: QueueRecord) -> str:
        """R53a: just before the landing push, the landing slot's release computed again; how
        it differs from the tested one (or from none), "" when it does not. Raises
        `ReleaseUnreadError` when that could not be told this pass."""
        from fr.triage.queue_release_exec import ReleaseTamperedError, release_changed

        p = self.ports
        rep = replay(record)
        alone = action.reason == "release"
        combo = rep.release_train if alone else next(
            (c for c in rep.combos.values() if c.sha == action.sha), None)  # fmt: skip
        if p.release is None or p.config.land != "push":
            # never land a recorded release commit that cannot be made again (security
            # review, phase 10): only a combination that carries none lands here
            if alone or (combo is not None and combo.released is not None):
                raise ReleaseTamperedError(
                    "the record names a release commit, but this queue makes no release it "
                    "could check it against (`queue.release: train` with `queue.land: push`)"
                )
            return ""
        if alone and (combo is None or combo.released is None or combo.tip != action.sha):
            raise ReleaseTamperedError("the release-only train's commit is not the recorded one")
        if combo is None:
            return ""
        left_out = combo.released is None and (
            rep.blocked is not None or any(c.retest_of for c in rep.combos.values()))  # fmt: skip
        upto = [p.entry_of(k) for k in combo.chain]
        if any(i is None for i in upto):
            raise ReleaseUnreadError("an entry's PR is not readable now")
        return release_changed(
            p.checkout, scratch=p.scratch, scope=p.scope, run=p.release, main=rep.base,
            combo_sha=combo.sha, tested=combo.released, upto=[i for i in upto if i is not None],
            at=p.now(), version=rep.asked if alone else None, left_out=left_out,
        )  # fmt: skip

    def _eject(self, action: QueueAction, record: QueueRecord | None) -> str:
        """Record *action*'s ejection; with no current record (a conflict met by the build
        that would have started it), it starts one at the action's base (R28)."""
        p = self.ports
        key = action.entries[0]
        ref = ref_of(key, record)
        reason: Literal["conflict", "red", "operator"] = (
            "conflict" if action.reason == "conflict"
            else "operator" if action.reason == "operator" else "red")  # fmt: skip
        if p.owe is not None and reason != "operator" and action.decision != "skip":
            p.owe(action)  # R8: owed first, so a crash between the two still retries it
        p.record(QueueEjectEvent(kind="queue_eject", at=p.now(), entry=ref, reason=reason,
                                 detail=action.detail, head=action.head or None,
                                 checks=list(action.checks) if reason == "red" else []),
                 base=action.base)  # fmt: skip
        if p.hand_back is None or reason == "operator":  # wave-queue-gaps R12: no hand-back
            return "ejected"
        return f"ejected; {p.hand_back(action)}"
