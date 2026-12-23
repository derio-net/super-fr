"""The next ticket of every live run of a repo, where it can start, and why not (spec
2026-12-batch-ready-tickets R1-R6, R9). It reads; it writes nothing.

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts import paths
from fr.git import GitUnavailableError, git_answer
from fr.run import tickets
from fr.run.model import RunState, RunStateError, parse_run_state
from fr.run.ticket_inputs import cause
from fr.run.ticket_source import TicketSource, checkout, feature_dirs, published
from fr.settings import SettingsError
from fr.workflow.model import WorkflowError

if TYPE_CHECKING:
    from fr.placement.live import MergedPrs

_WAKE_WORDS = {
    tickets.WAKE_RESTORE: "its inputs, contract or code moved since it was issued",
    tickets.WAKE_REPAIR: "an input, capability or selection must be repaired first",
    tickets.WAKE_CONTINUE: "it is paused until it is continued",
    tickets.WAKE_OPERATOR: "it waits for an operator's answer",
    tickets.WAKE_INSPECT: "a command's effect must be inspected first",
    tickets.WAKE_RETURN: "a session holds it until it returns",
    tickets.WAKE_REPAIR_PLAN: "its plan must be repaired first",
    tickets.WAKE_PUBLICATION: "a publication of this host is unfinished",
}
"""What each `wake` of a waiting unit means, in the words the listing gives."""

NO_WORKSPACE = "no workspace on this host"
BEHIND = "this checkout is behind the published state; bring it up to date"
AHEAD = "this host holds newer state of the run that is not published"
DIVERGED = "this host and the published state both changed"
UNPUBLISHED = "cursor not published"
NO_PRODUCT = "product branch not on the origin"
STEALTH = "a stealth run starts only on the host that has its workspace"
_READ_ERRORS = (
    OSError, ValueError, SettingsError, GitUnavailableError, RunStateError, WorkflowError,
)  # fmt: skip


@dataclass(frozen=True)
class Answer:
    ready: bool
    reason: str | None = None


@dataclass(frozen=True)
class Row:
    """One live run: its next ticket (`unit`, the projected decision), whether that can
    start on this host and elsewhere, and why the run is never offered (`withheld`)."""

    run: str
    placement: str
    unit: dict[str, Any]
    here: Answer
    elsewhere: Answer
    withheld: tuple[str, ...] = ()

    @property
    def offered(self) -> bool:
        return not self.withheld and (self.here.ready or self.elsewhere.ready)


@dataclass(frozen=True)
class Unreadable:
    """A run (or a workspace, or a record) that could not be read or judged. *transient*: the
    forge or a remote did not answer, so reading again may answer."""

    run: str
    reason: str
    transient: bool = False


@dataclass(frozen=True)
class Listing:
    rows: tuple[Row, ...]
    delivered: tuple[Row, ...]
    unreadable: tuple[Unreadable, ...]

    @property
    def transient(self) -> bool:
        """Whether this read waited on something that may answer otherwise next time: a forge
        or a remote that did not answer, or a publication of this host left unfinished."""
        return any(u.transient for u in self.unreadable) or any(
            r.unit.get("wake") == tickets.WAKE_PUBLICATION for r in self.rows
        )


@dataclass
class _Run:
    """What this host knows of one run before it is judged."""

    id: str
    placement: str
    feature: str | None = None
    branch: str | None = None
    state: RunState | None = None
    commit: str | None = None
    """The placement commit its published cursor is at."""
    workspace: Path | None = None
    local: bool = False
    """Its feature's files are in a checkout here (a workspace or the quiet `fr` checkout)."""


@dataclass
class _Reader:
    root: Path
    main: Path
    placement: str
    forge: MergedPrs | None
    origin: frozenset[str] | None
    runs: dict[str, _Run] = field(default_factory=dict)
    unreadable: list[Unreadable] = field(default_factory=list)
    settled: set[str] = field(default_factory=set)
    """The features judged not live, or not judged at all: none of their runs is a row."""
    unread_branches: set[str] = field(default_factory=set)
    """The branches whose workspace could not be read: named as such, never a row."""

    def run(self, run_id: str, placement: str) -> _Run:
        return self.runs.setdefault(run_id, _Run(run_id, placement))

    def refuse(self, what: str, exc: BaseException, *, transient: bool = False) -> None:
        self.unreadable.append(Unreadable(what, cause(exc, self.root, self.main), transient))


def main_checkout(root: Path) -> Path:
    """The main checkout of the repository *root* is a checkout of."""
    found = git_answer(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    common = Path(found.stdout.strip())
    if found.returncode or not common.is_dir():
        raise SettingsError(f"{root} is no git checkout")
    return common.parent if common.name == ".git" else common


class FetchError(SettingsError):
    """The origin could not be fetched."""


def fetch(main: Path) -> frozenset[str] | None:
    """Fetch every branch of the origin of the checkout *main* into `refs/remotes/origin/`,
    forced (a rewritten branch is no failure), with no tag and no `FETCH_HEAD`, and prune
    nothing: another tool may still need a ref whose branch is gone. The origin's branches;
    None when there is no origin. `FetchError` when the origin does not answer."""
    if not _has_origin(main):
        return None
    listed = git_answer(main, "ls-remote", "--heads", "origin")
    if listed.returncode:
        raise FetchError(f"the origin did not answer: {listed.stderr.strip()}")
    branches = frozenset(
        line.split("\t", 1)[1].removeprefix("refs/heads/")
        for line in listed.stdout.splitlines()
        if "\t" in line
    )
    if branches:
        specs = [f"+refs/heads/{b}:refs/remotes/origin/{b}" for b in sorted(branches)]
        done = git_answer(
            main, "fetch", "-q", "--no-tags", "--no-write-fetch-head", "origin", *specs
        )
        if done.returncode:
            raise FetchError(f"the origin could not be fetched: {done.stderr.strip()}")
    return branches


def fetch_tracking(main: Path) -> dict[str, str]:
    """Fetch the tracking branch of each stealth workspace of *main*: the branch of each
    workspace whose tracking repo did not answer, and why."""
    from fr.isolation.types import list_states
    from fr.placement import stealth

    failed = {}
    for state in list_states(main):
        if state.placement != paths.STEALTH or not state.tracking or state.acts_for:
            continue
        try:
            ref = stealth.parse_ref(state.tracking)
            clone = stealth.worktree_path(state.worktree, ref)
            spec = f"+refs/heads/{ref.branch}:refs/remotes/origin/{ref.branch}"
            done = git_answer(
                clone, "fetch", "-q", "--no-tags", "--no-write-fetch-head", "origin", spec
            )
            if done.returncode:
                failed[state.branch] = f"its tracking repo did not answer: {done.stderr.strip()}"
        except (SettingsError, OSError, GitUnavailableError) as exc:
            failed[state.branch] = f"its tracking repo did not answer: {exc}"
    return failed


def listing(
    root: Path,
    forge: MergedPrs | None,
    *,
    origin: frozenset[str] | None = None,
    unfetched: Mapping[str, str] | None = None,
) -> Listing:
    """Every live run of the repository *root* is a checkout of. *forge* says which branches
    merged (None: no forge, so only the merge graph does); *origin*, the origin's branches
    when they were asked for; *unfetched*, the workspaces (by branch) whose tracking repo did
    not answer (`fetch_tracking`). A placement branch or a default history that cannot be read
    raises (`SettingsError`); one run's problem is that run's `Unreadable`."""
    root = Path(root)
    main = main_checkout(root)
    placement = paths.outside_repo(main) or paths.REPO
    reader = _Reader(root, main, placement, forge, origin)
    for branch, why in (unfetched or {}).items():
        reader.unreadable.append(Unreadable(f"workspace {branch}", why, transient=True))
        reader.unread_branches.add(branch)
    _workspaces(reader)
    if placement == paths.QUIET:
        _quiet(reader)
    elif placement == paths.REPO:
        _repo(reader)
    rows: list[Row] = []
    delivered: list[Row] = []
    for run in sorted(reader.runs.values(), key=lambda r: r.id):
        if run.branch in reader.unread_branches:
            continue
        try:
            row = _row(reader, run)
        except _READ_ERRORS as exc:
            reader.refuse(run.id, exc)
            continue
        if row is None:
            continue
        (delivered if row.unit.get("action") == "complete" else rows).append(row)
    return Listing(tuple(rows), tuple(delivered), tuple(reader.unreadable))


# --- what this host has --------------------------------------------------------------------


def _workspaces(reader: _Reader) -> None:
    """Each run a workspace of this repo holds, and each workspace or record that cannot be
    read. One that acts for a gate stage is no run's."""
    from fr.artifacts.layout import held_here, layout_for
    from fr.isolation.types import list_states, state_dir, state_path

    states = list_states(reader.main)
    known = {state_path(reader.main, s.branch) for s in states}
    for record in sorted(state_dir(reader.main).glob("*.json")):
        if record not in known:
            reason = "a workspace record this fr cannot read (written by a newer fr?)"
            reader.unreadable.append(Unreadable(f"workspace record {record.name}", reason))
    found = [(s.worktree, s.branch, s.acts_for) for s in states]
    here = reader.root.resolve()
    if here != reader.main.resolve() and all(Path(w).resolve() != here for w, *_ in found):
        found.append((here, "", None))
    for worktree, branch, acts_for in found:
        if acts_for:
            continue
        what = f"workspace {branch or worktree}"
        if not Path(worktree).is_dir():
            reader.unreadable.append(Unreadable(what, "its directory is gone"))
            continue
        try:
            placement = paths.outside_repo(Path(worktree)) or paths.REPO
            layout = layout_for(Path(worktree), read_only=True)
            for path in held_here(layout, "run").values():
                found_id = layout.id_of(path)
                run_id = found_id[1] if found_id else path.stem
                state = _cursor(run_id, path.read_text(), _names_in(layout, layout.own))
                run = reader.run(run_id, placement)
                run.workspace, run.local = Path(worktree), True
                run.feature, run.branch, run.state = layout.own, state.branch, state
        except _READ_ERRORS as exc:
            reader.refuse(what, exc)
            reader.unread_branches.add(branch)


def _names_in(layout: Any, feature: str | None) -> Callable[[str, object], bool]:
    """Whether *layout* files a run served as its first argument under the id its second names."""
    from fr.artifacts.layout import names_run

    return lambda served, field: names_run(layout, served, field, feature=feature)


def _cursor(run_id: str, text: str, names: Callable[[str, object], bool]) -> RunState:
    """The cursor *text* of the run *run_id*; one whose `run:` is no name of its file (#2055)
    refuses (`fr.run.cursors.checked_run_id`)."""
    from fr.run.cursors import checked_run_id

    state = parse_run_state(text)
    if checked_run_id(run_id, state.run, lambda field: names(run_id, field)) != state.run:
        raise RunStateError(f"{run_id}: its cursor names the run {state.run!r}")
    return state


# --- what is published ---------------------------------------------------------------------


def _quiet(reader: _Reader) -> None:
    """The runs of `origin/fr`, judged live by `fr.placement.live`, and those of features that
    sit in this host's `fr` checkout only."""
    from fr.artifacts.view import FileProblem
    from fr.placement.live import ForgeHistoryError, LiveFeatures
    from fr.placement.view import PlacementView

    view = PlacementView(paths.QUIET, reader.main, paths.MEMORY_REF, "", reader.main)
    layout = view.layout()
    if layout.pushed != (reader.main, view.tip()):
        raise SettingsError("origin/fr is still in the old layout; convert it before listing")
    problems: list[FileProblem] = []
    cursors = view.every("run", problems=problems)
    for p in problems:
        reader.unreadable.append(Unreadable(p.key.removesuffix(".yaml"), p.why))
    live = LiveFeatures(view)
    live.read(cursors)
    commit = view.tip()
    for fid, texts in cursors.items():
        try:
            judged = live.state(fid, reader.forge or _NoForge())
        except ForgeHistoryError as exc:
            judged = None
            reader.refuse(fid, exc, transient=True)
        except SettingsError as exc:
            judged = None
            reader.refuse(fid, exc)
        if judged != "live":
            reader.settled.add(fid)
            for gone in [r for r in reader.runs.values() if r.feature == fid]:
                del reader.runs[gone.id]
            continue
        for name, text in texts.items():
            if not name.endswith(".yaml") or "/" in name:
                continue
            run_id = name.removesuffix(".yaml")
            try:
                state = _cursor(run_id, text, _names_in(view.layout(), fid))
            except _READ_ERRORS as exc:
                reader.refuse(run_id, exc)
                continue
            run = reader.run(run_id, paths.QUIET)
            run.feature, run.branch, run.commit = fid, state.branch, commit
            run.state = run.state or state
    _fr_checkout(reader)


def _fr_checkout(reader: _Reader) -> None:
    """The features of this host's quiet `fr` checkout that are not pushed: listed, though
    neither answer can say yes."""
    from fr.artifacts.clean_layout import clean_over
    from fr.placement.quiet import worktree_path

    top = worktree_path(reader.main)
    if not (top / ".git").exists():
        return
    try:
        layout = clean_over(top, paths.QUIET, product=reader.main)
        held = [
            (fid, run_id, path)
            for fid in layout.index.entries
            if fid not in reader.settled
            for run_id, path in layout.held("run", feature=fid).items()
        ]
    except _READ_ERRORS as exc:
        reader.refuse("the quiet fr checkout", exc)
        return
    named = {u.run for u in reader.unreadable}
    for fid, run_id, path in held:
        run = reader.runs.get(run_id)
        if run is not None:
            run.local = True
            continue
        try:
            state = _cursor(run_id, path.read_text(), _names_in(layout, fid))
        except _READ_ERRORS as exc:
            if run_id not in named:
                reader.refuse(run_id, exc)
            continue
        run = reader.run(run_id, paths.QUIET)
        run.feature, run.branch, run.state, run.local = fid, state.branch, state, True


class _NoForge:
    """No forge to ask: a branch merged only by a squash is not known."""

    def merged_prs(self, branch: str, *, strict: bool = False) -> list[Any]:
        return []


def _repo(reader: _Reader) -> None:
    """Under `repo` a run belongs to the branch its cursor names: every remote-tracking
    branch's cursors in one batched read, a copy on another branch ignored when its own
    branch carries it or it landed, and every run the default ref holds landed."""
    from fr.artifacts.layout import repo_rel
    from fr.placement.live import landed_on_default
    from fr.placement.merged import default_ref

    default, why = default_ref(reader.main)
    if default is None:
        if reader.origin is None and not _has_origin(reader.main):
            return  # no origin: the workspaces are all there is
        raise SettingsError(why or "no default ref")
    tips = _remote_tips(reader.main, default)
    runs_dir = repo_rel("run", "x").rsplit("/", 1)[0]
    trees = _cursor_blobs(reader.main, tips, runs_dir)
    on_default = _cursor_blobs(reader.main, {"": default}, runs_dir).get("", {})
    blobs = sorted({sha for found in trees.values() for sha in found.values()})
    texts = dict(zip(blobs, _blob_texts(reader.main, blobs), strict=True))
    carried: dict[str, set[str]] = {}
    parsed: dict[tuple[str, str], RunState | Exception] = {}
    for branch, found in trees.items():
        for run_id, sha in found.items():
            try:
                parsed[(branch, run_id)] = _cursor(run_id, texts[sha], lambda *_: False)
            except _READ_ERRORS as exc:
                parsed[(branch, run_id)] = exc
            carried.setdefault(run_id, set()).add(branch)
    wanted = {
        run_id: state.branch for (_, run_id), state in parsed.items() if isinstance(state, RunState)
    }
    wanted.update({r.id: r.branch for r in reader.runs.values() if r.branch})
    landed = landed_on_default(reader.main, wanted) if wanted else set()
    for (branch, run_id), state in sorted(parsed.items()):
        copy = on_default.get(run_id) == trees[branch][run_id]
        if isinstance(state, Exception):
            if not copy:
                reader.refuse(run_id, state)
            continue
        if run_id in landed or copy:
            continue
        if state.branch != branch:
            if state.branch not in carried.get(run_id, set()) and not _local(reader, run_id):
                reader.unreadable.append(Unreadable(run_id, (
                    f"its cursor on {branch} names the branch {state.branch}, which does not "
                    "exist or does not carry it"
                )))  # fmt: skip
            continue
        run = reader.run(run_id, paths.REPO)
        run.branch, run.commit = branch, tips[branch]
        run.state = run.state or state
    for run_id in landed:
        reader.runs.pop(run_id, None)


def _local(reader: _Reader, run_id: str) -> bool:
    run = reader.runs.get(run_id)
    return run is not None and run.workspace is not None


def _has_origin(root: Path) -> bool:
    return git_answer(root, "remote", "get-url", "origin").returncode == 0


def _remote_tips(root: Path, default: str) -> dict[str, str]:
    """Branch -> commit of every remote-tracking branch of origin but the default one."""
    out = git_answer(
        root, "for-each-ref", "--format=%(objectname) %(refname)", "refs/remotes/origin/"
    ).stdout
    tips = {}
    for line in out.splitlines():
        sha, _, ref = line.partition(" ")
        branch = ref.removeprefix("refs/remotes/origin/")
        if ref != default and branch != "HEAD":
            tips[branch] = sha
    return tips


def _cursor_blobs(root: Path, tips: Mapping[str, str], runs_dir: str) -> dict[str, dict[str, str]]:
    """Branch -> run id -> blob of each cursor directly in *runs_dir* at each tip: one git
    process for all of them."""
    from fr.artifacts.view import _objects

    names = list(tips)
    found = _objects(root, [f"{tips[n]}:{runs_dir}" for n in names])
    out: dict[str, dict[str, str]] = {}
    for name, got in zip(names, found, strict=True):
        if got is None or got[1] != b"tree":
            continue
        out[name] = {
            entry.removesuffix(".yaml"): sha
            for entry, sha in _tree_entries(got[2])
            if entry.endswith(".yaml")
        }
    return out


def _tree_entries(raw: bytes) -> Iterator[tuple[str, str]]:
    """(name, blob id) of each file entry of a raw tree object."""
    pos = 0
    while pos < len(raw):
        space = raw.index(b" ", pos)
        nul = raw.index(b"\0", space)
        mode, name = raw[pos:space], raw[space + 1 : nul].decode("utf-8", "surrogateescape")
        sha = raw[nul + 1 : nul + 21].hex()
        pos = nul + 21
        if mode in (b"100644", b"100755"):
            yield name, sha


def _blob_texts(root: Path, blobs: list[str]) -> list[str]:
    from fr.artifacts.view import _objects

    return [
        got[2].decode("utf-8", "surrogateescape") if got is not None else ""
        for got in _objects(root, blobs)
    ]


# --- judging one run -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Compare:
    """This host's copy of a run against the published one."""

    behind: bool = False
    ahead: bool = False

    @property
    def diverged(self) -> bool:
        return self.behind and self.ahead


def _row(reader: _Reader, run: _Run) -> Row | None:
    assert run.state is not None
    state = run.state
    if run.placement == paths.STEALTH:
        if not _stealth_live(reader, run):
            return None
        compare = _Compare()
    elif run.commit is None and run.workspace is None:
        no = Answer(False, f"not published, {NO_WORKSPACE}")
        return _undecided(run, state, no, no)
    else:
        compare = _compare(reader, run)
    if run.workspace is not None and (not compare.behind or run.commit is None):
        source = checkout(run.workspace, origin=reader.origin)
        unit, manifest = tickets.project(source, run.id), source.manifest(state)
    elif run.branch is None or not _sha(reader.main, f"refs/remotes/origin/{run.branch}"):
        here = Answer(False, NO_WORKSPACE if run.workspace is None else BEHIND)
        return _undecided(run, state, here, Answer(False, NO_PRODUCT))
    else:
        with _published(reader, run) as source:
            unit, manifest = tickets.project(source, run.id), source.manifest(state)
    withheld = tuple(
        why
        for why, holds in (
            ("schema-1 workflow", manifest.schema_version == 1),
            ("paused", bool(state.paused)),
            ("solo staffing", manifest.staffing == "solo"),
        )
        if holds
    )
    return Row(
        run.id, run.placement, unit, _here(run, unit, compare), _elsewhere(run, unit, compare),
        withheld,
    )  # fmt: skip


@contextmanager
def _published(reader: _Reader, run: _Run) -> Iterator[TicketSource]:
    assert run.commit is not None and run.branch is not None
    product = _sha(reader.main, f"refs/remotes/origin/{run.branch}")
    assert product is not None
    with published(
        reader.main, run.placement, commit=run.commit, branch=run.branch, product=product,
        feature=run.feature, origin=reader.origin,
    ) as source:  # fmt: skip
        yield source


def _undecided(run: _Run, state: RunState, here: Answer, elsewhere: Answer) -> Row:
    """A run no source here can decide (its cursor is in this host's `fr` checkout only, or
    its product branch is on no origin): its cursor's step, and why neither can start it."""
    unit = {"run": run.id, "step": state.cursor, "item": None, "station": None, "action": None}
    return Row(run.id, run.placement, unit, here, elsewhere)


def _waits(unit: Mapping[str, Any]) -> str | None:
    """Why the projected *unit* waits, in words, or None when it does not."""
    if unit.get("action") not in ("wait", "complete"):
        return None
    if unit.get("action") == "complete":
        return "the run is delivered"
    words = _WAKE_WORDS.get(str(unit.get("wake")), "it waits")
    blockers = ", ".join(str(b) for b in unit.get("blockers") or ())
    return f"{words}: {blockers}" if blockers else words


def _here(run: _Run, unit: Mapping[str, Any], compare: _Compare) -> Answer:
    if run.workspace is None:
        return Answer(False, NO_WORKSPACE)
    if compare.diverged:
        return Answer(False, DIVERGED)
    if compare.behind:
        return Answer(False, BEHIND)
    waits = _waits(unit)
    return Answer(False, waits) if waits else Answer(True)


def _elsewhere(run: _Run, unit: Mapping[str, Any], compare: _Compare) -> Answer:
    if run.placement == paths.STEALTH:
        return Answer(False, STEALTH)
    if run.commit is None:
        return Answer(False, UNPUBLISHED)
    if compare.diverged:
        return Answer(False, DIVERGED)
    if compare.ahead:
        return Answer(False, AHEAD)
    if waits := _waits(unit):
        return Answer(False, waits)
    if not unit.get("remote_ready"):
        return Answer(False, str(unit.get("publication") or UNPUBLISHED))
    return Answer(True)


def _compare(reader: _Reader, run: _Run) -> _Compare:
    """Whether this host is behind the published run, ahead of it, or both: its feature's
    files (quiet: in the `fr` checkout, committed or not; `repo`: in the workspace) and its
    workspace's product branch against the origin's."""
    behind = ahead = False
    if run.placement == paths.QUIET and run.commit is not None and run.local:
        from fr.placement.quiet import worktree_path

        dirs = feature_dirs(reader.main, paths.QUIET, run.commit, run.feature or "")
        behind, ahead = _files(worktree_path(reader.main), paths.MEMORY_REF, dirs)
    if run.workspace is not None and run.branch is not None:
        remote = f"refs/remotes/origin/{run.branch}"
        if run.placement == paths.REPO and run.commit is not None:
            copied = ("docs/fr", "docs/superpowers", ".fr")
            files = _files(run.workspace, remote, copied)
            behind, ahead = behind or files[0], ahead or files[1]
        if _sha(run.workspace, remote):
            head = _sha(run.workspace, "HEAD") or ""
            behind = behind or not _ancestor(run.workspace, remote, head)
            ahead = ahead or not _ancestor(run.workspace, head, remote)
        else:
            ahead = True
    return _Compare(behind, ahead)


def _files(checkout_root: Path, published_ref: str, dirs: tuple[str, ...]) -> tuple[bool, bool]:
    """(behind, ahead) of the files below *dirs* in *checkout_root* against *published_ref*:
    behind when the last published commit that touched them is not here, ahead when this
    checkout changed them since what it shares with the published ref."""
    last = git_answer(
        checkout_root, "log", "-1", "--format=%H", published_ref, "--", *dirs
    ).stdout.strip()
    behind = bool(last) and not _ancestor(checkout_root, last, "HEAD")
    base = published_ref
    if behind:
        base = git_answer(checkout_root, "merge-base", published_ref, "HEAD").stdout.strip()
    changed = (
        bool(base)
        and git_answer(checkout_root, "diff", "--quiet", base, "--", *dirs).returncode != 0
    )
    untracked = git_answer(
        checkout_root, "ls-files", "--others", "--exclude-standard", "--", *dirs
    ).stdout.strip()
    return behind, changed or bool(untracked)


def _ancestor(root: Path, older: str, newer: str) -> bool:
    return git_answer(root, "merge-base", "--is-ancestor", older, newer).returncode == 0


def _sha(root: Path, ref: str) -> str | None:
    found = git_answer(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return found.stdout.strip() or None


def _stealth_live(reader: _Reader, run: _Run) -> bool:
    """A stealth run is live while its tracking branch's feature has not merged."""
    from fr.placement.live import ForgeHistoryError, LiveFeatures
    from fr.placement.view import placement_view

    assert run.workspace is not None
    try:
        live = LiveFeatures(placement_view(run.workspace))
        if (run.feature or "") not in live.layout.index.entries:
            return True  # not pushed yet: this host's alone
        return live.state(run.feature or "", reader.forge or _NoForge()) == "live"
    except ForgeHistoryError as exc:
        reader.refuse(run.id, exc, transient=True)
    except (SettingsError, OSError, subprocess.SubprocessError) as exc:
        reader.refuse(run.id, exc)
    return False
