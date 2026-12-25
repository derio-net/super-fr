"""`fr archive` library — gate check, git mv, spec-archival sweep.

The lifecycle step the 2026-06-05 postmortem found missing: completed
plans move to `docs/fr/implemented/plans/`, and a spec whose
rows are all implemented follows to `implemented/specs/`. Moves are
`git mv` (rename history survives); committing is the operator's job.

The gate is `fr.render.archive_gate` — shared with the apply/status
nudge so the three surfaces can't disagree. The spec decision is
`fr.migrate._spec_fully_implemented` — shared with `fr migrate dirs`.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fr._hosts import without_url_creds
from fr.artifacts.layout import Layout, layout_at, layout_for, repo_rel
from fr.artifacts.paths import outside_repo, plan_id, spec_id
from fr.git import (
    GIT_TIMEOUT_SECONDS,
    GitRefusal,
    GitUnavailableError,
    git_answer,
    git_env,
    remote_default_ref,
    remote_name,
)
from fr.journal.model import archived_journal_path, journal_path, spec_journal_slug
from fr.migrate import DirsMove, MigrationError, _spec_fully_implemented
from fr.run.legacy import RunStateV4, RunStateV6, parse_run_state_v4, parse_run_state_v6
from fr.run.model import (
    RunState,
    RunStateError,
    archived_run_path,
    parse_run_state,
    run_path,
)

if TYPE_CHECKING:
    from fr.ghclient import GhClient
    from fr.journal.model import JournalEntry
    from fr.parser import Plan
    from fr.spec import Step
    from fr.states import GhState

__all__ = [
    "FETCH_TIMEOUT_SECONDS",
    "ArchiveError",
    "archive_blockers",
    "archive_journal",
    "DefaultRef",
    "MergeEvidence",
    "MoveLog",
    "SpecSweepResult",
    "archive_plan_dir",
    "archive_run_cursor",
    "completed_unarchived_plans",
    "deliver_done",
    "emitted_plan",
    "find_run_for_plan",
    "landed_for",
    "merge_evidence",
    "GitStatusError",
    "paths_dirty",
    "recording_moves",
    "undoing_staged_moves",
    "spec_archive_sweep",
    "missing_outcomes",
    "outcome_hold",
    "plan_spec_path",
    "run_branch",
    "run_spec_path",
]

PLANS_REL = Path(repo_rel("plan"))


def completed_unarchived_plans(repo_root: Path) -> list[str]:
    """Plan-dir names under ``docs/fr/plans/`` that are fully locally
    complete (#334).

    A plan counts iff it has at least one phase and *every* phase satisfies
    ``render.plan_locally_complete`` (``completion.at`` set, or all steps
    ticked). Deliberately offline (no gh observation, no ref).

    Local completeness is NOT "merged", and this is not the archive gate's
    answer: a plan can be complete in the working tree without ever having
    reached the default branch, and the mover must refuse that (#526/#544).
    "Merged" has one definition, ``merge_evidence``, whose ``complete_on_ref``
    applies this same per-phase predicate to the default ref's copy of the
    plans — the tripwire's signal. Malformed plan dirs are skipped, not
    flagged — a parse failure is a different problem and must not wedge the
    check red.
    """
    return [
        name
        for name, plan in _parsed_plans(layout_for(repo_root, read_only=True))
        if plan is not None and _fully_complete(plan)
    ]


def _parsed_plans(layout: Layout) -> Iterator[tuple[str, Plan | None]]:
    """Every plan dir (one with a ``_meta.yaml``) ``layout`` holds, by its id, sorted,
    with its parse — ``None`` when the current parser rejects it."""
    from fr.parser import PlanSchemaError, parse

    for name, plan_dir in sorted(layout.held("plan").items()):
        if not (plan_dir / "_meta.yaml").exists():
            continue
        try:
            yield name, parse(plan_dir)
        except PlanSchemaError:
            yield name, None


def _complete_phases(plan: Plan) -> frozenset[int]:
    """Phase numbers ``render.plan_locally_complete`` accepts."""
    from fr.render import plan_locally_complete

    return frozenset(p.phase.number for p in plan.phases if plan_locally_complete(p))


def _fully_complete(plan: Plan) -> bool:
    """At least one phase, and every phase locally complete."""
    return bool(plan.phases) and len(_complete_phases(plan)) == len(plan.phases)


# --- merge evidence: the one definition of "merged" (spec 2026-09-23 §3.A) ---

FETCH_TIMEOUT_SECONDS = 30
"""Cap on `_fetch`: a hanging fetch must not stall `fr status` (spec §4)."""


@dataclass(frozen=True)
class DefaultRef:
    ref: str
    """e.g. ``origin/main``: a remote-tracking ref, never a local branch."""
    sha: str
    """Short SHA read, so a stale ref is visible in output."""


@dataclass(frozen=True)
class MergeEvidence:
    """What the default branch's remote-tracking ref says has landed.

    ``ref is None`` means "unknown" — never "merged" — and ``ref_error`` says
    why. A failed fetch is not fatal: ``fetch_error`` is set and every set
    below is read from the stale local ref.
    """

    ref: DefaultRef | None
    ref_error: str | None
    fetched: bool
    """A fetch was attempted and succeeded."""
    fetch_error: str | None
    """A fetch was attempted and failed (offline, auth, timeout)."""
    landed_phases: Mapping[str, frozenset[int]]
    """Plan name → phase numbers locally complete on the ref."""
    agentic_landed: frozenset[str]
    """Plans on the ref whose every agentic phase is in ``landed_phases``.

    Manual phases are excluded: fr-goal ships its trailing ``[manual]`` phase
    unticked and the operator ticks it after merge, so requiring it on the ref
    would make every fr-goal plan unarchivable. A plan with no agentic phase is
    landed once its dir exists on the ref. Judged from the REF's copy of the
    plan: a phase that exists only in the working tree is not in it, so a
    caller judging a local phase must consult ``landed_phases``.
    """
    complete_on_ref: frozenset[str]
    """Plans with EVERY phase (manual included) complete on the ref."""
    unparsed_on_ref: tuple[str, ...]
    """Ref-side plan dirs the current fr could not parse — reported, never
    silently treated as unmerged."""


def _fetch(repo_root: Path, remote: str) -> None:
    """``git fetch`` the default remote, prompt-free and time-boxed.

    A module-level seam (the ``_make_gh_client`` pattern) so tests never touch
    a network. Raises ``CalledProcessError``/``TimeoutExpired``/``OSError`` on
    failure; ``merge_evidence`` records that and falls back to the local ref.
    A fetch moves only remote-tracking refs, so read-only callers stay so.
    """
    subprocess.run(
        ["git", "-C", str(repo_root), "fetch", "--quiet", "--no-tags", remote],
        check=True,
        capture_output=True,
        text=True,
        timeout=FETCH_TIMEOUT_SECONDS,
        env=git_env({"GIT_TERMINAL_PROMPT": "0"}),
    )


def _describe_fetch_failure(e: Exception) -> str:
    if isinstance(e, subprocess.TimeoutExpired):
        return f"git fetch timed out after {e.timeout:g}s"
    if isinstance(e, subprocess.CalledProcessError):
        detail = without_url_creds(e.stderr.strip()) if isinstance(e.stderr, str) else ""
        return f"git fetch failed (exit {e.returncode})" + (f": {detail}" if detail else "")
    return f"git fetch could not run: {e}"


def _unknown(reason: str, *, fetched: bool, fetch_error: str | None) -> MergeEvidence:
    """Evidence for an unresolvable ref: "unknown", with nothing merged."""
    return MergeEvidence(
        ref=None,
        ref_error=reason,
        fetched=fetched,
        fetch_error=fetch_error,
        landed_phases={},
        agentic_landed=frozenset(),
        complete_on_ref=frozenset(),
        unparsed_on_ref=(),
    )


def merge_evidence(repo_root: Path, *, fetch: bool) -> MergeEvidence:
    """The single definition of "merged": plans as they exist on the default
    branch's remote-tracking ref (spec 2026-09-23 §3.A).

    With ``fetch=True`` the default remote is fetched first through ``_fetch``;
    a failure degrades to the local ref with ``fetch_error`` set. The ref's
    ``docs/fr/plans`` tree is materialised with ``git archive`` and
    parsed per phase — the evidence is plan CONTENT on the ref, not commit
    ancestry, so a squash merge counts.
    """
    fetched = False
    fetch_error: str | None = None
    try:
        remote = remote_name(repo_root)
        if isinstance(remote, GitRefusal):
            return _unknown(remote.reason, fetched=False, fetch_error=None)
        if remote is None:
            return _unknown(
                "no git remote, so nothing can be shown to have merged",
                fetched=False,
                fetch_error=None,
            )
        if fetch:
            try:
                _fetch(repo_root, remote)
                fetched = True
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
                fetch_error = _describe_fetch_failure(e)
        ref = remote_default_ref(repo_root)
        if isinstance(ref, GitRefusal):
            return _unknown(ref.reason, fetched=fetched, fetch_error=fetch_error)
        if ref is None:
            return _unknown(
                f"no remote-tracking default branch for {remote} "
                f"(no {remote}/HEAD and no {remote}/main|master|trunk|develop)",
                fetched=fetched,
                fetch_error=fetch_error,
            )
        sha = git_answer(repo_root, "rev-parse", "--short", ref).stdout.strip()
        landed, agentic, complete, unparsed = _plans_on_ref(repo_root, ref)
    except GitUnavailableError as e:
        return _unknown(str(e), fetched=fetched, fetch_error=fetch_error)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        return _unknown(
            f"could not read the plans on {ref}: {e}", fetched=fetched, fetch_error=fetch_error
        )
    return MergeEvidence(
        ref=DefaultRef(ref=ref, sha=sha),
        ref_error=None,
        fetched=fetched,
        fetch_error=fetch_error,
        landed_phases=landed,
        agentic_landed=agentic,
        complete_on_ref=complete,
        unparsed_on_ref=unparsed,
    )


def landed_for(evidence: MergeEvidence, name: str) -> frozenset[int] | None:
    """Phase numbers of plan ``name`` locally complete on the ref; ``None``
    when the ref itself is unknown (never "merged"). A plan absent from the
    ref has an empty set, not ``None``: its merge state is known — unmerged."""
    if evidence.ref is None:
        return None
    return evidence.landed_phases.get(name, frozenset())


def archive_blockers(plan: Plan, observed: GhState, evidence: MergeEvidence) -> tuple[str, ...]:
    """``render.archive_gate`` fed from one ``MergeEvidence`` (#544).

    The single adapter the three gate surfaces share — `fr archive`, the
    `fr status <plan>` nudge + ``archive_ready``, and `fr apply`'s nudge — so
    each passes the same ``landed``, ref name and unknown-reason. Callers
    compute ``evidence`` ONCE per invocation (``merge_evidence(fetch=True)``).
    """
    from fr.render import archive_gate

    return archive_gate(
        plan,
        observed,
        landed=landed_for(evidence, plan_id(plan.dir)),
        ref=evidence.ref.ref if evidence.ref else "the default branch",
        unknown_reason=evidence.ref_error,
    )


_PlanSets = tuple[dict[str, frozenset[int]], frozenset[str], frozenset[str], tuple[str, ...]]


def _plans_on_ref(repo_root: Path, ref: str) -> _PlanSets:
    """Materialise ``ref``'s plans tree in a temp dir and judge it per phase.

    Returns ``(landed_phases, agentic_landed, complete_on_ref,
    unparsed_on_ref)``; all empty when the ref has no plans tree.
    """
    listed = git_answer(repo_root, "ls-tree", "-d", ref, "--", str(PLANS_REL))
    if listed.returncode != 0 or not listed.stdout.strip():
        return {}, frozenset(), frozenset(), ()

    landed: dict[str, frozenset[int]] = {}
    agentic: set[str] = set()
    complete: set[str] = set()
    unparsed: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        archived = subprocess.run(
            ["git", "-C", str(repo_root), "archive", ref, "--", str(PLANS_REL)],
            env=git_env(),
            capture_output=True,
            check=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
        subprocess.run(
            ["tar", "-x", "-C", td],
            input=archived.stdout,
            capture_output=True,
            check=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
        for name, plan in _parsed_plans(layout_at(Path(td))):
            if plan is None:
                unparsed.append(name)
                continue
            done = _complete_phases(plan)
            landed[name] = done
            if all(p.phase.number in done for p in plan.phases if p.phase.tag == "agentic"):
                agentic.add(name)
            if _fully_complete(plan):
                complete.add(name)
    return landed, frozenset(agentic), frozenset(complete), tuple(unparsed)


class ArchiveError(Exception):
    pass


@dataclass(frozen=True)
class SpecSweepResult:
    moves: tuple[DirsMove, ...]
    notes: tuple[str, ...]


class GitStatusError(ArchiveError):
    """git could not report a path's status: a refusal, never "clean"."""


def _checkout_of(repo_root: Path, path: Path) -> Path:
    """Ask from the nearest existing directory, even for nested linked worktrees.

    A missing path may be a deletion. A symlink is itself a tracked path, not
    an invitation to check the worktree at the other end.
    """
    anchor = path
    while (
        anchor != repo_root
        and anchor.parent != anchor
        and (anchor.is_symlink() or not anchor.is_dir())
    ):
        anchor = anchor.parent
    return anchor


def paths_dirty(repo_root: Path, *paths: Path) -> bool:
    """True iff `git status --porcelain` reports changes under any path, each asked of
    the checkout that holds it. `GitStatusError` when git cannot answer."""
    groups: dict[Path, list[str]] = {}
    for p in paths:
        p = Path(os.path.abspath(repo_root / p))
        groups.setdefault(_checkout_of(repo_root, p), []).append(str(p))
    for checkout, group in groups.items():
        done = subprocess.run(
            [
                "git",
                "-C",
                str(checkout),
                "status",
                "--porcelain",
                "--untracked-files=normal",
                "--",
                *group,
            ],
            env=git_env(),
            check=False,
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            raise GitStatusError(
                f"cannot read the git status of {', '.join(group)} in {checkout}: "
                f"{(done.stderr or '').strip() or f'git exited {done.returncode}'}"
            )
        if done.stdout.strip():
            return True
    return False


@dataclass
class MoveLog:
    """The ``(src_rel, dst_rel)`` pairs ``_git_mv`` staged, in order — and the
    `(scope, slug)` journals a hold wrote an `owed` entry into, which the owed
    filing reads beside the moved ones (spec 2026-10-11-debt-engine R22)."""

    moves: list[tuple[Path, Path]] = field(default_factory=list)
    owed_journals: list[tuple[str, str]] = field(default_factory=list)
    # `_keep_live_root`'s staged `.gitkeep`s, so R7's undo takes them back too:
    # `(len(moves) when staged, repo-relative path, whether fr created the file)`.
    keeps: list[tuple[int, Path, bool]] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.moves)


_MOVE_LOG: ContextVar[MoveLog | None] = ContextVar("fr_archive_move_log", default=None)


@contextmanager
def recording_moves() -> Iterator[MoveLog]:
    """Record every ``_git_mv`` made inside the block (spec 2026-10-06 §0)."""
    log = MoveLog()
    token = _MOVE_LOG.set(log)
    try:
        yield log
    finally:
        _MOVE_LOG.reset(token)


def note_owed_journal(scope: str, slug: str) -> None:
    """Tell the current archive's follow-ups that `scope/slug` holds owed work."""
    log = _MOVE_LOG.get()
    if log is not None and (scope, slug) not in log.owed_journals:
        log.owed_journals.append((scope, slug))


def _git_mv(repo_root: Path, src_rel: Path, dst_rel: Path) -> None:
    (repo_root / dst_rel).parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            ["git", "-C", str(repo_root), "mv", str(src_rel), str(dst_rel)],
            env=git_env(),
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        raise ArchiveError(
            f"git mv {src_rel} -> {dst_rel} failed: {(e.stderr or '').strip()}"
        ) from e
    log = _MOVE_LOG.get()
    if log is not None:
        log.moves.append((src_rel, dst_rel))


def _keep_live_root(repo_root: Path, plan_dir: Path) -> None:
    """Leave a staged `.gitkeep` when archiving emptied the live plans root (super-fr#1277).

    Git tracks no empty directory, so without it a fresh clone has no
    `docs/fr/plans` and the edit gate reads the repo as not fr-enabled. Acts only
    on the root `fr archive` itself reads. A `.gitkeep` that exists as anything but a
    regular file (a symlink included, dangling or not) is left alone and unstaged, and the
    create refuses to follow one; an existing regular one is staged, so an untracked copy
    still reaches the archive's commit (review p1-r1).

    Best effort: it never fails the archive (the plan has already moved), but a step that
    fails says so on stderr, naming the path and the cause, because the result is the
    silent ungated clone this exists to prevent (review l-errors-r1).
    """
    live_root = layout_for(repo_root).path("plan")
    # Compared resolved, then used as fr computes it: a caller may reach the plan through
    # a symlinked prefix (macOS `/var` vs `/private/var`) that `repo_root` does not carry
    # (independent review of #1478, item 3).
    if plan_dir.parent.resolve() != live_root.resolve():
        return
    keep = live_root / ".gitkeep"
    rel = keep.relative_to(repo_root)
    linked = _symlinked_component(repo_root, live_root)
    if linked is not None:
        # super-fr#1483: `O_NOFOLLOW` guards only `.gitkeep` itself; a link above it
        # would be followed by mkdir/iterdir/open and the file written elsewhere.
        _warn_live_root(rel, f"{linked} is a symbolic link, so fr will not write through it")
        return
    created = False
    try:
        live_root.mkdir(parents=True, exist_ok=True)
        if any(e.name != ".gitkeep" for e in live_root.iterdir()):
            return
        try:
            if not stat.S_ISREG(os.lstat(keep).st_mode):
                return
        except FileNotFoundError:
            flags = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY
            os.close(os.open(keep, flags, 0o644))
            created = True
    except OSError as e:
        _warn_live_root(rel, f"could not write it: {e}")
        return
    added = subprocess.run(
        ["git", "-C", str(repo_root), "add", "--", str(rel)],
        env=git_env(),
        check=False,
        capture_output=True,
        text=True,
    )
    if added.returncode != 0:
        _warn_live_root(rel, f"git add failed: {(added.stderr or '').strip()}")
    log = _MOVE_LOG.get()
    if log is not None and (created or added.returncode == 0):
        log.keeps.append((len(log.moves), rel, created))


def _symlinked_component(repo_root: Path, target: Path) -> Path | None:
    """The first path component of *target* below *repo_root* that is a symbolic
    link (repo-relative), else None. A component that does not exist yet is not a
    link, and nothing below it can be one either."""
    current = repo_root
    for part in target.relative_to(repo_root).parts:
        current = current / part
        try:
            if stat.S_ISLNK(os.lstat(current).st_mode):
                return current.relative_to(repo_root)
        except FileNotFoundError:
            return None
    return None


def _warn_live_root(rel: Path, cause: str) -> None:
    print(
        f"fr archive: warning: {rel} not staged ({cause}); commit it yourself, or a fresh "
        "clone of a repo with no devcontainer profile reads as not fr-enabled (super-fr#1277)",
        file=sys.stderr,
    )


def archive_plan_dir(repo_root: Path, plan_dir: Path) -> Path:
    """`git mv` an active plan dir to implemented/plans/. Returns the new path.

    Caller has already run the archive gate and the dirty check.
    """
    try:
        src_rel = plan_dir.resolve().relative_to(repo_root)
    except ValueError as e:
        # `fr archive /path/in/another/repo` (or wrong cwd): a clean
        # refusal, not a traceback (review finding, 2026-06-06).
        raise ArchiveError(
            f"plan dir {plan_dir} is not under this repo root ({repo_root}); "
            f"run fr archive from the repo that owns the plan"
        ) from e
    dst_rel = Path(repo_rel("plan-archived", plan_dir.name))
    if (repo_root / dst_rel).exists():
        # A prior botched archive (copied to implemented/ but never removed
        # from plans/) leaves a duplicate; `git mv` would nest src INTO the
        # existing dir (implemented/plans/X/X), corrupting the tree. Refuse
        # with a clear next step instead. (#334)
        raise ArchiveError(
            f"destination already exists: {dst_rel} — this plan appears already "
            f"archived. Remove the stale plans/ copy ({src_rel}) instead "
            f"(e.g. `git rm -r {src_rel}`)."
        )
    with _own_log() as log:
        start = len(log.moves)
        try:
            _git_mv(repo_root, src_rel, dst_rel)
            _keep_live_root(repo_root, plan_dir)
            _archive_journal(repo_root, "plan", plan_dir.name)
            _archive_run(repo_root, src_rel)
        except BaseException as e:
            # R7: any failure — not only an `ArchiveError` — leaves the index as it was.
            _undo_staged(repo_root, log, start, e)
            raise
    return repo_root / dst_rel


@contextmanager
def undoing_staged_moves(repo_root: Path) -> Iterator[None]:
    """R7 for a whole single-plan archive: on any exception or non-zero
    `typer.Exit`, every move staged inside the block is reversed (newest
    first) before the failure propagates."""
    with _own_log() as log:
        start = len(log.moves)
        try:
            yield
        except BaseException as e:
            # a `typer.Exit` carrying code 0 is a normal early return, not a failure
            if type(e).__name__ != "Exit" or getattr(e, "exit_code", True):
                _undo_staged(repo_root, log, start, e)
            raise


@contextmanager
def _own_log() -> Iterator[MoveLog]:
    """The current move log, or a private one when nothing is recording, so the
    moves a plan archive staged are always known to it."""
    log = _MOVE_LOG.get()
    if log is not None:
        yield log
        return
    with recording_moves() as own:
        yield own


def _reverse_mv(repo_root: Path, src_rel: Path, dst_rel: Path) -> str | None:
    """`git mv dst src`, undoing one staged move. The error text, or `None`."""
    done = subprocess.run(
        ["git", "-C", str(repo_root), "mv", str(dst_rel), str(src_rel)],
        env=git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    return None if done.returncode == 0 else (done.stderr or "").strip() or "git mv failed"


def _unstage_keep(repo_root: Path, rel: Path, created: bool) -> str | None:
    """Undo `_keep_live_root`: the index entry back to HEAD's, and the file removed when
    fr created it. The error text, or `None`."""
    done = subprocess.run(
        ["git", "-C", str(repo_root), "reset", "-q", "--", str(rel)],
        env=git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        # No HEAD yet: nothing to reset to, so drop the index entry instead.
        done = subprocess.run(
            [
                "git",
                "-C",
                str(repo_root),
                "rm",
                "-q",
                "--cached",
                "--ignore-unmatch",
                "--",
                str(rel),
            ],
            env=git_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            return (done.stderr or "").strip() or "git reset failed"
    if created:
        try:
            (repo_root / rel).unlink(missing_ok=True)
        except OSError as e:
            return f"could not remove it: {e}"
    return None


def _undo_staged(repo_root: Path, log: MoveLog, start: int, error: BaseException) -> None:
    """R7: a plan archive that fails after staging part of its moves leaves the
    index as it was. Reverses `log.moves[start:]`, newest first, and extends
    `error` with each staged path it could not put back."""
    stuck: list[str] = []
    # A `.gitkeep` was staged after the move that emptied the plans root, so it goes
    # first: unstaged back to HEAD, and deleted when fr created it.
    for entry in reversed([k for k in log.keeps if k[0] > start]):
        _, rel, created = entry
        why = _unstage_keep(repo_root, rel, created)
        if why is None:
            log.keeps.remove(entry)
        else:
            stuck.append(f"{rel} (staged by the archive: {why})")
    for src, dst in reversed(log.moves[start:]):
        why = _reverse_mv(repo_root, src, dst)
        if why is None:
            log.moves.remove((src, dst))
        else:
            stuck.append(f"{dst} (staged from {src}: {why})")
    if stuck:
        error.args = (
            f"{error}; these staged changes could not be undone, put them back by hand: "
            + "; ".join(stuck),
        )


def find_run_for_plan(
    repo_root: Path, plan_rel: Path, *, branch: str | None = None, raw: bool = False
) -> str | None:
    """The id of the run whose recorded `emitted.plan` points at `plan_rel`,
    or `None` if no run file references it (a plan not born from `fr run
    start` — the common case today, and a correct no-op).

    Matches by DATA — the `plan` step's `emitted` artifact every run file
    already carries (spec §4.B) — never by a name/slug convention. A run id
    is `<date>-<flattened-branch>` (`fr.run.steps.derive_run_id`)
    and a plan slug is authored independently by whatever agent step
    creates it; the two share no naming relationship in real use (Phase 7
    review finding: a name-keyed lookup silently never matched). A
    malformed run file is skipped, not fatal to archival — a parse failure
    there is a different problem.

    Public (it was `_find_run_for_plan` until the 2026-08-30 §3.E adoption
    work) because `fr.run.adopt` asks the same question from the other end —
    "does this plan already have a run?" — and a second implementation of
    the match would be a second chance to key it on a name.

    Under quiet and stealth a feature that was taken over has a run of each branch: the
    newest one of *branch* then, or the newest of all where it has none.

    A run's id is its cursor's `run:` only where the layout files that id at the cursor's path,
    else the name the layout serves it by (`fr.run.cursors.checked_run_id`, #2052), so the
    archive moves and names the cursor that emitted the plan, never another run's. With *raw*,
    the cursor's own `run:` as written: `fr run adopt --supersede` refuses a cursor whose name
    disagrees with it, and needs the field to tell (`fr.run.adopt._owning_old_cursor`).
    """
    from functools import partial

    from fr.artifacts.layout import names_run
    from fr.run.cursors import checked_run_id

    layout = layout_for(repo_root, read_only=True)
    target, feature = _plan_named(layout, str(plan_rel))
    matches: list[tuple[bool, str, str]] = []
    for served, run_file in layout.held("run", feature=feature).items():
        state = _read_any_version(run_file.read_text())
        if state is None:
            continue
        named = partial(names_run, layout, served, feature=feature)
        run_id = state.run if raw else checked_run_id(served, state.run, named)
        for record in state.steps.values():
            plan = (record.emitted or {}).get("plan")
            if plan and _plan_named(layout, str(plan))[0] == target:
                if layout.archives or branch is None:
                    return run_id
                matches.append((state.branch == branch, state.started, run_id))
                break
    return max(matches)[2] if matches else None


def _plan_named(layout: Layout, rel: str) -> tuple[str, str | None]:
    """What identifies the plan at *rel*, so that two spellings of one compare equal, and the
    feature it is in: under `repo` its path, below the live root's name, and in no feature."""
    from fr.settings import SettingsError

    if layout.archives:
        return _emitted(rel), None
    try:
        path = layout.emitted(rel.rstrip("/"))
    except SettingsError:
        return rel, None
    home, found = layout.home_of(path), layout.id_of(path)
    return (found[1] if found is not None else rel), home.feature if home is not None else None


def _emitted(path: str) -> str:
    """An `emitted` path as the live model reads it: below the new root (spec
    2026-12-09-quiet-cutover R48; the frozen readers keep a cursor's old-root bytes)."""
    from fr.artifacts.paths import from_old_root

    path = path.rstrip("/")
    return from_old_root(path) or path


def emitted_plan(cursor: Path) -> str | None:
    """The plan path a run cursor's steps recorded as `emitted.plan`, or
    `None` when the file is unreadable, not a cursor of any version, or names
    no plan. The reverse question of `find_run_for_plan`, read the same way —
    by data, never by a name convention — so `fr archive --branch` can say
    which plan an unmoved run or usage file follows (2026-09-28-closeout-always
    §B.4)."""
    try:
        state = _read_any_version(cursor.read_text())
    except OSError:
        return None
    if state is None:
        return None
    for record in state.steps.values():
        plan = (record.emitted or {}).get("plan")
        if plan:
            return _emitted(str(plan))
    return None


def deliver_done(cursor: Path) -> bool:
    """True iff `cursor`'s `deliver` step is recorded `done`, read the same
    way as `emitted_plan` (any cursor version, never the live model alone).
    `False` when the file is unreadable, not a cursor, or has no `deliver`
    step — an unfinished or unrecognized cursor is never treated as orphaned
    (2026-09-28-closeout-always §C's no-named-plan orphan-run rule)."""
    try:
        state = _read_any_version(cursor.read_text())
    except OSError:
        return False
    if state is None:
        return False
    record = state.steps.get("deliver")
    return record is not None and record.state == "done"


def run_branch(cursor: Path) -> str | None:
    """The `branch` `cursor` records, read like `deliver_done` (any cursor
    version). `None` when unreadable, not a cursor, or it records none."""
    try:
        state = _read_any_version(cursor.read_text())
    except OSError:
        return None
    return getattr(state, "branch", None) if state is not None else None


def _read_any_version(text: str) -> RunState | RunStateV6 | RunStateV4 | None:
    """`text` as a run cursor of ANY version, or `None` if it is not one.

    A cursor fr has not migrated yet is still a cursor. The live model is the
    current shape only (`run` 5 removed `items`/`dispatch`/`accounting`), so
    reading with it alone made every stale cursor look like NO cursor — and
    `fr migrate artifacts` then offered to adopt plans that already had one.
    For a cursor the 4 -> 5 rewrite refuses, which stays v4 indefinitely,
    `--adopt` would have written a second cursor for the same plan.

    `emitted.plan` and `run` are the same facts in every version, so the match
    falls back to the frozen readers (`fr.run.legacy`: v5/v6, then v1-v4).
    Not a migration, and
    nothing is written: this only answers "whose cursor is this?".
    """
    try:
        return parse_run_state(text)
    except RunStateError:
        pass
    try:
        return parse_run_state_v6(text)
    except RunStateError:
        pass
    try:
        return parse_run_state_v4(text)
    except RunStateError:
        return None


def _archive_run(repo_root: Path, plan_rel: Path) -> None:
    """Move the run-state file that created `plan_rel` (if any) to
    implemented/runs/, alongside its plan. A no-op when no run file
    references this plan, or when the destination already holds one (a
    re-run) — same shape as `_archive_journal`.
    """
    run_id = find_run_for_plan(repo_root, plan_rel)
    if run_id is None:
        return
    if run_path(repo_root, run_id).exists():
        archive_run_cursor(repo_root, run_id)


def archive_run_cursor(repo_root: Path, run_id: str) -> None:
    """Move run `run_id`'s cursor to implemented/runs/, carrying its usage
    file (`_archive_usage`). With the cursor already archived, a usage file,
    PR body render or shape file left live is moved on its own. A no-op when the
    destination already holds a cursor (a re-run) — the caller sees the live file
    remain.

    Public so `fr archive --branch` can move an orphan cursor — one whose
    `emitted.plan` is already archived (2026-09-28-closeout-always §C's
    orphan rule; review p2 #2) — through the same path a plan move uses.
    """
    src = run_path(repo_root, run_id)
    dst = archived_run_path(repo_root, run_id)
    if not src.exists():
        if dst.exists():
            _archive_usage(repo_root, dst, run_id)
            _archive_pr_body(repo_root, run_id)
            _archive_shape(repo_root, run_id)
        return
    if dst.exists():
        return
    _archive_usage(repo_root, src, run_id)
    dst.parent.mkdir(parents=True, exist_ok=True)
    _git_mv(repo_root, src.relative_to(repo_root), dst.relative_to(repo_root))
    _archive_pr_body(repo_root, run_id)
    _archive_shape(repo_root, run_id)


def _archive_pr_body(repo_root: Path, run_id: str) -> None:
    """Carry the run's durable PR body render (`forge.pr_body: minimal`, spec
    2026-11-04-repo-feature-settings R10) to implemented/runs/ beside its cursor."""
    from fr.record.pr_body import durable_pr_body_path

    _archive_beside_cursor(repo_root, run_id, durable_pr_body_path(repo_root, run_id))


def _archive_shape(repo_root: Path, run_id: str) -> None:
    """Carry the run's shape file (spec 2026-11-24-show-me-visuals R12) to
    implemented/runs/ beside its cursor."""
    from fr.shape import shape_path

    _archive_beside_cursor(repo_root, run_id, shape_path(repo_root, run_id))
    from fr.artifacts.layout import layout_for

    for kind in ("followup", "tester-results"):
        _archive_beside_cursor(repo_root, run_id, layout_for(repo_root).path(kind, run_id))


def _archive_beside_cursor(repo_root: Path, run_id: str, src: Path) -> None:
    """Move `src`, a file kept beside the run's live cursor, beside the archived one.
    Staged first, like the usage file, so an uncommitted file moves too; an existing
    destination is left alone (a re-run)."""
    if not src.is_file():
        return
    dst = archived_run_path(repo_root, run_id).with_name(src.name)
    if dst.exists():
        return
    rel = src.relative_to(repo_root)
    subprocess.run(["git", "-C", str(repo_root), "add", "--", str(rel)], env=git_env(), check=False)
    _git_mv(repo_root, rel, dst.relative_to(repo_root))


def _archive_usage(repo_root: Path, cursor: Path, run_id: str) -> None:
    """Capture the run's evidenced sessions into its usage file, then move the
    file to implemented/usage/ with the plan (spec 2026-09-25 §5.B.3). Never the
    closeout process's own session: whoever closes a run out is not evidence
    that it ran in their session (spec 2026-10-02-opencode-observe-2 §C, #848).
    The capture never fails the archive; the move is staged like every other."""
    import os

    from fr.usage.capture import capture
    from fr.usage.file import archived_usage_path, usage_path

    src = usage_path(repo_root, run_id)
    dst = archived_usage_path(repo_root, run_id)
    if dst.exists():
        return
    try:
        state = parse_run_state(cursor.read_text())
    except OSError, RunStateError:
        state = None
    if state is not None:
        written = capture(repo_root, state, "closeout", os.environ, ambient=False)
        if written is not None:
            _note_unpriced(written, state, os.environ)
    if not src.exists():
        return
    rel = src.relative_to(repo_root)
    subprocess.run(["git", "-C", str(repo_root), "add", "--", str(rel)], env=git_env(), check=False)
    _git_mv(repo_root, rel, dst.relative_to(repo_root))


def _note_unpriced(path: Path, state: RunState, env: Mapping[str, str]) -> None:
    """Name the sessions the closeout capture read no dollars for (gh#756).

    #682's closeout ran a second before the delivering session exited, and
    Claude Code writes a session's dollars only at exit: the archived file kept
    `usd: null` and nothing said so. Says it; never fails the archive."""
    import sys

    from fr.usage.capture import this_host, unpriced_sessions
    from fr.usage.file import load_usage

    try:
        usage = load_usage(path)
        mine = usage.host(this_host(state.run, env)) if usage is not None else None
        sessions = unpriced_sessions(mine) if mine is not None else []
    except Exception:  # noqa: BLE001 — a note is not worth failing an archive
        return
    if sessions:
        print(
            f"fr archive: no dollars yet for session(s) {', '.join(sessions)} of run "
            f"{state.run}: a harness may write a session's cost only when it exits "
            "(Claude Code does). The next `fr archive` here will price it (or run "
            "`fr usage backfill`).",
            file=sys.stderr,
        )


def archive_journal(repo_root: Path, scope: str, slug: str) -> None:
    """Move a scoped journal to implemented/journals/<scope-dir>/.

    A no-op when no journal exists (back-compat with pre-journal plans/specs)
    or when the destination already holds one (a re-run). Path resolution is
    delegated to `fr.journal.model` so the layout has one source of truth
    (2026-07-22 fr-goal-subagent-execution spec §A).
    """
    src = journal_path(repo_root, scope, slug)  # type: ignore[arg-type]
    if not src.exists():
        return
    dst = archived_journal_path(repo_root, scope, slug)  # type: ignore[arg-type]
    if dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    _git_mv(repo_root, src.relative_to(repo_root), dst.relative_to(repo_root))


# The internal name every existing caller uses; `archive_journal` is the
# public one for callers outside this module (review p2 #5).
_archive_journal = archive_journal


def spec_archive_sweep(repo_root: Path, gh: GhClient | None) -> SpecSweepResult:
    """Move every spec whose rows are all implemented to implemented/specs/.

    Runs after plan moves (single archive or end of an `--all` sweep), so a
    spec whose last plans archived in the same run qualifies. Cross-repo
    rows resolve via the gh contents API when `gh` is given; unresolved
    rows leave the spec in place with a note — never a silent pass.

    A spec delivered in slices holds itself: a plan row whose File cell is a
    `pending`/`tbd` placeholder marks a decided-but-unbuilt slice and keeps
    the spec in place (a note is emitted) until that slice's plan is built and
    archived (#351).
    """
    moves: list[DirsMove] = []
    notes: list[str] = []
    for name, spec_path in layout_for(repo_root).held("spec").items():
        implemented, note = _spec_fully_implemented(spec_path, repo_root, gh)
        if implemented:
            src_rel = spec_path.relative_to(repo_root)
            dst_rel = Path(repo_rel("spec-archived", name))
            try:
                _git_mv(repo_root, src_rel, dst_rel)
            except ArchiveError as e:
                notes.append(str(e))
                continue
            # A spec journal is keyed by the bare feature slug, not the spec's
            # `<slug>-design` filename stem; strip the suffix so the move
            # resolves the real file and follows the spec into
            # implemented/journals/specs/ (2026-07-22 spec §A; #417).
            moves.append(DirsMove(src=src_rel, dst=dst_rel, kind="spec"))
            try:
                _archive_journal(repo_root, "spec", spec_journal_slug(spec_path.stem))
            except ArchiveError as e:  # review p3-r3(c): a note, never a traceback
                notes.append(f"{spec_path.name}: its journal stayed live — {e}")
        elif note and "no Implementation Plans rows" not in note:
            notes.append(f"{spec_path.name}: {note}")
    return SpecSweepResult(moves=tuple(moves), notes=tuple(notes))


# --- the Test Plan outcome hold (spec 2026-10-11-debt-engine §E, R19) -------

OUTCOME_PREFIX = "test-plan-step-"


def outcome_id(n: int) -> str:
    """The spec-journal entry id of Test Plan step `n`'s outcome."""
    return f"{OUTCOME_PREFIX}{n}"


def spec_slug_of(spec_path: Path) -> str:
    """The spec-journal slug of a spec file."""
    return spec_id(spec_path)


def resolve_local_spec(repo_root: Path, ref: str) -> Path | None:
    """`ref` (any spec-ref form) as a spec file this repo holds, live or
    archived; `None` for a cross-repo or unresolvable ref."""
    from fr import refs

    if not ref.strip() or ref.strip().startswith("-"):
        return None
    try:
        res = refs.resolve_spec_ref(ref, repo_root)
    except Exception:  # noqa: BLE001 — an unreadable ref is "no local spec", not a crash
        return None
    return res.path if res.path is not None and res.path.is_file() else None


def plan_spec_path(repo_root: Path, plan: Plan) -> Path | None:
    """The local spec a plan names in `_meta.yaml`, or `None`."""
    return resolve_local_spec(repo_root, plan.meta.spec) if plan.meta.spec else None


def run_files(repo_root: Path, run_id: str) -> tuple[Path, ...]:
    """Where the cursor of run *run_id* may be, from any checkout: live, then archived."""
    live = layout_for(repo_root, read_only=True).path("run", run_id)
    if outside_repo(repo_root) is not None:
        return (live,)
    return live, archived_run_path(repo_root, run_id)


def run_spec_path(repo_root: Path, run_id: str) -> Path | None:
    """The local spec a run cursor (live or archived, any version) recorded as
    `emitted.spec`, or `None`."""
    for cursor in run_files(repo_root, run_id):
        if not cursor.is_file():
            continue
        try:
            state = _read_any_version(cursor.read_text())
        except OSError:
            continue
        if state is None:
            continue
        for record in state.steps.values():
            spec = (record.emitted or {}).get("spec")
            if spec:
                return resolve_local_spec(repo_root, str(spec))
    return None


def outcomes_in(entries: Iterable[JournalEntry]) -> set[str]:
    """Ids of the Test Plan outcomes a spec journal's *entries* hold (any kind)."""
    return {e.id for e in entries if e.resolves is None and e.id.startswith(OUTCOME_PREFIX)}


def display_path(repo_root: Path, path: Path) -> str:
    """*path* relative to *repo_root* when it is inside it, for messages."""
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()


def missing_outcomes(repo_root: Path, spec_path: Path) -> list[Step]:
    """The spec's Test Plan steps with no recorded outcome (R19), in order.
    `fr.spec.TestPlanHeadingError` when the spec's heading is a near-miss."""
    from fr.journal.model import journal_entries
    from fr.settings import disabled
    from fr.spec import test_plan_steps

    if disabled(repo_root, "test_plan"):
        return []  # R7: the repo owes no Test Plan outcomes
    try:
        text = spec_path.read_text()
    except OSError:
        return []
    # A near-miss heading raises `TestPlanHeadingError`: never "no steps" (#1315).
    steps = test_plan_steps(text, source=display_path(repo_root, spec_path))
    if not steps:
        return []
    done = outcomes_in(journal_entries(repo_root, "spec", spec_slug_of(spec_path)))
    return [s for s in steps if outcome_id(s.n) not in done]


def outcome_command(selector: str, n: int) -> list[str]:
    """The commands that record step `n`'s outcome — one pasteable line per
    alternative (ran, owed, n/a); `selector` is `--run <id>` or `--spec <path>`."""
    base = f"fr closeout outcome {selector} --step {n}"
    return [
        f"{base} --ran --evidence '<what it showed>'",
        f"{base} --owed --why '<why not now>'",
        f"{base} --na --reason '<why it does not apply>'",
    ]


def outcome_selector(repo_root: Path, plan_rel: Path, spec_path: Path) -> str:
    """`--run <id>` when a run cursor created the plan, else `--spec <path>`."""
    run_id = find_run_for_plan(repo_root, plan_rel)
    if run_id:
        return f"--run {run_id}"
    try:
        if outside_repo(repo_root) is not None:
            return f"--spec {spec_id(spec_path)}"
        return f"--spec {spec_path.relative_to(repo_root).as_posix()}"
    except ValueError:
        return f"--spec {spec_path.as_posix()}"


def outcome_hold(repo_root: Path, plan: Plan, plan_rel: Path) -> list[str]:
    """Why `plan` cannot archive yet for want of Test Plan outcomes — a
    one-line reason, then one indented line per missing step and its command —
    or `[]` when nothing is missing (R19). Every archive mode calls this before
    it moves anything."""
    from fr.spec import TestPlanHeadingError

    spec = plan_spec_path(repo_root, plan)
    if spec is None:
        return []
    try:
        missing = missing_outcomes(repo_root, spec)
    except TestPlanHeadingError as e:
        # A near-miss heading holds the plan: archiving it would skip every step (#1315).
        return [str(e)]
    if missing:
        selector = outcome_selector(repo_root, plan_rel, spec)
        lines = [
            f"{spec.name}: Test Plan step(s) {', '.join(str(s.n) for s in missing)} have no "
            "recorded outcome"
        ]
        for s in missing:
            lines.append(f"    step {s.n}: {s.text}")
            lines.extend(f"      {cmd}" for cmd in outcome_command(selector, s.n))
        return lines
    # Review p3-r3(a): the outcomes are recorded, but a spec journal git does not
    # hold yet (an outcome written on the default branch, where fr never commits)
    # would break the spec sweep's `git mv` half-way. Refuse before any move.
    journal = journal_path(repo_root, "spec", spec_slug_of(spec))
    try:
        dirty = journal.exists() and paths_dirty(repo_root, journal)
    except GitStatusError as e:
        return [str(e)]
    if dirty:
        # Under quiet and stealth the journal sits in the feature root, not below
        # repo_root (`fr debt` reads this under every placement).
        return [
            f"{repo_rel('journal-specs', journal.stem)} holds uncommitted Test Plan outcomes — "
            "commit it on a branch (not the default branch), then re-run fr archive"
        ]
    return []


def unticked_manual_phases(plan: Plan, blockers: tuple[str, ...]) -> list[int]:
    """The `[manual]` phases holding `plan` when they are ALL that holds it
    (R22): every blocker names one of them. A plan held for anything else
    (an agentic phase open or unmerged) owes its manual phases nothing yet."""
    import re

    from fr.render import plan_locally_complete

    manual = [
        p.phase.number
        for p in plan.phases
        if p.phase.tag == "manual" and not plan_locally_complete(p)
    ]
    if not manual or not blockers:
        return []
    named: set[int] = set()
    for b in blockers:
        m = re.match(r"Phase (\d+):", b)
        if m is None:
            return []
        named.add(int(m.group(1)))
    return manual if named <= set(manual) else []


# Re-exported for callers that catch both error families with one except.
_ = MigrationError
