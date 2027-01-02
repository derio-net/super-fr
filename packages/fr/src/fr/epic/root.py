"""The epic root under the quiet and stealth placements (specs 2026-12-09-epics-off-repo R2-R6,
R8 and 2026-12-batch-epic-write-isolation).

Every epic and its journal live in one shared directory, `epics/` at the top of the
placement branch (`fr` under quiet, `<target-dir>/epics/` on the tracking branch under
stealth). Many branches write it over an epic's life, so it never freezes, and two hosts
can write it at once. The sessions of one host share one worktree of that branch, which holds
their unpublished work most of the time. `commit_epic` is the epic root's one writer, and
needs only the published tip, so it never builds in that worktree:

- in a private detached checkout, one epic writer of the host at a time, fetch the placement
  branch and stand on the fetched tip;
- run *build* there; it writes the change and returns the files it wrote. What it reads of the
  product checkout's artifacts is read there too (`paths.moved_space`);
- refuse when the shared worktree holds an unpublished change of the same epic: two versions
  of one epic would meet when that one is published;
- commit exactly those files and push the commit compare-and-swap against the tip it was
  built on, never replaying it on another tip (a replay would land a change whose checks
  ran against a state that no longer holds). When the remote moved and *retry* is set, build
  again on the new tip, at most three attempts. Any other refusal, or a third, raises
  `EpicRootRefused` with nothing written;
- once it has landed, bring the shared worktree up to it when that only lacks commits and
  nobody is using it. Otherwise it stays, and its sessions publish their work on top of the
  new tip as they do after any other push.

Pure of the CLI: no `typer`, no console, no `fr.commands`. A refusal is a `SettingsError`.
"""

from __future__ import annotations

import re
import reprlib
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr import scratch
from fr.artifacts import paths
from fr.artifacts.layout import layout_for, layout_over
from fr.file_lock import FileLockError, FileLockHeld, FileLockUnconfirmed, exclusive_file_lock
from fr.git import NO_ORDER_FILE
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView

ATTEMPTS = 3
"""At most this many attempts for a write fr builds itself (R3)."""
FETCH_TRIES = 5
_LOST_REF = ("cannot lock ref", "fetching ref")
"""git's words, old and new, when another process moved or holds the ref a fetch writes."""
LOCK_NAME = "epic-writers.lock"
LOCK_WAIT_SECONDS: float = 60.0
"""How long an epic writer waits for its turn: a write is some seconds of git and network."""
POLL_SECONDS = 0.1
SCRATCH_PREFIX = "fr-epic-write-"

Build = Callable[[Path], Sequence[Path]]
"""Writes the change below the epic root it is given; returns every file it wrote."""


class EpicRootRefused(SettingsError):  # noqa: N818 - reads as the state it names
    """A write to the epic root that did not happen: nothing was written."""


@dataclass(frozen=True)
class Home:
    """Where the epic root of one checkout is written: the git worktree that holds the
    placement branch, the epic root inside it, and that branch as the remote names it."""

    worktree: Path
    epic_root: Path
    branch: str

    @property
    def tracking(self) -> str:
        return f"refs/remotes/origin/{self.branch}"

    @property
    def prefix(self) -> str:
        """The placement's root in the branch's tree: empty under quiet."""
        rel = self.epic_root.parent.relative_to(self.worktree).as_posix()
        return "" if rel == "." else rel

    @property
    def top(self) -> str:
        """The epic root in the branch's tree."""
        return self.epic_root.relative_to(self.worktree).as_posix()


def home(repo_root: Path) -> Home:
    """Where the epics of the checkout at *repo_root* are written for every session of this
    host: the shared worktree, asked for by its placement even where the space is moved
    (`paths.moved_space`). One that is there is neither moved nor synced. `EpicRootRefused`
    under `repo`, which has no epic root of its own: an epic there is a file on the branch."""
    root = Path(repo_root)
    placement = paths.outside_repo(root)
    there = placement is not None and paths.placement_home(root, placement) is not None
    space = paths.placement_space(root, create=not there)
    if space.placement == paths.QUIET:
        from fr.placement.quiet import QUIET_BRANCH, check_repo

        check_repo(root, space.root)
        return Home(space.root, _epics_of(space), QUIET_BRANCH)
    if space.placement == paths.STEALTH:
        from fr.placement import stealth

        found = stealth.marker_tracking(root)
        if found is None:
            raise EpicRootRefused("placement stealth: no tracking ref is recorded")
        stealth.check_privacy(found[0], stealth.origin_url(root), target_root=root)
        return Home(stealth.tracking_root(space), _epics_of(space), found[0].branch)
    raise EpicRootRefused(
        "the repo placement has no epic root: an epic there is a file on the branch, "
        "edited and committed like any other"
    )


def _epics_of(space: paths.ArtifactSpace) -> Path:
    """The epic root of *space*, also of one whose branch fr does not write as it stands
    (`ArtifactSpace.refused`): the published tip is what a write is judged on."""
    return layout_over(space.root, space.placement).epic_root


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    from fr.git import GitUnavailableError, git_answer

    try:
        return git_answer(cwd, *args)
    except GitUnavailableError as e:
        raise EpicRootRefused(str(e)) from e


def _words(done: subprocess.CompletedProcess[str]) -> str:
    return (done.stderr or done.stdout or f"exit {done.returncode}").strip()


def _sha(cwd: Path, ref: str) -> str | None:
    done = _git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return done.stdout.strip() or None if done.returncode == 0 else None


def _file(epic_root: Path, kind: str, slug: str) -> Path:
    """Epic *slug*'s file of *kind* below *epic_root*, the placement's `epics/`."""
    return layout_over(epic_root.parent, paths.QUIET).path(kind, slug)


def branch_name(epic_root: Path, path: Path) -> Path:
    """The name that *path*, below *epic_root*, has on the placement branch: what a message
    says, for no checkout this host keeps has to hold the file yet."""
    return Path(path).resolve().relative_to(epic_root.resolve().parent)


def fetch(h: Home) -> str:
    """Fetch the placement branch into its tracking ref; the fetched tip. Every session of the
    host fetches into that one ref, so a fetch that lost it to another is made again."""
    spec = f"+refs/heads/{h.branch}:{h.tracking}"
    for left in reversed(range(FETCH_TRIES)):
        done = _git(h.worktree, "fetch", "--quiet", "--no-tags", "origin", spec)
        if done.returncode == 0:
            break
        if left == 0 or not any(words in done.stderr for words in _LOST_REF):
            raise EpicRootRefused(
                f"cannot fetch the placement branch `{h.branch}` into {h.worktree}: "
                f"{_words(done)}; nothing was written"
            )
        time.sleep(POLL_SECONDS)
    tip = _sha(h.worktree, h.tracking)
    if tip is None:
        raise EpicRootRefused(f"origin has no branch `{h.branch}`; nothing was written")
    return tip


# --- the private checkout ----------------------------------------------------------


@contextmanager
def _private(h: Home) -> Iterator[Path]:
    """A detached checkout of the placement repository in the temporary directory, for this
    write alone. It is gone when the block ends, so a path in it says nothing to a reader:
    an exception that leaves the block names the file as the branch does (R11). One of the
    system (a full disk, a file that cannot be read) is a refusal: nothing has landed then."""
    start = h.tracking if _sha(h.worktree, h.tracking) is not None else fetch(h)
    made: list[Path] = []

    def public(said: object) -> str:
        return _public(str(said), made[0], h) if made else str(said)

    try:
        with scratch.detached_worktree(h.worktree, start, SCRATCH_PREFIX) as checkout:
            made.append(checkout)
            yield checkout
    except (scratch.ScratchError, OSError) as e:
        raise EpicRootRefused(public(f"{e}; nothing was written")) from e
    except BaseException as e:
        e.args = tuple(public(a) if isinstance(a, str | Path) else a for a in e.args)
        raise


def _public(text: str, checkout: Path, h: Home) -> str:
    """*text* with each path in the private *checkout* replaced by the file's name on the
    branch."""
    here = re.escape(str(checkout))
    if h.prefix:
        here += f"(?:/{re.escape(h.prefix)}(?![^/\\s'\"`:,;)]))?"
    named = re.sub(rf"{here}/(?=[\w.])", "", text)
    return re.sub(here, "the placement branch", named)


def _to(checkout: Path, tip: str) -> None:
    """Bring the private *checkout* to *tip*, with nothing in it that *tip* does not hold."""
    scratch.run_git(checkout, "reset", "--quiet", "--hard", tip)
    scratch.run_git(checkout, "clean", "-ffdxq")


@contextmanager
def _as_space(repo_root: Path, h: Home, checkout: Path) -> Iterator[Path]:
    """A block in which the artifacts of *repo_root* are those of the private *checkout*
    (`paths.moved_space`); the epic root in it."""
    from fr.artifacts.clean_layout import unlinked
    from fr.placement.own import refusal

    root = unlinked(checkout, checkout / h.prefix) if h.prefix else checkout
    placement = paths.outside_repo(Path(repo_root))
    assert placement is not None  # `home` refuses it
    space = paths.ArtifactSpace(placement, root, None)
    with paths.moved_space(repo_root, space, checkout, h.tracking):
        why = refusal(placement, root, Path(repo_root), move=False)
        if why is not None:
            raise EpicRootRefused(why)
        yield _epics_of(space)


@contextmanager
def at_tip(repo_root: Path) -> Iterator[None]:
    """A block in which the artifacts of *repo_root* are those of the fetched tip of the
    placement branch: for who must judge the tip and writes nothing (the preview of `fr epic
    close`). The shared worktree is left alone. `EpicRootRefused` as `commit_epic` refuses."""
    h = home(repo_root)
    with _private(h) as checkout:
        _to(checkout, fetch(h))
        with _as_space(repo_root, h, checkout):
            yield


# --- the shared worktree -------------------------------------------------------------


def pending_on(repo_root: Path, slug: str) -> str | None:
    """Why epic *slug* cannot be written now: the shared worktree holds a change of it that is
    not on the remote, uncommitted or in a commit (R5). None when it holds none."""
    return _pending(home(repo_root), slug)


def _pending(h: Home, slug: str) -> str | None:
    from fr.placement.published_epics import unpublished
    from fr.placement.quiet import worktree_held

    if slug not in unpublished(h.worktree, h.top, h.tracking, slug):
        return None
    # A command that moves the files there can make them look changed for a moment.
    with worktree_held(h.worktree, wait=True):
        what = unpublished(h.worktree, h.top, h.tracking, slug).get(slug)
    if what is None:
        return None
    return (
        f"epic {slug} has an unpublished change in {h.worktree} ({what}): the session that made "
        "it has to publish it or take it back first"
    )


def _move_forward(h: Home, tip: str) -> None:
    """Bring the shared worktree to *tip* when it only lacks commits, keeping what is not
    committed there. Where it cannot be, or another command is using it, it stays: the write
    has landed, and the worktree's next own command takes it up (R7). A move that broke off is
    said, for it may leave the worktree half moved. git is called here and not through
    `fr.placement.quiet.fast_forward`, which takes the same lock."""
    from fr.git_policy.boundaries import marker
    from fr.placement.quiet import PLACEMENT_COMMIT, fr_worktree_problem, head_branch, worktree_held

    merge = (*PLACEMENT_COMMIT[:-1], *NO_ORDER_FILE, "-c", "merge.autoStash=false", "merge",
             "--ff-only", "--quiet", tip)  # fmt: skip
    with worktree_held(h.worktree, wait=False) as held:
        if (
            held
            and fr_worktree_problem(h.worktree, dirty=False) is None
            and not (publishing := marker(h.worktree)).exists()
            and head_branch(h.worktree) == h.branch
            and _git(h.worktree, "merge-base", "--is-ancestor", "HEAD", tip).returncode == 0
        ):
            interrupted: KeyboardInterrupt | None = None
            lock = publishing.parents[1] / "index.lock"
            locked = lock.exists()
            try:
                broke_off, interrupted = _uncut(h.worktree, *merge)
            except OSError as e:
                broke_off = f"could not run git: {e}"
            if broke_off and not any(words in broke_off for words in _IN_THE_WAY):
                left = None if locked or not lock.exists() else lock
                _say(_not_moved(h, tip, broke_off, left))
            if interrupted is not None:
                _say(f"fr: the epic's change has landed as {tip[:12]}")
                raise interrupted


_IN_THE_WAY = ("would be overwritten by merge", "would lose untracked files")
"""git's words when it moves nothing, for a file that nobody committed: that one's session
goes on with it, and nothing is wrong."""


def _uncut(cwd: Path, *args: str) -> tuple[str, KeyboardInterrupt | None]:
    """Run a git call that must not be cut in two: with no limit of time, and in a session of its
    own, so that Ctrl-C reaches fr alone. What git said when it failed, else nothing; and the
    Ctrl-C that came meanwhile, for the caller to raise. A second one is not waited for."""
    from fr.git import _GIT_ENV, git_argv, git_env

    done = subprocess.Popen(
        git_argv(cwd, *args), cwd=cwd, env=git_env(_GIT_ENV), start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace",
    )  # fmt: skip
    interrupted: KeyboardInterrupt | None = None
    while True:
        try:
            said = done.communicate()[0].strip()
            break
        except KeyboardInterrupt as e:
            if interrupted is not None:
                raise
            interrupted = e
    if done.returncode == 0:
        return "", interrupted
    return said or f"git ended with {done.returncode}", interrupted


def _say(text: str) -> None:
    """Print to stderr after a push that landed: a stderr that takes nothing fails nothing."""
    with suppress(OSError, ValueError):
        print(text, file=sys.stderr)


def _not_moved(h: Home, tip: str, why: str, lock: Path | None) -> str:
    """What to say of a move forward that broke off, and left the index locked by *lock*. No
    file is named: one that the move changed cannot be told from one that a session changed
    meanwhile, and that may be all there is of the session's work."""
    text = (
        f"fr: warning: the epic's change has landed as {tip[:12]}, but the shared worktree "
        f"{h.worktree} was not moved to it ({why}). Look at `git -C {h.worktree} status`: a move "
        "that was cut short can leave changed files that no session made. Ask the sessions that "
        "work there before you undo any"
    )
    if lock is not None:
        text += f". There is a new {lock}, which stops every git write there: remove it when no "
        text += "git runs in that worktree"
    return text


# --- the write ---------------------------------------------------------------------


@contextmanager
def _writers_turn(h: Home) -> Iterator[None]:
    """Epic writers of this host take turns (R6), by a lock of their own: the shared worktree's
    is held by a run's step for longer than a write can wait, and guards nothing that a write
    touches before it has landed."""
    git_dir = _git(h.worktree, "rev-parse", "--absolute-git-dir")
    if git_dir.returncode != 0:
        raise EpicRootRefused(f"git cannot name the git dir of {h.worktree}: {_words(git_dir)}")
    lock = Path(git_dir.stdout.strip()) / "fr" / LOCK_NAME
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    with ExitStack() as turn:
        while True:
            try:
                turn.enter_context(exclusive_file_lock(lock))
                break
            except (FileLockError, OSError) as e:
                held = isinstance(e, FileLockHeld)
                if (held or isinstance(e, FileLockUnconfirmed)) and time.monotonic() < deadline:
                    time.sleep(POLL_SECONDS)
                    continue
                why = (
                    f"another epic write is running on this host ({lock}: {e}); nothing was "
                    "written. Run the command again when it is done"
                    if held
                    else f"cannot lock the epic root: {e}; nothing was written"
                )
                raise EpicRootRefused(why) from e
        yield


def _stage(checkout: Path, epic_root: Path, files: Sequence[Path]) -> list[str]:
    """Stage exactly *files* (each below the epic root); those that change something, as
    paths of the tree."""
    top = epic_root.resolve()
    rels = []
    for f in files:
        path = Path(f).resolve()
        if not path.is_relative_to(top):
            raise EpicRootRefused(f"{f} is not below the epic root {epic_root}")
        rels.append(path.relative_to(checkout.resolve()).as_posix())
    if not rels:
        return []
    add = ("--literal-pathspecs", "add", "--all", "--", *rels)
    added = _git(checkout, *scratch.SCRATCH_GIT_CONFIG, *add)
    if added.returncode != 0:
        raise EpicRootRefused(f"cannot stage the epic root's change: {_words(added)}")
    # plumbing: no `diff.*` setting changes the answer, and a failure is never "nothing changed"
    staged = _git(checkout, "diff-index", "--cached", "--name-only", "--no-renames", "-z", "HEAD")
    if staged.returncode != 0:
        raise EpicRootRefused(
            f"git cannot say what the epic root's change is: {_words(staged)}; nothing was written"
        )
    return [name for name in staged.stdout.split("\0") if name]


def _commit(checkout: Path, message: str) -> str:
    """Commit what is staged in the private *checkout*, by fr itself (no hook runs) and signed
    as the repository says; the commit."""
    from fr.placement.quiet import PLACEMENT_COMMIT

    done = _git(checkout, *NO_ORDER_FILE, *PLACEMENT_COMMIT, "--quiet", "-m", message)
    head = _sha(checkout, "HEAD") if done.returncode == 0 else None
    if head is None:
        raise EpicRootRefused(f"cannot commit the epic root's change: {_words(done)}")
    return head


def _push(h: Home, head: str, base: str) -> bool:
    """Push *head* to the placement branch only while the remote still holds *base*;
    whether it landed (False: the remote moved). A refusal or a failed connection raises, and
    nothing does once it landed."""
    from fr.triage.gitseam import GitError, push_ref_cas, push_verb

    try:
        return push_ref_cas(h.worktree, "origin", head, f"refs/heads/{h.branch}", expected_old=base)
    except GitError as e:
        raise EpicRootRefused(
            f"origin {push_verb(e)} the push of the epic root's change to `{h.branch}` "
            f"({str(e).strip()}); nothing was written here"
        ) from e


def commit_epic(repo_root: Path, build: Build, message: str, *, retry: bool) -> str | None:
    """Write the epic root through *build* and land it in one pushed commit (R3); the
    commit, or None when *build* changed nothing. *build* is given the epic root of a private
    checkout, and whatever it asks about *repo_root*'s artifacts is answered there. *retry*:
    build again on the new tip when the remote moved, at most `ATTEMPTS` attempts in all.
    `EpicRootRefused` (or the refusal *build* raised) with nothing written otherwise.

    Once the push has landed the write counts, and its commit is returned whatever fails after
    it: a caller that saw an error would run the command again and write twice."""
    landed: list[str] = []
    try:
        return _land(repo_root, build, message, retry, landed)
    except Exception as e:
        if not landed:
            raise
        why = e.__cause__ or e  # a refusal around it says that nothing was written
        _say(
            f"fr: warning: the epic's change has landed as {landed[0][:12]}, but fr could not "
            f"finish what it does after that ({why})"
        )
        return landed[0]


def _land(
    repo_root: Path, build: Build, message: str, retry: bool, landed: list[str]
) -> str | None:
    """`commit_epic`, which puts the commit into *landed* as soon as the remote has it."""
    h = home(repo_root)
    attempts = ATTEMPTS if retry else 1
    with _private(h) as checkout, _writers_turn(h):
        base = fetch(h)
        for _ in range(attempts):
            _to(checkout, base)
            with _as_space(repo_root, h, checkout) as epic_root:
                if epic_root.is_symlink():  # others push that branch, and a write follows it
                    raise EpicRootRefused(f"{epic_root} is a link; nothing was written")
                changed = _stage(checkout, epic_root, list(build(epic_root)))
                if not changed:
                    return None
                for slug in dict.fromkeys(
                    n.removeprefix(f"{h.top}/").split("/")[0] for n in changed
                ):
                    if (pending := _pending(h, slug)) is not None:
                        raise EpicRootRefused(f"{pending}; nothing was written")
                head = _commit(checkout, message)
            if _push(h, head, base):
                landed.append(head)
                # unless another session has fetched it, or something newer, already
                _git(h.worktree, "update-ref", h.tracking, head, base)
                _move_forward(h, head)
                return head
            moved = fetch(h)
            if moved == base:
                raise EpicRootRefused(
                    f"origin did not take the push to `{h.branch}`, and its tip did not "
                    "move; nothing was written"
                )
            base = moved
    tries = f"{attempts} attempts" if attempts > 1 else "1 attempt"
    raise EpicRootRefused(
        f"the `{h.branch}` branch moved under this write ({tries}: another writer pushed "
        "first); nothing was written. Run the command again"
    )


# --- closed (R8) -----------------------------------------------------------------

CLOSED_FILE = "closed.yaml"
"""`epics/<slug>/closed.yaml`: the record `{epic: <slug>, closed: <ISO>}` of a closed epic, a
list of its own: "closed" under quiet and stealth (R8)."""


def parse_closed(text: str, where: str) -> dict[str, str]:
    """Slug -> when it closed, from a `closed.yaml` *text* read at *where*. `EpicError`
    naming *where* when it does not parse: unreadable is never "nothing closed"."""
    import yaml

    from fr.epic.model import EpicError

    try:
        data = yaml.safe_load(text)
    except Exception as e:  # YAML's own constructors raise whatever they meet: a date that is none
        why = str(e)[:200]
        raise EpicError(f"{where} does not parse ({why}): fix it on the placement branch") from e
    if data is None:
        return {}
    if not isinstance(data, list):
        raise EpicError(f"{where} is not a list of `{{epic: <slug>, closed: <ISO>}}` records")
    out: dict[str, str] = {}
    for item in data:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("epic"), str)
            or not isinstance(item.get("closed"), str | date)  # a datetime is a date
        ):
            shown = reprlib.repr(item)  # never the whole of somebody else's text
            raise EpicError(f"{where}: {shown} is not an `{{epic: <slug>, closed: <ISO>}}` record")
        out.setdefault(item["epic"], str(item["closed"]))
    return out


def closed(repo_root: Path) -> dict[str, str]:
    """Every closed epic's slug -> when it closed: the union of every `epics/<slug>/closed.yaml`
    at the placement branch's fetched ref and in the reader's epic root (R8). Empty under `repo`,
    where a closed epic is a file below the archive. `EpicError` naming the copy that does
    not parse, or the ref that cannot be read."""
    from fr.artifacts.view import view_for
    from fr.epic.model import EpicError

    root = Path(repo_root)
    if paths.outside_repo(root) is None:
        return {}
    view = view_for(root)
    found = closed_at(view)
    try:
        layout = layout_for(root, read_only=True)
        here = layout.held("epic-closed")
    except SettingsError as e:
        raise EpicError(f"cannot read which epics are closed: {e}") from e
    for path in here.values():
        for slug, when in parse_closed(path.read_text(), layout.name_of(path)).items():
            found.setdefault(slug, when)
    return found


def closed_at(view: ArtifactView) -> dict[str, str]:
    """The closed epics' slugs -> when they closed, as *view*'s ref holds them alone: what
    landed, with no copy a reader's epic root holds. Empty under `repo`."""
    from fr.epic.model import EpicError

    try:
        at_ref = view.epic_closed()
    except SettingsError as e:
        raise EpicError(f"cannot read which epics are closed: {e}") from e
    found: dict[str, str] = {}
    for slug, text in at_ref.items():
        found |= parse_closed(text, f"{slug}'s {CLOSED_FILE} at {view.ref}")
    return found


def closed_record(slug: str, when: str) -> str:
    """One `closed.yaml` record, a list item, so the file stays a valid list: what
    `fr epic close` appends and `fr placement move` writes for an archived epic (R11). YAML
    writes both values, so neither can end its own and begin another record."""
    import yaml

    class Quoted(str):
        """A date, quoted as it always was."""

    class Dumper(yaml.SafeDumper):
        pass

    Dumper.add_representer(
        Quoted, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style="'")
    )
    record = [{"epic": slug, "closed": Quoted(when)}]
    return str(yaml.dump(record, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=10**6))


def _append_closed(epic_root: Path, slug: str, when: str) -> Path:
    path = _file(epic_root, "epic-closed", slug)
    before = path.read_text() if path.is_file() else ""
    if before and not before.endswith("\n"):
        before += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(before + closed_record(slug, when))
    return path


# --- the verbs' builders (R4, R8) ------------------------------------------------


def create(repo_root: Path, slug: str, title: str) -> tuple[Path, Path]:
    """Write the empty epic *slug* and its journal header into the epic root in one pushed
    commit (R4); the names of `(epic, journal)` on the placement branch. The slug is checked
    against the fetched tip: a live or archived epic, an epic journal, or a closed record
    refuses (`EpicError`)."""
    from fr.artifacts.registry import artifact_kind
    from fr.epic.check import epic_files
    from fr.epic.create import new_epic_text
    from fr.epic.model import EpicError
    from fr.journal.model import journal_header

    written: list[Path] = []

    def build(epic_root: Path) -> list[Path]:
        if epic_files(repo_root, slug):
            raise EpicError(f"epic {slug!r} already exists (live or archived)")
        if slug in closed(repo_root):
            raise EpicError(f"epic {slug!r} is closed ({CLOSED_FILE}): choose another slug")
        epic = _file(epic_root, "epic", slug)
        journal = _file(epic_root, "journal-epics", slug)
        if journal.exists():
            raise EpicError(
                f"a journal for epic {slug!r} already exists at {journal}: "
                "restore its epic file, or choose another slug"
            )
        for path, text in (
            (epic, new_epic_text(title, artifact_kind("epic").current_version)),
            (journal, journal_header(slug)),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        written[:] = [branch_name(epic_root, p) for p in (epic, journal)]
        return [epic, journal]

    commit_epic(repo_root, build, f"chore(epic): create {slug}", retry=True)
    return written[0], written[1]


def close(repo_root: Path, slug: str, issues: Any) -> str:
    """Append `{epic: <slug>, closed: <now>}` to `epics/<slug>/closed.yaml` in one pushed commit
    (R8), re-running `close_plan`'s checks on the tip each attempt; when it closed.
    `EpicError` naming every refusal."""
    from datetime import UTC, datetime

    from fr.epic.close import close_plan
    from fr.epic.model import EpicError

    when = datetime.now(UTC).replace(microsecond=0).isoformat()

    def build(epic_root: Path) -> list[Path]:
        plan = close_plan(repo_root, slug, issues)
        if plan.refusals:
            raise EpicError(f"cannot close {slug}:\n  " + "\n  ".join(plan.refusals))
        return [_append_closed(epic_root, slug, when)]

    commit_epic(repo_root, build, f"chore(epic): close {slug}", retry=True)
    return when


# --- a hand edit on a copy (R6) -----------------------------------------------------

EDITS_DIR = ("fr", "epic-edits")
"""`$HOME/.cache/fr/epic-edits/<owner--repo>/`: where `fr epic edit` puts its copies, outside
every git checkout, so the shared placement worktree never holds an uncommitted edit."""


def _edits(repo_root: Path) -> Path:
    import os

    from fr._hosts import origin_slug
    from fr.placement import stealth

    slug = origin_slug(Path(repo_root))
    name = slug.replace("/", "--") if slug else stealth.target_dir(Path(repo_root))
    home_dir = Path(os.environ.get("HOME", str(Path.home())))
    return home_dir.joinpath(".cache", *EDITS_DIR, name)


def _off_repo(repo_root: Path) -> None:
    from fr.epic.model import EpicError

    if paths.outside_repo(Path(repo_root)) is None:
        raise EpicError(
            "under the repo placement an epic is a file on the branch: edit and commit the "
            "epic on the branch (no copy is needed)"
        )


def _epic_rel(h: Home, slug: str) -> str:
    return _file(h.epic_root, "epic", slug).relative_to(h.worktree).as_posix()


def _blob(cwd: Path, commit: str, rel: str) -> str | None:
    done = _git(cwd, "rev-parse", "--verify", "--quiet", f"{commit}:{rel}")
    return done.stdout.strip() or None if done.returncode == 0 else None


def edit(repo_root: Path, slug: str) -> Path:
    """Copy epic *slug* as it stands at the placement branch's fetched tip to
    `<edits dir>/<slug>.md`, and the tip's commit to `<slug>.base`; the copy (R6).
    `EpicError` under `repo`, for an epic the tip does not hold in the epic root, and
    when a copy is already there (an edit in progress is never overwritten)."""
    from fr.epic.create import check_slug
    from fr.epic.model import EpicError

    check_slug(slug)  # the slug names a path below the edits dir and the epic root (p1-r3)
    _off_repo(repo_root)
    h = home(repo_root)
    tip = fetch(h)
    rel = _epic_rel(h, slug)
    if _git(h.worktree, "cat-file", "-e", f"{tip}:{rel}").returncode != 0:
        raise EpicError(f"no epic {slug!r} in the epic root at the tip of `{h.branch}` ({rel})")
    shown = _git(h.worktree, "show", f"{tip}:{rel}")
    if shown.returncode != 0:
        raise EpicError(f"cannot read epic {slug!r} at the tip of `{h.branch}`: {_words(shown)}")
    copy = _edits(repo_root) / f"{slug}.md"
    base = copy.with_suffix(".base")
    if copy.exists() or base.exists():
        raise EpicError(
            f"an edit of epic {slug} is already in progress at {copy}: save it with "
            f"`fr epic save {slug}`, or delete {copy} and {base} to start over"
        )
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(shown.stdout)
    base.write_text(f"{tip}\n")
    return copy


def _stamped(text: str, slug: str, scratch: Path) -> Path:
    """*text* written as `<scratch>/<slug>.md`, at the stamp the `## Relationships` table needs
    when it holds one (spec 2026-12-batch-epic-relationships R1): the migration gate never
    writes the shared epic root, so a hand-edited copy is raised here."""
    from fr.artifacts.registry import artifact_kind
    from fr.epic.model import RELATIONSHIPS_SCHEMA, EpicError, parse_epic

    path = scratch / f"{slug}.md"
    path.write_text(text)
    try:
        epic = parse_epic(text)
    except EpicError:
        return path  # the check reports what the grammar cannot read
    if epic.holds_relationships and (epic.schema or 0) < RELATIONSHIPS_SCHEMA:
        artifact_kind("epic").write_version(path, RELATIONSHIPS_SCHEMA)
    return path


def save(repo_root: Path, slug: str) -> str | None:
    """Land the copy `edit` made of epic *slug* in one pushed commit, with no retry (R6);
    the commit. Refuses (`EpicError`, or `EpicRootRefused`) on any problem `check_epic`
    reports for the copy (structure, decisions and journal, cross-file, relationships), when
    the epic file changed on the fetched tip since the commit the copy was taken from, and
    when the push is refused. The copy is never changed: what is checked and landed is its
    text at the stamp it needs (`_stamped`). It and its base file are deleted once the commit
    is on the remote."""
    import tempfile

    from fr.epic.check import check_epic
    from fr.epic.create import check_slug
    from fr.epic.model import EpicError

    check_slug(slug)  # the slug names a path below the edits dir and the epic root (p1-r3)
    _off_repo(repo_root)
    copy = _edits(repo_root) / f"{slug}.md"
    base_file = copy.with_suffix(".base")
    if not copy.is_file() or not base_file.is_file():
        raise EpicError(f"no edit of epic {slug} in progress: run `fr epic edit {slug}` first")
    text = copy.read_text()
    base = base_file.read_text().strip()
    h = home(repo_root)
    rel = _epic_rel(h, slug)
    if _sha(h.worktree, base) is None:
        fetch(h)
    if _sha(h.worktree, base) is None:
        raise EpicError(
            f"the commit your copy of epic {slug} was taken from ({base[:12]}, in {base_file}) "
            f"is not in {h.worktree}: fetch it there, or set your copy {copy} aside and run "
            f"`fr epic edit {slug}` again"
        )

    def build(epic_root: Path) -> list[Path]:
        moved = paths.moved_of(repo_root)
        assert moved is not None  # `commit_epic` runs this in one
        taken = _blob(h.worktree, base, rel)
        if taken is None:
            raise EpicError(f"epic {slug} is not at {rel} in the commit your copy came from")
        if taken != _blob(moved.checkout, "HEAD", rel):
            tip = _sha(moved.checkout, "HEAD") or "?"
            raise EpicError(
                f"epic {slug} changed on the tip of `{h.branch}` ({tip[:12]}) since your copy "
                f"was taken from {base[:12]}: run `fr epic edit {slug}` again after setting "
                f"your copy {copy} aside, and re-apply your change"
            )
        with tempfile.TemporaryDirectory(prefix="fr-epic-save-") as scratch:
            checked = _stamped(text, slug, Path(scratch))
            problems = check_epic(repo_root, slug, path=checked)
            landed = checked.read_text()
        if problems:
            raise EpicError(
                f"cannot save {copy}:\n  " + "\n  ".join(f"{p.code}: {p.message}" for p in problems)
            )
        target = _file(epic_root, "epic", slug)
        target.write_text(landed)
        return [target]

    sha = commit_epic(repo_root, build, f"chore(epic): save {slug}", retry=False)
    copy.unlink(missing_ok=True)
    base_file.unlink(missing_ok=True)
    return sha


__all__ = [
    "ATTEMPTS",
    "CLOSED_FILE",
    "Build",
    "EpicRootRefused",
    "Home",
    "at_tip",
    "branch_name",
    "close",
    "closed",
    "closed_record",
    "commit_epic",
    "create",
    "edit",
    "fetch",
    "home",
    "parse_closed",
    "pending_on",
    "save",
]
