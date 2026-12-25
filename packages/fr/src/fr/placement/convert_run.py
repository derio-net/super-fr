"""`fr placement convert`: the placement branch of a repository, from the old layout to the
clean one (spec 2026-12-12-fr-branch-layout R14-R18, R23, section E).

`convert` builds the conversion of the remote's tip (`fr.placement.convert`), compares it with
that tip (`fr.placement.convert_check`) and says what it found. With *yes* and no difference it
pushes one commit, whose first parent is the tip it was made of: a plain push, so the remote
takes it only while that tip is still the branch. When the branch moved meanwhile, everything
is done again from the new tip; nothing is ever replayed, for a replay drops a merge.

Until that push nothing but objects is written: no ref, no file of a checkout. So there is
nothing to resume (R23): stopped before its push it left the branch as it was, and after it the
branch is converted.

What this clone has and the remote does not would be left in the old layout, so uncommitted
files and unpushed commits in the shared checkout of the branch refuse it, as do a queue that
is landing and a close-out under way (R18). Another host's are not seen from here: what it
pushes later is folded in by its own fr (R21, `fr.placement.straggler`).

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.view import _git
from fr.git import GitRefusal, remote_default_ref
from fr.git_policy.push import run_git
from fr.placement import convert_check, forms, unconverted
from fr.placement.convert import Built, build
from fr.placement.move import OpenHeads, QueueBusy, _origin_slug
from fr.placement.old_layout import OldLayout
from fr.settings import SettingsError

ATTEMPTS: Final = 3
"""How often the conversion is made again because the branch moved meanwhile."""
REMOTE: Final = "origin"


class ConvertError(SettingsError):
    """The branch was not converted, and why; nothing was pushed."""

    def __init__(self, why: str) -> None:
        super().__init__(forms.plain_lines(why))


@dataclass(frozen=True)
class Place:
    """The placement branch of a checkout: where it is pushed, and this clone's copy of it."""

    placement: str
    product: Path
    """The checkout whose default branch says what merged."""
    repo: Path
    """A checkout of the repository that holds the branch."""
    branch: str
    base: str
    """The directory of that branch the placement's root is at; empty for its top."""
    shared: Path
    """The checkout of the branch that every session here shares; it may not exist yet."""
    name: str

    @property
    def ref(self) -> str:
        return f"refs/heads/{self.branch}"


def place_of(product: Path) -> Place:
    """The branch that the checkout *product* keeps its artifacts on; nothing is made."""
    from fr.isolation.marker import marker_at
    from fr.placement import quiet, stealth
    from fr.placement.recorded import recorded_checkout

    placement = paths.outside_repo(product)
    if placement is None:
        raise ConvertError(
            "this repository keeps its artifacts on its product branches (placement: repo); "
            "there is no placement branch to convert. `fr placement move --to quiet` makes one"
        )
    if placement == paths.STEALTH:
        found = stealth.marker_tracking(product)
        assert found is not None  # noqa: S101 — its marker is what says stealth
        ref, target = found
        clone = stealth.worktree_path(product, ref)
        if not (clone / ".git").exists():
            raise ConvertError(
                f"the tracking worktree {clone} is gone; re-create it with "
                f"`fr isolation up --stealth {stealth.command_ref(ref.text)}`, then convert"
            )
        return Place(placement, product, clone, ref.branch, target, clone,
                     f"{target}/ of {ref.shown}")  # fmt: skip
    derived = quiet.worktree_path(product)
    shared = recorded_checkout(product, marker_at(product), derived) or derived
    if (shared / ".git").exists() and paths._common_dir(shared) != paths._common_dir(product):
        quiet._check_owner(product, shared)  # another clone's, of the same name: it says so
    return Place(placement, product, product, quiet.QUIET_BRANCH, "", shared,
                 f"{REMOTE}/{quiet.QUIET_BRANCH}")  # fmt: skip


# --- what stands in the way (R18) ---------------------------------------------------------------


def _few(lines: Sequence[str]) -> str:
    more = f"; and {len(lines) - _NAMED} more" if len(lines) > _NAMED else ""
    return "; ".join(forms.plain(line) for line in lines[:_NAMED]) + more


_NAMED: Final = 5


def unpushed(place: Place, tip: str) -> list[str]:
    """What this clone holds of the branch and the remote's *tip* does not: files nobody
    committed and commits nobody pushed, of whichever session, each a line that names them."""
    from fr.placement.quiet import fr_worktree_problem

    out: list[str] = []
    heads = [place.ref]
    if (place.shared / ".git").exists():
        stopped = fr_worktree_problem(place.shared, dirty=False)
        if stopped is not None:
            out.append(stopped)
        told = _git(place.shared, ["status", "--porcelain", "-z", "--untracked-files=all"])
        files = [w for w in told.decode("utf-8", "surrogateescape").split("\0") if w]
        if files:
            out.append(
                f"{place.shared} has uncommitted work of some session ({_few(files)}): commit "
                "and push it, or discard it"
            )
        heads.append(unconverted.commit_of(place.shared, "HEAD"))
    for head in dict.fromkeys(heads):
        commit = unconverted.commit_of(place.repo, head) if head else ""
        if not commit:
            continue
        ahead = _git(place.repo, ["log", "--format=%h %s", f"{tip}..{commit}", "--"])
        commits = ahead.decode("utf-8", "replace").splitlines()
        if commits:
            out.append(
                f"{len(commits)} commit(s) of this clone's `{place.branch}` are not pushed "
                f"({_few(commits)}): run `fr push` in the workspace of each, with the fr that "
                "made them"
            )
            break  # HEAD's are the branch's own
    return out


# --- the remote ---------------------------------------------------------------------------------


def _remote_tip(place: Place) -> str:
    """The commit the remote has the branch at, with its objects fetched and no ref written."""
    asked = run_git(place.repo, ["ls-remote", REMOTE, place.ref])
    if asked.returncode != 0:
        why = (asked.stderr or asked.stdout).strip()
        raise ConvertError(f"{place.name} cannot be read ({why}): nothing was converted")
    lines = (line.partition("\t") for line in asked.stdout.splitlines())
    tip = next((sha for sha, _, ref in lines if ref == place.ref), "")
    if not tip:
        raise ConvertError(
            f"the remote has no branch `{place.branch}`: there is nothing to convert"
        )
    if not unconverted.commit_of(place.repo, tip):
        # an empty refmap: the configured one would move `refs/remotes/...` along
        got = run_git(place.repo, ["fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                                   "--refmap=", REMOTE, place.ref])  # fmt: skip
        if got.returncode != 0 or not unconverted.commit_of(place.repo, tip):
            why = (got.stderr or got.stdout).strip() or f"{tip[:12]} did not arrive"
            raise ConvertError(f"{place.name} cannot be fetched ({why}): nothing was converted")
    return tip


def _push(place: Place, sha: str, tip: str) -> bool:
    """*sha*, which goes on from *tip*, as the branch on the remote: False when the branch is
    no longer at *tip*. One plain push; under stealth through its seam, whose privacy guard is
    held here: the compare-and-swap push itself asks nothing, and a fold may carry what this
    clone never pushed."""
    if place.placement == paths.STEALTH:
        _refuse_visible(place)
        from fr.triage.gitseam import GitError, push_ref_cas, push_verb

        try:
            return push_ref_cas(place.repo, REMOTE, sha, place.ref, expected_old=tip)
        except GitError as e:
            raise ConvertError(
                f"{place.name} {push_verb(e)} the conversion: {str(e).strip()}"
            ) from e
    done = run_git(place.repo, ["push", REMOTE, f"{sha}:{place.ref}"])
    if done.returncode == 0:
        return True
    if _remote_tip(place) != tip:
        return False
    raise ConvertError(
        f"{place.name} refused the conversion: {(done.stderr or done.stdout).strip()}. Nothing "
        "was pushed"
    )


def _refuse_visible(place: Place) -> None:
    """Under stealth, the privacy guard of every push to the tracking repository."""
    if place.placement == paths.STEALTH:
        from fr.placement import stealth

        found = stealth.marker_tracking(place.product)
        assert found is not None  # noqa: S101 — `place_of` read it
        stealth.check_privacy(
            found[0], stealth.origin_url(place.product), target_root=place.product
        )


@contextmanager
def _alone(place: Place) -> Iterator[None]:
    """The shared checkout's lock, where there is one: no session commits or pushes meanwhile."""
    from fr.placement.quiet import fr_worktree_lock

    there = (place.shared / ".git").exists()
    with fr_worktree_lock(place.shared) if there else nullcontext():
        yield


def _catch_up(place: Place) -> None:
    """This clone's copy of the branch, at what was pushed."""
    from fr.placement import quiet, stealth
    from fr.placement.move import paths_cache_reset

    if place.placement == paths.STEALTH:
        found = stealth.marker_tracking(place.product)
        assert found is not None  # noqa: S101
        stealth.sync(place.repo, found[0])
    else:
        run_git(place.repo, ["fetch", "--quiet", "--no-tags", REMOTE,
                             f"+{place.ref}:{paths.MEMORY_REF}"])  # fmt: skip
        if (place.shared / ".git").exists():
            quiet.fast_forward(place.product)
    unconverted.clear()
    paths_cache_reset()


def _caught_up(place: Place, emit: Callable[[str], None]) -> None:
    """`_catch_up`, after a push that landed: what stops it is told, and fails nothing."""
    try:
        _catch_up(place)
    except SettingsError as e:
        emit(f"this clone's own copy of the branch is still behind ({e}); the next fr command "
             "that writes brings it up")  # fmt: skip


def _tell_default(place: Place) -> str:
    """The name of the product's default branch, which says what merged."""
    default = remote_default_ref(place.product)
    if default is None or isinstance(default, GitRefusal):
        raise ConvertError(
            "this clone does not say which branch of the product is its default "
            f"({default or 'no remote names one'}), so fr cannot tell what merged: run "
            "`git remote set-head origin --auto`"
        )
    return default.removeprefix("refs/remotes/").partition("/")[2]


# --- the command --------------------------------------------------------------------------------


def _made(place: Place, tip: str, emit: Callable[[str], None], now: datetime) -> Built:
    """The conversion of *tip*, built and compared, with the report of it; `ConvertError` when
    it says anything otherwise."""
    from fr.placement.merged import merged_features

    default = _tell_default(place)
    old = OldLayout(
        unconverted._copy(place.repo, tip, place.base, tip), None, place.product, place.placement
    )
    merges = {f.feature: f.sha for f in merged_features(old, place.product).features}
    made = build(
        place.repo, tip, base=place.base, product=place.product, merges=merges,
        default_branch=default,
    )  # fmt: skip
    emit(f"{place.name} is at {tip[:12]}, in the old layout; its conversion is {made.sha[:12]}")
    joined = made.joined
    emit(f"  {len(joined.features)} features, made of {_old_directories(old)} directories")
    for old_path in joined.late():
        emit(f"  changed after its merge; the later version goes to after-merge/late/: {old_path}")
    for fid in joined.never_started:
        emit(f"  nobody started it, so it gets no branch and has not merged: {fid}")
    for fid, why in joined.unjudged:
        emit(
            f"  cannot tell whether anyone started it, so it keeps its merge record: {fid} ({why})"
        )
    if made.needs:
        raise ConvertError(
            f"this clone does not hold {len(made.needs)} commit(s) of the product that merge "
            f"records name ({_few([n[:12] for n in made.needs])}), so fr cannot tell what was "
            "there when they merged: run `git fetch origin`"
        )
    checked = convert_check.check(
        place.repo, tip, made, base=place.base, product=place.product,
        placement=place.placement, now=now,
    )  # fmt: skip
    emit("  compared with the old branch: "
         + ", ".join(f"{n} {what}" for what, n in checked.counts.items()))  # fmt: skip
    for line in checked.expected:
        emit(f"  otherwise on purpose: {line}")
    for line in checked.unread:
        emit(f"  not compared, for neither side can be read, for one reason: {line}")
    if checked.problems:
        for line in checked.problems:
            emit(f"  NOT AS BEFORE: {line}")
        raise ConvertError(
            f"the conversion does not say what the branch says, in {len(checked.problems)} "
            "thing(s), named above: nothing was pushed. This is a defect of fr, or a file of the "
            "branch it cannot place: report it, with those lines"
        )
    return made


def _old_directories(old: OldLayout) -> int:
    return len(list(old.features()))


def _tell_prs(place: Place, emit: Callable[[str], None], forge: OpenHeads | None) -> None:
    """The open pull requests, whose CI reads the branch with the fr of their own branch."""
    from fr.placement.move import _forge_open_heads

    slug = _origin_slug(place.product)
    if slug is None:
        emit("open PRs not read: origin is no forge URL")
        return
    try:
        heads = sorted(forge(slug) if forge else _forge_open_heads(place.product, slug))
    except Exception as e:  # noqa: BLE001 — it is only told, and that it is not known is told too
        emit(f"open PRs could not be read ({str(e).strip() or type(e).__name__}): look yourself")
        return
    if heads:
        emit(f"{len(heads)} open PR(s) must merge the default branch before their CI can read "
             f"the converted branch: {', '.join(heads)}")  # fmt: skip


def _folded(place: Place, tip: str, emit: Callable[[str], None], *, yes: bool) -> bool:
    """R21: the old directories that an older fr pushed beside the clean ones at *tip*, folded
    in and, with *yes*, pushed. False when the branch moved meanwhile.

    What is landing is not asked: every reader refuses a branch in both layouts, a landing and a
    close-out among them, so they wait for this fold and it can never wait for them. It takes
    none of their work away either: one commit on top of the tip, whose clean files stay, and the
    first write of any fr makes the same (`fr.placement.straggler.fold_in`)."""
    from fr.placement import straggler

    folded = straggler.pushed(place, tip)
    assert folded is not None  # noqa: S101 — the caller saw an old directory there
    emit(f"{place.name}: {folded.said()}: {', '.join(folded.changed) or 'they say nothing new'}")
    if not yes:
        emit("nothing was written; `fr placement convert --yes` pushes it")
        return True
    with _alone(place):
        landed = _push(place, folded.sha, tip)
        if landed:
            emit(f"{place.name} is in the clean layout alone: {tip[:12]}..{folded.sha[:12]}")
            _caught_up(place, emit)
    if not landed:
        emit(f"{place.name} moved meanwhile; starting again from its new tip")
    return landed


def convert(
    product: Path,
    *,
    yes: bool,
    emit: Callable[[str], None] = print,
    queue: QueueBusy | None = None,
    forge: OpenHeads | None = None,
    now: datetime | None = None,
) -> None:
    """R14: say what the conversion of the branch is, and with *yes* push it. *queue* names what
    is landing or being closed out; `ConvertError` for every reason not to convert."""

    def told(line: str) -> None:
        emit(forms.plain(line))  # it may name a file of the branch, or quote one

    _convert(Path(product), yes, told, queue, forge, now)


def _convert(
    product: Path,
    yes: bool,
    emit: Callable[[str], None],
    queue: QueueBusy | None,
    forge: OpenHeads | None,
    now: datetime | None,
) -> None:
    from fr.placement import straggler

    place = place_of(product)
    if yes:
        _refuse_visible(place)
    for attempt in range(ATTEMPTS):
        tip = _remote_tip(place)
        found = unconverted.forms_at(place.repo, tip, place.base)
        if found.form == forms.CLEAN:
            emit(f"{place.name} is in the clean layout: there is nothing to do")
            if yes:
                straggler.fold_in(product, emit=emit)  # what this clone still has to push
            return
        if found.form == forms.EMPTY:
            emit(f"{place.name} holds no feature: there is nothing to convert")
            return
        if found.form == forms.BOTH:
            if _folded(place, tip, emit, yes=yes):
                return
            continue
        waits = [*(queue(product) if queue is not None else []), *unpushed(place, tip)]
        for line in waits:
            emit(f"in the way: {line}")
        if waits and yes:
            raise ConvertError(
                f"{place.name} was not converted: {len(waits)} thing(s) are in the way, named above"
            )
        made = _made(place, tip, emit, now or datetime.now(UTC))
        if attempt == 0:
            _tell_prs(place, emit, forge)
        if not yes:
            emit("nothing was written; `fr placement convert --yes` pushes it"
                 + (", once nothing is in the way" if waits else ""))  # fmt: skip
            return
        with _alone(place):
            # both again, for minutes went by: the forge first, then what is here, which a plain
            # `git commit` changes without the lock
            late = [*(queue(product) if queue is not None else []), *unpushed(place, tip)]
            for line in late:
                emit(f"in the way: {line}")
            if late:
                raise ConvertError(f"{place.name} was not converted: {_few(late)}")
            landed = _push(place, made.sha, tip)
            if landed:
                emit(f"{place.name} is converted: {tip[:12]}..{made.sha[:12]}")
                _caught_up(place, emit)
                return
        emit(f"{place.name} moved meanwhile; starting again from its new tip")
    raise ConvertError(
        f"{place.name} kept moving ({ATTEMPTS} attempts): nothing was converted. Stop what pushes "
        "to it, and run the command again"
    )


__all__ = ["ATTEMPTS", "ConvertError", "Place", "convert", "place_of", "unpushed"]
