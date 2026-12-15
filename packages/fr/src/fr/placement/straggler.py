"""What an older fr wrote in the old layout after the placement branch was converted (spec
2026-12-12-fr-branch-layout R21).

It comes in three ways. Commits the older fr has not pushed stand on the branch as it was
before (its push is refused, for `HEADS` is gone). Commits it replayed stand on the converted
branch: git carried each edit of an old file into the clean one, and what was new is in an old
directory. And such an old directory may have been pushed.

None is translated here. Each is a pair of trees of the OLD layout, what there was and what
there is, and both are converted by `fr.placement.convert`, so every rule of where a file goes
is the conversion's own. What differs between the two conversions is then put on the clean
branch, in one commit. Where the clean branch changed the same file meanwhile it is refused,
named, and nothing is folded. Only a `feature.yaml` (and `repo/formerly.yaml`) is put together
from both: its heads and its old names are lists that only grow, and the rest is written once.

The last commit of the branch in the old layout says what there was. Work nobody committed is
somebody's who is still at it: it is refused, named.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import dataclasses
import shlex
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

from fr.artifacts import paths
from fr.artifacts.bookkeeping import FilesBookkeeping
from fr.artifacts.clean_index import FORMERLY_FILE, REPO_DIR
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.artifacts.feature_kind import (
    FeatureFile,
    RepoFormerly,
    parse_feature,
    parse_repo_formerly,
    render_feature,
    render_repo_formerly,
)
from fr.artifacts.layout import FEATURE_FILE
from fr.artifacts.view import ViewUnreachable, _git
from fr.git_policy.push import run_git
from fr.placement import forms, unconverted
from fr.placement.convert import Built, build
from fr.placement.convert_run import REMOTE, Place, _alone, _push, _tell_default, place_of
from fr.placement.join import KEPT
from fr.placement.pins import Pin, pins_of
from fr.settings import SettingsError

ATTEMPTS: Final = 3
"""How often a fold is made again because somebody committed in the shared checkout meanwhile."""

Entry = tuple[str, str]
"""(mode, blob) of a file."""


class StragglerError(SettingsError):
    """What an older fr wrote could not be folded in, and why; nothing changed."""

    def __init__(self, why: str) -> None:
        super().__init__(
            f"an older fr wrote in the old layout after the placement branch was converted, and "
            f"that cannot be folded in, so nothing was folded: {forms.plain_lines(why)}"
        )


@dataclass(frozen=True)
class Folded:
    """One fold: the commit that holds it, on *onto*, and the old directories it is of."""

    sha: str
    onto: str
    old: tuple[str, ...]
    changed: tuple[str, ...]
    was_pushed: bool = False
    """Whether some of it is on the remote in the old layout."""

    def said(self) -> str:
        return (
            f"{len(self.changed)} file(s) that an older fr wrote in the old layout "
            f"({forms.few(self.old)}) are folded into the clean directories"
        )


@dataclass(frozen=True)
class _Change:
    """A file of the clean layout as two conversions have it."""

    before: Entry | None
    after: Entry | None
    old: str
    """Where the older fr has it."""
    mine: bool
    """Whether only this clone has it: what came in on the remote has not."""


# --- reading ------------------------------------------------------------------------------------


def _entries(repo: Path, commit: str) -> dict[str, Entry]:
    out: dict[str, Entry] = {}
    for raw in _git(repo, ["ls-tree", "-r", "-z", "--full-tree", commit]).split(b"\0"):
        if raw:
            head, _, name = raw.partition(b"\t")
            mode, _, sha = head.decode().split(" ")
            out[name.decode("utf-8", "surrogateescape")] = (mode, sha)
    return out


def _date(repo: Path, commit: str) -> int:
    return int(_git(repo, ["show", "-s", "--format=%ct", commit]).decode())


def _inside(place: Place, path: str) -> str | None:
    """*path* below the placement's root, or None when it is outside."""
    prefix = f"{place.base}/" if place.base else ""
    return path.removeprefix(prefix) if path.startswith(prefix) else None


def _is_old(place: Place, path: str) -> bool:
    rel = _inside(place, path)
    return rel is not None and forms.old_place(rel) is not None


def last_old(place: Place, commit: str) -> str | None:
    """The newest commit of *commit*'s first parents that is in the old layout alone: what the
    branch was converted from. None for a branch that never was in it."""
    line = _git(place.repo, ["rev-list", "--first-parent", commit, "--"]).decode().split()
    low, high = 0, len(line)  # the clean layout, once there, stays
    while low < high:
        mid = (low + high) // 2
        if unconverted.forms_at(place.repo, line[mid], place.base).clean:
            low = mid + 1
        else:
            high = mid
    if low == len(line):
        return None
    return line[low] if unconverted.forms_at(place.repo, line[low], place.base).old else None


# --- the two sides ------------------------------------------------------------------------------


@dataclass
class _Fold:
    """The fold of what is in the old layout onto *onto*, a commit that is in the clean one but
    for that."""

    place: Place
    onto: str
    default: str | None
    changes: dict[str, _Change] = field(default_factory=dict)
    old: set[str] = field(default_factory=set)
    """The old directories that something came from."""
    own: tuple[str | None, str] | None = None
    """The commits that this clone's own change is between."""

    def __post_init__(self) -> None:
        self.repo = self.place.repo
        self.there = _entries(self.repo, self.onto)
        self.left = {n for n in self.there if _is_old(self.place, n)}
        self.clean = {n: e for n, e in self.there.items() if n not in self.left}
        self.pins, self.merges = self._known()

    def _known(self) -> tuple[list[Pin], dict[str, str]]:
        """The names the clean branch has, for the two conversions to give the same ones, and
        where each of its features merged, by its old names."""
        from fr.placement.merged import merged_features

        only = self._commit(self.clean, (self.onto,), "the clean files")
        layout: CleanLayout = clean_over(
            unconverted._copy(self.repo, only, self.place.base, only),
            self.place.placement, product=self.place.product,
        )  # fmt: skip
        files = {fid: e.file for fid, e in layout.index.entries.items() if e.file is not None}
        pins = {p.id: p for p in pins_of(files)}
        for fid, file in files.items():
            # one that began in the clean layout keeps its name too, and is its branch's
            marks = {("branch", file.branch)} if file.branch is not None else set()
            known = pins.get(fid) or Pin(fid, (), frozenset())
            pins[fid] = dataclasses.replace(known, marks=known.marks | marks)
        merges: dict[str, str] = {}
        for f in merged_features(layout, self.place.product).features:
            entry = files.get(f.feature)
            if entry is None:
                continue
            was = entry.formerly.features if entry.formerly is not None else []
            named = was or ([paths.feature_id(entry.branch)] if entry.branch else [])
            merges |= {name: f.sha for name in named}
        return list(pins.values()), merges

    def _commit(self, entries: Mapping[str, Entry], parents: Iterable[str], why: str) -> str:
        """A commit of *entries*, which no ref names, dated after its parents."""
        with tempfile.TemporaryDirectory(prefix="fr-index-") as tmp:
            env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
            rows = b"".join(
                f"{mode} {sha}\t".encode() + name.encode("utf-8", "surrogateescape") + b"\0"
                for name, (mode, sha) in sorted(entries.items())
            )
            _git(self.repo, ["read-tree", "--empty"], env=env)
            _git(self.repo, ["update-index", "-z", "--index-info"], rows, env=env)
            tree = _git(self.repo, ["write-tree"], env=env).decode().strip()
        own = [*parents]
        when = max((_date(self.repo, p) for p in [*own, self.onto]), default=0) + 1
        return unconverted._commit_of(self.repo, tree, own[0] if own else "", str(when), why)

    def _build(self, commit: str) -> tuple[Built, dict[str, Entry]]:
        made = build(
            self.repo, commit, base=self.place.base, product=self.place.product,
            default_branch=self.default, pins=self.pins, merges=self.merges,
        )  # fmt: skip
        return made, _entries(self.repo, made.sha)

    def add(self, before: str | None, after: str, *, mine: bool = False) -> None:
        """What changed between two commits in the old layout, as the clean one has it. *mine*:
        in this clone alone."""
        if mine:
            self.own = (before, after)
        made, now = self._build(after)
        was = self._build(before)[1] if before is not None else {}
        if before is not None:
            self._dirs(_entries(self.repo, before), _entries(self.repo, after))
        else:
            self._dirs({}, _entries(self.repo, after))
        prefix = f"{self.place.base}/" if self.place.base else ""
        from_ = {f"{prefix}{f.rel}/{p.path}": p.old for f in made.joined.features for p in f.files}
        from_ |= {f"{prefix}{f.rel}/{p.path}": p.old for f in made.joined.features for p in f.late}
        from_ |= {f"{prefix}{p.path}": p.old for p in made.joined.shared}
        for path in sorted(was.keys() | now.keys()):
            if was.get(path) == now.get(path) or _inside(self.place, path) in KEPT:
                continue  # the README is fr's own text, which this fr has written
            change = _Change(was.get(path), now.get(path), from_.get(path, path), mine)
            first = self.changes.get(path)
            if first is not None and first.after != change.after:
                raise StragglerError(
                    f"{forms.plain(change.old)}: what was pushed and what is here differ."
                    f"{self._mine_by_hand({path: change})}"
                )
            self.changes[path] = change

    def _dirs(self, before: Mapping[str, Entry], after: Mapping[str, Entry]) -> None:
        for path in before.keys() | after.keys():
            if before.get(path) != after.get(path) and (rel := _inside(self.place, path)):
                where = forms.old_place(rel)
                if where is not None:
                    self.old.add(where)

    def add_left(self) -> None:
        """The old directories that are beside the clean ones, as if they had been written on
        the last commit in the old layout."""
        if not self.left:
            return
        origin = last_old(self.place, self.onto)
        whole = _entries(self.repo, origin) if origin is not None else {}
        new = dict(whole)
        for path in sorted(self.left):
            entry = self._on(whole.get(path), self.there[path], path)
            if entry is not None:
                new[path] = entry
        self.old |= {d for n in self.left if (d := forms.old_place(str(_inside(self.place, n))))}
        if new != whole:
            parents = [origin] if origin is not None else []
            self.add(origin, self._commit(new, parents, "what an older fr wrote"))

    def _on(self, was: Entry | None, now: Entry, path: str) -> Entry | None:
        """The file *path* that the conversion took away and an older fr made again: None when
        it says nothing new. What goes on from the old one is an edit of it; anything else would
        take away what the old one held."""
        if was is None:
            return now
        if was == now:
            return None
        name = str(_inside(self.place, path))
        book = FilesBookkeeping(Path(*Path(name).parts[:2]))
        own = Path(name)
        if own == book.where("base"):
            return None  # written once, at the first claim
        old, new = (_git(self.repo, ["cat-file", "blob", e[1]]) for e in (was, now))
        if own == book.where("heads"):
            lines = dict.fromkeys([*old.splitlines(), *new.splitlines()])
            return was[0], self._blob(b"".join(line + b"\n" for line in lines))
        if new.startswith(old):
            return now
        raise StragglerError(
            f"both sides changed {forms.plain(name)}: the conversion moved it, and an older fr "
            "wrote another one at its old place. Put what is new in it into the clean file by "
            "hand (`fr spec show` and `fr status` name the places), and take the old file "
            f"away{self._where()}"
        )

    def _blob(self, text: bytes) -> str:
        return _git(self.repo, ["hash-object", "-w", "--stdin"], text).decode().strip()

    # --- putting it on the clean branch

    def made(self) -> Folded | None:
        """The commit that has every change; None when there is none and nothing to take away."""
        if not self.changes and not self.left:
            return None
        out = dict(self.clean)
        both: dict[str, _Change] = {}
        changed: list[str] = []
        for path, change in self.changes.items():
            now = self.clean.get(path)
            if now == change.after:
                continue
            if now == change.before:
                after = change.after
            else:
                after = self._together(path, change, now)
                if after is None:
                    both[path] = change
                    continue
            changed.append(path)
            if after is None:
                out.pop(path, None)
            else:
                out[path] = after
        if both:
            # what came in on the remote first: this clone's own can follow only then
            first = {p: c for p, c in both.items() if not c.mine} or both
            told = forms.few([f"{change.old} (now {path})" for path, change in first.items()])
            if first is both:
                raise StragglerError(f"both sides changed {told}.{self._mine_by_hand(both)}")
            raise StragglerError(
                f"both sides changed {told}. Put the two together by hand: bring the clean file "
                f"up to date, and take the change of the old one back{self._where()}"
            )
        sha = self._commit(out, (self.onto,), self._message(changed))
        self._judge(sha)
        return Folded(sha, self.onto, tuple(sorted(self.old)), tuple(changed))

    def _aside(self) -> Path:
        """Where the steps keep something: below the repository's own git directory, where no
        other user can write and no checkout sees it. They make it themselves."""
        asked = ["rev-parse", "--path-format=absolute", "--git-common-dir"]
        return Path(_git(self.place.shared, asked).decode().rstrip("\n")) / "fr-by-hand"

    def _where(self) -> str:
        """Where to do by hand what the pushed branch needs, when the shared checkout has not
        the clean files yet: in a checkout beside it."""
        shared = self.place.shared
        head = unconverted.commit_of(shared, "HEAD")
        if unconverted.forms_at(self.repo, head, self.place.base).clean:
            return ""
        ref = self.place.ref  # the operator's (a stealth tracking branch): data, never a word
        if none := _no_command([*self.left, ref]):
            return f". {none}"
        git = f"git -C {shlex.quote(str(shared))}"
        aside = shlex.quote(str(self._aside() / self.onto[:12]))
        old = " ".join(shlex.quote(n) for n in sorted(self.left))
        onto, push = shlex.quote(self.onto), f"{shlex.quote(REMOTE)} {shlex.quote(f'HEAD:{ref}')}"
        return (
            f". {shared} is in the old layout still, so do it in a checkout of its own, in this "
            "order:\n"
            f"1. make it:\n    {git} worktree add --detach {aside} {onto}\n"
            f"2. change the clean file in {aside}, and take the old ones away:\n"
            f"    git -C {aside} --literal-pathspecs rm --quiet -- {old}\n"
            f"3. commit and push it:\n    git -C {aside} commit --quiet --all -m "
            "'put together by hand'\n"
            f"    git -C {aside} push {push}\n"
            f"4. take the checkout away, and run the command again:\n"
            f"    {git} worktree remove {aside}"
        )

    def _mine_by_hand(self, both: Mapping[str, _Change]) -> str:
        """How to put the two sides together when one of them is this clone's alone, in commits
        of the old layout: until it is taken back the shared checkout cannot move on, and the
        clean file is not in it."""
        assert self.own is not None  # noqa: S101 — a change of this clone's is between two
        before, after = self.own
        shared = self.place.shared
        was = _entries(self.repo, before) if before is not None else {}
        now = _entries(self.repo, after)
        files = {c.old for c in both.values()}
        if not all(_is_old(self.place, f) for f in files):
            # a file that is made of several: every change of the old ones goes the same way
            files = {n for n in was.keys() | now.keys()
                     if was.get(n) != now.get(n) and _is_old(self.place, n)}  # fmt: skip
        if none := _no_command([*files, *both]):
            return f" Put the two together by hand. {none}"
        git = f"git -C {shlex.quote(str(shared))} --literal-pathspecs"
        aside = self._aside()
        keep, back = [], []
        for n, name in enumerate(sorted(files), 1):
            if name in now:
                copy = aside / f"{after[:12]}-{n}"
                keep.append(f"    {git} show {shlex.quote(f'{after}:{name}')} > "
                            f"{shlex.quote(str(copy))}\n")  # fmt: skip
            back.append(f"    {git} restore --source={before} --staged --worktree -- "
                        f"{shlex.quote(name)}\n" if name in was
                        else f"    {git} rm --quiet -- {shlex.quote(name)}\n")  # fmt: skip
        clean = [str(shared / path) for path in sorted(both)]
        put = " ".join(shlex.quote(path) for path in sorted(both))
        return (
            f" {shared} is in the old layout still, so the clean file is not there yet. Put the "
            "two together by hand, in this order:\n"
            "1. keep what is yours:\n"
            f"    mkdir -p -m 700 {shlex.quote(str(aside))}\n{''.join(keep)}"
            f"2. take it back there, so that nothing is in the way:\n{''.join(back)}"
            f"    {git} commit --quiet -m 'take back, to put together by hand'\n"
            "3. bring the checkout up to the branch:\n    fr placement convert --yes\n"
            f"4. put what you kept into {', '.join(clean)}, and commit it:\n"
            f"    {git} add -- {put} && {git} commit --quiet -m 'put together by hand'"
        )

    def _message(self, changed: list[str]) -> str:
        from fr.git_policy.templates import fr_message

        return fr_message(
            self.place.product,
            f"chore(fr): fold in what an older fr wrote ({len(changed)} files)\n\n"
            f"Old layout: {forms.few(self.old)}",
            of_run=False,
        )

    def _together(self, path: str, change: _Change, now: Entry | None) -> Entry | None:
        """The two versions of a file that only fr writes, put together; None for any other."""
        if now is None or change.after is None:
            return None
        rel = str(_inside(self.place, path))
        if rel == f"{REPO_DIR}/{FORMERLY_FILE}":
            parse: Any = parse_repo_formerly
            render: Any = render_repo_formerly
        elif rel.startswith(f"{paths.FEATURES_DIR}/") and rel.endswith(f"/{FEATURE_FILE}"):
            parse, render = parse_feature, render_feature
        else:
            return None

        def read(entry: Entry | None) -> dict[str, Any]:
            if entry is None:
                return {}
            text = _git(self.repo, ["cat-file", "blob", entry[1]]).decode()
            model: FeatureFile | RepoFormerly = parse(text, path)
            return model.model_dump(exclude_none=True)

        joined = _join(read(change.before), read(change.after), read(now))
        if joined is None:
            return None
        return now[0], self._blob(render(parse(yaml.safe_dump(joined), path)).encode())

    def _judge(self, sha: str) -> None:
        """The fold is in the clean layout alone, and no feature has a problem it had not."""
        base = self.place.base
        if unconverted.forms_at(self.repo, sha, base).old:
            raise StragglerError("some of it is in the old layout still, a defect of fr")
        found = clean_over(
            unconverted._copy(self.repo, sha, base, sha), self.place.placement,
            product=self.place.product,
        ).index.problems()  # fmt: skip
        was = clean_over(
            unconverted._copy(self.repo, self.onto, base, self.onto), self.place.placement,
            product=self.place.product,
        ).index.problems()  # fmt: skip
        new = [f"{fid}: {p}" for fid, ps in found.items() for p in ps if p not in was.get(fid, [])]
        if new:
            raise StragglerError(f"it would leave {forms.few(new)}")


def _no_command(names: Iterable[str]) -> str:
    """Why no command is printed that has *names*, which come from the branch, in it: quoted for
    a shell, one that does not print still changes what the terminal shows. Empty when all do."""
    odd = [n for n in names if not n.isprintable()]
    return f"fr prints no command for it: {forms.few(odd)} is no name to copy" if odd else ""


def _join(before: Any, after: Any, now: Any) -> Any | None:
    """*now* with what *after* added to *before*: of a list what is new, of a mapping each key,
    of a value the one that is there. None where a name would mean two things."""
    if isinstance(now, dict):
        out = dict(now)
        for key, value in (after or {}).items():
            if key not in out:
                out[key] = value
            elif isinstance(value, dict | list):
                held = _join((before or {}).get(key), value, out[key])
                if held is None:
                    return None
                out[key] = held
            elif out[key] != value and key not in _ONCE:
                return None
        return out
    if isinstance(now, list):
        had = before or []
        return [*now, *(v for v in after if v not in had and v not in now)]
    return now


_ONCE: Final = frozenset({"fr_schema", "branch", "fork", "base"})
"""What a `feature.yaml` says once (R4): the one that is there stands."""


# --- doing it -----------------------------------------------------------------------------------


def pushed(place: Place, tip: str) -> Folded | None:
    """What is in the old layout on the pushed branch, at *tip*, folded in."""
    fold = _Fold(place, tip, _tell_default(place))
    fold.add_left()
    return fold.made()


def _fetched(place: Place) -> str:
    """The branch as the remote has it now, or, offline, as it was fetched last; empty when this
    clone never had it."""
    from fr.placement.own import pushed_name

    checkout = place.shared if place.placement == paths.STEALTH else place.repo
    ref = pushed_name(place.placement, checkout)
    run_git(checkout, ["fetch", "--quiet", "--no-tags", REMOTE, f"+{place.ref}:{ref}"])
    return unconverted.commit_of(checkout, ref)


def _replayed(place: Place) -> None:
    """This clone's own commits, all in the clean layout, on top of the pushed branch."""
    from fr.git_policy.push import PushRefusedError, replay
    from fr.placement import stealth

    if place.placement == paths.STEALTH:
        found = stealth.marker_tracking(place.product)
        assert found is not None  # noqa: S101 — `place_of` read it
        stealth.sync(place.shared, found[0])
        return
    try:
        replay(place.shared, REMOTE)
    except PushRefusedError as e:
        raise StragglerError(str(e)) from e


def _not_committed(place: Place) -> list[str]:
    """The files of the old layout in the shared checkout that differ from its HEAD."""
    told = _git(place.shared, ["status", "--porcelain", "-z", "--no-renames",
                               "--untracked-files=all"])  # fmt: skip
    files = [w[3:] for w in told.decode("utf-8", "surrogateescape").split("\0") if w]
    return [f for f in files if _is_old(place, f)]


def _ancestor(repo: Path, a: str, b: str) -> bool:
    return run_git(repo, ["merge-base", "--is-ancestor", a, b]).returncode == 0


def _warn(text: str) -> None:
    print(f"fr: {forms.plain_lines(text)}", file=sys.stderr)


def fold_in(product: Path, *, emit: Callable[[str], None] = _warn) -> bool:
    """R21: bring the shared checkout of the placement branch up to the converted one, with what
    an older fr wrote in the old layout folded in, as one commit for the next push. False when
    there was none, or the pushed branch is not converted. Every session's work in that checkout
    is folded, for they share its one branch. `StragglerError` names why it cannot be."""
    from fr.placement import quiet

    place = place_of(Path(product))
    if not (place.shared / ".git").exists():
        if place.placement == paths.STEALTH or place.shared != quiet.worktree_path(place.product):
            return False
        quiet.ensure_worktree(place.product)
    with _alone(place):
        for _ in range(ATTEMPTS):
            tip = _fetched(place)
            if not tip or not unconverted.forms_at(place.repo, tip, place.base).clean:
                return False
            try:
                folded = _fold_here(place, tip)
                break
            except _MovedOnError:
                continue  # what was committed there is folded too
            except ViewUnreachable as e:
                raise StragglerError(str(e)) from e
        else:
            raise StragglerError(
                f"commits keep being made in {place.shared} ({ATTEMPTS} attempts). Each is on "
                f"`{place.branch}` there; run the command again when the session that makes them "
                "is done"
            )
        if folded is None:
            return False
        sent = folded.was_pushed and _sent(place, folded.sha, tip)
        _forget()
    emit(
        f"{folded.said()}, in one commit ({folded.sha[:12]}) that "
        + (f"is pushed to {place.name}" if sent else "the next push sends")
    )
    return True


def _sent(place: Place, sha: str, tip: str) -> bool:
    """Whether the fold is pushed, at once: what it is of was pushed, and no reader of the
    branch, its CI included, gets an answer while both layouts are there. One that cannot be
    pushed now goes with the next push."""
    try:
        if not _push(place, sha, tip):
            return False
    except SettingsError as e:
        _warn(str(e))
        return False
    _fetched(place)
    return True


def _fold_here(place: Place, tip: str) -> Folded | None:
    from fr.placement.quiet import fr_worktree_problem, head_branch

    def state() -> tuple[str, forms.Forms]:
        head = unconverted.commit_of(place.shared, "HEAD")
        return head, unconverted.forms_at(place.repo, head, place.base)

    def there() -> forms.Forms:
        return unconverted.forms_at(place.repo, tip, place.base)

    head, here = state()
    ours = _not_committed(place)
    if not (here.old or there().old or ours):
        return None  # each side is clean: the next push puts them together
    problem = fr_worktree_problem(place.shared, dirty=False)
    if problem is not None:
        raise StragglerError(problem)
    if head_branch(place.shared) != place.branch:
        raise StragglerError(f"{place.shared} is not on `{place.branch}`: check it out there")
    if ours:
        raise StragglerError(
            f"{place.shared} holds files of the old layout that are not committed "
            f"({forms.few(ours)}). Commit them there (`git -C {place.shared} add` and `commit`), "
            "or take them away, and run the command again"
        )
    if _ancestor(place.repo, head, tip):
        fold = pushed(place, tip)  # this clone is only behind
        _move(place, fold.sha if fold is not None else tip, head)
        return _here(place, tip, fold)
    since = _git(place.repo, ["merge-base", head, tip], missing_ok=True).decode().strip()
    if since and not unconverted.forms_at(place.repo, since, place.base).clean:
        both = _Fold(place, tip, _tell_default(place))
        both.add_left()
        both.add(
            since if unconverted.forms_at(place.repo, since, place.base).old else None,
            head,
            mine=True,
        )
        made = both.made()
        if made is None:
            # all that is here was taken back, or is there already
            _move(place, tip, head)
    else:
        if not _ancestor(place.repo, tip, head):
            _replayed(place)
            head, _ = state()
        made = pushed(place, head)
    if made is not None:
        _move(place, made.sha, head)
    return _here(place, tip, made)


def _here(place: Place, tip: str, made: Folded | None) -> Folded | None:
    if made is None:
        return None
    old = bool(unconverted.forms_at(place.repo, tip, place.base).old)
    return dataclasses.replace(made, was_pushed=old)


def _move(place: Place, sha: str, onto: str) -> None:
    """The shared checkout from *onto*, the commit that *sha* was made of, to *sha*; `_MovedOnError`
    when it is at another one. What is not committed there stays, and stops it when it is of a
    file that differs.

    A session commits there with plain git, which takes no lock of fr's, and no commit may end
    on no branch (R21). So it is not `git reset`, which moves away from whatever is there by
    then: git's own lock of the index is held from before HEAD is read, so no `git add` or
    `git commit` begins meanwhile, and HEAD is moved only from *onto*, as `git commit` moves it
    only from its parent. Of one that had begun before and this, the first to come stands, and
    the other changes nothing."""
    named = ["rev-parse", "--path-format=absolute", "--git-path", "index"]
    index = Path(_git(place.shared, named).decode().rstrip("\n"))
    lock = index.with_name(f"{index.name}.lock")
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise StragglerError(
            f"another git command is at work in {place.shared} ({lock} is there). Run the command "
            "again when it is done; when none is, one was stopped there: take that file away"
        ) from None
    try:
        with tempfile.TemporaryDirectory(prefix="fr-index-") as tmp:
            other = Path(tmp) / "index"
            shutil.copyfile(index, other)
            env = {"GIT_INDEX_FILE": str(other)}

            def files(old: str, new: str) -> str | None:
                """The files from *old* to *new*, as `git checkout` does it; why not."""
                done = run_git(place.shared, ["read-tree", "-m", "-u", old, new], env)
                return (done.stderr or done.stdout).strip() if done.returncode != 0 else None

            if unconverted.commit_of(place.shared, "HEAD") != onto:
                raise _MovedOnError
            run_git(place.shared, ["update-index", "-q", "--refresh"], env)
            if (why := files(onto, sha)) is not None:
                raise StragglerError(f"{place.shared} cannot be brought up to the branch ({why})")
            moved = run_git(place.shared, ["update-ref", "-m", "fr: to the clean layout", "HEAD",
                                           sha, onto])  # fmt: skip
            if moved.returncode != 0:
                if (why := files(sha, onto)) is not None:
                    raise StragglerError(
                        f"{place.shared} went on while it was brought up to the branch, and its "
                        f"files cannot be put back ({why}): every commit is on "
                        f"`{place.branch}`; see `git -C {place.shared} status`"
                    )
                raise _MovedOnError
            shutil.copyfile(other, lock)
    except BaseException:
        lock.unlink(missing_ok=True)
        raise
    lock.replace(index)  # from here on a lock there is another command's


class _MovedOnError(Exception):
    """Somebody committed in the shared checkout while what was to follow was made."""


def _forget() -> None:
    from fr.placement.move import paths_cache_reset

    unconverted.clear()
    paths_cache_reset()


__all__ = ["Folded", "StragglerError", "fold_in", "last_old", "pushed"]
