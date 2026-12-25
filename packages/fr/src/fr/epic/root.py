"""The epic root under the quiet and stealth placements (spec 2026-12-09-epics-off-repo R2-R6,
R8).

Every epic and its journal live in one shared directory, `epics/` at the top of the
placement branch (`fr` under quiet, `<target-dir>/epics/` on the tracking branch under
stealth). Many branches write it over an epic's life, so it never freezes, and two hosts
can write it at once. `commit_epic` is its one writer (R3):

- under the placement's lock, fetch the placement branch and bring its worktree to the
  fetched tip (a worktree holding commits the remote does not, or uncommitted changes in
  the epic root, refuses: nothing is ever left "push pending" in a shared root);
- run *build* on that tip; it writes the change and returns the files it wrote;
- commit exactly those files and push the commit compare-and-swap against the tip it was
  built on, never replaying it on another tip (a replay would land a change whose checks
  ran against a state that no longer holds);
- on a refused push take the commit back, so the local branch is as it was; when the
  remote moved and *retry* is set, build again on the new tip, at most three attempts.
  Any other refusal, or a third, raises `EpicRootRefused` with nothing written.

Pure of the CLI: no `typer`, no console, no `fr.commands`. A refusal is a `SettingsError`.
"""

from __future__ import annotations

import reprlib
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from fr.artifacts import paths
from fr.artifacts.layout import layout_for, layout_of, layout_over
from fr.settings import SettingsError

ATTEMPTS = 3
"""At most this many attempts for a write fr builds itself (R3)."""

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


def home(repo_root: Path) -> Home:
    """The epic root's writer home for the checkout at *repo_root*. `EpicRootRefused`
    under `repo`, which has no epic root of its own: an epic there is a file on the branch."""
    space = paths.space_for(Path(repo_root))
    if space.placement == paths.QUIET:
        from fr.placement.quiet import QUIET_BRANCH

        return Home(space.root, layout_of(space).epic_root, QUIET_BRANCH)
    if space.placement == paths.STEALTH:
        from fr.placement import stealth

        found = stealth.marker_tracking(Path(repo_root))
        if found is None:
            raise EpicRootRefused("placement stealth: no tracking ref is recorded")
        stealth.check_privacy(found[0], stealth.origin_url(repo_root), target_root=repo_root)
        wt = stealth.tracking_root(space)
        return Home(wt, layout_of(space).epic_root, found[0].branch)
    raise EpicRootRefused(
        "the repo placement has no epic root: an epic there is a file on the branch, "
        "edited and committed like any other"
    )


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


def _rel(h: Home) -> str:
    return h.epic_root.relative_to(h.worktree).as_posix()


def fetch(h: Home) -> str:
    """Fetch the placement branch into its tracking ref; the fetched tip."""
    spec = f"+refs/heads/{h.branch}:{h.tracking}"
    done = _git(h.worktree, "fetch", "--quiet", "--no-tags", "origin", spec)
    if done.returncode != 0:
        raise EpicRootRefused(
            f"cannot fetch the placement branch `{h.branch}` into {h.worktree}: {_words(done)}; "
            "nothing was written"
        )
    tip = _sha(h.worktree, h.tracking)
    if tip is None:
        raise EpicRootRefused(f"origin has no branch `{h.branch}`; nothing was written")
    return tip


def _to_tip(h: Home) -> str:
    """Fetch, and bring the worktree to the fetched tip; the tip. Refuses a worktree that
    is mid-rebase, that holds commits the remote does not, or whose epic root holds
    changes git has not committed."""
    from fr.placement.quiet import fr_worktree_problem

    problem = fr_worktree_problem(h.worktree, dirty=False)
    if problem is not None:
        raise EpicRootRefused(f"{problem}; nothing was written")
    dirty = _git(h.worktree, "status", "--porcelain", "--untracked-files=all", "--", _rel(h))
    if dirty.returncode != 0 or dirty.stdout.strip():
        first = dirty.stdout.strip().splitlines()[0][3:] if dirty.stdout.strip() else _words(dirty)
        raise EpicRootRefused(
            f"the epic root in {h.worktree} has uncommitted changes ({first}): fr writes it "
            "only from the branch's tip. Discard them there (an epic is hand-edited with "
            "`fr epic edit` and `fr epic save`) and retry; nothing was written"
        )
    tip = fetch(h)
    head = _sha(h.worktree, "HEAD")
    if head == tip:
        return tip
    if (
        head is not None
        and _git(h.worktree, "merge-base", "--is-ancestor", head, tip).returncode == 0
    ):
        done = _git(h.worktree, "merge", "--ff-only", "--quiet", tip)
        if done.returncode != 0:
            raise EpicRootRefused(
                f"cannot bring {h.worktree} to the tip of `{h.branch}`: {_words(done)}; "
                "nothing was written"
            )
        return tip
    raise EpicRootRefused(
        f"the `{h.branch}` branch in {h.worktree} holds commits that are not on the remote: "
        "the epic root is shared, so fr writes it only on the remote's tip. Push them first "
        "(`fr push`), or drop them there, and retry; nothing was written"
    )


def _put_back(h: Home, base: str) -> None:
    """Take this attempt back: the branch to *base* (a commit made on it dropped), and the
    epic root to *base*'s bytes, files the attempt added removed. The epic root was clean
    at *base* (`_to_tip`), so nothing of anyone else's is lost. `EpicRootRefused` naming
    git's words when a step fails, so the cause is reported here and not as a dirty or
    ahead branch on the next write (review l-errors-r1)."""

    def step(*args: str) -> None:
        done = _git(h.worktree, *args)
        if done.returncode != 0:
            head = _sha(h.worktree, "HEAD") or "?"
            raise EpicRootRefused(
                f"could not take this attempt back in {h.worktree} (`git {' '.join(args[:2])}`: "
                f"{_words(done)}); the `{h.branch}` branch is at {head[:12]}, the attempt's base "
                f"was {base[:12]}. Reset it there (`git reset --keep {base[:12]}`, then "
                f"`git clean -fd -- {_rel(h)}`) before the next write"
            )

    if _sha(h.worktree, "HEAD") != base:
        step("reset", "--quiet", "--keep", base)
    rel = _rel(h)
    # Unstage first, files the attempt added included: a `restore` of a pathspec *base*
    # does not hold fails, and `clean` never removes a staged file (review p1-r2).
    step("reset", "--quiet", "--", rel)
    if _git(h.worktree, "cat-file", "-e", f"HEAD:{rel}").returncode == 0:
        step("restore", "--quiet", "--source=HEAD", "--worktree", "--", rel)
    step("clean", "-fdq", "--", rel)


def _commit(h: Home, files: Sequence[Path], message: str) -> str | None:
    """Commit exactly *files* (each below the epic root); the commit, or None when they
    change nothing."""
    top = h.epic_root.resolve()
    rels = []
    for f in files:
        path = Path(f).resolve()
        if not path.is_relative_to(top):
            raise EpicRootRefused(f"{f} is not below the epic root {h.epic_root}")
        rels.append(path.relative_to(h.worktree.resolve()).as_posix())
    if not rels:
        return None
    added = _git(h.worktree, "add", "--all", "--", *rels)
    if added.returncode != 0:
        raise EpicRootRefused(f"cannot stage the epic root's change: {_words(added)}")
    if not _git(h.worktree, "diff", "--cached", "--name-only", "--", *rels).stdout.strip():
        return None
    from fr.git_policy.vouch import fr_head, made_since
    from fr.placement.quiet import PLACEMENT_COMMIT, placement_checkout

    fr_tip = fr_head(h.worktree)
    command = (
        PLACEMENT_COMMIT if placement_checkout(h.worktree, h.branch) else ("commit", "--no-verify")
    )
    done = _git(h.worktree, *command, "--quiet", "-m", message, "--", *rels)
    if done.returncode != 0:
        raise EpicRootRefused(f"cannot commit the epic root's change: {_words(done)}")
    made_since(h.worktree, fr_tip)  # on `fr`, the push vouches for fr's own commit (gh#2057)
    return _sha(h.worktree, "HEAD")


def _push(h: Home, head: str, base: str) -> bool:
    """Push *head* to the placement branch only while the remote still holds *base*;
    whether it landed (False: the remote moved). A refusal or a failed connection raises."""
    from fr.triage.gitseam import GitError, push_ref_cas, push_verb

    try:
        landed = push_ref_cas(
            h.worktree, "origin", head, f"refs/heads/{h.branch}", expected_old=base
        )
    except GitError as e:
        raise EpicRootRefused(
            f"origin {push_verb(e)} the push of the epic root's change to `{h.branch}` "
            f"({str(e).strip()}); nothing was written here"
        ) from e
    if landed:
        _git(h.worktree, "update-ref", h.tracking, head)
    return landed


def to_tip(repo_root: Path) -> str:
    """Under the placement's lock, fetch and bring the placement worktree to the fetched
    tip; the tip. A reader that must judge the tip (the `fr epic close` preview) calls it
    first. `EpicRootRefused` as `commit_epic` refuses."""
    from fr.placement.quiet import fr_worktree_lock

    h = home(repo_root)
    with fr_worktree_lock(h.worktree):
        return _to_tip(h)


def commit_epic(repo_root: Path, build: Build, message: str, *, retry: bool) -> str | None:
    """Write the epic root through *build* and land it in one pushed commit (R3); the
    commit, or None when *build* changed nothing. *retry*: build again on the new tip
    when the remote moved, at most `ATTEMPTS` attempts in all. `EpicRootRefused` (or the
    refusal *build* raised) with nothing written otherwise."""
    from fr.placement.quiet import fr_worktree_lock

    h = home(repo_root)
    attempts = ATTEMPTS if retry else 1
    for _ in range(attempts):
        with fr_worktree_lock(h.worktree):
            base = _to_tip(h)
            if h.epic_root.is_symlink():  # others push that branch, and a write follows it
                raise EpicRootRefused(f"{h.epic_root} is a link; nothing was written")
            try:
                written = list(build(h.epic_root))
                head = _commit(h, written, message)
            except BaseException:
                _put_back(h, base)
                raise
            if head is None:
                _put_back(h, base)
                return None
            try:
                if _push(h, head, base):
                    return head
            except BaseException:
                _put_back(h, base)
                raise
            _put_back(h, base)
            if fetch(h) == base:
                raise EpicRootRefused(
                    f"origin did not take the push to `{h.branch}`, and its tip did not "
                    "move; nothing was written"
                )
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
    try:
        at_ref = view.epic_closed()
        here = layout_for(root, read_only=True).held("epic-closed")
    except SettingsError as e:
        raise EpicError(f"cannot read which epics are closed: {e}") from e
    found: dict[str, str] = {}
    for slug, text in at_ref.items():
        found |= parse_closed(text, f"{slug}'s {CLOSED_FILE} at {view.ref}")
    for path in here.values():
        for slug, when in parse_closed(path.read_text(), str(path)).items():
            found.setdefault(slug, when)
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


def pending_change(repo_root: Path, path: Path) -> str | None:
    """Why the epic root file at *path* holds a change that is not on the remote yet
    (uncommitted, or in a local commit), or None. What `close` refuses (R8)."""
    h = home(repo_root)
    try:
        rel = Path(path).resolve().relative_to(h.worktree.resolve()).as_posix()
    except ValueError:
        return None  # read from a snapshot of the ref: on the remote by construction
    dirty = _git(h.worktree, "status", "--porcelain", "--", rel)
    if dirty.stdout.strip():
        return f"{rel} has uncommitted changes in {h.worktree}: save or discard them first"
    ahead = _git(h.worktree, "log", "--format=%h", f"{h.tracking}..HEAD", "--", rel)
    if ahead.stdout.strip():
        return (
            f"{rel} has a change in a local commit that is not on the remote "
            f"({ahead.stdout.split()[0]}): push it (`fr push`) first"
        )
    return None


# --- the verbs' builders (R4, R8) ------------------------------------------------


def create(repo_root: Path, slug: str, title: str) -> tuple[Path, Path]:
    """Write the empty epic *slug* and its journal header into the epic root in one pushed
    commit (R4); `(epic, journal)`. The slug is checked against the fetched tip: a live or
    archived epic, an epic journal, or a closed record refuses (`EpicError`)."""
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
        written[:] = [epic, journal]
        return written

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


def _blob(h: Home, commit: str, rel: str) -> str | None:
    done = _git(h.worktree, "rev-parse", "--verify", "--quiet", f"{commit}:{rel}")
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


def save(repo_root: Path, slug: str) -> str | None:
    """Land the copy `edit` made of epic *slug* in one pushed commit, with no retry (R6);
    the commit. Refuses (`EpicError`, or `EpicRootRefused`) on any problem `check_epic`
    reports for the copy (structure, decisions and journal, cross-file), when the epic file
    changed on the fetched tip since the commit the copy was taken from, and when the push
    is refused. The copy is never changed; it and its base file are deleted once the
    commit is on the remote."""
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
    fetch(h)
    if _sha(h.worktree, base) is None:
        raise EpicError(
            f"the commit your copy of epic {slug} was taken from ({base[:12]}, in {base_file}) "
            f"is not in {h.worktree}: fetch it there, or set your copy {copy} aside and run "
            f"`fr epic edit {slug}` again"
        )

    def build(epic_root: Path) -> list[Path]:
        if _blob(h, base, rel) is None:
            raise EpicError(f"epic {slug} is not at {rel} in the commit your copy came from")
        if _blob(h, base, rel) != _blob(h, "HEAD", rel):
            tip = _sha(h.worktree, "HEAD") or "?"
            raise EpicError(
                f"epic {slug} changed on the tip of `{h.branch}` ({tip[:12]}) since your copy "
                f"was taken from {base[:12]}: run `fr epic edit {slug}` again after setting "
                f"your copy {copy} aside, and re-apply your change"
            )
        problems = check_epic(repo_root, slug, path=copy)
        if problems:
            raise EpicError(
                f"cannot save {copy}:\n  " + "\n  ".join(f"{p.code}: {p.message}" for p in problems)
            )
        target = _file(epic_root, "epic", slug)
        target.write_text(text)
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
    "close",
    "closed",
    "closed_record",
    "commit_epic",
    "create",
    "edit",
    "fetch",
    "home",
    "parse_closed",
    "pending_change",
    "save",
    "to_tip",
]
